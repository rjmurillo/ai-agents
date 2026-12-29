"""Run base tests on the base and on the merge, and compare the two (issue #8614)."""

from __future__ import annotations

import re
import time
from collections import defaultdict
from typing import TYPE_CHECKING, NamedTuple, TypedDict

from scripts.grading.files import make_plan
from scripts.grading.tree import check_out, clean_env, graded_commit, own_clone, set_up
from scripts.oneshot_cases.grade import is_report, read_testcases, smoke_report
from scripts.recheck.tools import Done, run_process, tail

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping, Sequence
    from pathlib import Path
    from xml.etree.ElementTree import Element

    from scripts.grading.files import Change, Plan
    from scripts.grading.tree import Pair

RUN_SECONDS = 1200
WORKERS = "auto"
SHOWN_CHARS = 600
PASSED, SKIPPED, FAILED = "passed", "skipped", "failed"
#: One test can report twice, for example when its cleanup fails. The worst result counts.
ORDER = (PASSED, SKIPPED, FAILED)
FINISHED = (0, 1)


class Test(NamedTuple):
    """One test function. ``name`` has the class and no parameters."""

    file: str
    name: str


#: The result of each case of a test, by the text of its parameters.
Outcomes = dict[Test, dict[str, str]]


class RunFacts(TypedDict, total=False):
    """One run of pytest, for the record. ``output`` is there when pytest did not finish."""

    code: int
    seconds: int
    output: str


class Results(TypedDict):
    """What the runs showed, for the record."""

    runs: dict[str, RunFacts]
    broken: dict[str, str]
    #: Tests that failed on the merge and passed in the rerun, so they do not count.
    passed_on_rerun: list[str]
    vanished: list[str]
    not_passed_on_base: list[str]
    not_graded: list[str]


class Comparison(NamedTuple):
    """How the merge does on the base tests, next to how the base does on them."""

    broken: dict[Test, str]
    #: Cases that pass on the base and are not there on the merge, in a test that passes there.
    vanished: list[str]
    #: Tests with a case that fails or is skipped on the base. The run cannot speak for it.
    not_passed: list[str]
    #: Files with no test that passes on the base, so a run says nothing about them.
    silent: list[str]


def collected_file(case: Element, files: Collection[str]) -> tuple[str, str]:
    """The report names the file that defines a test. An inherited one is in another file.

    Returns:
        The file that pytest collected the test from, and the class of the test.
    """
    group = case.get("classname") or ""
    for file in files:
        module = file.removesuffix(".py").replace("/", ".")
        if f"{group}.".startswith(f"{module}."):
            return file, group[len(module) + 1 :].replace(".", "::")
    return case.get("file") or "", group


def read_results(report: Path, files: Collection[str]) -> Outcomes:
    """
    Returns:
        The results in a report. A report that is missing or not readable has none.
    """
    results: defaultdict[Test, dict[str, str]] = defaultdict(dict)
    if not is_report(report):
        return results
    try:
        cases = list(read_testcases(report))
    except (smoke_report.SmokeReportError, UnicodeDecodeError):
        return results
    for case in cases:
        file, group = collected_file(case, files)
        function, _, parameters = (case.get("name") or "").partition("[")
        if case.find("failure") is not None or case.find("error") is not None:
            result = FAILED
        else:
            result = PASSED if case.find("skipped") is None else SKIPPED
        test = Test(file, "::".join(filter(None, [group, function])))
        known = results[test].get(parameters, PASSED)
        results[test][parameters] = max(known, result, key=ORDER.index)
    return results


def run_tests(
    python: Path, tree: Path, files: Collection[str], only: Collection[Test] = ()
) -> tuple[Outcomes, RunFacts]:
    """Run all tests of the files, or only the given ones, with the settings of the project.

    A timeout gives no result.

    Returns:
        The results, and the facts of the run for the record.
    """
    scratch = tree.parent
    report = scratch / "report.xml"
    report.unlink(missing_ok=True)
    (scratch / "tmp").mkdir(exist_ok=True)
    options = ["-p", "no:cacheprovider", "--no-cov", "-n", WORKERS, "-o", "junit_family=xunit1"]
    options += [f"--basetemp={scratch / 'pytest'}", f"--junitxml={report}"]
    path = f"{python.parent}:{clean_env().get('PATH', '')}"
    env = clean_env(PATH=path, VIRTUAL_ENV=str(python.parents[1]), TMPDIR=str(scratch / "tmp"))
    started = time.monotonic()
    try:
        names = sorted(map("::".join, only)) or sorted(files)
        command = [str(python), "-m", "pytest", "-q", *options, "--", *names]
        done = run_process(command, env=env, cwd=tree, timeout=RUN_SECONDS)
    except OSError as exc:
        # The report of a stopped run is not complete.
        report.unlink(missing_ok=True)
        done = Done(-1, "", f"pytest stopped: {exc}")
    facts: RunFacts = {"code": done.code, "seconds": round(time.monotonic() - started)}
    if done.code not in FINISHED:
        facts["output"] = tail(done.stderr or done.stdout, SHOWN_CHARS)
    return read_results(report, files), facts


