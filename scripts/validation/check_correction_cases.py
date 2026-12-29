#!/usr/bin/env python3
"""Check the eval cases made from repeated owner corrections (issue #8207).

Each directory in ``evals/corrections/`` is one held-out case. ``evals/corrections/README.md``
states the rules for an author. This script enforces them without a model call:

1. **Traced.** The case names its correction in a ``correction:<key>`` tag, and
   ``provenance.json`` lists two or more distinct sessions that show it.
2. **More than one discriminating test.** Two or more deterministic, non-route graders each
   pass the good answer in ``controls.json`` and fail the bad one. An LLM judge does not count.
3. **Class from runs.** The ``class:`` tag equals the class that the recorded runs give at the
   ``min-pass-rate:`` threshold, and the tokens of those runs are recorded.
4. **Held out.** No case or split under ``evals/skills/`` uses a correction case. The skill
   optimizers read that tree, so a case that stays out of it is one they never see.
5. **Frozen.** While a case exists, its prompt text, graders, and controls do not change after
   the merge base. To change one, retire the case and add another: cases rotate, graders do not.

EXIT CODES (ADR-035): 0 = no findings; 1 = findings; 2 = git or config error.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.eval.skill_cases import CaseTreeError, load_case, parse_frontmatter

ROOT = "evals/corrections"
SKILL_CASES = "evals/skills"
CORPUS_TAG = "corpus:correction"
KEY_TAG = "correction:"
MIN_SESSIONS = 2
MIN_TESTS = 2
# Three runs in each arm once gave 3/3 with the plugin and 1/3 without it, a discriminator. Ten
# more in each arm made it 6/13 against 6/13, a both-fail (2026-12-29, issue #8207).
MIN_RUNS = 10
_FLAGS = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL}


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


def discriminating(case_dir: Path, controls: dict[str, str]) -> tuple[list[str], list[str]]:
    """Run each counted grader on the two control answers.

    Returns:
        The names of the graders that pass the good answer and fail the bad one, then the
        problems of the others.
    """
    good: list[str] = []
    problems: list[str] = []
    patterns: set[str] = set()
    for path in sorted((case_dir / "graders").glob("*.md")):
        meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"), str(path))
        if meta.get("type") != "regex" or meta.get("target") != "last_message":
            continue
        if meta.get("arm") != "both":
            problems.append(f"{path.name}: arm must be both, or the baseline is not graded")
            continue
        try:
            passes = {name: regex_passes(meta, controls[name]) for name in ("good", "bad")}
        except (re.error, KeyError) as exc:
            problems.append(f"{path.name}: cannot run the grader: {exc}")
            continue
        if not passes["good"] or passes["bad"]:
            problems.append(f"{path.name}: must pass controls.good and fail controls.bad")
        elif str(meta["pattern"]) in patterns:
            problems.append(f"{path.name}: repeats the pattern of another grader")
        else:
            patterns.add(str(meta["pattern"]))
            good.append(path.stem)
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


def _run_problems(tags: list[str], runs: dict[str, Any]) -> list[str]:
    if any(runs[arm]["total"] < MIN_RUNS for arm in ("with", "without")):
        return [f"provenance.runs needs {MIN_RUNS} or more runs in each arm"]
    if not isinstance(runs["tokens"], int) or runs["tokens"] <= 0:
        return ["provenance.runs.tokens must hold the measured token total"]
    rates, classes = _values(tags, "min-pass-rate:"), _values(tags, "class:")
    if len(rates) != 1 or len(classes) != 1:
        return ["needs exactly one min-pass-rate: tag and one class: tag"]
    measured = class_of(runs, float(rates[0]))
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
        return problems + _run_problems(tags, provenance["runs"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ZeroDivisionError) as exc:
        return [f"unreadable case: {type(exc).__name__}: {exc}"]


def held_out(repo: Path, names: set[str]) -> list[str]:
    """Check rule 4: nothing under ``evals/skills/`` uses a correction case.

    Returns:
        The problems found.
    """
    problems = []
    for prompt in sorted((repo / SKILL_CASES).glob("*/*/prompt.md")):
        if CORPUS_TAG in prompt.read_text(encoding="utf-8"):
            problems.append(f"{prompt.relative_to(repo)}: a correction case belongs in {ROOT}/")
    for split in sorted((repo / SKILL_CASES).glob("*/split.json")):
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


def _frozen_text(name: str, text: str) -> str:
    # The tags of a prompt can change when later runs give another class. The task cannot.
    return parse_frontmatter(text, name)[1] if name.endswith("/prompt.md") else text


def frozen(repo: Path, base_ref: str) -> list[str]:
    """Check rule 5 against the merge base with ``base_ref``.

    Returns:
        One problem for each changed, added, or removed file of a case that still exists.
    """
    base = _git(repo, "merge-base", base_ref, "HEAD").strip()
    fixed = re.compile(rf"{ROOT}/([^/]+)/(?:prompt\.md|controls\.json|graders/[^/]+\.md)")
    listed = _git(repo, "ls-tree", "-r", "--name-only", base, "--", ROOT).splitlines()
    before = {name: match[1] for name in listed if (match := fixed.fullmatch(name))}
    kept = {case for case in before.values() if (repo / ROOT / case).is_dir()}
    problems = []
    for name, case in sorted(before.items()):
        if case not in kept:
            continue
        path = repo / name
        old = _frozen_text(name, _git(repo, "show", f"{base}:{name}"))
        if not path.is_file() or _frozen_text(name, path.read_text(encoding="utf-8")) != old:
            problems.append(f"{name}: frozen since it merged; retire the case and add a new one")
    for case in sorted(kept):
        for path in sorted((repo / ROOT / case / "graders").glob("*.md")):
            name = path.relative_to(repo).as_posix()
            if name not in before:
                problems.append(f"{name}: adds a grader to a merged case; add a new case instead")
    return problems


def check(repo: Path, base_ref: str) -> tuple[int, list[str]]:
    """Check every correction case in ``repo``.

    Returns:
        The number of cases read and the problems found.
    """
    # Python writes __pycache__ beside the runner in this tree.
    cases = sorted(p for p in (repo / ROOT).glob("[!_.]*") if p.is_dir())
    problems = [f"{ROOT}/{case.name}: {text}" for case in cases for text in check_case(case)]
    problems += held_out(repo, {case.name for case in cases})
    return len(cases), problems + frozen(repo, base_ref)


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
