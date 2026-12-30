#!/usr/bin/env python3
"""Check the eval cases made from repeated owner corrections (issue #8207).

Each directory in ``evals/corrections/`` is one held-out case. ``evals/corrections/README.md``
states the rules for an author. This script enforces them without a model call:

1. **Traced.** The case names its correction in a ``correction:<key>`` tag, and
   ``provenance.json`` lists two or more distinct sessions that show it.
2. **More than one discriminating test.** Two or more ``regex`` graders on the last message each
   pass each good answer in ``controls.json`` and fail a bad one that no other grader fails. An
   LLM judge does not count.
3. **Class from runs.** The ``class:`` tag equals the class that the recorded runs give at the
   ``min-pass-rate:`` threshold. The runs hold their tokens and the digest of the task and
   graders that ran, so the runs of another case, or of an earlier draft, do not count.
4. **Held out.** No case or split in the trees that optimizers read (``TUNED``) uses a
   correction case. A case that stays out of them is one no optimizer sees.
5. **Frozen.** While a case exists, its prompt, graders, and controls do not change after the
   merge base. Only the ``class:`` tag can. To change more, retire the case and add another:
   cases rotate, graders do not. A new case with the runs of a merged one is that case renamed,
   and could take a threshold picked after its scores, so it is refused.
6. **Safe to run as a draft.** A case holds only the files of ``CASE_FILE`` and the prompt keys
   of ``PROMPT_KEYS``, asks only for the tools of ``CASE_TOOLS``, and publishes nothing.

EXIT CODES (ADR-035): 0 = no findings; 1 = findings; 2 = git or config error.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.eval.skill_cases import CaseTreeError, frontmatter_lines, load_case, parse_frontmatter

if TYPE_CHECKING:
    from collections.abc import Callable

ROOT = "evals/corrections"
TUNED = ("evals/skills", "evals/agents")
CORPUS_TAG = "corpus:correction"
KEY_TAG = "correction:"
RATE_TAG = "min-pass-rate:"
CLASS_TAG = "class:"
_RATE = re.compile(r"0?\.\d*[1-9]\d*|1(?:\.0+)?")
MIN_SESSIONS = 2
MIN_TESTS = 2
# Three runs in each arm once gave 3/3 with the plugin and 1/3 without it, a discriminator. Ten
# more in each arm made it 6/13 against 6/13, a both-fail (2026-12-29, issue #8207).
MIN_RUNS = 10
_FLAGS = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL}
# The host reads JavaScript patterns. There, \A is the letter A, and (?i) is an error.
_NOT_JS = re.compile(r"\\[AZUN]|\(\?[^:=!<]")
# The grader fields that ``digest`` holds. The gate refuses a grader with any other field,
# because an edit to it would not show in the digest.
GRADER_TYPES = ("regex", "llm")
GRADER_FIELDS = ("arm", "target", "pattern", "flags", "match")
# An agent drafts a case from text that an outside person can have written, and the case runs
# before a person reviews it. So it lists no tool that writes, runs a command, or uses the network.
CASE_TOOLS = frozenset({"Skill", "Read", "Glob", "Grep"})
_SETTINGS = ("max_turns", "allowed_tools", "artifact_publish")
PROMPT_KEYS = frozenset(("name", "description", "expected_outcome", "tags", *_SETTINGS))
# The host runs each prompt.md at any depth as a case, so no grader can have that name.
FROZEN_FILE = r"prompt\.md|controls\.json|graders/(?!(?i:prompt\.md))[^/]+\.md"
CASE_FILE = re.compile(rf"{FROZEN_FILE}|provenance\.json|graders")
NO_RUNS = "provenance.json has no runs: run this case"
TREE_FILES = ("README.md", "run.py", "__pycache__")
# A case name, and the key of a correction.
NAME_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def digest(prompt: str, graders: list[dict[str, Any]]) -> str:
    """Identify the task and graders of a run.

    ``graders`` has the shape of a host result: ``name``, ``type``, ``config``, and
    ``graderMarkdown`` for a judge. So one function reads both a result and the case files.

    Returns:
        A SHA-256 hex digest that does not depend on the order of the graders.
    """
    rows = sorted(
        [
            grader["name"],
            grader["type"],
            *(str(grader["config"].get(field) or "") for field in GRADER_FIELDS),
            str(grader.get("graderMarkdown") or "").strip(),
        ]
        for grader in graders
    )
    return hashlib.sha256(json.dumps([prompt.strip(), rows]).encode()).hexdigest()


_UNREADABLE = (OSError, ValueError, KeyError, TypeError, AttributeError, ZeroDivisionError)


def case_digest(case_dir: Path) -> str:
    """The digest of the committed files of a case.

    Returns:
        What ``digest`` gives for a host result of this exact case.
    """
    graders = []
    for path in sorted((case_dir / "graders").glob("*.md")):
        meta, body = parse_frontmatter(path.read_text(encoding="utf-8"), str(path))
        row = {"name": path.stem, "type": meta["type"], "config": meta, "graderMarkdown": body}
        graders.append(row)
    return digest(load_case(case_dir).body, graders)


def regex_passes(meta: dict[str, Any], answer: str) -> bool:
    """Whether a ``regex`` grader on the last message passes ``answer``.

    Returns:
        True for a pass.
    """
    flags = re.RegexFlag(0)
    for letter in str(meta.get("flags") or ""):
        flags |= _FLAGS[letter]
    if _NOT_JS.search(re.sub(r"\\[^AZUN]", "", str(meta["pattern"]))):
        raise re.error("the host reads JavaScript patterns, which have no such syntax")
    found = re.search(str(meta["pattern"]), answer, flags) is not None
    return found is (meta.get("match", "contains") == "contains")


def discriminating(case_dir: Path, controls: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Run each counted grader on the control answers.

    Returns:
        The names of the graders that pass each good answer and are the only one to fail some
        bad answer, then the problems of the others.

    Raises:
        TypeError: ``good`` or ``bad`` is not a list of answers.
    """
    for side in ("good", "bad"):
        if not isinstance(controls[side], list) or not controls[side]:
            raise TypeError(f"controls.{side} must be a list of answers")
    problems: list[str] = []
    fails: dict[str, set[int]] = {}
    for path in sorted((case_dir / "graders").glob("*.md")):
        meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"), str(path))
        if meta.get("type") != "regex" or meta.get("target") != "last_message":
            continue
        if meta.get("arm") != "both":
            problems.append(f"{path.name}: arm must be both, or the baseline is not graded")
            continue
        try:
            keeps = all(regex_passes(meta, good) for good in controls["good"])
            caught = {n for n, bad in enumerate(controls["bad"]) if not regex_passes(meta, bad)}
        except (re.error, KeyError) as exc:
            problems.append(f"{path.name}: cannot run the grader: {exc}")
            continue
        if not keeps or not caught:
            problems.append(f"{path.name}: must pass every good control and fail a bad one")
        else:
            fails[path.name] = caught
    good = []
    for name, caught in fails.items():
        if caught - set().union(*(other for key, other in fails.items() if key != name)):
            good.append(name)
        else:
            problems.append(f"{name}: needs an answer in controls.bad that only it fails")
    return good, problems


