"""Field validators shared by the budget file loaders (`skill_description_budget*.py`).

Any bad shape raises `BudgetFileError`, which the CLI maps to exit 2.
"""

from __future__ import annotations

import re
from datetime import date

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class BudgetFileError(ValueError):
    """The budget file is missing, unparseable, or has an invalid entry."""


def is_positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def is_non_negative_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def require_object(where: str, entry: object) -> dict[str, object]:
    if not isinstance(entry, dict):
        raise BudgetFileError(f"{where} must be an object")
    return entry


def require_text(where: str, entry: dict[str, object], keys: tuple[str, ...]) -> None:
    for key in keys:
        if not is_text(entry.get(key)):
            raise BudgetFileError(f"{where} needs a non-empty string {key!r}")


def require_iso_date(where: str, value: object) -> None:
    try:
        if not isinstance(value, str) or not _ISO_DATE.fullmatch(value):
            raise ValueError(value)
        date.fromisoformat(value)
    except ValueError as exc:
        raise BudgetFileError(f"{where} 'date' must be an ISO date (YYYY-MM-DD)") from exc
