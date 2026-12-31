"""Shared constants, types, and strict JSON handling for the loop modules."""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TypedDict

from jsonschema import Draft202012Validator

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
EXIT_AUTH = 4

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BLUEPRINT = REPO_ROOT / ".project-toolkit/factory/improvement-loop/blueprint.yaml"

MAX_MESSAGE_CHARS = 200

Json = dict[str, "Json"] | list["Json"] | str | int | float | bool | None
JsonObject = dict[str, Json]


class Issue(TypedDict, total=False):
    """A GitHub REST issue, reduced to the fields the loop reads."""

    number: int
    title: str
    html_url: str
    created_at: str
    updated_at: str
    body: str | None
    author_association: str | None
    comments: int
    state: str
    pull_request: JsonObject
    labels: list[JsonObject]
    issue_dependencies_summary: JsonObject


class Comment(TypedDict, total=False):
    """A GitHub REST issue comment, reduced to the fields the loop reads."""

    id: int
    body: str | None
    author_association: str | None


class _CycleRecordRequired(TypedDict):
    cycle: int
    started_at: str
    worked: list[int]
    prs: list[str]
    outcome: str
    scoreboard: JsonObject


class CycleRecord(_CycleRecordRequired, total=False):
    """One ledger entry. The shape comes from ``types.CycleRecord`` in the blueprint.

    ``shipped`` and ``live_checked`` are optional lists of objects, read by ``loop_shipped``.
    ``blocked`` lists the issues a cycle linked to a prerequisite instead of working them.
    ``t3_run_id`` records the cycle author's assertion of the corresponding T3 run.
    """

    shipped: list[JsonObject]
    live_checked: list[JsonObject]
    blocked: list[int]
    t3_run_id: str


class LoopError(Exception):
    """A failure that maps to an ADR-035 exit code."""

    def __init__(
        self, code: int, message: str, details: list[str] | None = None, reason: str | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or []
        self.reason = reason


def _reject_constant(name: str) -> float:
    message = f"non-finite JSON constant {name}"
    raise ValueError(message)


def _parse_finite_float(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):
        message = f"non-finite JSON number {text[:MAX_MESSAGE_CHARS]}"
        raise ValueError(message)
    return number


def utc_today() -> date:
    return datetime.now(UTC).date()


def window_fits(days: int, end: date) -> bool:
    """Say whether a window of ``days`` ending on ``end`` starts on a date Python can hold.

    Returns:
        False when ``end`` minus ``days`` leaves the calendar, which would raise
        ``OverflowError`` in the scoreboard.
    """
    try:
        end - timedelta(days=days)
    except OverflowError:
        return False
    return True


def load_json_strict(text: str) -> Json:
    """Parse JSON and reject NaN, Infinity, and numbers that overflow to infinity.

    Args:
        text: The JSON text.

    Returns:
        The parsed value.

    Raises:
        ValueError: For invalid JSON, non-finite numbers, and nesting deep enough to
            exhaust the parser. ``json.JSONDecodeError`` is a subclass.
    """
    try:
        value: Json = json.loads(
            text, parse_constant=_reject_constant, parse_float=_parse_finite_float
        )
    except RecursionError as exc:
        message = "JSON is nested too deeply"
        raise ValueError(message) from exc
    return value


def schema_errors(schema: JsonObject, data: Json) -> list[str]:
    """Validate ``data`` against a JSON Schema.

    Args:
        schema: The JSON Schema.
        data: The value to check.

    Returns:
        One sorted ``location: message`` line per violation. Empty when valid.
    """
    validator = Draft202012Validator(schema)
    return sorted(
        f"{'.'.join(str(part) for part in error.absolute_path) or 'root'}: "
        f"{error.message[:MAX_MESSAGE_CHARS]}"
        for error in validator.iter_errors(data)
    )


def blueprint_repo_path(blueprint: Path) -> str:
    """Return the repository-relative POSIX path of the blueprint.

    Args:
        blueprint: A path to the blueprint file.

    Returns:
        The path relative to the repository root.

    Raises:
        LoopError: Exit 2 when the blueprint is outside the repository.
    """
    try:
        relative = blueprint.resolve().relative_to(REPO_ROOT)
    except ValueError as exc:
        raise LoopError(EXIT_CONFIG, "the blueprint is outside the repository") from exc
    return relative.as_posix()
