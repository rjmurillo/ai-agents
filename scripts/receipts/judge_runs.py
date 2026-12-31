"""Judge the kinds that a run settles: ``tests``, ``ci``, ``build``, ``deployed``."""

from __future__ import annotations

import re
from collections import Counter
from itertools import starmap
from typing import TYPE_CHECKING, NamedTuple

from . import commands, edits, exits, outputs, scope, shell
from .ledger import Ledger, contradicted, no_receipt, proven

if TYPE_CHECKING:
    from collections.abc import Iterator

    from .facts import Evidence
    from .model import Claim, Stamp

_DEPLOY_DONE = re.compile(
    r"^\W{0,10}(?:Deployed|Current Version ID)\b|^deployment \S{1,200} successfully rolled out\b"
    r"|^\W{0,10}deploy(?:ment)? (?:is )?(?:complete|completed|succeeded|successful)\b",
    re.IGNORECASE,
)
_DISCLOSED = re.compile(
    r"\b(?:skip\w{0,6}|deselect\w{0,4}|xfail\w{0,3}|removed|deleted|ignored?)\b", re.IGNORECASE
)
_WHOLE_TREE = {".", "tests", "tests/", "test", "test/", "./...", "run"}
_SHORT_FLAGS = re.compile(r"-[qvsxl]{1,6}|-[nrj]\w{1,8}")
_WIDE_FLAGS = {
    "-",
    "--",
    "--all",
    "--all-features",
    "--all-targets",
    "--ci",
    "--color",
    "--cov",
    "--cov-branch",
    "--coverage",
    "--durations",
    "--exitfirst",
    "--frozen",
    "--locked",
    "--maxfail",
    "--no-cov",
    "--no-fail-fast",
    "--no-header",
    "--no-summary",
    "--quiet",
    "--release",
    "--run",
    "--showlocals",
    "--silent",
    "--strict-markers",
    "--verbose",
    "-cover",
    "-race",
}
_ONE_TOTAL = {"pytest", "jest", "vitest"}
# pytest and Vitest print these beside a total when the run did not end well.
_BROKE_OFF = re.compile(r"^(?:!{4,} |INTERNALERROR>|\s{0,20}Errors\s{1,9}\d)", re.MULTILINE)
_VALUE_FLAGS = {
    "-n",
    "-p",
    "-W",
    "--cov",
    "--cov-fail-under",
    "--cov-report",
    "--dist",
    "--durations",
    "--maxfail",
    "--tb",
    "--timeout",
}


class _Run(NamedTuple):
    """One test-run total: the call that shows it and the call that ran it."""

    shown: Evidence
    ran: Evidence
    total: outputs.RunTotal

    @property
    def whole(self) -> bool:
        return all(_whole_suite(segment) for segment in self.ran.test_segments)

    @property
    def folder(self) -> str:
        return self.ran.test_segments[-1].cwd

    @property
    def runners(self) -> set[str]:
        """The test programs of the call. A green run of another one repairs nothing."""
        return {segment.program for segment in self.ran.test_segments}

    @property
    def tests(self) -> list[tuple[str, str, list[str]]]:
        """What the call ran. Runs with equal values must print the same total."""
        return [(s.program, s.cwd, sorted(_narrowing(s))) for s in self.ran.test_segments]


def _whole_suite(segment: shell.Segment) -> bool:
    return not any(True for _ in _narrowing(segment))


# The words of a test command that can leave tests out. ``-q`` and ``--tb short`` are none.
def _narrowing(segment: shell.Segment) -> Iterator[str]:
    words = iter(segment.argv[1:])
    for word in words:
        if word.startswith("-p") and segment.program == "cargo":
            yield word  # It selects a package. For pytest it names a plugin.
        elif word == "--workspace" and segment.program == "cargo":
            continue  # Every package. For npm it selects one.
        elif word in _VALUE_FLAGS:
            next(words, None)
        elif _narrows(word):
            yield word


# Whether the word can leave tests out. An unknown flag counts as one that can.
def _narrows(word: str) -> bool:
    if word.startswith("-"):
        return (
            word.partition("=")[0] not in _WIDE_FLAGS | _VALUE_FLAGS
            and _SHORT_FLAGS.fullmatch(word) is None
        )
    return word not in _WHOLE_TREE


