"""Builders for the rows, pairs, routes and files that the model frontier tests share."""

from __future__ import annotations

import json
import shutil
from typing import TYPE_CHECKING

from scripts.factory.model_frontier import ROUTER
from scripts.factory.model_frontier_pairs import Pair, pairs
from scripts.factory.model_frontier_routes import MERGE_OUTCOME, Route
from scripts.factory.model_frontier_rows import load

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_core import Json, JsonObject

OPUS, MEDIUM = "claude-opus-5-6", "Opus 5.6 / medium"
WINDOWS = {"current": "now", "earlier": "then"}
START, END = "<!-- frontier:start -->", "<!-- frontier:end -->"
MARKERS = f"<!-- verdict:start -->\n<!-- verdict:end -->\n{START}\n{END}"
NO_SPEND: JsonObject = {"spend_low_usd": None, "spend_high_usd": None}


def make_row(**changes: Json) -> JsonObject:
    """Build a counted delivery row, with some fields changed.

    Returns:
        The row.
    """
    row: JsonObject = {
        "window": "current",
        "model": OPUS,
        "effort": "high",
        "status": "counted",
        "task_class": "worker",
        "led_by": [],
        "threads": 1,
        "runs": 2,
        "merged": 1,
        "closed": 0,
        "open": 0,
        "public_prs": [],
        "spend_low_usd": 10.0,
        "spend_high_usd": 10.0,
        "advisor_usd": 0.0,
        "codex_usd": None,
        **changes,
    }
    prs = row["merged"] or row["closed"] or row["open"]
    return {"scope": "private" if prs else "none", **row}


def make_pairs(*rows: JsonObject) -> list[Pair]:
    """Load rows and group them by model and thinking level.

    Returns:
        The pairs.
    """
    return pairs(load("\n".join(json.dumps(row) for row in rows)))


def large_sample(cost: float, effort: str = "high", spread: float = 0) -> list[JsonObject]:
    """Build the rows of one large sample.

    Returns:
        The rows.
    """
    # 10 deliveries with 3 merged PRs each pass both floors.
    prices = [cost * 3 * share for share in (1 - spread, 1 + spread)] * 5
    return [
        make_row(merged=3, effort=effort, spend_low_usd=price, spend_high_usd=price)
        for price in prices
    ]


def table_cells(table: str) -> list[list[str]]:
    """Read the body of a Markdown table.

    Returns:
        The cells, by row.
    """
    return [line.strip("| ").split(" | ") for line in table.splitlines()[2:]]


def make_route(name: str = "worker", effort: str = "high", outcome: str = MERGE_OUTCOME) -> Route:
    """Build a router.yaml route.

    Returns:
        The route.
    """
    return Route(name, OPUS, effort, outcome, "5")


def router_root(tmp_path: Path, text: str = "") -> Path:
    """Make a router directory with the committed input.

    Returns:
        The path of the directory.
    """
    root = tmp_path / "router"
    (root / "frontier").mkdir(parents=True)
    source = ROUTER / "frontier/deliveries.jsonl"
    rows = text or source.read_text(encoding="utf-8")
    (root / "frontier/deliveries.jsonl").write_text(rows, encoding="utf-8")
    shutil.copy(ROUTER / "router.yaml", root)
    (root / "FRONTIER.md").write_text(f"before\n{MARKERS}\nafter\n", encoding="utf-8")
    return root