def _front(path: Path) -> tuple[dict[str, Any], bool]:
    text = path.read_bytes().decode("utf-8")
    # The host can end a line where this reader does not, and find another key there.
    if text.splitlines() != text.removesuffix("\n").split("\n"):
        raise ValueError(f"{path.name} holds a line break other than LF")
    keys = [line.partition(": ")[0] for line in frontmatter_lines(text, str(path))[0]]
    # The reader keeps the last copy of a key. The host can keep another one.
    return parse_frontmatter(text, str(path))[0], len(keys) != len(set(keys))


def _outside_digest(case_dir: Path) -> list[str]:
    problems = []
    for path in sorted((case_dir / "graders").glob("*.md")):
        meta, repeats = _front(path)
        extra = sorted(set(meta) - {"type", *GRADER_FIELDS})
        if meta.get("type") not in GRADER_TYPES or extra or repeats:
            problems.append(
                f"{path.name}: the digest covers only the types {', '.join(GRADER_TYPES)}"
                f" and the fields {', '.join(GRADER_FIELDS)}, each one time; found type"
                f" {meta.get('type')}, extra fields {extra}"
            )
        # The digest reads an empty value as an absent one, but the grader would not.
        if meta.get("match", "contains") not in ("contains", "not_contains"):
            problems.append(f"{path.name}: match must be contains or not_contains")
    return problems