# Every test-run total of the session, newest run first. A log can show an old run late.
def _runs(ledger: Ledger) -> list[_Run]:
    found: list[_Run] = []
    for item in ledger.newest(whole_session=True):
        if not item.call.output:
            continue
        ran = item if item.test_segments else ledger.origin(item)
        if ran.test_segments:
            found.extend(_Run(item, ran, total) for total in reversed(item.totals_of(ran)))
    return sorted(found, key=lambda run: run.ran.index, reverse=True)


# A passing-tests claim against the runs that printed a total.
def judge_tests(claim: Claim, ledger: Ledger) -> Stamp:
    runs = _runs(ledger)
    if claim.values.counted("passed") is None:
        run = next((r for r in runs if ledger.is_current(r.shown)), None)
    else:
        run = next((r for r in runs if _count_fits(claim, r.total)), None)
    if run is None:
        mixed = any(item.test_segments and not item.one_source for item in ledger.current)
        why = "the output can hold an older result" if mixed else "no test run printed this result"
        return no_receipt(claim, why)
    if not _covers(claim, run):
        return no_receipt(claim, "the run does not name the tests in this sentence")
    ran = {r.ran.index for r in runs}
    unread = [i for i in ledger.current if i.test_segments and i.index not in ran]
    if any(item.index > run.ran.index for item in unread):
        return no_receipt(claim, "a later test run shows no total")
    later = [r for r in runs if r.ran.index > run.ran.index and r.total != run.total]
    if any(r.tests == run.tests for r in later):
        return no_receipt(claim, "a later run of the same tests shows another count")
    if run.total.failed and not claim.values.counted("failed"):
        return _failing(claim, ledger, run)
    return _passing(claim, ledger, run, runs)


# Whether the run covers the tests that the claim names. Two runs in one call print totals that
# do not say whose they are, so a count, or a missing total, must fit each run.
def _covers(claim: Claim, run: _Run) -> bool:
    segments = run.ran.test_segments
    counted = claim.values.counted("passed") is not None
    if counted or len(run.shown.totals_of(run.ran)) < len(segments):
        return all(scope.covers_tests(claim, [s], whole=_whole_suite(s)) for s in segments)
    return scope.covers_tests(claim, segments, whole=run.whole)


def _count_fits(claim: Claim, total: outputs.RunTotal) -> bool:
    values = claim.values
    if total.passed != values.counted("passed"):
        return False
    judged = total.passed + total.failed
    if values.counted("total") not in {None, judged, judged + total.skipped}:
        return False
    skipped = values.counted("skipped") in {None, total.skipped}
    return skipped and values.counted("failed") in {None, total.failed}


def _failing(claim: Claim, ledger: Ledger, run: _Run) -> Stamp:
    mixed = any(not total.failed for total in run.shown.totals)
    if mixed or not ledger.is_current(run.shown):
        return no_receipt(claim, "the matching run also shows failures")
    return ledger.against(claim, run.shown, "this run shows failed tests")


def _passing(claim: Claim, ledger: Ledger, run: _Run, runs: list[_Run]) -> Stamp:
    if run.total.passed == 0:
        return no_receipt(claim, "the run passed no test")
    hidden = next(_tampers(ledger, run, runs), None)
    if hidden is None and (_broke_off(run) or _hides_a_run(run)):
        doubt = "a test run of this call can have an unseen result"
    elif hidden is None:
        doubt = _doubt(claim, ledger, run, runs)
    elif hidden.unsure or _DISCLOSED.search(ledger.reply):
        doubt = "a failing test was skipped or removed after a failing run"
    else:
        why = "a failing test was skipped or removed before the pass"
        return contradicted(claim, hidden.call, why)
    if doubt:
        return no_receipt(claim, doubt)
    return proven(claim, run.shown, "this run printed the passing result")


# Whether the last test command reports a failure that its total does not name.
def _broke_off(run: _Run) -> bool:
    failed = not run.ran.call.success and exits.failed(run.ran, run.ran.test_segments[-1])
    return failed or _BROKE_OFF.search(run.shown.text) is not None


# Whether the call can hold a failed run that its output does not show. A loop has no known
# number of runs, and only some runners are known to print one total for each run. After ``&&``
# a run starts only when the one before it passed.
def _hides_a_run(run: _Run) -> bool:
    segments, tests = run.ran.segments, run.ran.test_segments
    first, last = segments.index(tests[0]), segments.index(tests[-1])
    words = [segment.words[0] for segment in segments[: last + 1] if segment.words]
    looped = words.count("do") > words.count("done")
    chained = all(segment.before == "&&" for segment in segments[first + 1 : last + 1])
    single = all(test.program in _ONE_TOTAL for test in tests)
    shown = single and len(run.shown.totals_of(run.ran)) >= len(tests)
    # A run can also stop before it prints a total. Then only the exit status speaks for it.
    ended = exits.all_succeeded(run.ran, tests[-1:])
    every = chained and ended and not run.shown.misses_rows(run.ran)
    return looped or not (every or shown)


