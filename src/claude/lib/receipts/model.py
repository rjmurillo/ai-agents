"""The data model of REQ-050: turns, tool calls, claims, and stamps."""

from __future__ import annotations

from enum import StrEnum
from typing import NamedTuple, TypeAlias

JsonValue: TypeAlias = "bool | int | float | str | list[JsonValue] | dict[str, JsonValue] | None"
JsonObject: TypeAlias = "dict[str, JsonValue]"
_MAX_DIGITS = 9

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


# The text of a plain JSON value. The text of a nested one can cost seconds, and says nothing.
def plain_text(value: JsonValue) -> str:
    return "" if isinstance(value, dict | list) else str(value)


# The whole number that a JSON value holds, or 0.
def whole_number(value: JsonValue) -> int:
    text = plain_text(value)
    return int(text) if text.isdecimal() and len(text) <= _MAX_DIGITS else 0


class Verdict(StrEnum):
    """The three labels a stamp can carry."""

    PROVEN = "proven"
    CONTRADICTED = "contradicted"
    NO_RECEIPT = "no receipt"


class ToolCall(NamedTuple):
    """One completed tool call. A call with no completion record is not evidence.

    ``number`` is the call's 1-based position in the session, which is also the
    order that freshness uses. ``changed`` holds the paths that the harness
    recorded as changed by this call. ``unfinished`` says that the command can still run.
    """

    call_id: str
    name: str
    args: JsonObject
    output: str
    exit_code: int | None = None
    success: bool = True
    number: int = 0
    turn: int = 0
    cwd: str = ""
    changed: tuple[str, ...] = ()
    created: tuple[str, ...] = ()
    log_path: str = ""
    truncated: bool = False
    unfinished: bool = False

    @property
    def command(self) -> str:
        """The shell command text, or an empty string for a tool with none."""
        shell_code = self.args.get("code") if self.args.get("language") == "shell" else None
        value = self.args.get("command", shell_code)
        return value if isinstance(value, str) else ""


class Turn(NamedTuple):
    """One main-thread turn: its completed calls and the text after the last one."""

    number: int
    calls: tuple[ToolCall, ...] = ()
    reply: str = ""
    open_call: bool = False


class Session(NamedTuple):
    """Every turn of one transcript, plus the directories the session worked in."""

    turns: tuple[Turn, ...]
    directories: tuple[str, ...] = ()


class Values(NamedTuple):
    """The normalized values of one claim. REQ-050 "Normalized claim values"."""

    counts: tuple[tuple[str, int], ...] = ()
    shas: tuple[str, ...] = ()
    urls: tuple[str, ...] = ()
    paths: tuple[str, ...] = ()
    refs: tuple[int, ...] = ()
    repos: tuple[str, ...] = ()
    flags: frozenset[str] = frozenset()

    # The parsed count called ``name``, or ``None``.
    def counted(self, name: str) -> int | None:
        return dict(self.counts).get(name)


class Claim(NamedTuple):
    """One checkable statement. ``clause`` is the part of the reply it stands in."""

    kind: str
    text: str
    span: tuple[int, int]
    values: Values = Values()
    clause: str = ""


class Receipt(NamedTuple):
    """The call that a stamp cites."""

    number: int
    tool: str


class Stamp(NamedTuple):
    """The verdict on one claim. ``why`` is a fixed phrase, never tool output."""

    claim: Claim
    verdict: Verdict
    receipt: Receipt | None
    why: str