def _file_problems(case_dir: Path) -> list[str]:
    names = [path.relative_to(case_dir).as_posix() for path in sorted(case_dir.rglob("*"))]
    # The freeze and the digest read only these files, so another one could change unseen.
    problems = [f"{name}: not a file of a case" for name in names if not CASE_FILE.fullmatch(name)]
    # git stores a link as its target path, so the freeze would read that path as the file.
    if any(path.is_symlink() for path in (case_dir, *case_dir.rglob("*"))):
        problems.append("holds a symlink; commit the file itself")
    if not NAME_RE.fullmatch(case_dir.name):
        problems.append("the name must be kebab-case")
    return problems


def _prompt_problems(case_dir: Path) -> list[str]:
    meta, repeats = _front(case_dir / "prompt.md")
    problems = []
    if repeats or not set(meta) <= PROMPT_KEYS:
        problems.append(
            f"prompt.md must hold each key one time, and only {', '.join(sorted(PROMPT_KEYS))}"
        )
    tools = meta.get("allowed_tools")
    # The host reads an empty list as its default tools.
    if not isinstance(tools, list) or not tools or not set(tools) <= CASE_TOOLS:
        problems.append(f"allowed_tools must list only {', '.join(sorted(CASE_TOOLS))}")
    if meta.get("artifact_publish") is not False:
        problems.append("artifact_publish must be false")
    return problems


def class_of(runs: dict[str, Any], threshold: float) -> str | None:
    """The class that the pass counts give: with the plugin against without it.

    Returns:
        The class, or None when only the arm without the plugin reaches the threshold.
    """
    with_plugin, without = (
        runs[arm]["passed"] / runs[arm]["total"] >= threshold for arm in ("with", "without")
    )
    if with_plugin:
        return "regression-guard" if without else "discriminator"
    return None if without else "both-fail"


def _values(tags: list[str], prefix: str) -> list[str]:
    return [tag.removeprefix(prefix) for tag in tags if tag.startswith(prefix)]


def _tag_problems(case_dir: Path) -> list[str]:
    tags = load_case(case_dir).tags
    keys, rates, classes = (_values(tags, prefix) for prefix in (KEY_TAG, RATE_TAG, CLASS_TAG))
    problems = []
    if CORPUS_TAG not in tags or len(keys) != 1 or not NAME_RE.fullmatch(keys[0]):
        problems.append(f"needs the tag {CORPUS_TAG} and exactly one {KEY_TAG}<kebab-case key> tag")
    if len(rates) != 1 or len(classes) != 1:
        problems.append(f"needs exactly one {RATE_TAG} tag and one {CLASS_TAG} tag")
    if not all(_RATE.fullmatch(rate) for rate in rates):
        problems.append("min-pass-rate must be a number more than 0 and at most 1")
    return problems


def _run_problems(case_dir: Path) -> list[str]:
    provenance = _provenance(case_dir)
    if "runs" not in provenance:
        return [NO_RUNS]
    runs = provenance["runs"]
    if runs["digest"] != case_digest(case_dir):
        return ["provenance.runs are from another task or other graders: run this case"]
    counts = [(runs[arm]["passed"], runs[arm]["total"]) for arm in ("with", "without")]
    if not all(type(n) is type(total) is int and 0 <= n <= total for n, total in counts):
        return ["provenance.runs needs whole counts, with passed from 0 to total"]
    if any(total < MIN_RUNS for _, total in counts):
        return [f"provenance.runs needs {MIN_RUNS} or more runs in each arm"]
    if not isinstance(runs["tokens"], int) or runs["tokens"] <= 0:
        return ["provenance.runs.tokens must hold the measured token total"]
    if _tag_problems(case_dir):  # That rule reports them. No class follows from a bad tag.
        return []
    rate, tagged = (_values(load_case(case_dir).tags, tag)[0] for tag in (RATE_TAG, CLASS_TAG))
    measured = class_of(runs, float(rate))
    if measured is None:
        return ["passes only without the plugin: that is a regression, not a case"]
    if measured != tagged:
        return [f"class:{tagged} does not follow from the runs, which give {measured}"]
    return []


