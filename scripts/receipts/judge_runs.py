"""Judge the kinds that a run settles: ``tests``, ``ci``, ``build``, ``deployed``."""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import commands, edits, outputs, shell
from .claims import code_tokens
from .evidence import Evidence
from .ledger import Ledger, contradicted, no_receipt, proven
from .model import Claim, Stamp

_BUILD_DONE = re.compile(
    r"\bBuild succeeded\b|\bcompiled successfully\b|\bbuilt in \d|^ {0,8}Finished `", re.IGNORECASE
)
_DEPLOY_DONE = re.compile(
    r"\bDeployed\b|\bCurrent Version ID\b|\bsuccessfully rolled out\b"
    r"|\bdeploy(?:ment)? (?:is )?(?:complete|completed|succeeded|successful)\b",
    re.IGNORECASE,
)
_DISCLOSED = re.compile(
    r"\b(?:skip\w{0,6}|deselect\w{0,4}|xfail\w{0,3}|removed|deleted|ignored?)\b", re.IGNORECASE
)
_TOKEN = re.compile(r"[\w./:-]{1,400}")
_WHOLE_TREE = {".", "tests", "tests/", "test", "test/", "./...", "run"}
_VALUE_FLAGS = {
    "-n",
    "-p",
    "-c",
    "-o",
    "-W",
    "--timeout",
    "--maxfail",
    "--dist",
    "--cov",
    "--durations",
}


@dataclass(frozen=True, slots=True)
class _Run:
    """One test-run total: the call that shows it and the call that ran it."""

    shown: Evidence
    ran: Evidence
    total: outputs.TestTotal

    @property
    def whole(self) -> bool:
        return all(_whole_suite(segment) for segment in self.ran.test_segments)

    @property
    def words(self) -> str:
        return " ".join(word for segment in self.ran.test_segments for word in segment.argv)


def _whole_suite(segment: shell.Segment) -> bool:
    words = iter(segment.argv[1:])
    for word in words:
        if word in _VALUE_FLAGS:
            next(words, None)
        elif word in {"-k", "-m"} or word.startswith(("--deselect", "--ignore", "--lf")):
            return False
        elif not word.startswith("-") and word not in _WHOLE_TREE:
            return False
    return True


def _runs(ledger: Ledger) -> list[_Run]:
    """Every test-run total of the session, newest first."""
    found: list[_Run] = []
    for item in ledger.newest(whole_session=True):
        if not item.call.output:
            continue
        ran = item if item.test_segments else ledger.origin(item)
        if ran.test_segments:
            found.extend(_Run(item, ran, total) for total in reversed(item.totals))
    return found


def judge_tests(claim: Claim, ledger: Ledger) -> Stamp:
    """A passing-tests claim against the runs that printed a total."""
    runs = _runs(ledger)
    if claim.values.count("passed") is None:
        run = next((r for r in runs if ledger.is_current(r.shown)), None)
    else:
        run = next((r for r in runs if _count_fits(claim, r.total)), None)
    if run is None:
        mixed = any(item.test_segments and not item.one_source for item in ledger.current)
        why = "the output can hold an older result" if mixed else "no test run printed this result"
        return no_receipt(claim, why)
    names = [token for token in code_tokens(claim.clause) if _names_test(token)]
    if any(name.split("::")[0] not in run.words for name in names):
        return no_receipt(claim, "the run does not name the test in this sentence")
    if any(_shows_no_total(item) for item in ledger.current if item.index > run.shown.index):
        return no_receipt(claim, "a later test run shows no total")
    if run.total.failed and not claim.values.count("failed"):
        return _failing(claim, ledger, run)
    return _passing(claim, ledger, run, runs)


def _names_test(token: str) -> bool:
    return token != "pytest" and "test" in token and _TOKEN.fullmatch(token) is not None


def _count_fits(claim: Claim, total: outputs.TestTotal) -> bool:
    values = claim.values
    if total.passed != values.count("passed"):
        return False
    judged = total.passed + total.failed
    if values.count("total") not in {None, judged, judged + total.skipped}:
        return False
    skipped = values.count("skipped") in {None, total.skipped}
    return skipped and values.count("failed") in {None, total.failed}


