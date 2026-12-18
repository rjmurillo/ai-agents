"""Shared constants, the error type, number checks, and strict JSON for the loop modules."""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
EXIT_AUTH = 4

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BLUEPRINT = REPO_ROOT / ".project-toolkit/factory/improvement-loop/blueprint.yaml"

JsonObject = dict[str, Any]


class LoopError(Exception):
    """A failure that maps to an ADR-035 exit code."""

    def __init__(self, code: int, message: str, details: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = list(details)


def is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def clean_number(value: object) -> float | None:
    """Return the value as a finite, non-negative float, or None.

    A bool, a string, NaN, an infinity, a negative number, and an int too large for
    a float (OverflowError) all return None.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) and number >= 0 else None


def _reject_constant(name: str) -> float:
    raise ValueError(f"non-finite JSON constant {name}")


def _parse_finite_float(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):
        raise ValueError(f"non-finite JSON number {text}")
    return number


def load_json_strict(text: str) -> object:
    """``json.loads`` that rejects NaN, Infinity, and numbers that overflow to infinity.

    Raises ValueError (``json.JSONDecodeError`` is a subclass) on any of them.
    """
    value: object = json.loads(
        text, parse_constant=_reject_constant, parse_float=_parse_finite_float
    )
    return value


def blueprint_repo_path(blueprint: Path) -> str:
    """Repository-relative POSIX path of the blueprint. Raises exit 2 outside the repo."""
    try:
        return blueprint.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError as exc:
        raise LoopError(EXIT_CONFIG, f"blueprint {blueprint} is outside the repository") from exc
