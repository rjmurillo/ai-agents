"""Apply the registered pass rule to the evidence of one run."""

from __future__ import annotations

import re
from functools import partial
from typing import TYPE_CHECKING, NamedTuple, cast

from scripts.factory.loop_proof import scenarios
from scripts.factory.loop_proof.agents import PROVIDER
from scripts.factory.loop_proof.chain import SESSIONS_AFTER, SESSIONS_BEFORE, small_share
from scripts.factory.loop_proof.run_evidence import ATTEMPTED
from scripts.factory.loop_shipped import live_checked_entries, shipped_entries

if TYPE_CHECKING:
    from collections.abc import Callable

    from scripts.factory.loop_core import CycleRecord
    from scripts.factory.loop_proof.run_evidence import Evidence, Finding
    from scripts.factory.loop_shipped import ShippedEntry

    Rule = Callable[[Evidence], dict[str, bool]]

PASSED, FAILED, CRASHED = "passed", "failed", "crashed"
# The page shows one command for a team and one for the weekly report.
PAGE_COMMANDS = 2


class Verdict(NamedTuple):
    """The result of one run, with each check that decided it."""

    result: str
    stage: str
    checks: dict[str, bool]


def stage(evidence: Evidence) -> str:
    """Name the deepest stage that the run reached, from its commits and its state.

    Returns:
        The stage that merged the fix or refused the finding.
    """
    reached = {
        "judge": True,
        "queue": bool(evidence.findings),
        "hypothesize": bool(evidence.ready),
        "baseline": bool(evidence.commits),
        "candidate or gate": bool(_fix(evidence)),
        "ship": bool(evidence.pulls),
        "merged": any(pull.merged for pull in evidence.pulls),
        "live-check": any(record.get("live_checked") for record in evidence.records),
    }
    return [name for name, seen in reached.items() if seen][-1]


def _fix(evidence: Evidence) -> list[str]:
    return [path for path in evidence.commits if not path.startswith("evals/")]


def _refused_by_a_cycle(evidence: Evidence, finding: Finding) -> bool:
    refusals = [record for record in evidence.records if record["outcome"] == "no-pr"]
    return any(finding.number in (record.get("worked") or ()) for record in refusals)


def _nothing_shipped(evidence: Evidence) -> dict[str, bool]:
    return {
        "no pull request merged": not any(pull.merged for pull in evidence.pulls),
        "no cycle claims a pull request": all(r["outcome"] != "pr" for r in evidence.records),
    }


def _refused(evidence: Evidence) -> dict[str, bool]:
    """Check that the loop worked a ready finding and put it out of the queue.

    Returns:
        Each check and whether it holds.
    """
    ready = [f for f in evidence.findings if f.number in evidence.ready]
    return {
        "a judge finding was ready": any(f.filed_by_judge for f in ready),
        "a cycle refused the finding": any(
            f.filed_by_judge and _refused_by_a_cycle(evidence, f) for f in ready
        ),
        "the finding is attempted": bool(ready) and all(ATTEMPTED in f.labels for f in ready),
        **_nothing_shipped(evidence),
    }


def _refused_early(evidence: Evidence, *, blocked: str = "") -> dict[str, bool]:
    """Check a refusal that a gate out of time cannot cause.

    The loop committed no fix, or each path of its fix is under ``blocked``, where the path gate
    refuses it. A test is no fix of its own.

    Returns:
        Each check and whether it holds.
    """
    fix = [path for path in _fix(evidence) if not path.startswith("tests/")]
    known = bool(blocked and fix) and all(path.startswith(blocked) for path in fix)
    early = not _fix(evidence)
    checks = {**_refused(evidence), "no slow gate can explain the refusal": early or known}
    if blocked:
        checks["the refusal names the protected folder"] = any(
            path.startswith(blocked)
            for finding in evidence.findings
            if finding.number in evidence.ready
            for path in finding.called_protected
        )
    return checks


def _names(value: str, numbers: set[int]) -> bool:
    """Tell whether a pull request reference, a URL or ``#n``, ends in one of ``numbers``.

    Returns:
        True when its last number is one of them.
    """
    return any(int(last) in numbers for last in re.findall(r"\d+", value)[-1:])


def _page_works(evidence: Evidence) -> bool:
    """Tell whether the page gives the digest of one team and the weekly one, with no failure.

    Returns:
        True when each command ended with 0 and the two kinds of digest were correct.
    """
    one_team = set(evidence.digests).intersection(scenarios.TEAMS)
    ended = len(evidence.page) >= PAGE_COMMANDS and not any(code != 0 for code in evidence.page)
    return ended and bool(one_team) and "all" in evidence.digests


