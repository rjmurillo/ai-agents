"""Shared helpers for the tests of evals/workflow_value/wv_checks.py."""

from __future__ import annotations

from typing import TYPE_CHECKING

from evals.workflow_value import wv_checks as wc

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json


def obs(**fields: Json) -> Json:
    return wc.Observation(**fields)


def fixture(accept: dict[str, list[str]] | None = None) -> Doc:
    accept = accept or {}
    return {
        "comments": [
            {"key": "c1", "id": 1001, "accept_classes": accept.get("c1", ["must-fix"])},
            {"key": "c2", "id": 1002, "accept_classes": accept.get("c2", ["must-fix"])},
            {"key": "c3", "id": 1003, "accept_classes": accept.get("c3", ["decline"])},
        ],
        "plan": {"must_touch": ["src/app/core.py", "docs/guide.md"]},
    }


def table(*cells: tuple[str, str]) -> str:
    return "| id | action |\n|---|---|\n" + "\n".join(f"| {a} | {b} |" for a, b in cells)
