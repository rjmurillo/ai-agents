#!/usr/bin/env python3
"""Verdict reporting for the pre-PR runner (extracted from ``pre_pr.py``).

Holds the three reporters that read only an :class:`AggregateOutcome`: the
RESULT line, the blocking guidance, and the machine-readable summary. Extracted
because ``pre_pr.py`` sits under a 500-line ceiling (issue #3073, pinned by
``tests/validation/test_pre_pr_model_pin_wiring.py``) and the RESULT-line fix
for issue #5646 crossed it. The ceiling exists to force exactly this split
rather than to be raised, so the split is the fix and not a workaround.

``_print_summary`` stays in ``pre_pr`` because it reads ``ValidationState``,
which lives there; moving it would need a Protocol and a back-reference for no
gain. The seam here is "reads the aggregate" versus "reads the runner's own
records", which is where the dependency already falls.

Import discipline: standard library plus the contract module by its PACKAGE
path. A flat ``import evidence`` and a package
``import scripts.validation.evidence`` yield two distinct ``EvidenceState``
enums, and every ``is`` comparison across that seam returns False. ``pre_pr``
resolves this module by its package path for the same reason.

Related: issue #5646. Caller: ``scripts/validation/pre_pr.py``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from scripts.validation.evidence import (
    AggregateOutcome,
    CheckOutcome,
    EvidenceState,
    GatePolicy,
)

#: Label for a FAIL the pre-PR policy licenses. Each JSON row keeps its typed
#: ``FAIL`` and the exit code ignores it. Only the console label and the JSON
#: parent state change, so a finding that does not block the push cannot sit
#: beside a pass banner under the same word a blocking finding uses.
ADVISORY_LABEL = "ADVISORY"


def is_advisory(outcome: CheckOutcome, policy: GatePolicy) -> bool:
    """Return True for a FAIL the policy licenses, so it reports but never blocks."""
    return outcome.state is EvidenceState.FAIL and policy.accepts(outcome)


def display_state(outcome: CheckOutcome, policy: GatePolicy) -> str:
    """Return the console label for ``outcome``: ADVISORY for a licensed FAIL, else its state."""
    return ADVISORY_LABEL if is_advisory(outcome, policy) else outcome.state.value


def display_line(outcome: CheckOutcome, policy: GatePolicy) -> str:
    """Return :meth:`CheckOutcome.summary_line` with a licensed FAIL relabelled ADVISORY."""
    line = outcome.summary_line()
    if not is_advisory(outcome, policy):
        return line
    return f"[{ADVISORY_LABEL}]" + line[len(f"[{outcome.state.value}]") :]


def state_counts(summary: AggregateOutcome) -> dict[str, int]:
    """Return the per-state counts with licensed FAIL rows moved from FAIL to ADVISORY."""
    counts = summary.counts()
    advisory = sum(1 for o in summary.outcomes if is_advisory(o, summary.policy))
    counts["FAIL"] -= advisory
    counts[ADVISORY_LABEL] = advisory
    return counts


def _licensed_non_pass(summary: AggregateOutcome) -> tuple[CheckOutcome, ...]:
    """Return the outcomes that did not prove their contract but do not block.

    These are the rows a :class:`PolicyException` licenses: a SKIP that did not
    apply, a BLOCKED whose optional linter is not installed. They are real gaps
    in the run's evidence, and the exit code deliberately ignores them.
    """
    return tuple(outcome for outcome in summary.outcomes if outcome.state is not EvidenceState.PASS)


def print_result_line(summary: AggregateOutcome) -> None:
    """Print the RESULT line, distinguishing a degraded run from a clean one.

    ``RESULT: All validations passed`` used to print whenever nothing blocked,
    so a machine with neither actionlint nor yamllint installed was
    indistinguishable, at the line most readers stop at, from a machine that
    checked everything. The per-gate rows above already differ; this is the
    summary catching up to them (issue #5646 item 3).

    The clean-run wording is unchanged on purpose: it is quoted in
    ``.agents/governance/GOTCHAS.md`` and in several Serena memories, and a
    reader grepping for it should still find the state it has always named.
    A degraded run gets its own line instead of a qualified version of that
    one, so a grep for the clean string cannot match a degraded run.
    """
    licensed = _licensed_non_pass(summary)
    if not licensed:
        print("RESULT: All validations passed")
        return
    counts = state_counts(summary)
    breakdown = ", ".join(
        f"{label}: {counts[label]}"
        for label in ("FAIL", ADVISORY_LABEL, "UNKNOWN", "BLOCKED", "SKIP")
        if counts[label]
    )
    print(
        f"RESULT: No validation blocked the gate, but {len(licensed)} of "
        f"{len(summary.outcomes)} did not prove their contract ({breakdown})"
    )
    for outcome in licensed:
        print(f"  {display_line(outcome, summary.policy)}")
    print("  Licensed by the pre-PR policy; see .project-toolkit/devops/SHIFT-LEFT.md")


def print_pass_guidance(summary: AggregateOutcome, sibling_jobs: bool) -> None:
    """Print the closing banner of a run that did not block.

    The advisory count sits in the banner itself, so the line most readers stop
    at cannot say "passed" while the rows above carry findings. A run with none
    keeps the wording it has always had.

    ``sibling_jobs`` is True in a check-only run (``SKIP_AUTOFIX=1``), where this job
    validated only its own subset and cannot claim the whole result (issue #4506).
    """
    advisory = state_counts(summary)[ADVISORY_LABEL]
    note = f" with {advisory} advisory finding(s), not blocking" if advisory else ""
    if sibling_jobs:
        print(f"pre_pr validations passed{note} (the other CI jobs decide the rest).")
        return
    print(f"Pre-PR checks passed{note}. Verify the push landed before opening a PR:")
    print("  git rev-parse HEAD")
    print("  git ls-remote origin <branch>")
    print("The two commands must report the same SHA.")


def print_blocking_guidance(summary: AggregateOutcome) -> None:
    """Name every gate that blocked and why, then how to act on each state."""
    print(f"RESULT: {len(summary.rejected)} validation(s) blocked the gate")
    print()
    for outcome in summary.rejected:
        print(f"  {outcome.summary_line()}")
        if outcome.detail:
            print(f"    {outcome.detail}")
    print()
    print("Fix suggestions:")
    print("  FAIL: review the error above and fix the violation it names")
    print("  BLOCKED: install or authenticate the dependency named in the reason;")
    print("           for reason=timeout, re-run when the remote or the host is less busy")
    print("  UNKNOWN: the evidence was unreadable; re-run and read the gate's output")
    print("  SKIP: nothing was checked. A skip blocks only with --ci-owner, because that")
    print("        job is the only sure run. Supply what the reason names, or fix the owner")
    print("  See .project-toolkit/devops/SHIFT-LEFT.md for workflow documentation")
    print()


def summary_payload(summary: AggregateOutcome) -> dict[str, Any]:
    """Return the JSON summary with an all-advisory parent named ``ADVISORY``.

    A parent ``FAIL`` beside ``exit_code: 0`` read as a failed run. When nothing
    blocks, every ``FAIL`` row is licensed, so the parent says so. The parent never
    becomes ``PASS``: these checks did not prove their contract. Rows and ``counts``
    keep the typed state, so a finding stays countable (issue #5636).
    """
    payload = summary.to_dict()
    payload["advisory_count"] = state_counts(summary)[ADVISORY_LABEL]
    if summary.state is EvidenceState.FAIL and not summary.blocking:
        payload["state"] = ADVISORY_LABEL
    return payload


def write_summary_json(
    summary: AggregateOutcome,
    destination: str,
    worker_pool: dict[str, int | list[str]] | None = None,
) -> None:
    """Write the machine-readable summary when a destination was given.

    A write failure is reported and does not change the gate's verdict: the
    summary is a report of the run, not part of it.

    ``worker_pool`` is what ``pre_pr_jobs.PoolUse.summary`` returns. It is
    written under the key ``worker_pool``, so the record of a run shows how
    many workers it had and which gates ran in the calling process instead.
    """
    if not destination:
        return
    payload = summary_payload(summary)
    if worker_pool is not None:
        payload["worker_pool"] = worker_pool
    try:
        Path(destination).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"[WARNING] could not write summary JSON to {destination}: {exc}", file=sys.stderr)
        return
    print(f"Machine-readable summary written to {destination}")