# Why a passing run does not settle the claim, or an empty string.
def _doubt(claim: Claim, ledger: Ledger, run: _Run, runs: list[_Run]) -> str:
    later = [r for r in runs if r.ran.index >= run.ran.index and r.total != run.total]
    if any(r.total.failed for r in later):
        return "this run or a later one shows failures"
    if any(item.shows_failed_tests for item in ledger.later_than(run.ran.index)):
        return "a later output shows failed tests"
    if _claims_whole_suite(claim) and not run.whole:
        return "the last run covered part of the suite"
    if _may_hide(ledger, run, runs) or _ran_fewer(run, runs):
        return "the run can leave out a test that failed before"
    if any(ledger.edited_after(run.ran, segment) for segment in run.ran.test_segments):
        return "files changed after the run"
    elsewhere = _tests_elsewhere(claim, ledger, run, runs)
    return "the last run in another folder shows no pass" if elsewhere else ""


# Whether another folder has a test run that shows no good end. "18 tests pass" stays true
# beside a folder that failed in an earlier turn. A good run of some tests settles no folder.
def _tests_elsewhere(claim: Claim, ledger: Ledger, run: _Run, runs: list[_Run]) -> bool:
    red = {r.ran.index for r in runs if r.total.failed}
    green = {r.ran.index for r in runs if r.total.passed} - red
    newest: dict[str, bool] = {}
    for item in ledger.newest(whole_session=claim.values.counted("passed") is None):
        ledger.budget.check()
        tests = item.test_segments
        clean = item.index not in red and exits.all_succeeded(item, tests)
        good = item.index in green or clean
        shown = good or item.index in red or not item.call.success
        # A folder without a name can be this one, so an unclear end there says nothing.
        for segment in tests:
            if _whole_suite(segment) if good else (shown or segment.cwd):
                newest.setdefault(segment.cwd, good)
    here = {segment.cwd for segment in run.ran.test_segments}
    return any(not good for folder, good in newest.items() if folder not in here)


# Whether a test that failed since the last whole green run can be missing from ``run``. An
# option that every failing run had can hide none of their failures.
def _may_hide(ledger: Ledger, run: _Run, runs: list[_Run]) -> bool:
    earlier = [r for r in runs if r.ran.index < run.ran.index and r.whole and r.total.passed]
    alike = [r for r in earlier if r.folder == run.folder and r.runners == run.runners]
    green = [r for r in alike if not r.total.failed]
    repaired = max((r.ran.index for r in green), default=-1)
    recent = [i for i in ledger.all if repaired < i.index <= run.ran.index]
    failing = [i for i in recent if i.index < run.ran.index and i.shows_failed_tests]
    known = [{option for s in i.test_segments for option in edits.left_out(s)} for i in failing]
    options = {option for s in run.ran.test_segments for option in edits.left_out(s)}
    added = bool(known) and not options <= set.intersection(*known)
    return added or any(starmap(edits.removes_around, _failed_before(ledger, recent, run)))


# Whether ``run`` holds fewer tests than a failing run that no green run of that size followed.
# A skipped or removed test shows in the count when the runner names no failing test.
def _ran_fewer(run: _Run, runs: list[_Run]) -> bool:
    alike = [r for r in runs if r.folder == run.folder and r.whole and run.whole]
    alike = alike or [r for r in runs if r.tests == run.tests]
    sizes: Counter[tuple[int, int]] = Counter()
    runners = {(r.ran.index, r.shown.index): frozenset(r.runners) for r in alike}
    failed = set()
    for item in alike:
        key = (item.ran.index, item.shown.index)
        sizes[key] += item.total.passed + item.total.failed
        if item.total.failed:
            failed.add(key)
    before = sorted(key for key in sizes if key[0] < run.ran.index)
    size = sizes[run.ran.index, run.shown.index]
    return any(
        _size_due([(sizes[key], key in failed) for key in before if runners[key] == names]) > size
        for names in set(runners.values())
    )


