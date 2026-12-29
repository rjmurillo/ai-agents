"""The abort issue: filed once per aborted cycle, and labeled on a retry."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from scripts.friction_judge.filing import open_keys, private_file
from scripts.friction_judge.filing_gate import gate, required_labels
from scripts.friction_judge.findings import key_marker, one_line
from scripts.friction_judge.github_io import LabelError

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.github_io import GitHub
    from scripts.friction_judge.schema import Config, CycleRecord, Decision

ABORT_KEY = "judge:abort"
# The abort issue measures nothing: no cost, no run counts. It still follows friction
# schema v1 (the ``friction`` skill) in its unmeasured form, so the loop skips it.
ABORT_CLASS = "agent-tool"
ABORT_SOURCE = "judge"
UNMEASURED = "unmeasured"
SCAN_OVER_FRICTION = "scan_over_friction"


def _tokens_text(tokens: int | None) -> str:
    if tokens is None:
        return "unmeasured (no transcript of this run on the host)"
    return f"{tokens} tokens"


def _fix_target(decision: Decision) -> str:
    # A scan that costs more than the friction it finds is a defect in the judge's own design.
    # An abort for missing routes to records is a runner or environment problem.
    if decision.get("token_check") == SCAN_OVER_FRICTION:
        return "factory definition: the friction judge scan cost and its token check"
    return "environment and runner config: the sources the friction judge reads"


def abort_body(current: CycleRecord, ledger_number: int) -> str:
    """Render the abort issue to friction schema v1, in its unmeasured form.

    Returns:
        The Markdown body: the identity marker, the header, an unmeasured cost,
        the evidence, the cause with its recovery steps, and the fix target.
    """
    decision = current["decision"]
    cycle_id = current["cycle_id"]
    lines = [
        key_marker(ABORT_KEY),
        f"Friction class: `{ABORT_CLASS}`. Source: `{ABORT_SOURCE}`.",
        f"Scan window: {current['window_start']} to {current['window_end']}.",
        "",
        "## Measured cost",
        "",
        f"- cost: {UNMEASURED}",
        "- Reason: the judge stopped before it could measure what the cause costs the factory",
        "- Closing measurement: the tokens and runs lost while the schedule stays disabled",
        "",
        "## Evidence",
        "",
        f"- failed_runs: {UNMEASURED}",
        f"- total_runs: {UNMEASURED}",
        f"- failure_rate: {UNMEASURED}",
        f"- Scan window: {current['window_start']} to {current['window_end']}",
        *[
            f"- Source `{one_line(name)}`: {one_line(state)} ({cycle_id})"
            for name, state in sorted(current["sources"].items())
        ],
        f"- Scan cost: {_tokens_text(current['scan_tokens'])} ({cycle_id})",
        (f"- Token-measured friction this cycle: {current['friction_tokens']} tokens ({cycle_id})"),
        "",
        "## Suspected root cause",
        "",
        f"The friction judge stopped at cycle {cycle_id}: {one_line(decision['reason'])}.",
        "",
        "The scheduled run disables its schedule after it files this issue.",
        f"`scan` refuses to run while the last record on ledger #{ledger_number} is an abort.",
        f"Fix the cause, close this issue, close ledger #{ledger_number}, and enable the",
        "schedule again. The next cycle opens a new ledger and starts a new history.",
        "",
        "## Fix target",
        "",
        _fix_target(decision),
    ]
    return "\n".join(lines) + "\n"


def finish_committed(
    config: Config, gh: GitHub, run_dir: Path, committed: CycleRecord, ledger_number: int
) -> CycleRecord:
    # A retry returns the decision the ledger holds and posts no second record.
    # An abort issue an earlier call created gets its labels; a missing one is filed now.
    committed["ledger_issue"] = ledger_number
    created = run_dir / "abort.json"
    if committed["decision"]["action"] != "abort":
        return committed
    if created.is_file():
        number = int(json.loads(created.read_text(encoding="utf-8"))["number"])
        labels = required_labels(config["label"], abort_body(committed, ledger_number))
        gh.label_owned(number, key_marker(ABORT_KEY), labels)
        committed["abort_issue"] = number
    elif ABORT_KEY not in open_keys(gh, config["label"], lambda _: False).known:
        committed["abort_issue"] = file_abort(config, gh, run_dir, committed, ledger_number)
    return committed


def file_abort(
    config: Config, gh: GitHub, run_dir: Path, current: CycleRecord, ledger_number: int
) -> int:
    """File the abort issue, after the filing gate accepts its body.

    ``gate`` raises ``FilingGateError`` when the body breaks friction schema v1,
    and no issue is created then.

    Returns:
        The number of the issue created.

    Raises:
        LabelError: The issue exists but its labels did not apply.
    """
    decision = current["decision"]
    text = abort_body(current, ledger_number)
    gate({ABORT_KEY: text})
    body = private_file(run_dir / "abort.md", text)
    try:
        number = int(
            gh.new_issue(
                title=f"friction(judge): the friction judge aborted: {decision['reason']}"[:240],
                body_file=body,
                labels=required_labels(config["label"], text),
                blocked_by="The friction judge loop, which stops until the cause is fixed",
                signal=decision["reason"],
            )["number"]
        )
    except LabelError as exc:
        # The issue exists without its label. A retry labels it instead of filing another.
        private_file(run_dir / "abort.json", json.dumps({"number": exc.number}) + "\n")
        raise
    private_file(run_dir / "abort.json", json.dumps({"number": number}) + "\n")
    return number