def _test_problems(case_dir: Path) -> list[str]:
    controls = json.loads((case_dir / "controls.json").read_text(encoding="utf-8"))
    tests, problems = discriminating(case_dir, controls)
    if len(tests) < MIN_TESTS:
        problems.append(f"has {len(tests)} discriminating tests, needs {MIN_TESTS}")
    return problems


def _provenance(case_dir: Path) -> dict[str, Any]:
    return dict(json.loads((case_dir / "provenance.json").read_text(encoding="utf-8")))


def _source_problems(case_dir: Path) -> list[str]:
    ids = {session["id"] for session in _provenance(case_dir)["sessions"]}
    if len({name for name in ids if isinstance(name, str) and name.strip()}) < MIN_SESSIONS:
        return [f"provenance.sessions needs {MIN_SESSIONS} distinct sessions"]
    return []


def _each(case_dir: Path, *rules: Callable[[Path], list[str]]) -> list[str]:
    # A draft with no runs, or a bad file, must not hide what another rule finds.
    problems: list[str] = []
    for rule in rules:
        try:
            problems += rule(case_dir)
        except _UNREADABLE as exc:
            problems.append(f"unreadable case: {type(exc).__name__}: {exc}")
    return list(dict.fromkeys(problems))


_SAFE = (_file_problems, _prompt_problems, _outside_digest)


def unsafe(case_dir: Path) -> list[str]:
    """Check what a case can do when it runs. The runner calls this before it starts the host.

    Returns:
        The problems of the file list, the prompt, and the graders. It reads no provenance.
    """
    return _each(case_dir, *_SAFE)


def check_case(case_dir: Path) -> list[str]:
    """Check rules 1 to 3 and rule 6 for one case.

    Returns:
        The problems found, empty for a valid case. A good draft gives only ``NO_RUNS``.
    """
    rules = (_test_problems, _tag_problems, _source_problems, _run_problems)
    return _each(case_dir, *_SAFE, *rules)


def _task(prompt: Path) -> str:
    return " ".join(parse_frontmatter(prompt.read_text(encoding="utf-8"), str(prompt))[1].split())


def held_out(repo: Path, cases: list[Path]) -> list[str]:
    """Check rule 4: nothing in the trees that optimizers read uses a correction case.

    Returns:
        The problems found.
    """
    problems = []
    names = {case.name for case in cases}
    tasks = set()
    for case in cases:
        with contextlib.suppress(OSError, CaseTreeError):  # check_case reports it.
            tasks.add(_task(case / "prompt.md"))
    files = [p for tree in TUNED for p in sorted((repo / tree).rglob("*"))]
    # The host runs a case at any depth, from either file.
    for path in (p for p in files if p.name.lower() in ("prompt.md", "case.yaml")):
        text = " ".join(path.read_text(encoding="utf-8").split())
        if CORPUS_TAG in text or any(task and task in text for task in tasks):
            problems.append(f"{path.relative_to(repo)}: a correction case belongs in {ROOT}/")
    for split in (p for p in files if p.name == "split.json"):
        try:
            members = json.loads(split.read_text(encoding="utf-8")).get("splits", {})
            used = names & {case for ids in members.values() for case in ids}
        except (ValueError, AttributeError, TypeError) as exc:
            raise ValueError(f"{split.relative_to(repo)}: not a split: {exc}") from exc
        name = split.relative_to(repo)
        problems += [f"{name}: lists the held-out case {case}" for case in sorted(used)]
    return problems


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    ).stdout


def _listed(repo: Path, base: str) -> list[str]:
    # Without -z, git quotes a name that is not ASCII, and the rules below would miss it.
    return _git(repo, "ls-tree", "-r", "-z", "--name-only", base, "--", ROOT).split("\0")