def compare(files: Collection[str], base: Outcomes, merge: Outcomes) -> Comparison:
    """A test that passes on the base must run and pass on the merge.

    Returns:
        Each test that does not, and what the run cannot say.
    """
    broken: dict[Test, str] = {}
    vanished: list[str] = []
    not_passed: list[str] = []
    speaking: set[str] = set()
    for test, cases in sorted(base.items()):
        passed = [case for case, result in cases.items() if result == PASSED]
        if len(passed) < len(cases):
            not_passed.append("::".join(test))
        now = merge.get(test, {})
        # A new case that fails is a new file or a new name that breaks the rule of the test.
        new = [result for case, result in now.items() if case not in cases and result == FAILED]
        if not passed:
            # A test with an empty list of cases has one skipped case on the base.
            broken |= dict.fromkeys([test] if new else [], FAILED)
            continue
        speaking.add(test.file)
        if not now:
            broken[test] = "gives no result"
            continue
        # With no case left of those that pass on the base, what is there instead must pass.
        kept = [now[case] for case in passed if case in now] or list(now.values())
        worst = max(kept + new, key=ORDER.index)
        if worst != PASSED:
            broken[test] = worst
            continue
        vanished += [f"{'::'.join(test)}[{case}" for case in passed if case not in now]
    return Comparison(broken, vanished, not_passed, sorted(set(files) - speaking))


def passes_again(
    base: Mapping[str, str], merge: Mapping[str, str], again: Mapping[str, str] | None
) -> bool:
    """A failure is a matter of luck only when the same case runs again and passes.

    Returns:
        Whether each case that failed on the merge, and not on the base, passes in the rerun.
    """
    blamed = [
        case
        for case, result in merge.items()
        if result == FAILED and base.get(case, PASSED) == PASSED
    ]
    return again is not None and all(again.get(case) == PASSED for case in blamed)


def run_at(
    repo: Path, pair: Pair, plan: Plan, *, merged: bool, only: Collection[Test] = ()
) -> tuple[Outcomes, RunFacts]:
    """Run the plan on the merge or on the base. Each run gets a clone that no run used before.

    Returns:
        The results, and the facts of the run for the record.
    """
    with own_clone(repo, pair) as tree:
        python = set_up(tree)
        commit = graded_commit(tree, pair, plan.restore, plan.left_out) if merged else pair.base
        check_out(tree, commit)
        return run_tests(python, tree, plan.run, only)


def grade(repo: Path, pair: Pair, edits: Collection[Change]) -> tuple[Plan, Results]:
    """Run the plan and add a reason to each touched file that a base test speaks against.

    Returns:
        The plan with all its reasons, and the results for the record.
    """
    plan = make_plan(repo, pair, edits)
    runs: dict[str, RunFacts] = {}
    if not plan.run:
        return plan, Results(
            runs=runs,
            broken={},
            passed_on_rerun=[],
            vanished=[],
            not_passed_on_base=[],
            not_graded=[],
        )
    base, runs["base"] = run_at(repo, pair, plan, merged=False)
    merge, runs["merge"] = run_at(repo, pair, plan, merged=True)
    found = compare(plan.run, base, merge)
    failed = {test for test, how in found.broken.items() if how == FAILED}
    passes: set[Test] = set()
    if failed:
        # A test that fails only sometimes is not evidence against the change.
        again, runs["again"] = run_at(repo, pair, plan, merged=True, only=failed)
        still = compare(plan.run, base, again).broken
        passes = {t for t in failed - still.keys() if passes_again(base[t], merge[t], again.get(t))}
        broken = {test: how for test, how in found.broken.items() if test not in passes}
        found = found._replace(broken=broken)
    blame(plan, found)
    return plan, Results(
        runs=runs,
        broken={"::".join(test): how for test, how in found.broken.items()},
        passed_on_rerun=sorted(map("::".join, passes)),
        vanished=found.vanished,
        not_passed_on_base=found.not_passed,
        not_graded=found.silent,
    )


def blame(plan: Plan, found: Comparison) -> None:
    """Give each problem of a test file to the touched files that put it in the run."""
    by_file: defaultdict[str, list[str]] = defaultdict(list)
    for test, how in found.broken.items():
        by_file[test.file].append(f"{test.name} ({how})")
    problems = {
        **dict.fromkeys(found.silent, "no test passes on the base, so a run shows nothing"),
        **{file: f"base tests: {shown(tests)}" for file, tests in by_file.items()},
    }
    touched = set().union(*plan.run.values())
    for file, problem in sorted(problems.items()):
        # A problem that belongs to no known file counts against each touched one.
        for path in plan.run.get(file, touched):
            plan.reasons[path].append(problem if path == file else f"{file}: {problem}")


def shown(names: Sequence[str], most: int = 5) -> str:
    """
    Returns:
        The first names, and the count of the others.
    """
    more = f", and {len(names) - most} more" if len(names) > most else ""
    return re.sub(r"\s+", " ", ", ".join(names[:most])) + more
