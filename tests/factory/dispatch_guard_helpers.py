"""Build dispatcher states and facts for the dispatch guard tests."""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.factory import dispatch_guard as guard
from scripts.factory import dispatch_rules as rules

#: What a test puts in one field of a state, a fact, or an event.
Value = dict | list | str | int | None
ROOT = Path(__file__).resolve().parents[2]
CONFIG = json.loads(guard.DEFAULT_ROUTES.read_text(encoding="utf-8"))
LIMITS = CONFIG["limits"]
START = datetime(2026, 12, 29, tzinfo=UTC)
LOST = "mcp:97c4afcf-4a6d-447e-b51f-944d6cc227f6"


def new_state(*workers: dict, **fields: Value) -> dict:
    return {
        "schema": rules.STATE_SCHEMA,
        "active_workers": [dict(row) for row in workers],
        "finished": [],
        **fields,
    }


def run_cycle(state: dict, cycle: int = 1, **facts: Value) -> tuple[dict, dict]:
    """Apply one cycle of facts, 30 minutes after the one before it.

    Returns:
        The next state and the printed result.
    """
    now = (START + timedelta(minutes=30 * int(cycle or 1))).isoformat()
    applied = guard.Guard(
        state, {"now": now, "cycle": cycle, "relay_ok": True, **facts}, copy.deepcopy(CONFIG)
    )
    result = applied.run()
    return applied.state, result


def worker_read(issue: int, **fields: Value) -> dict:
    return {"issue": issue, "readable": True, "run_count": 1, "progress": None, **fields}


def failure(number: int | str, error: str = "boom", **fields: Value) -> dict:
    row = {"kind": "failure", "issue": 7, "id": f"run-{number}", "error": error}
    return {**row, "outcome": "failed", "step": "launch", **fields}


def open_names(state: dict) -> list[str]:
    return [row["name"] for row in state["exceptions"] if row["exited_at"] is None]


def routed(result: dict) -> list[str]:
    return [row["outcome"] for row in result["decisions"] if "route" in row]


def pick(state: dict, cycle: int, issue: int = 7, **event: Value) -> tuple[dict, dict]:
    workers = [worker_read(row["issue"], progress=cycle) for row in state["active_workers"]]
    state, result = run_cycle(
        state, cycle, workers=workers, events=[{"kind": "pick", "issue": issue, **event}]
    )
    return state, result["decisions"][-1]


def pick_capped() -> tuple[dict, dict]:
    old = [{"issue": 7, "outcome": "stalled"}] * LIMITS["worker_attempts_per_issue"]
    return run_cycle(new_state(finished=old), events=[{"kind": "pick", "issue": 7}])
