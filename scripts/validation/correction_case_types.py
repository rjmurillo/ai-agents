"""Shapes of the JSON in a correction case, and of the host result that its runs come from.

These types name the keys that a valid file holds. An author or an agent writes the files, so
``check_correction_cases.py`` still checks each value that a rule depends on.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, NotRequired, TypeAlias, TypedDict

if TYPE_CHECKING:
    from collections.abc import Mapping

JsonValue: TypeAlias = "str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None"
JsonObject: TypeAlias = "dict[str, JsonValue]"

Arm: TypeAlias = Literal["with", "without"]
ARMS: tuple[Arm, ...] = ("with", "without")


class ArmCount(TypedDict):
    passed: int
    total: int


# ``with`` is a keyword, so this shape needs the call form.
ArmCounts = TypedDict("ArmCounts", {"with": ArmCount, "without": ArmCount})


class CaseRuns(ArmCounts):
    """The part of the ``runs`` object of ``provenance.json`` that the gate reads."""

    tokens: int
    digest: str


class Session(TypedDict):
    id: str


class Provenance(TypedDict):
    sessions: list[Session]
    runs: NotRequired[CaseRuns]


class HostGrader(TypedDict):
    """A grader as a host result holds it. Only a judge has ``graderMarkdown``."""

    name: str
    type: str
    config: Mapping[str, JsonValue]
    graderMarkdown: NotRequired[str | None]
