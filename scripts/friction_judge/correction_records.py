"""Shapes of the JSON that ``corrections.py`` reads and writes (issue #8207)."""

from __future__ import annotations

from typing import TYPE_CHECKING, NotRequired, TypeAlias, TypedDict

from scripts.validation.correction_case_types import ArmCounts

if TYPE_CHECKING:
    from scripts.friction_judge.schema import JsonValue
    from scripts.validation.correction_case_types import HostGrader

# For each model, the token count of each kind.
ModelUsage: TypeAlias = dict[str, dict[str, int]]


class TranscriptFilter(TypedDict):
    """The part of the ``transcripts`` settings that finds a terminal session."""

    slug_contains: list[str]
    exclude_branch_prefixes: list[str]
    exclude_cwd_patterns: list[str]


class SaidTurn(TypedDict):
    """The part of a collected message that a label is checked against."""

    id: str
    session: str
    timestamp: str
    text: str


class QuotableTurn(TypedDict):
    """The part of a collected message that public text must not quote."""

    id: str
    text: str
    before: list[str]


class Label(TypedDict):
    """A checked label. A correction has a ``key`` and a ``rule``."""

    id: str
    correction: bool
    key: NotRequired[str]
    rule: NotRequired[str]


class Window(TypedDict):
    since: str
    until: str


class SourceState(TypedDict):
    state: str
    turns: int
    first_turn: NotRequired[str | None]


class KnownRule(TypedDict):
    key: str
    rule: str


class CollectSummary(TypedDict):
    window: Window
    sources: dict[str, SourceState]
    known: list[KnownRule]


class CollectReport(CollectSummary):
    turns: int


class CoveredKey(TypedDict):
    rule: str
    cases: list[str]


class RepeatedRow(TypedDict):
    key: str
    rule: str
    turns: int
    sessions: dict[str, str]
    cases: list[str]


class LabelReport(TypedDict):
    window: Window
    sources: dict[str, SourceState]
    turns: int
    corrections: int
    repeated: list[RepeatedRow]
    uncovered: list[str]
    label_tokens: int | None
    tokens_per_repeated: int | None


class RunGrader(TypedDict):
    name: str
    passed: bool


class HostRun(TypedDict):
    passed: bool
    error: NotRequired[JsonValue]
    tracePath: NotRequired[str | None]
    graders: list[RunGrader]


# ``with`` is a keyword, so these two shapes need the call form.
HostArms = TypedDict("HostArms", {"with": list[HostRun], "without": list[HostRun]})
ArmPasses = TypedDict("ArmPasses", {"with": int, "without": int})


class HostCase(TypedDict):
    dir: str
    arms: HostArms
    promptMarkdown: str
    graders: list[HostGrader]


class HostResult(TypedDict):
    partial: bool
    startedAt: str
    cases: list[HostCase]


class PooledRuns(ArmCounts):
    graders: dict[str, ArmPasses]
    models: list[str]
    date: str
    tokens: int
    digest: str


class QuoteReport(TypedDict):
    files: int
    quotes: list[str]