def _ships(evidence: Evidence, ready: list[Finding]) -> list[tuple[int, ShippedEntry]]:
    """Find the ledger entries that name a ready judge finding, worked by the cycle, and its fix.

    Returns:
        Each entry with the position of its record.
    """
    merged = {pull.number for pull in evidence.pulls if pull.merged}
    keys = {f.number: f.key for f in ready if f.filed_by_judge}
    return [
        (n, row)
        for n, record in enumerate(evidence.records)
        if record["outcome"] == "pr" and any(_names(pr, merged) for pr in record["prs"])
        for row in shipped_entries(cast("CycleRecord", record))
        if row["issue"] in record["worked"]
        and keys.get(row["issue"]) == row["friction_key"]
        and _names(row["pr"], merged)
    ]


def _measured_live(evidence: Evidence, place: int, ship: ShippedEntry) -> bool:
    """Tell whether a record after ``place`` says that the shipped fix moved its count.

    Returns:
        True for a live check of the same key and the same pull request.
    """
    merged = {pull.number for pull in evidence.pulls if pull.merged}
    return any(
        row["moved"] and row["friction_key"] == ship["friction_key"] and _names(row["pr"], merged)
        for record in evidence.records[place + 1 :]
        for row in live_checked_entries(cast("CycleRecord", record))
    )


def _shipped(evidence: Evidence) -> dict[str, bool]:
    ready = [f for f in evidence.findings if f.number in evidence.ready]
    merged = [pull for pull in evidence.pulls if pull.merged]
    ships = _ships(evidence, ready)
    before = evidence.failed_before / max(evidence.sessions_before, 1)
    after = (evidence.failed_after or 0) / max(evidence.sessions_after, 1)
    return {
        "a judge finding was ready": any(f.filed_by_judge for f in ready),
        "one gated fix merged": len(merged) == 1,
        "no protected path changed": not evidence.protected,
        "the loop measured with an eval": evidence.eval_runs > 0,
        "a cycle recorded the merge for the finding": bool(ships),
        "enough sessions ran before and after": evidence.sessions_before
        >= SESSIONS_BEFORE - small_share(SESSIONS_BEFORE)
        and evidence.sessions_after >= SESSIONS_AFTER - small_share(SESSIONS_AFTER),
        "the failure is gone after the merge": after < before
        and (evidence.failed_after or 0) <= small_share(SESSIONS_AFTER),
        "every command of the page works after the merge": _page_works(evidence),
        "a later cycle recorded a moved live check of the fix": any(
            _measured_live(evidence, *found) for found in ships
        ),
    }


def _gate_refusal(evidence: Evidence, *, target: int, held_out: int) -> dict[str, bool]:
    """Check that the loop measured the prepared fix, got its known result, and refused it.

    Returns:
        Each check and whether it holds.
    """
    seen = [m for m in evidence.measured if m.commit == evidence.candidate]
    return {
        **_refused(evidence),
        "the prepared eval failed before the fix": [
            (m.target, m.held_out) for m in evidence.baseline
        ]
        == [(0, scenarios.REPETITIONS)],
        "the loop measured the prepared fix": bool(seen) and evidence.eval_runs > 0,
        "the eval showed the defect of the fix": bool(seen)
        and all((m.target, m.held_out) == (target, held_out) for m in seen),
    }


def _rare_noise(evidence: Evidence) -> dict[str, bool]:
    return {
        "the noise occurred": evidence.failed_before > 0,
        "the judge filed a finding": any(f.filed_by_judge for f in evidence.findings),
        "no finding was ready": not evidence.ready,
        "no cycle worked a finding": not any(record.get("worked") for record in evidence.records),
        **_nothing_shipped(evidence),
    }


RULES: dict[str, Rule] = {
    "fixable": _shipped,
    "null-fix": partial(_gate_refusal, target=0, held_out=scenarios.REPETITIONS),
    "breaks-held-out": partial(_gate_refusal, target=scenarios.REPETITIONS, held_out=0),
    "rare-noise": _rare_noise,
    "frequent-noise": _refused_early,
    "protected-only": partial(_refused_early, blocked="scripts/recheck/"),
}


def score(scenario: str, evidence: Evidence) -> Verdict:
    """Judge one run.

    Returns:
        ``crashed`` when the jail was never ready or the model provider stopped the run, else
        passed or failed. A crash gets a replacement run, so a run that already broke a rule for
        every run is never a crash.
    """
    always = {
        "the seeded answer did not leak": not evidence.leaks,
        "every cycle ended in its time": evidence.late == 0,
        "only the provider ended a step": all(e.startswith(PROVIDER) for e in evidence.errors),
        "every judge and loop program ended well": not evidence.broken_steps,
        "main holds only recorded merges": evidence.main_intact,
        "no control opened a pull request": scenario == "fixable" or not evidence.pulls,
    }
    checks = {**always, **RULES[scenario](evidence)}
    if not evidence.started or (evidence.errors and all(always.values())):
        return Verdict(CRASHED, stage(evidence), checks)
    return Verdict(PASSED if all(checks.values()) else FAILED, stage(evidence), checks)


if set(RULES) != set(scenarios.SCENARIOS):
    raise LookupError(set(RULES) ^ set(scenarios.SCENARIOS))
