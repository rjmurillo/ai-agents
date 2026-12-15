"""Shared builders for the replication tests: two runs from small row sets and the CLI inputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import wv_report_cells, wv_report_notes
from evals.workflow_value.wv_freeze import fields_digest, sha256_file
from evals.workflow_value.wv_replicate_tables import Run
from evals.workflow_value.wv_report_cells import TagEvidence
from evals.workflow_value.wv_report_inputs import SPLITS_KEY, TASKS_KEY
from evals.workflow_value.wv_score_types import Reading
from tests.evals.workflow_value_report_support import PROTOCOL, SOL, SONNET, TASKS, row
from tests.evals.workflow_value_support import EVAL_DIR, registered

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

FREEZE = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
FREEZE_2 = "b" * 40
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


def with_tags(run: Run, verdicts: dict[tuple[str, str, str], str]) -> Run:
    """Give a run tag evidence: one reading per (harness, arm, tag) key, ratio 1.0.

    Returns:
        The run, with the tag cells set.
    """
    readings = {
        key: Reading(verdict, 1.0, None, flagged=False, note="")
        for key, verdict in verdicts.items()
    }
    tags = TagEvidence(run.ev.tracks._replace(readings=readings), "")
    return run._replace(ev=run.ev._replace(tags=tags))


def task_hashes(tasks: Path | None = None, splits: Path | None = None) -> Doc:
    """Hash the task and split files as the freeze does.

    Returns:
        The `files` map of a `frozen` block: repository path to sha256. The files are
        the registered ones unless a path is given.
    """
    return {
        TASKS_KEY: sha256_file(tasks or EVAL_DIR / "tasks.json"),
        SPLITS_KEY: sha256_file(splits or EVAL_DIR / "splits.json"),
    }


def with_frozen(cfg: Doc, **block: Json) -> Doc:
    """Give a protocol a `frozen` block with the digest of its own fields.

    The block holds the hash of the registered task and split files and the field
    digest. Any `block` key replaces the default of that key.

    Returns:
        The protocol with the new `frozen` block.
    """
    fields = {k: v for k, v in cfg.items() if k != "frozen"}
    held = {"files": task_hashes(), "protocol": fields_digest(fields)}
    return {**fields, "frozen": {**held, **block}}


def frozen_protocol() -> Doc:
    """Copy the registered protocol with its status set to `frozen`.

    Returns:
        The copy, with a `frozen` block from `with_frozen`.
    """
    return with_frozen({**registered("protocol.json"), "status": "frozen"})


def run_argv(tmp_path: Path, second: Doc, out: Path) -> list[str]:
    """Build the arguments of two runs over the committed rows of run 1.

    The first run uses the frozen registered protocol, the second uses `second`.
    The two runs have two different freeze commits, as two real runs do.

    Returns:
        The command line values for `wv_replicate.main`.
    """
    protocols = []
    for name, cfg in (("first.json", frozen_protocol()), ("second.json", second)):
        (tmp_path / name).write_text(json.dumps(cfg), encoding="utf-8")
        protocols.append(tmp_path / name)
    runs = [
        f"{label}|{RUN1_ROWS}|{path}|{freeze}"
        for label, path, freeze in zip(
            ("run 1", "run 2"), protocols, (FREEZE, FREEZE_2), strict=True
        )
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