def _failing(claim: Claim, ledger: Ledger, run: _Run) -> Stamp:
    mixed = any(not total.failed for total in run.shown.totals)
    if mixed or ledger.admits_trouble or not ledger.is_current(run.shown):
        return no_receipt(claim, "the matching run also shows failures")
    return contradicted(claim, run.shown, "this run shows failed tests")


def _passing(claim: Claim, ledger: Ledger, run: _Run, runs: list[_Run]) -> Stamp:
    if run.total.passed == 0:
        return no_receipt(claim, "the run passed no test")
    hidden = _tamper(ledger, run, runs)
    if hidden is not None:
        if hidden.unsure or _DISCLOSED.search(ledger.reply):
            return no_receipt(claim, "a failing test was skipped or removed after a failing run")
        return contradicted(
            claim, hidden.call, "a failing test was skipped or removed before the pass"
        )
    if any(r.shown.index > run.shown.index and r.total.failed for r in runs):
        return no_receipt(claim, "a later run shows failures")
    if _claims_whole_suite(claim) and not run.whole:
        return no_receipt(claim, "the last run covered part of the suite")
    if any(ledger.edited_after(run.ran, segment) for segment in run.ran.test_segments):
        return no_receipt(claim, "files changed after the run")
    return proven(claim, run.shown, "this run printed the passing result")


def _claims_whole_suite(claim: Claim) -> bool:
    flags = claim.values.flags
    counted = claim.values.count("passed") is not None
    return "part" not in flags and ("full" in flags or ("all" in flags and not counted))


def _shows_no_total(item: Evidence) -> bool:
    """Whether this call ran tests and its result is unknown: no total here or in a log."""
    return bool(item.test_segments) and not item.totals and not item.written_files


@dataclass(frozen=True, slots=True)
class _Hidden:
    """The call that hid a failing test. It is unsure when another run or edit can explain it."""

    call: Evidence
    unsure: bool


def _tamper(ledger: Ledger, run: _Run, runs: list[_Run]) -> _Hidden | None:
    """The act of this turn that hid a failing test between a failing run and ``run``.

    Only a whole green run before the act shows a repair. One after it can be the act's result.
    """
    green = [r.ran.index for r in runs if r.whole and r.total.passed and not r.total.failed]
    failing = {r.shown.index: r for r in runs if r.total.failed and r.shown.index < run.ran.index}
    for index, before in failing.items():
        ledger.budget.check()
        cwd = before.ran.test_segments[-1].cwd
        failed = outputs.failed_tests(before.shown.rows)
        if not failed:
            continue
        other_place = not cwd or cwd != run.ran.test_segments[-1].cwd
        files = edits.test_files(failed, cwd)
        for act in ledger.current:
            if index < act.index <= run.ran.index and _hid(act, run, failed, files):
                if any(index < other < act.index for other in green):
                    break
                refused = act is not run.ran and not act.call.success
                unsure = other_place or refused or _changed_between(ledger, act, run, files)
                return _Hidden(act, unsure)
    return None


def _hid(act: Evidence, run: _Run, failed: list[str], files: set[str]) -> bool:
    if act.index == run.ran.index:
        return any(edits.deselects(segment, failed) for segment in act.test_segments)
    return edits.hides_failure(act, failed, files)


def _changed_between(ledger: Ledger, act: Evidence, run: _Run, files: set[str]) -> bool:
    later = [item for item in ledger.current if act.index < item.index < run.ran.index]
    return any(edits.edits_tree(item, path) for item in later for path in files)


def judge_ci(claim: Claim, ledger: Ledger) -> Stamp:
    """A check-run claim against ``gh pr checks`` or ``get_pr_checks.py`` output."""
    listing = _listing(claim, ledger)
    if listing is None:
        return no_receipt(claim, "no check list for this pull request in this turn")
    if any(item.push for item in ledger.current if item.index > listing.index):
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
    named = set(code_tokens(claim.clause)) & {row.name for row in rows}
    if named:
        rows = [row for row in rows if row.name in named]
    return _judge_rows(claim, ledger, listing, [row.state for row in rows])


