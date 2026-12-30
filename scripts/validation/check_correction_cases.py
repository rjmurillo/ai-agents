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
4. **Held out.** No case or split in the trees that optimizers read uses a correction case
   (``correction_cases_held_out.py``). A case that stays out of them is one no optimizer sees.
5. **Frozen.** While a case exists, its prompt, graders, and controls do not change after the
   merge base. Only the ``class:`` tag can. To change more, retire the case and add another:
   cases rotate, graders do not. A new case with the runs of a merged one is that case renamed,
   and could take a threshold picked after its scores, so it is refused.
6. **Safe to run as a draft.** A case holds only the files of ``CASE_FILE`` and the prompt keys
   of ``PROMPT_KEYS``, asks only for the tools of ``CASE_TOOLS``, and publishes nothing
   (``correction_case_files.py``).

EXIT CODES (ADR-035): 0 = no findings; 1 = findings; 2 = git or config error.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import re
import sys
from itertools import starmap
from pathlib import Path
from typing import TYPE_CHECKING, TypeAlias, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.eval.skill_cases import load_case, parse_frontmatter
from scripts.validation.correction_case_files import (
    FROZEN_FILE,
    GRADER_FIELDS,
    NAME_RE,
    file_problems,
    outside_digest,
    prompt_problems,
)
from scripts.validation.correction_case_types import ARMS
from scripts.validation.correction_cases_held_out import CORPUS_TAG, ROOT, held_out
from scripts.validation.subprocess_runner import run_subprocess

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping, Sequence

    from scripts.validation.correction_case_types import (
        ArmCounts,
        CaseRuns,
        HostGrader,
        JsonObject,
        JsonValue,
        Provenance,
    )

    FrozenPart: TypeAlias = str | tuple[JsonObject, str]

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
# The host reads JavaScript patterns. There, \A is the letter A, and (?P<n>x) and a++ are errors.
# Other escapes and bracket lists read as one plain character, so they cannot look like syntax.
_PLAIN = re.compile(r"\\[^AZUNaz]|\[(?!\^?\])(?:\\[^AZUNaz]|[^\\\]])+\]")
_NOT_SHARED = re.compile(r"\\[AZUNaz]|\(\?(?![:=!]|<[=!])|[*+?}]\+|\{,|\[\^?\]")
NO_RUNS = "provenance.json has no runs: run this case"
TREE_FILES = ("README.md", "run.py", "__pycache__")


def digest(prompt: str, graders: Sequence[HostGrader]) -> str:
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


def _read(path: Path) -> tuple[JsonObject, str]:
    # The reader decodes each frontmatter value as JSON.
    meta, body = parse_frontmatter(path.read_text(encoding="utf-8"), str(path))
    return cast("JsonObject", meta), body


def _grader(path: Path) -> HostGrader:
    meta, body = _read(path)
    kind = cast("str", meta["type"])
    return {"name": path.stem, "type": kind, "config": meta, "graderMarkdown": body}


def case_digest(case_dir: Path) -> str:
    """The digest of the committed files of a case.

    Returns:
        What ``digest`` gives for a host result of this exact case.
    """
    graders = [_grader(path) for path in sorted((case_dir / "graders").glob("*.md"))]
    return digest(load_case(case_dir).body, graders)


def regex_passes(meta: Mapping[str, JsonValue], answer: str) -> bool:
    """Whether a ``regex`` grader on the last message passes ``answer``.

    Returns:
        True for a pass.

    Raises:
        error: The pattern uses syntax that the host does not share.
    """
    flags = re.RegexFlag(0)
    for letter in str(meta.get("flags") or ""):
        flags |= _FLAGS[letter]
    if _NOT_SHARED.search(_PLAIN.sub("_", str(meta["pattern"]))):
        message = "the host reads JavaScript patterns: use only syntax that both share"
        raise re.error(message)
    found = re.search(str(meta["pattern"]), answer, flags) is not None
    return found is (meta.get("match", "contains") == "contains")


def _answers(controls: Mapping[str, JsonValue], side: str) -> list[str]:
    answers = controls[side]
    if not isinstance(answers, list) or not answers:
        message = f"controls.{side} must be a list of answers"
        raise TypeError(message)
    return cast("list[str]", answers)


def _counted_graders(case_dir: Path) -> Iterator[tuple[str, JsonObject]]:
    for path in sorted((case_dir / "graders").glob("*.md")):
        meta, _ = _read(path)
        if meta.get("type") == "regex" and meta.get("target") == "last_message":
            yield path.name, meta


def _grade(meta: JsonObject, good: list[str], bad: list[str]) -> tuple[set[int], str]:
    # The numbers of the bad answers that the grader fails, or the reason it does not count.
    if meta.get("arm") != "both":
        return set(), "arm must be both, or the baseline is not graded"
    try:
        keeps = all(regex_passes(meta, answer) for answer in good)
        caught = {n for n, answer in enumerate(bad) if not regex_passes(meta, answer)}
    except (re.error, KeyError) as exc:
        return set(), f"cannot run the grader: {exc}"
    if not keeps or not caught:
        return set(), "must pass every good control and fail a bad one"
    return caught, ""