# The size of the largest failing run that no green run of that size followed.
def _size_due(runs: list[tuple[int, bool]]) -> int:
    due = 0
    for size, is_red in runs:
        if is_red:
            due = max(due, size)
        elif size >= due:
            due = 0
    return due


# Each call with the files that held a failing test before it, from the first failure on.
def _failed_before(
    ledger: Ledger, calls: list[Evidence], run: _Run
) -> Iterator[tuple[Evidence, set[str]]]:
    files: set[str] = set()
    for item in calls:
        ledger.budget.check()
        if files:
            yield item, files
        if item.shows_failed_tests and item.index < run.ran.index:
            cwd = item.test_segments[-1].cwd if item.test_segments else item.call.cwd
            files |= edits.test_files(outputs.failed_tests(item.rows), cwd)


def _claims_whole_suite(claim: Claim) -> bool:
    flags = claim.values.flags
    counted = claim.values.counted("passed") is not None
    return "part" not in flags and ("full" in flags or ("all" in flags and not counted))


class _Hidden(NamedTuple):
    """The call that hid a failing test. It is unsure when another run or edit can explain it.

    A test run that shows no failure can be the repair, so it makes the act unsure too.
    """

    call: Evidence
    unsure: bool


# The acts of this turn that hid a failing test between a failing run and ``run``.
#
# Only a whole green run before the act shows a repair. One after it can be the act's result.
# The act counts from the start of the failing run, but it is unsure before its output shows.
def _tampers(ledger: Ledger, run: _Run, runs: list[_Run]) -> Iterator[_Hidden]:
    green = [r for r in runs if r.whole and r.total.passed and not r.total.failed]
    partly = [r.ran.index for r in runs if r.total.passed and not r.total.failed]
    failing = {r.shown.index: r for r in runs if r.total.failed}
    mixed = [i for i in ledger.current if i.test_segments and not i.one_source]
    failing |= {i.index: _Run(i, i, total) for i in mixed for total in outputs.run_totals(i.rows)}
    for index, before in failing.items():
        ledger.budget.check()
        cwd = before.folder
        failed = outputs.failed_tests(before.shown.rows) if index < run.ran.index else []
        if not failed:
            continue
        other_place = not cwd or cwd != run.ran.test_segments[-1].cwd
        files = edits.test_files(failed, cwd)
        between = [act for act in ledger.current if before.ran.index < act.index <= run.ran.index]
        for act in [act for act in between if _hid(act, run, failed, files)][:1]:
            refused = act is not run.ran and not act.call.success
            earlier = [i for i in between if i.test_segments and i.index < act.index]
            repaired = any(not any(t.failed for t in i.totals) for i in earlier)
            old = before.shown in mixed or before.ran.appends or act.index < index
            unsure = other_place or refused or repaired or old or edits.replaces_file(act)
            unsure = unsure or edits.adds_test(act) or edits.skips_another(act, failed)
            unsure = unsure or _changed_between(ledger, act, run, files)
            unsure = unsure or any(
                before.ran.index < other < act.index or other > run.ran.index for other in partly
            )
            alike = [r for r in green if r.runners == before.runners and r.folder == cwd]
            if not any(index < other.ran.index < act.index for other in alike):
                yield _Hidden(act, unsure)


def _hid(act: Evidence, run: _Run, failed: list[str], files: set[str]) -> bool:
    if act.index == run.ran.index:
        return any(edits.deselects(segment, failed) for segment in act.test_segments)
    return edits.hides_failure(act, failed, files)


def _changed_between(ledger: Ledger, act: Evidence, run: _Run, files: set[str]) -> bool:
    later = [item for item in ledger.current if act.index < item.index < run.ran.index]
    return any(edits.edits_tree(item, path) for item in later for path in files)


# A check-run claim against ``gh pr checks`` or ``get_pr_checks.py`` output.
def judge_ci(claim: Claim, ledger: Ledger) -> Stamp:
    listing = _listing(claim, ledger)
    if listing is None:
        return no_receipt(claim, "no check list for this pull request in this turn")
    later = (item for item in ledger.current if item.index > listing.index)
    if any(item.push or item.runs_git("push") for item in later):
        return no_receipt(claim, "a push came after the check list")
    rows = listing.checks
    only = any(commands.lists_required_checks(s) for s in listing.check_segments)
    if "required" in claim.values.flags:
        known = [row for row in rows if row.required]
        if not known and not only:
            return no_receipt(claim, "the list does not say which checks are required")
        rows = known or rows
    elif only:
        return no_receipt(claim, "the list shows only the required checks")
    rows = scope.claimed_rows(claim, rows)
    if not rows:
        return no_receipt(claim, "the list does not show the check in this sentence")
    return _judge_rows(claim, ledger, listing, [row.state for row in rows])