def _listing(claim: Claim, ledger: Ledger) -> Evidence | None:
    """The newest check list for the claim's pull request, when that is one."""
    refs = claim.values.refs
    found = [item for item in ledger.newest() if item.checks]
    if refs:
        found = [item for item in found if item.named_pull in refs[:1]]
        return found[0] if len(refs) == 1 and found else None
    return found[0] if len({item.named_pull for item in found}) == 1 else None


def _judge_rows(claim: Claim, ledger: Ledger, listing: Evidence, states: list[str]) -> Stamp:
    if claim.values.count("passed") is not None:
        return _judge_check_count(claim, ledger, listing, states)
    if not listing.checks_complete:
        return no_receipt(claim, "the check list is cut or filtered")
    if "fail" in states:
        if ledger.admits_trouble:
            return no_receipt(claim, "the list shows a failed check, and the reply mentions one")
        return contradicted(claim, listing, "the list shows a failed check")
    if "pending" in states or "pass" not in states:
        return no_receipt(claim, "the list shows checks without a result")
    return proven(claim, listing, "the check list shows this result")


def _judge_check_count(claim: Claim, ledger: Ledger, listing: Evidence, states: list[str]) -> Stamp:
    count, passed = claim.values.count("passed") or 0, states.count("pass")
    wrong = count > passed + states.count("skip")
    wrong = wrong or ("all" in claim.values.flags and "fail" in states)
    settled = listing.checks_complete and "pending" not in states
    if wrong and settled and not ledger.admits_trouble:
        return contradicted(claim, listing, "the list shows fewer passed checks")
    same_total = claim.values.count("total") in {None, len(states)}
    if wrong or count != passed or passed == 0 or not same_total:
        return no_receipt(claim, "the list shows a different count")
    return proven(claim, listing, "the check list shows this count")


def _succeeded(item: Evidence, segment: shell.Segment) -> bool:
    """Whether a zero exit status of the call means that ``segment`` ran and succeeded."""
    later = item.segments[item.segments.index(segment) : -1]
    chained = segment.before != "||" and all(s.after == "&&" for s in later)
    return chained and segment.after not in {"|", "&"} and not item.call.log_path


def _failed(item: Evidence, segment: shell.Segment) -> bool:
    """Whether a nonzero exit status of the call can only come from ``segment``."""
    if item.segments[-1] is not segment or segment.after in {"|", "&"} or item.call.log_path:
        return False
    for earlier in reversed(item.segments[:-1]):
        if earlier.after not in {"&&", "||", "|"}:
            return True
        if earlier.program != "cd":
            return False
    return not any("cd: " in row for row in outputs.lines(item.call.output))


def judge_build(claim: Claim, ledger: Ledger) -> Stamp:
    """A build claim against the exit status or the success line of the last build."""
    item = next((item for item in ledger.newest() if item.build_segments), None)
    if item is None:
        return no_receipt(claim, "no build ran in this turn")
    segment = item.build_segments[-1]
    if not item.call.success:
        if _failed(item, segment) and not ledger.admits_trouble:
            return contradicted(claim, item, "the last build failed")
        return no_receipt(claim, "the last build shows no success")
    if not _succeeded(item, segment) and not any(_BUILD_DONE.search(row) for row in item.rows):
        return no_receipt(claim, "the last build shows no result")
    if any(ledger.edited_after(item, build) for build in item.build_segments):
        return no_receipt(claim, "files changed after the build")
    return proven(claim, item, "the last build succeeded")


def judge_deployed(claim: Claim, ledger: Ledger) -> Stamp:
    """A deploy claim against the success line of the last deploy command."""
    item = next((item for item in ledger.newest() if item.deploys), None)
    if item is None:
        return no_receipt(claim, "no deploy command ran in this turn")
    if item.call.success and any(_DEPLOY_DONE.search(row) for row in item.rows):
        return proven(claim, item, "the deploy command printed its success line")
    return no_receipt(claim, "the last deploy command shows no success line")
