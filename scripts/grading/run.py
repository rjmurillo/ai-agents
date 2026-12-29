"""Run base tests on the base and on the merge, and compare the two (issue #8614)."""

from __future__ import annotations

import re
import time
from collections import defaultdict
from typing import TYPE_CHECKING, NamedTuple, TypedDict

from scripts.grading.files import make_plan
from scripts.grading.tree import check_out, clean_env, graded_commit, set_up, worktree
from scripts.oneshot_cases.grade import is_report, read_testcases, smoke_report
from scripts.recheck.tools import Done, run_process, tail

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence
    from pathlib import Path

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
    vanished: list[str]
    failed_on_base: list[str]
    not_graded: list[str]


class Comparison(NamedTuple):
    """How the merge does on the base tests, next to how the base does on them."""

    broken: dict[Test, str]
    #: Cases that pass on the base and are not there on the merge, when others of the test are.
    vanished: list[str]
    failed_on_base: list[str]
    #: Files with no test that passes on the base, so a run says nothing about them.
    silent: list[str]


def read_results(report: Path) -> Outcomes:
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
        file = case.get("file") or ""
        module = file.removesuffix(".py").replace("/", ".")
        group = (case.get("classname") or "").removeprefix(module).strip(".")
        function, _, parameters = (case.get("name") or "").partition("[")
        if case.find("failure") is not None or case.find("error") is not None:
            result = FAILED
        else:
            result = PASSED if case.find("skipped") is None else SKIPPED
        test = Test(file, "::".join(filter(None, [group.replace(".", "::"), function])))
        known = results[test].get(parameters, PASSED)
        results[test][parameters] = max(known, result, key=ORDER.index)
    return results


def run_tests(python: Path, tree: Path, tests: Collection[str]) -> tuple[Outcomes, RunFacts]:
    """Run tests with the settings of the repository. A timeout gives no result.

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
        command = [str(python), "-m", "pytest", "-q", *options, "--", *sorted(tests)]
        done = run_process(command, env=env, cwd=tree, timeout=RUN_SECONDS)
    except OSError as exc:
        # The report of a stopped run is not complete.
        report.unlink(missing_ok=True)
        done = Done(-1, "", f"pytest stopped: {exc}")
    facts: RunFacts = {"code": done.code, "seconds": round(time.monotonic() - started)}
    if done.code not in FINISHED:
        facts["output"] = tail(done.stderr or done.stdout, SHOWN_CHARS)
    return read_results(report), facts


def compare(files: Collection[str], base: Outcomes, merge: Outcomes) -> Comparison:
    """A test that passes on the base must run and pass on the merge.

    Returns:
        Each test that does not, and what the run cannot say.
    """
    broken: dict[Test, str] = {}
    vanished: list[str] = []
    failed: list[str] = []
    speaking: set[str] = set()
    for test, cases in sorted(base.items()):
        passed = [case for case, result in cases.items() if result == PASSED]
        if FAILED in cases.values():
            failed.append("::".join(test))
        if not passed:
            continue
        speaking.add(test.file)
        now = merge.get(test)
        if not now:
            broken[test] = "gives no result"
            continue
        worst = max((now.get(case, PASSED) for case in passed), key=ORDER.index)
        if worst != PASSED:
            broken[test] = worst
        vanished += [f"{'::'.join(test)}[{case}" for case in passed if case not in now]
    return Comparison(broken, vanished, failed, sorted(set(files) - speaking))


def grade(repo: Path, pair: Pair, edits: Collection[Change]) -> tuple[Plan, Results]:
    """Run the plan and add a reason to each touched file that a base test speaks against.

    Returns:
        The plan with all its reasons, and the results for the record.
    """
    plan = make_plan(repo, pair, edits)
    runs: dict[str, RunFacts] = {}
    if not plan.run:
        nothing = Results(runs=runs, broken={}, vanished=[], failed_on_base=[], not_graded=[])
        return plan, nothing
    with worktree(repo, pair.merge) as tree:
        python = set_up(tree)
        commit = graded_commit(tree, pair, plan.restore, plan.left_out)
        # The base runs first, before any code of the pull request.
        check_out(tree, pair.base)
        base, runs["base"] = run_tests(python, tree, plan.run)
        check_out(tree, commit)
        merge, runs["merge"] = run_tests(python, tree, plan.run)
        found = compare(plan.run, base, merge)
        failed = {test for test, how in found.broken.items() if how == FAILED}
        if failed:
            # A test that fails only sometimes is not evidence against the change.
            check_out(tree, commit)
            again, runs["again"] = run_tests(python, tree, ["::".join(test) for test in failed])
            passes = failed - compare(plan.run, base, again).broken.keys()
            broken = {test: how for test, how in found.broken.items() if test not in passes}
            found = found._replace(broken=broken)
    blame(plan, found)
    return plan, Results(
        runs=runs,
        broken={"::".join(test): how for test, how in found.broken.items()},
        vanished=found.vanished,
        failed_on_base=found.failed_on_base,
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
    for file, problem in sorted(problems.items()):
        for path in plan.run[file]:
            plan.reasons[path].append(problem if path == file else f"{file}: {problem}")


def shown(names: Sequence[str], most: int = 5) -> str:
    """
    Returns:
        The first names, and the count of the others.
    """
    more = f", and {len(names) - most} more" if len(names) > most else ""
    return re.sub(r"\s+", " ", ", ".join(names[:most])) + more
