"""Shapes, limits, and errors shared by the Forge modules (issue #8535)."""

from __future__ import annotations

import re
from datetime import date
from typing import ClassVar, NamedTuple, NotRequired, TypedDict

SCHEMA_VERSION = 1
KINDS = ("model", "skill", "agent")
NAME_RE = re.compile(r"[a-z0-9][a-z0-9._-]*")

# A baseline must hold these
# limits between its own two halves, and a candidate must hold them against the
# baseline, so one table defines "the same behavior" for both questions.
MIN_SESSIONS = 30
MIN_COMPLETENESS = 0.95
MAX_RATE_DELTA = 0.05
OUTPUT_RATIO_RANGE = (0.67, 1.5)
MAX_TOOL_DISTANCE = 0.25


class ForgeError(RuntimeError):
    """The Forge cannot answer: bad input, a missing version, or a damaged one."""

    exit_code: ClassVar[int] = 2

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class NotGradeableError(ForgeError):
    """The profile exists, but its own window is too thin or too unstable."""

    exit_code: ClassVar[int] = 1

    def __init__(self, label: str, failed: list[str]) -> None:
        super().__init__(f"{label} is not gradeable: {', '.join(failed) or 'no data'}")
        self.failed = failed


class Window(NamedTuple):
    """A half-open UTC date window, ``start`` included and ``end`` excluded."""

    start: str
    end: str

    @property
    def version(self) -> str:
        """The version id: the window itself."""
        return f"{self.start}_{self.end}"

    @classmethod
    def parse(cls, start: str, end: str) -> Window:
        """Check both dates and their order.

        Returns:
            The window.

        Raises:
            ForgeError: A date is not ``YYYY-MM-DD``, or the window is empty.
        """
        for value in (start, end):
            check_date(value)
        if start >= end:
            message = f"window is empty: {start} to {end}"
            raise ForgeError(message)
        return cls(start, end)


class Subject(NamedTuple):
    """What a profile describes. ``effort`` is set for a model pick only."""

    kind: str
    name: str
    effort: str = ""

    @property
    def slug(self) -> str:
        """The directory name of this subject."""
        return f"{self.name}@{self.effort}" if self.effort else self.name

    @classmethod
    def parse(cls, kind: str, name: str, effort: str = "") -> Subject:
        """Check each part, because the parts become a path.

        Returns:
            The subject.

        Raises:
            ForgeError: The kind is unknown, a part is not a plain id, or the
                effort does not fit the kind.
        """
        if kind not in KINDS:
            message = f"unknown kind {kind!r}, expected one of {', '.join(KINDS)}"
            raise ForgeError(message)
        if not NAME_RE.fullmatch(name) or (effort and not NAME_RE.fullmatch(effort)):
            message = f"not a plain id: {name!r} {effort!r}"
            raise ForgeError(message)
        if bool(effort) != (kind == "model"):
            message = "a model needs an effort, and only a model takes one"
            raise ForgeError(message)
        return cls(kind, name, effort)


class Metrics(TypedDict):
    """The recorded behavior of one group of sessions. None means not measured."""

    sessions: int
    requests: int
    completeness: float | None
    output_tokens_p50: float | None
    output_tokens_p90: float | None
    fresh_tokens_per_session_p50: float | None
    request_error_rate: float | None
    tool_calls: int | None
    tool_error_rate: float | None
    tool_share: dict[str, float] | None
    failure_modes: dict[str, int] | None
    models: dict[str, float] | None
    pr_session_rate: float | None


class Check(TypedDict):
    """One comparison. ``status`` is pass, fail, or unavailable."""

    name: str
    left: float | None
    right: float | None
    limit: str
    status: str


class Source(TypedDict):
    """Where the numbers came from, or why a store gave none."""

    status: str
    population: NotRequired[str]
    reason: NotRequired[str]
    session_refs: NotRequired[list[str]]
    query: NotRequired[dict[str, str]]
    metrics: NotRequired[Metrics]


class Profile(TypedDict):
    """One immutable version of one subject's recorded behavior."""

    schema_version: int
    kind: str
    name: str
    effort: str
    version: str
    window: dict[str, str]
    graded_source: str
    metrics: Metrics
    unavailable: dict[str, str]
    stability: list[Check]
    gradeable: bool
    sources: dict[str, Source]
    digest: str


def check_date(value: str) -> str:
    """Accept one ``YYYY-MM-DD`` date.

    Returns:
        The same text.

    Raises:
        ForgeError: The text is not a real calendar date in that form.
    """
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        message = f"not a YYYY-MM-DD date: {value!r}"
        raise ForgeError(message) from exc
    if parsed.isoformat() != value:
        message = f"not a YYYY-MM-DD date: {value!r}"
        raise ForgeError(message)
    return value
