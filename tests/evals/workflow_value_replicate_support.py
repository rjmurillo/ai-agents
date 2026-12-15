"""Shared builders for the replication tests: two runs from small row sets and the CLI inputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import wv_report_cells, wv_report_notes
from evals.workflow_value.wv_replicate_tables import Run
from tests.evals.workflow_value_report_support import PROTOCOL, SOL, SONNET, TASKS, row
from tests.evals.workflow_value_support import registered

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc

FREEZE = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
DATE = "2026-12-15"
RUN1_ROWS = (
    Path(__file__).resolve().parents[2]
    / "evals/reports/workflow-value-paired-2026-12-15/run-1/runs.jsonl"
)


def rows_of(
    toolkit: int = 500, *, codex_toolkit_accepted: bool = True, codex_cost: bool = True
) -> list[Doc]:
    """Build the rows of a small run: base, toolkit, and aa on two harnesses, one track.

    The toolkit arm spends `toolkit` tokens for the one outcome of each cell.

    Returns:
        The rows.
    """
    out: list[Doc] = []
    for harness, model in (("claude", SONNET), ("codex", SOL)):
        common: Doc = {"harness": harness, "served_models": [model], "requested_model": model}
        if harness == "codex" and not codex_cost:
            common["cost_usd"] = None
        accepted = codex_toolkit_accepted or harness != "codex"
        out += [
            row(**common),
            row(arm="toolkit", tokens=toolkit, accepted=accepted, **common),
            row(arm="aa", **common),
        ]
    return out


def make_run(label: str, rows: list[Doc], freeze: str = FREEZE, cfg: Doc | None = None) -> Run:
    """Build a run with the evidence of its own rows, no splits.

    Returns:
        The run.
    """
    stamp = wv_report_notes.Stamp(freeze, DATE)
    stamped = wv_report_notes.with_stamp(cfg or PROTOCOL, stamp)
    return Run(label, rows, stamped, stamp, wv_report_cells.evidence(rows, stamped, TASKS, None))


def frozen_protocol() -> Doc:
    """Copy the registered protocol with its status set to `frozen`.

    Returns:
        The copy.
    """
    return {**registered("protocol.json"), "status": "frozen"}


def run_argv(tmp_path: Path, second: Doc, out: Path) -> list[str]:
    """Build the arguments of two runs over the committed rows of run 1.

    The first run uses the frozen registered protocol, the second uses `second`.

    Returns:
        The command line values for `wv_replicate.main`.
    """
    protocols = []
    for name, cfg in (("first.json", frozen_protocol()), ("second.json", second)):
        (tmp_path / name).write_text(json.dumps(cfg), encoding="utf-8")
        protocols.append(tmp_path / name)
    runs = [
        f"{label}|{RUN1_ROWS}|{path}|{FREEZE}"
        for label, path in zip(("run 1", "run 2"), protocols, strict=True)
    ]
    return [
        "--run",
        runs[0],
        "--run",
        runs[1],
        "--record",
        "run 2",
        "--date",
        DATE,
        "--out",
        str(out),
    ]
