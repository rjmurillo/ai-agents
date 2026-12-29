#!/usr/bin/env python3
"""Check the eval cases made from repeated owner corrections (issue #8207).

Each directory in ``evals/corrections/`` is one held-out case. ``evals/corrections/README.md``
states the rules for an author. This script enforces them without a model call:

1. **Traced.** The case names its correction in a ``correction:<key>`` tag, and
   ``provenance.json`` lists two or more distinct sessions that show it.
2. **More than one discriminating test.** Two or more deterministic, non-route graders each
   pass the good answer in ``controls.json`` and fail a bad one that no other grader fails. An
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

EXIT CODES (ADR-035): 0 = no findings; 1 = findings; 2 = git or config error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.eval.skill_cases import CaseTreeError, load_case, parse_frontmatter

ROOT = "evals/corrections"
TUNED = ("evals/skills", "evals/agents")
CORPUS_TAG = "corpus:correction"
KEY_TAG = "correction:"
MIN_SESSIONS = 2
MIN_TESTS = 2
# Three runs in each arm once gave 3/3 with the plugin and 1/3 without it, a discriminator. Ten
# more in each arm made it 6/13 against 6/13, a both-fail (2026-12-29, issue #8207).
MIN_RUNS = 10
_FLAGS = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL}


def digest(prompt: str, graders: list[dict[str, Any]]) -> str:
    """Identify the task and graders of a run.

    ``graders`` has the shape of a host result: ``name``, ``type``, ``config``, and
    ``graderMarkdown`` for a judge. So one function reads both a result and the case files.

    Returns:
        A SHA-256 hex digest that does not depend on the order of the graders.
    """
    fields = ("arm", "target", "pattern", "flags", "match")
    rows = sorted(
        [
            grader["name"],
            grader["type"],
            *(str(grader["config"].get(field) or "") for field in fields),
            str(grader.get("graderMarkdown") or "").strip(),
        ]
        for grader in graders
    )
    return hashlib.sha256(json.dumps([prompt.strip(), rows]).encode()).hexdigest()


_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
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
    found = re.search(str(meta["pattern"]), answer, flags) is not None
    return found is (meta.get("match", "contains") == "contains")


def discriminating(case_dir: Path, controls: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Run each counted grader on the control answers.

    Returns:
        The names of the graders that pass the good answer and are the only one to fail some
        bad answer, then the problems of the others.

    Raises:
        TypeError: ``bad`` is not a list.
    """
    if not isinstance(controls["bad"], list):
        raise TypeError("controls.bad must be a list of answers")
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
            keeps = regex_passes(meta, controls["good"])
            caught = {n for n, bad in enumerate(controls["bad"]) if not regex_passes(meta, bad)}
        except (re.error, KeyError) as exc:
            problems.append(f"{path.name}: cannot run the grader: {exc}")
            continue
        if not keeps or not caught:
            problems.append(f"{path.name}: must pass controls.good and fail one of controls.bad")
        else:
            fails[path.name] = caught
    good = []
    for name, caught in fails.items():
        if caught - set().union(*(other for key, other in fails.items() if key != name)):
            good.append(name)
        else:
            problems.append(f"{name}: needs an answer in controls.bad that only it fails")
    return good, problems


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


def _run_problems(tags: list[str], runs: dict[str, Any], current: str) -> list[str]:
    if runs["digest"] != current:
        return ["provenance.runs are from another task or other graders: run this case"]
    counts = [(runs[arm]["passed"], runs[arm]["total"]) for arm in ("with", "without")]
    if any(type(n) is not int for arm in counts for n in arm) or any(
        not 0 <= passed <= total for passed, total in counts
    ):
        return ["provenance.runs needs whole counts, with passed from 0 to total"]
    if any(total < MIN_RUNS for _, total in counts):
        return [f"provenance.runs needs {MIN_RUNS} or more runs in each arm"]
    if not isinstance(runs["tokens"], int) or runs["tokens"] <= 0:
        return ["provenance.runs.tokens must hold the measured token total"]
    rates, classes = _values(tags, "min-pass-rate:"), _values(tags, "class:")
    if len(rates) != 1 or len(classes) != 1:
        return ["needs exactly one min-pass-rate: tag and one class: tag"]
    rate = float(rates[0])
    if not 0 < rate <= 1:
        return ["min-pass-rate must be more than 0 and at most 1"]
    measured = class_of(runs, rate)
    if measured is None:
        return ["passes only without the plugin: that is a regression, not a case"]
    if measured != classes[0]:
        return [f"class:{classes[0]} does not follow from the runs, which give {measured}"]
    return []


