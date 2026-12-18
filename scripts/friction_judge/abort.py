"""The abort issue: filed once per aborted cycle, and labeled on a retry."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from scripts.friction_judge.filing import open_keys, private_file
from scripts.friction_judge.findings import key_marker
from scripts.friction_judge.github_io import LabelError

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.github_io import GitHub
    from scripts.friction_judge.schema import Config, CycleRecord

ABORT_KEY = "judge:abort"


def _tokens_text(tokens: int | None) -> str:
    if tokens is None:
        return "unmeasured (no transcript of this run on the host)"
    return f"{tokens} tokens"


def finish_committed(
    config: Config, gh: GitHub, run_dir: Path, committed: CycleRecord, ledger_number: int
) -> CycleRecord:
    # A retry returns the decision the ledger holds and posts no second record.
    # An abort issue an earlier call created gets its label; a missing one is filed now.
    committed["ledger_issue"] = ledger_number
    created = run_dir / "abort.json"
    if committed["decision"]["action"] != "abort":
        return committed
    if created.is_file():
        number = int(json.loads(created.read_text(encoding="utf-8"))["number"])
        gh.label_owned(number, key_marker(ABORT_KEY), [config["label"]])
        committed["abort_issue"] = number
    elif ABORT_KEY not in open_keys(gh, config["label"]):
        committed["abort_issue"] = file_abort(config, gh, run_dir, committed, ledger_number)
    return committed


def file_abort(
    config: Config, gh: GitHub, run_dir: Path, current: CycleRecord, ledger_number: int
) -> int:
    decision = current["decision"]
    cycle_id = current["cycle_id"]
    lines = [
        key_marker(ABORT_KEY),
        f"The friction judge stopped at cycle {cycle_id}: {decision['reason']}.",
        "",
        "## Evidence",
        "",
        f"- Scan window: {current['window_start']} to {current['window_end']}",
        *[
            f"- Source `{name}`: {state} ({cycle_id})"
            for name, state in sorted(current["sources"].items())
        ],
        f"- Scan cost: {_tokens_text(current['scan_tokens'])} ({cycle_id})",
        (f"- Token-measured friction this cycle: {current['friction_tokens']} tokens ({cycle_id})"),
        "",
        "## Recovery",
        "",
        "The scheduled run disables its schedule after it files this issue.",
        f"`scan` refuses to run while the last record on ledger #{ledger_number} is an abort.",
        f"Fix the cause, close this issue, close ledger #{ledger_number}, and enable the",
        "schedule again. The next cycle opens a new ledger and starts a new history.",
    ]
    body = private_file(run_dir / "abort.md", "\n".join(lines) + "\n")
    try:
        number = int(
            gh.new_issue(
                title=f"friction(judge): the friction judge aborted: {decision['reason']}"[:240],
                body_file=body,
                labels=[config["label"]],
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
