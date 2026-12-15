"""Split ``${{ }}`` expressions out of workflow text the way the Actions runner does.

A regex that ends a body at the first ``}}`` also ends it inside a single-quoted
string, so ``${{ format('}}') == github.token }}`` would hide ``github.token``.
The scanner keeps string state instead. The module also owns the single-quoted
string-literal pattern the leg and trust checks share. It imports nothing from the
other host tier matrix modules.
"""

from __future__ import annotations

import re

OPEN = "${{"
CLOSE = "}}"
_QUOTE = "'"
# Single-quoted literals, where '' escapes a quote.
STRING_LITERAL = re.compile(r"'(?:[^']|'')*'")


def _end_of(text: str, start: int) -> int:
    """Find the ``}}`` that ends an expression whose body starts at ``start``.

    Each quote flips the string state, so the ``''`` escape returns to the same
    state and needs no special case.

    Returns:
        The index of the closing ``}}`` outside a string, or -1 when there is none.
    """
    in_string = False
    for index in range(start, len(text)):
        if text[index] == _QUOTE:
            in_string = not in_string
        elif not in_string and text.startswith(CLOSE, index):
            return index
    return -1


def scan_expressions(text: str) -> tuple[list[str], bool]:
    """List the bodies of the ``${{ }}`` expressions in ``text``.

    An expression with no end contributes the rest of the text as its body, so a
    caller that scans the bodies still sees what follows the opening.

    Returns:
        The expression bodies, and True when one expression has no end.
    """
    bodies: list[str] = []
    position = text.find(OPEN)
    while position != -1:
        start = position + len(OPEN)
        end = _end_of(text, start)
        if end == -1:
            return [*bodies, text[start:]], True
        bodies.append(text[start:end])
        position = text.find(OPEN, end + len(CLOSE))
    return bodies, False


def unwrap_whole_value(text: str) -> str | None:
    """Read ``text`` the way the runner reads a YAML string value for ``${{ }}`` tokens.

    The runner does not strip the value. Any character outside the one expression,
    whitespace included, makes the value a format string, which is never empty. A block
    scalar adds a trailing newline and a quoted value can start with a space, so both
    are mixed values. The runner also looks for ``${{`` before it knows about expression
    quotes, so a quoted ``${{`` in a value with no whole-value wrapper still opens an
    expression.

    Returns:
        The stripped text when it holds no expression, the body of the one expression
        that starts at the first character and ends at the last, or None for an open
        expression, two or more expressions, or an expression with any other character.
    """
    bodies, open_end = scan_expressions(text)
    if open_end:
        return None
    if not bodies:
        return text.strip()
    whole = len(OPEN) + len(bodies[0]) + len(CLOSE) == len(text)
    return bodies[0] if len(bodies) == 1 and text.startswith(OPEN) and whole else None
