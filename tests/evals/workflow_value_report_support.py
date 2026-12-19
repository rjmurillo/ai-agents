"""Shared constants and row builders for the report table tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

from evals.workflow_value import wv_report_cells as wc
from evals.workflow_value import wv_report_cost as wco
from evals.workflow_value import wv_score as score

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json
BAND = score.Band(0.8, 1.25)
SONNET = "claude-sonnet-5-5"
SOL = "gpt-6.2-sol"
HARNESSES = {"claude": ["base", "toolkit", "lean", "aa"], "codex": ["base", "toolkit", "aa"]}
ARM_COMMIT = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
PROTOCOL = {
    "title": "T",
    "arm_commit": ARM_COMMIT,
    "reps": 1,
    "max_attempts": 3,
    "max_infra_attempts": 10,
    "band": {"lo": 0.8, "hi": 1.25, "min_accepted": 1, "count_alpha": 0.001},
    "harnesses": {
        "claude": {"model": SONNET, "arms": ["base", "toolkit", "lean", "aa"]},
        "codex": {"model": SOL, "arms": ["base", "toolkit", "aa"]},
    },
}
TASKS = {"scored_fixtures": ["f1"], "tracks": {"t1": {}}}


def row(**overrides: Json) -> Doc:
    # fmt: off
    base: Doc = {
        "harness": "claude", "arm": "base", "fixture": "f1", "track": "t1", "rep": 1,
        "attempt": 1, "void": None, "timed_out": False, "isolation_hit": False, "tokens": 1000,
        "cost_usd": 1.0, "accepted": True, "rework_items": 0, "started_skills": [],
        "skill_calls": [], "references": [], "elapsed_s": 10.0, "served_models": [SONNET],
        "judge": {"r1": True}, "judge_fault": None, "checks": {"a": True},
        "unsupported_calls": 0, "run_id": "run-1", "requested_model": SONNET, "turns": 3,
    }
    # fmt: on
    base.update(overrides)
    if "accepted" in overrides and "gated" not in overrides:
        base["gated"] = overrides["accepted"]
    if "requested_model" not in overrides and base["harness"] == "codex":
        base["requested_model"] = SOL
    if base["harness"] == "codex":  # a Codex row is priced by its provider count (rule 4.2)
        base.setdefault("provider_tokens", base["tokens"])
    return base


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def body(text: str) -> list[list[str]]:
    return [cells(line) for line in text.splitlines()[2:]]


def section(text: str, heading: str) -> str:
    return text.split(heading, 1)[1].split("\n## ", 1)[0]


def tcost(accepted: int, low: int, dollars: float | None = None) -> Json:
    return score.TrackCost(max(accepted, 1), accepted, low, low, 0, dollars, 0, 0, 0.0)


def gcells(costs: Json, names: tuple[str, ...] = ("t1",)) -> wc.Cells:
    # The table tests print one cell family without an A/A arm. `registered=False` keeps
    # their verdicts: the withholding of rule 2.5 has its own tests.
    return wc.cells_of(costs, HARNESSES, BAND, wc.Scope(list(names), registered=False))


def tt(rows: list[Doc], arms: list[str], harness: str = "claude") -> list[list[str]]:
    return body(wco.track_table(gcells(score.track_costs(rows, "judged")), harness, arms))
