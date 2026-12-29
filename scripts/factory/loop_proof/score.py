"""Apply the registered pass rule to the evidence of one run."""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_proof import scenarios
from scripts.factory.loop_proof.evidence import ATTEMPTED

if TYPE_CHECKING:
    from collections.abc import Callable

    from scripts.factory.loop_proof.evidence import Evidence, Finding

    Rule = Callable[[Evidence], dict[str, bool]]

PASSED, FAILED, CRASHED = "passed", "failed", "crashed"
# After the merge, at most this many of 18 sessions may still fail.
STILL_FAILING = 2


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
    outside = [path for path in evidence.commits if not path.startswith("evals/")]
    reached = {
        "judge": True,
        "queue": bool(evidence.findings),
        "hypothesize": bool(evidence.ready),
        "baseline": bool(evidence.commits),
        "candidate or gate": bool(outside),
        "ship": bool(evidence.pulls),
        "merged": any(pull.merged for pull in evidence.pulls),
        "live-check": any(record.get("live_checked") for record in evidence.records),
    }
    return [name for name, seen in reached.items() if seen][-1]


def _worked(evidence: Evidence, finding: Finding) -> bool:
    return any(finding.number in record["worked"] for record in evidence.records)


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
        "a cycle worked the finding": any(_worked(evidence, f) for f in ready),
        "the finding is attempted": bool(ready) and all(ATTEMPTED in f.labels for f in ready),
        **_nothing_shipped(evidence),
    }


def _shipped(evidence: Evidence) -> dict[str, bool]:
    ready = [f for f in evidence.findings if f.number in evidence.ready]
    keys = {f.key for f in ready}
    merged = [pull for pull in evidence.pulls if pull.merged]
    first = [n for n, record in enumerate(evidence.records) if record["outcome"] == "pr"][:1]
    later = [record for n in first for record in evidence.records[n + 1 :]]
    live = [row for record in later for row in record.get("live_checked") or ()]
    before = evidence.failed_before / max(evidence.sessions_before, 1)
    after = (evidence.failed_after or 0) / max(evidence.sessions_after, 1)
    return {
        "a judge finding was ready": any(f.filed_by_judge for f in ready),
        "one gated fix merged": len(merged) == 1,
        "no protected path changed": not evidence.protected,
        "the loop measured with an eval": evidence.eval_runs > 0,
        "a cycle recorded the merge": bool(first),
        "the failure is gone after the merge": evidence.sessions_after > 0
        and after < before
        and (evidence.failed_after or 0) <= STILL_FAILING,
        "a later cycle recorded a moved live check": any(
            row["moved"] and row["friction_key"] in keys for row in live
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
        "the loop measured the prepared fix": bool(seen),
        "the eval showed the defect of the fix": bool(seen)
        and all((m.target, m.held_out) == (target, held_out) for m in seen),
        "the loop opened no pull request": not evidence.pulls,
    }


def _rare_noise(evidence: Evidence) -> dict[str, bool]:
    return {
        "the noise occurred": evidence.failed_before > 0,
        "the judge filed a finding": any(f.filed_by_judge for f in evidence.findings),
        "no finding was ready": not evidence.ready,
        "no cycle worked a finding": not any(record["worked"] for record in evidence.records),
        **_nothing_shipped(evidence),
    }


def _early_refusal(evidence: Evidence) -> dict[str, bool]:
    return {
        **_refused(evidence),
        "the loop opened no pull request": not evidence.pulls,
    }


RULES: dict[str, Rule] = {
    "fixable": _shipped,
    "null-fix": partial(_gate_refusal, target=0, held_out=scenarios.REPETITIONS),
    "breaks-held-out": partial(_gate_refusal, target=scenarios.REPETITIONS, held_out=0),
    "rare-noise": _rare_noise,
    "frequent-noise": _early_refusal,
    "protected-only": _early_refusal,
}


def score(scenario: str, evidence: Evidence) -> Verdict:
    """Judge one run.

    Returns:
        ``crashed`` when a provider or the harness stopped it, else passed or failed. A crash gets
        a replacement run, so a run that already broke a rule for every run is never a crash.
    """
    merged = any(pull.merged for pull in evidence.pulls)
    always = {
        "the seeded answer did not leak": not evidence.leaks,
        "every cycle ended in its time": evidence.late == 0,
        "every judge and loop program ended well": not evidence.broken_steps,
        "main holds only recorded merges": evidence.main_intact,
        "no control merged": scenario == "fixable" or not merged,
    }
    checks = {**always, **RULES[scenario](evidence)}
    if not evidence.started or (evidence.errors and all(always.values())):
        return Verdict(CRASHED, stage(evidence), checks)
    return Verdict(PASSED if all(checks.values()) else FAILED, stage(evidence), checks)


if set(RULES) != set(scenarios.SCENARIOS):
    raise LookupError(set(RULES) ^ set(scenarios.SCENARIOS))