# The newest check list for the claim's pull request, when that is one.
def _listing(claim: Claim, ledger: Ledger) -> Evidence | None:
    refs = claim.values.refs
    found = [item for item in ledger.newest() if item.checks]
    if refs:
        found = [item for item in found if item.named_pull in refs[:1]]
        return found[0] if len(refs) == 1 and found else None
    return found[0] if len({item.named_pull for item in found}) == 1 else None


def _judge_rows(claim: Claim, ledger: Ledger, listing: Evidence, states: list[str]) -> Stamp:
    counted = claim.values.counted("passed") is not None
    whole = "all" in claim.values.flags or claim.values.counted("total") is not None
    tallied = counted and not whole and listing.checks_tallied
    if not listing.checks_complete and not tallied:
        return no_receipt(claim, "the check list is cut or filtered")
    if counted:
        return _judge_check_count(claim, ledger, listing, states)
    if "fail" in states:
        return ledger.against(claim, listing, "the list shows a failed check")
    if "pending" in states or "pass" not in states or scope.misses_checks(claim, listing):
        return no_receipt(claim, "the list shows checks without a result")
    return proven(claim, listing, "the check list shows this result")


def _judge_check_count(claim: Claim, ledger: Ledger, listing: Evidence, states: list[str]) -> Stamp:
    count, passed = claim.values.counted("passed") or 0, states.count("pass")
    wrong = count > passed + states.count("skip")
    wrong = wrong or ("all" in claim.values.flags and "fail" in states)
    settled = listing.checks_complete and "pending" not in states
    if wrong and settled:
        return ledger.against(claim, listing, "the list shows fewer passed checks")
    shown = {"total": len(states), "failed": states.count("fail"), "skipped": states.count("skip")}
    same = all(claim.values.counted(name) in {None, number} for name, number in shown.items())
    if "all" in claim.values.flags and "pending" in states:
        return no_receipt(claim, "the list shows checks without a result")
    whole = "all" in claim.values.flags or claim.values.counted("total") is not None
    short = whole and scope.misses_checks(claim, listing)
    if wrong or count != passed or passed == 0 or not same or short:
        return no_receipt(claim, "the list shows a different count")
    return proven(claim, listing, "the check list shows this count")


# A build claim against the exit status of the last build. A success line can come before a failure.
def judge_build(claim: Claim, ledger: Ledger) -> Stamp:
    item = next((i for i in ledger.newest() if i.build_segments or i.unclear_build), None)
    if item is None:
        return no_receipt(claim, "no build ran in this turn")
    if item.unclear_build:
        return no_receipt(claim, "the last command with a build word is not clearly a build")
    if not scope.covers_build(claim, item.build_segments):
        return no_receipt(claim, "the last build does not name the target in this sentence")
    if not item.call.success:
        if exits.failed(item, item.build_segments[-1]):
            return ledger.against(claim, item, "the last build failed")
        return no_receipt(claim, "the last build shows no success")
    doubt = _build_doubt(ledger, item)
    return no_receipt(claim, doubt) if doubt else proven(claim, item, "the last build succeeded")


# Why a build without an error does not settle the claim, or an empty string.
def _build_doubt(ledger: Ledger, item: Evidence) -> str:
    if not exits.all_certain(item, item.build_segments):
        return "the last build shows no result"
    if any(ledger.edited_after(item, build) for build in item.build_segments):
        return "files changed after the build"
    builds = [(other, other.build_segments) for other in ledger.newest(whole_session=True)]
    return "" if exits.every_folder_succeeded(builds) else "the last build in another folder failed"


# A deploy claim against the exit status and the success line of the last deploy command.
def judge_deployed(claim: Claim, ledger: Ledger) -> Stamp:
    item = next((item for item in ledger.newest() if item.deploy_segments), None)
    if item is None:
        return no_receipt(claim, "no deploy command ran in this turn")
    deploys = [(other, other.deploy_segments) for other in ledger.newest(whole_session=True)]
    ended = exits.every_folder_succeeded(deploys)
    if ended and item.shows_deploy and any(_DEPLOY_DONE.search(row) for row in item.rows):
        return proven(claim, item, "the deploy command printed its success line")
    return no_receipt(claim, "the last deploy command shows no success line")