def _frozen_part(name: str, text: str) -> object:
    # Later runs can give a merged case another class. Nothing else about its prompt can change.
    if not name.endswith("/prompt.md"):
        return text
    meta, body = parse_frontmatter(text, name)
    tags = meta.get("tags")
    if isinstance(tags, list):
        meta["tags"] = [tag for tag in tags if not str(tag).startswith(CLASS_TAG)]
    return meta, body


def merge_base(repo: Path, base_ref: str) -> str:
    """The commit that rule 5 compares with.

    Returns:
        The merge base of ``base_ref`` and ``HEAD``.

    Raises:
        ValueError: There is none, as in a shallow clone.
    """
    try:
        return _git(repo, "merge-base", base_ref, "HEAD").strip()
    except subprocess.CalledProcessError as exc:
        reason = exc.stderr.strip() or "no common commit; fetch the full history"
        raise ValueError(f"no merge base with {base_ref}: {reason}") from exc


def frozen(repo: Path, base: str) -> list[str]:
    """Check rule 5 for the cases that exist at ``base``.

    Returns:
        One problem for each changed, added, or removed file of a case that still exists.
    """
    fixed = re.compile(rf"{ROOT}/([^/]+)/(?:{FROZEN_FILE})")
    before = {n: match[1] for n in _listed(repo, base) if (match := fixed.fullmatch(n))}
    kept = {case for case in before.values() if (repo / ROOT / case).is_dir()}
    problems = []
    for name in sorted(n for n, case in before.items() if case in kept):
        path = repo / name
        old = _frozen_part(name, _git(repo, "show", f"{base}:{name}"))
        if not path.is_file() or _frozen_part(name, path.read_text(encoding="utf-8")) != old:
            problems.append(f"{name}: frozen since it merged; retire the case and add a new one")
    for case in sorted(kept):
        for path in sorted((repo / ROOT / case / "graders").glob("*.md")):
            name = path.relative_to(repo).as_posix()
            if name not in before:
                problems.append(f"{name}: adds a grader to a merged case; add a new case instead")
    return problems


def renamed(repo: Path, base: str, cases: list[Path]) -> list[str]:
    """Find a case that has the task and graders of another one, for rule 5.

    Returns:
        One problem for each new case with the digest of a case at ``base`` or of
        another new case.
    """
    sources = [name for name in _listed(repo, base) if name.endswith("/provenance.json")]
    owners = {}
    for name in sources:
        # A file on the base with no digest names no task, and must not fail each later change.
        with contextlib.suppress(ValueError, KeyError, TypeError):
            owners[json.loads(_git(repo, "show", f"{base}:{name}"))["runs"]["digest"]] = name
    merged = {Path(name).parent.name for name in sources}
    problems = []
    for case in cases:
        if case.name in merged:
            continue
        try:
            key = case_digest(case)
        except _UNREADABLE:  # check_case reports it.
            continue
        name = f"{ROOT}/{case.name}"
        if key in owners:
            problems.append(f"{name}: has the task and graders of {owners[key]}")
        owners.setdefault(key, name)
    return problems


def check(repo: Path, base_ref: str) -> tuple[int, list[str]]:
    """Check every correction case in ``repo``.

    Returns:
        The number of cases read and the problems found.
    """
    entries = sorted(p for p in (repo / ROOT).glob("*") if p.name not in TREE_FILES)
    cases = [path for path in entries if path.is_dir()]
    problems = [f"{ROOT}/{p.name}: not a case directory" for p in entries if p not in cases]
    problems += [f"{ROOT}/{case.name}: {text}" for case in cases for text in check_case(case)]
    problems += held_out(repo, cases)
    base = merge_base(repo, base_ref)
    return len(cases), problems + frozen(repo, base) + renamed(repo, base, cases)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--base-ref", required=True)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args(argv)
    try:
        count, problems = check(args.repo, args.base_ref)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"config error: {getattr(exc, 'stderr', None) or exc}", file=sys.stderr)
        return 2
    for problem in problems:
        print(f"FAIL {problem}")
    print(f"correction cases: {count} read, {len(problems)} findings")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
