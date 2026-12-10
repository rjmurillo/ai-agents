"""Set `disable-model-invocation: true` in SKILL.md frontmatter, or refuse.

`scripts/build_lean_plugin.py` uses this module for each SKILL.md. The rewrite
changes one line. A YAML check then accepts the result only when the key is
true once and every other value, with its type, is unchanged. Otherwise it
raises `FrontmatterError`, and the build exits 1 with an empty --out.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, TypeAlias

import yaml

if TYPE_CHECKING:
    from collections.abc import Hashable

KEY = "disable-model-invocation"
_KEY_LINE = re.compile(rf"^{re.escape(KEY)}\s*:.*$")
_STR_TAG = "tag:yaml.org,2002:str"
_NO_OPENING_LINE = "no opening '---' line"
_NO_CLOSING_LINE = "no closing '---' line with the line ending of the opening line"
_NOT_YAML = "the frontmatter is not a YAML mapping that PyYAML can load and compare"
_DUPLICATE_KEY = f"setting {KEY} would leave the key in the frontmatter more than once"
_REWRITE_CHANGES = f"setting {KEY} would change or break other frontmatter values"
# PyYAML raises many types for a value it cannot build (`!!bool abc`: KeyError,
# `!!int ""`: IndexError) or for deep nesting (RecursionError). Each one means
# the frontmatter cannot be checked.
_LOAD_ERRORS = Exception

JsonValue: TypeAlias = "str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None"


class FrontmatterError(ValueError):
    """A source file is not UTF-8, or its frontmatter cannot be set safely.

    The message is `<rel>: <reason>` when a path is given, else `<reason>`.
    """

    def __init__(self, reason: str, rel: str = "") -> None:
        """Build the message from the reason and the optional relative path."""
        super().__init__(f"{rel}: {reason}" if rel else reason)


def set_user_started(text: str) -> str:
    """Return SKILL.md text with `disable-model-invocation: true` in its frontmatter.

    The opening and closing `---` lines start at column 0; trailing spaces
    are allowed. An existing key line is set to true. Otherwise the key goes
    on the last line of the frontmatter. The key line uses the indent of the
    first frontmatter line that is not blank and not a comment. The line
    ending of the opening `---` line (LF or CRLF) splits the text and ends
    the key line. Every other byte stays the same.

    Args:
        text: The SKILL.md text.

    Returns:
        The text with the key set to true.

    Raises:
        FrontmatterError: The text has no opening or no closing `---` line,
            or the rewrite fails a check in `_check_rewrite`.
    """
    newline = "\r\n" if text.split("\n", 1)[0].endswith("\r") else "\n"
    lines = text.split(newline)
    if not lines or lines[0].rstrip() != "---":
        raise FrontmatterError(_NO_OPENING_LINE)
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].rstrip() == "---")
    except StopIteration:
        raise FrontmatterError(_NO_CLOSING_LINE) from None
    body = [line for line in lines[1:end] if line.strip() and line.lstrip()[0] != "#"]
    indent = body[0][: len(body[0]) - len(body[0].lstrip())] if body else ""
    key_line = f"{indent}{KEY}: true"
    # The final line break keeps a block scalar in the last key the same.
    before = newline.join([*lines[1:end], ""])
    key_index = _top_level_key_line(before, newline, indent)
    if key_index is not None:
        key_index += 1  # `before` starts after the opening line.
        if not _KEY_LINE.match(lines[key_index].removeprefix(indent)):
            key_index = None  # Not a one-line plain key; the check refuses it.
    if key_index is None:
        lines.insert(end, key_line)
        end += 1
    else:
        lines[key_index] = key_line
    _check_rewrite(before, newline.join([*lines[1:end], ""]))
    return newline.join(lines)


def _check_rewrite(before: str, after: str) -> None:
    """Check that the rewrite set the key to true and changed no other value.

    Args:
        before: The frontmatter text before the rewrite.
        after: The frontmatter text after the rewrite.

    Raises:
        FrontmatterError: `before` is not a mapping PyYAML can load and
            compare; `after` has the key twice (a quoted key, which a loader
            that keeps the first key reads as the old value); or `after` is
            not `before` with the key true (a value continued on a later line).
    """
    old = _load_mapping(before)
    try:
        new = yaml.safe_load(after)
        # `before` is a mapping, so a valid `after` is one too.
        keys = [key.value for key, _ in yaml.compose(after).value]
    except _LOAD_ERRORS:
        raise FrontmatterError(_REWRITE_CHANGES) from None
    if keys.count(KEY) > 1:
        raise FrontmatterError(_DUPLICATE_KEY)
    expected = {**old, KEY: True}
    if typed_form(new) != typed_form(expected):
        raise FrontmatterError(_REWRITE_CHANGES)


def _load_mapping(text: str) -> dict[str, JsonValue]:
    """Load frontmatter text as a mapping; empty or comment-only text gives {}.

    Args:
        text: The frontmatter text.

    Returns:
        The loaded mapping.

    Raises:
        FrontmatterError: The text is not a mapping PyYAML can load and compare.
    """
    try:
        match yaml.safe_load(text):
            case None:
                return {}
            case loaded:
                # Unpacking a list or a scalar raises TypeError: not a mapping.
                mapping = {**loaded}
                # Comparing two separate loads raises RecursionError for an
                # anchor that refers to itself; the result is not needed.
                _ = mapping == yaml.safe_load(text)
                return mapping
    except _LOAD_ERRORS:
        raise FrontmatterError(_NOT_YAML) from None


def _top_level_key_line(frontmatter: str, newline: str, indent: str) -> int | None:
    """Return the line of the plain top-level key in the frontmatter, or None.

    The key comes from the composed top-level mapping, so a key-like line
    inside a flow collection or a multi-line value never matches. The line
    comes from the key's character index, not PyYAML's line number: PyYAML
    also counts U+2028, U+2029, U+0085, and a bare CR as line breaks.

    Args:
        frontmatter: The frontmatter text.
        newline: The line ending that splits the text into lines.
        indent: The indent a top-level key starts at.

    Returns:
        The 0-based line of the key, or None when the key is absent, is not
        a plain string that starts a line at `indent`, or the text does not
        compose. `_check_rewrite` then refuses a result that is wrong.
    """
    try:
        root = yaml.compose(frontmatter)
    except _LOAD_ERRORS:
        return None
    match root:
        case yaml.MappingNode():
            plain = (k for k, _ in root.value if k.tag == _STR_TAG and k.style is None)
            index = next((k.start_mark.index for k in plain if k.value == KEY), None)
        case _:
            return None
    if index is None:
        return None
    before_key = frontmatter[:index]
    # The text between the line start and the key must be the indent alone.
    if before_key.rpartition(newline)[2] != indent:
        return None
    return before_key.count(newline)


def typed_form(value: JsonValue) -> Hashable:
    """Return a form of a loaded value that keeps each value's type.

    `==` treats `1`, `1.0`, and `True` as equal; this form does not. Mapping
    order does not count.

    Args:
        value: A value from `yaml.safe_load`.

    Returns:
        A hashable form that is equal only for values of the same types.
    """
    match value:
        case dict():
            return ("map", frozenset((typed_form(k), typed_form(v)) for k, v in value.items()))
        case list() | tuple():  # `!!omap` and `!!pairs` load as tuples in a list.
            return (type(value).__name__, tuple(typed_form(v) for v in value))
        case set():
            return ("set", frozenset(typed_form(v) for v in value))
        case _:
            return (type(value).__name__, value)
