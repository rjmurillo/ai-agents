"""Shared helpers for the workflow value tests.

A fresh copy of a registered document, one report row for a slot, and a link that
skips the test on Windows when the platform refuses links.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_jail

if TYPE_CHECKING:
    from evals.workflow_value import wv_score
    from evals.workflow_value.wv_types import Doc, Json

EVAL_DIR = Path(__file__).resolve().parents[2] / "evals" / "workflow_value"
TOKENS = {"base": 1000, "aa": 1000, "toolkit": 500, "lean": 900}


def registered(name: str) -> Doc:
    """Read one registered document of the harness, for example `tasks.json`.

    Returns:
        A fresh copy, so a test can change it.
    """
    doc: Doc = json.loads((EVAL_DIR / name).read_text(encoding="utf-8"))
    return doc


def report_row(slot: wv_score.Slot, **over: Json) -> Doc:
    """Build the row of one accepted attempt of `slot`, with `over` on top.

    Returns:
        The row, in the shape that `wv_pipeline rows` writes.
    """
    requested_model = registered("protocol.json")["harnesses"][slot[0]]["model"]
    run: Doc = {
        "harness": slot[0],
        "requested_model": requested_model,
        "arm": slot[1],
        "fixture": slot[2],
        "track": slot[3],
        "rep": slot[4],
        "attempt": 1,
        "run_id": "-".join(map(str, slot)),
        "tokens": TOKENS[slot[1]],
        "accepted": True,
        "void": None,
        "checks": {"deliverable_exists": True},
        "judge": {},
        "rework_items": 0,
        "started_skills": [],
        "skill_calls": [],
        "references": [],
        "elapsed_s": 1.0,
        "cost_usd": None,
        "served_models": [requested_model] if slot[0] == "codex" else [],
        "timed_out": False,
        "isolation_hit": False,
        "judge_fault": None,
        "unsupported_calls": 0,
        "threads": 1,
        "skipped_lines": 0,
    }
    run.update(over)
    if "accepted" in over and "gated" not in over:
        run["gated"] = over["accepted"]
    if run["harness"] == "codex":  # a Codex row is priced by its provider count (rule 4.2)
        run.setdefault("provider_tokens", run["tokens"])
    return run


def link_or_skip(link: Path, target: Path, *, folder: bool = False) -> None:
    """Make `link` point to `target`. On Windows, skip the test when the platform refuses.

    Raises:
        OSError: On every other platform, where a failure is a defect of the test setup.
    """
    try:
        link.symlink_to(target, target_is_directory=folder)
    except (OSError, NotImplementedError):
        if os.name != "nt":
            raise
        pytest.skip("this platform does not let the test make a link")


def unmask_tmp(monkeypatch: pytest.MonkeyPatch, base: Path) -> Path:
    """Point the jail masks at a folder that no test path uses.

    The pytest base folder sits under `/tmp`, which the jail masks, so a bind test that
    builds its layout there would trip the masked-folder refusal of `jail_binds`.

    Returns:
        The folder now masked, which tests may use to build a masked layout.
    """
    masked = base / "masked"
    monkeypatch.setattr(wv_jail, "JAIL_HIDDEN", (str(masked),))
    return masked