def check_case(case_dir: Path) -> list[str]:
    """Check rules 1 to 3 for one case.

    Returns:
        The problems found, empty for a valid case.
    """
    try:
        tags = load_case(case_dir).tags
        provenance = json.loads((case_dir / "provenance.json").read_text(encoding="utf-8"))
        controls = json.loads((case_dir / "controls.json").read_text(encoding="utf-8"))
        tests, problems = discriminating(case_dir, controls)
        if CORPUS_TAG not in tags or len(_values(tags, KEY_TAG)) != 1:
            problems.append(f"needs the tag {CORPUS_TAG} and exactly one {KEY_TAG}<key> tag")
        if len({session["id"] for session in provenance["sessions"]}) < MIN_SESSIONS:
            problems.append(f"provenance.sessions needs {MIN_SESSIONS} distinct sessions")
        if len(tests) < MIN_TESTS:
            problems.append(f"has {len(tests)} discriminating tests, needs {MIN_TESTS}")
        return problems + _run_problems(tags, provenance["runs"], case_digest(case_dir))
    except _UNREADABLE as exc:
        return [f"unreadable case: {type(exc).__name__}: {exc}"]


def _task(prompt: Path) -> str:
    return " ".join(parse_frontmatter(prompt.read_text(encoding="utf-8"), str(prompt))[1].split())


def held_out(repo: Path, cases: list[Path]) -> list[str]:
    """Check rule 4: nothing in the trees that optimizers read uses a correction case.

    Returns:
        The problems found.
    """
    problems = []
    names = {case.name for case in cases}
    tasks = {_task(case / "prompt.md") for case in cases if (case / "prompt.md").is_file()}
    for prompt in sorted(p for tree in TUNED for p in (repo / tree).glob("*/*/prompt.md")):
        if CORPUS_TAG in prompt.read_text(encoding="utf-8") or _task(prompt) in tasks:
            problems.append(f"{prompt.relative_to(repo)}: a correction case belongs in {ROOT}/")
    for split in sorted(p for tree in TUNED for p in (repo / tree).glob("*/split.json")):
        members = json.loads(split.read_text(encoding="utf-8")).get("splits", {})
        used = names & {case for ids in members.values() for case in ids}
        problems += [
            f"{split.relative_to(repo)}: lists the held-out case {n}" for n in sorted(used)
        ]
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


def _frozen_part(name: str, text: str) -> object:
    # Later runs can give a merged case another class. Nothing else about its prompt can change.
    if not name.endswith("/prompt.md"):
        return text
    meta, body = parse_frontmatter(text, name)
    tags = meta.get("tags")
    if isinstance(tags, list):
        meta["tags"] = [tag for tag in tags if not str(tag).startswith("class:")]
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
    fixed = re.compile(rf"{ROOT}/([^/]+)/(?:prompt\.md|controls\.json|graders/[^/]+\.md)")
    listed = _git(repo, "ls-tree", "-r", "--name-only", base, "--", ROOT).splitlines()
    before = {name: match[1] for name in listed if (match := fixed.fullmatch(name))}
    kept = {case for case in before.values() if (repo / ROOT / case).is_dir()}
    problems = []
    for name, case in sorted(before.items()):
        if case not in kept:
            continue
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
    listed = _git(repo, "ls-tree", "-r", "--name-only", base, "--", ROOT).splitlines()
    sources = [name for name in listed if name.endswith("/provenance.json")]
    owners = {
        json.loads(_git(repo, "show", f"{base}:{name}"))["runs"]["digest"]: name for name in sources
    }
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
    # Python writes __pycache__ beside the runner in this tree.
    found = (p for p in (repo / ROOT).glob("*") if p.is_dir() and p.name != "__pycache__")
    cases = sorted(found)
    problems = [f"{ROOT}/{case.name}: {text}" for case in cases for text in check_case(case)]
    # git quotes other names in its listing, so the freeze would not see them.
    problems += [
        f"{ROOT}/{case.name}: the name must be kebab-case"
        for case in cases
        if not _NAME.fullmatch(case.name)
    ]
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
    except subprocess.CalledProcessError as exc:
        print(f"config error: {exc.stderr.strip() or exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, CaseTreeError, subprocess.TimeoutExpired) as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    for problem in problems:
        print(f"FAIL {problem}")
    print(f"correction cases: {count} read, {len(problems)} findings")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