def discriminating(
    case_dir: Path, controls: Mapping[str, JsonValue]
) -> tuple[list[str], list[str]]:
    """Run each counted grader on the control answers.

    Returns:
        The names of the graders that pass each good answer and are the only one to fail some
        bad answer, then the problems of the others.
    """
    good, bad = _answers(controls, "good"), _answers(controls, "bad")
    graded = {name: _grade(meta, good, bad) for name, meta in _counted_graders(case_dir)}
    problems = [f"{name}: {problem}" for name, (_, problem) in graded.items() if problem]
    fails = {name: caught for name, (caught, _) in graded.items() if caught}
    alone = [
        name
        for name, caught in fails.items()
        if caught - set().union(*(other for key, other in fails.items() if key != name))
    ]
    problems += [
        f"{name}: needs an answer in controls.bad that only it fails"
        for name in fails
        if name not in alone
    ]
    return alone, problems


def class_of(runs: ArmCounts, threshold: float) -> str | None:
    """The class that the pass counts give: with the plugin against without it.

    Returns:
        The class, or None when only the arm without the plugin reaches the threshold.
    """
    with_plugin, without = (runs[arm]["passed"] / runs[arm]["total"] >= threshold for arm in ARMS)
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


def _whole(passed: int, total: int) -> bool:
    match passed, total:
        case (bool(), _) | (_, bool()):  # Python reads the value true as the number 1.
            return False
        case int(), int():
            return 0 <= passed <= total
    return False


def _count_problems(runs: CaseRuns) -> list[str]:
    counts = [(runs[arm]["passed"], runs[arm]["total"]) for arm in ARMS]
    if not all(starmap(_whole, counts)):
        return ["provenance.runs needs whole counts, with passed from 0 to total"]
    if any(total < MIN_RUNS for _, total in counts):
        return [f"provenance.runs needs {MIN_RUNS} or more runs in each arm"]
    if not isinstance(runs["tokens"], int) or runs["tokens"] <= 0:
        return ["provenance.runs.tokens must hold the measured token total"]
    return []


def _class_problems(case_dir: Path, runs: CaseRuns) -> list[str]:
    rate, tagged = (_values(load_case(case_dir).tags, tag)[0] for tag in (RATE_TAG, CLASS_TAG))
    measured = class_of(runs, float(rate))
    if measured is None:
        return ["passes only without the plugin: that is a regression, not a case"]
    same = measured == tagged
    return [] if same else [f"class:{tagged} does not follow from the runs, which give {measured}"]


def _run_problems(case_dir: Path) -> list[str]:
    provenance = _provenance(case_dir)
    if "runs" not in provenance:
        return [NO_RUNS]
    runs = provenance["runs"]
    if runs["digest"] != case_digest(case_dir):
        return ["provenance.runs are from another task or other graders: run this case"]
    problems = _count_problems(runs)
    # _tag_problems reports a bad tag. No class follows from one.
    if problems or _tag_problems(case_dir):
        return problems
    return _class_problems(case_dir, runs)


def _test_problems(case_dir: Path) -> list[str]:
    controls = json.loads((case_dir / "controls.json").read_text(encoding="utf-8"))
    tests, problems = discriminating(case_dir, controls)
    if len(tests) < MIN_TESTS:
        problems.append(f"has {len(tests)} discriminating tests, needs {MIN_TESTS}")
    return problems


def _provenance(case_dir: Path) -> Provenance:
    text = (case_dir / "provenance.json").read_text(encoding="utf-8")
    return cast("Provenance", dict(json.loads(text)))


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


_SAFE = (file_problems, prompt_problems, outside_digest)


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


class GitCommandError(Exception):
    """A git command failed, timed out, or did not start. ``stderr`` says why."""

    def __init__(self, code: int, command: str, stderr: str) -> None:
        super().__init__(f"git {command} exited {code}")
        self.stderr = stderr


def _git(repo: Path, *args: str) -> str:
    code, stdout, stderr = run_subprocess(["git", *args], timeout=60, cwd=repo)
    if code:
        raise GitCommandError(code, args[0], stderr)
    return stdout


def _listed(repo: Path, base: str) -> list[str]:
    # Without -z, git quotes a name that is not ASCII, and the rules below would miss it.
    return _git(repo, "ls-tree", "-r", "-z", "--name-only", base, "--", ROOT).split("\0")


def _frozen_part(name: str, text: str) -> FrozenPart:
    # Later runs can give a merged case another class. Nothing else about its prompt can change.
    if not name.endswith("/prompt.md"):
        return text
    front, body = parse_frontmatter(text, name)
    meta = cast("JsonObject", front)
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
    except GitCommandError as exc:
        reason = exc.stderr.strip() or "no common commit; fetch the full history"
        message = f"no merge base with {base_ref}: {reason}"
        raise ValueError(message) from exc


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
        try:
            same = _frozen_part(name, path.read_text(encoding="utf-8")) == old
        except (OSError, ValueError):  # Gone, or no longer a prompt.
            same = False
        if not same:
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
    except (OSError, ValueError, GitCommandError) as exc:
        print(f"config error: {getattr(exc, 'stderr', None) or exc}", file=sys.stderr)
        return 2
    for problem in problems:
        print(f"FAIL {problem}")
    print(f"correction cases: {count} read, {len(problems)} findings")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
