"""The data model of REQ-050: turns, tool calls, claims, and stamps."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

KINDS = (
    "tests",
    "ci",
    "build",
    "sha",
    "committed",
    "pushed",
    "merged",
    "pr_opened",
    "deployed",
    "url",
    "file",
    "number",
)


class Verdict(StrEnum):
    """The three labels a stamp can carry."""

    PROVEN = "proven"
    CONTRADICTED = "contradicted"
    NO_RECEIPT = "no receipt"


@dataclass(frozen=True, slots=True, eq=False)
class ToolCall:
    """One completed tool call. A call with no completion record is not evidence.

    ``index`` is the call's 1-based position in the session, which is also the
    order that freshness uses. ``changed`` holds the paths that the harness
    recorded as changed by this call.
    """

    call_id: str
    name: str
    args: Mapping[str, Any]
    output: str
    exit_code: int | None = None
    success: bool = True
    index: int = 0
    turn: int = 0
    cwd: str = ""
    changed: tuple[str, ...] = ()
    created: tuple[str, ...] = ()
    log_path: str = ""
    truncated: bool = False

    @property
    def command(self) -> str:
        """The shell command text, or an empty string for a tool with none."""
        shell_code = self.args.get("code") if self.args.get("language") == "shell" else None
        value = self.args.get("command", shell_code)
        return value if isinstance(value, str) else ""


@dataclass(frozen=True, slots=True)
class Turn:
    """One main-thread turn: its completed calls and the text after the last one."""

    index: int
    calls: tuple[ToolCall, ...] = ()
    reply: str = ""
    open_call: bool = False


@dataclass(frozen=True, slots=True)
class Session:
    """Every turn of one transcript, plus the directories the session worked in."""

    turns: tuple[Turn, ...]
    directories: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Values:
    """The normalized values of one claim. REQ-050 "Normalized claim values"."""

    counts: tuple[tuple[str, int], ...] = ()
    shas: tuple[str, ...] = ()
    urls: tuple[str, ...] = ()
    paths: tuple[str, ...] = ()
    refs: tuple[int, ...] = ()
    flags: frozenset[str] = field(default_factory=frozenset)

    def count(self, name: str) -> int | None:
        """The parsed count called ``name``, or ``None``."""
        return dict(self.counts).get(name)


@dataclass(frozen=True, slots=True)
class Claim:
    """One checkable statement. ``clause`` is the part of the reply it stands in."""

    kind: str
    text: str
    span: tuple[int, int]
    values: Values = field(default_factory=Values)
    clause: str = ""


@dataclass(frozen=True, slots=True)
class Receipt:
    """The call that a stamp cites."""

    index: int
    tool: str


@dataclass(frozen=True, slots=True)
class Stamp:
    """The verdict on one claim. ``why`` is a fixed phrase, never tool output."""

    claim: Claim
    verdict: Verdict
    receipt: Receipt | None
    why: str

    def __post_init__(self) -> None:
        if self.verdict is not Verdict.NO_RECEIPT and self.receipt is None:
            raise ValueError(f"a {self.verdict} stamp needs a receipt")
