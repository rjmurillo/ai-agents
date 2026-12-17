"""The job ``if:`` trust rule of the host tier matrix gate.

Reports a smoke leg that can run without the ``authorize`` job's trusted output:
a leg that does not list ``authorize`` in ``needs``, or whose ``if:`` is not a
top-level ``&&`` chain that holds the trusted term. The expression text helpers
(the ``${{ }}`` scanner and the string-literal pattern) live in
``host_tier_matrix_expressions.py``; the other leg checks live in
``host_tier_matrix_legs.py``.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from host_tier_matrix_expressions import CLOSE, OPEN, STRING_LITERAL, unwrap_whole_value
from host_tier_matrix_inputs import WORKFLOW, YamlValue
from host_tier_matrix_result import needs_list

_TRUSTED_TERM = "needs.authorize.outputs.trusted == 'true'"
_CLOSERS = {"(": ")", "[": "]"}


def _balanced(term: str) -> bool:
    """Report whether the parentheses and index brackets of ``term`` nest and all close.

    An index ``[...]`` holds a full expression, so an ``&&`` inside it is not a
    top-level term. A term that cuts an index or a group in two is therefore a
    violation, not a chain link.

    Returns:
        True when each closer matches the latest open ``(`` or ``[`` and none stays open.
    """
    expected: list[str] = []
    for char in term:
        if char in ")]":
            if not expected or expected.pop() != char:
                return False
        elif char in _CLOSERS:
            expected.append(_CLOSERS[char])
    return not expected


def _mask_literals(text: str) -> str:
    """Overwrite each single-quoted string literal with ``_``, keeping every index in place.

    Returns:
        ``text`` with the same length, so an index found in it is valid in ``text``.
    """
    return STRING_LITERAL.sub(lambda match: "_" * len(match.group()), text)


def _split_on_and(text: str, masked: str) -> list[str]:
    """Split ``text`` on each ``&&`` that ``masked`` shows outside a string literal.

    ``masked`` is ``text`` after ``_mask_literals``, so its indexes are valid in ``text``.

    Returns:
        The stripped terms, in order; a literal that holds ``&&`` stays inside its term.
    """
    terms: list[str] = []
    start = 0
    while (index := masked.find("&&", start)) != -1:
        terms.append(text[start:index].strip())
        start = index + len("&&")
    return [*terms, text[start:].strip()]


def _trust_condition_violations(leg: str, value: YamlValue) -> list[str]:
    """Check that the ``if:`` ``value`` is a top-level AND chain with the trusted term in it.

    The gate accepts a bare condition or a single whole-value expression.
    It rejects malformed delimiters and mixed wrappers without predicting
    how the runner handles them. Whitespace outside the wrapper and a quoted
    opener in a bare value also fail the gate (see ``unwrap_whole_value``).
    The gate checks the trusted term at the top level of the AND chain.
    It ignores operators, parentheses, index brackets and stray ``}}`` inside
    string literals. Each term must have balanced parentheses and brackets,
    so ``x[a && trusted && b]`` cannot supply the trusted term.

    Returns:
        One message when the chain can be bypassed or lacks the term; empty otherwise.
    """
    body = unwrap_whole_value(str(value or ""))
    condition = " ".join((body or "").split())
    masked = _mask_literals(condition)
    if body is None or OPEN in masked or CLOSE in masked:
        rule = f"must be bare or use one {OPEN} {CLOSE} wrapper around the entire value"
        return [f"{WORKFLOW}: leg {leg!r} if: {rule}"]
    terms = _split_on_and(condition, masked)
    if "||" in masked or not all(_balanced(term) for term in _split_on_and(masked, masked)):
        return [
            (
                f"{WORKFLOW}: leg {leg!r} if: must be an && chain with no ||, "
                "so the authorize trusted check cannot be bypassed"
            )
        ]
    if _TRUSTED_TERM not in terms:
        return [f"{WORKFLOW}: leg {leg!r} if: lacks the authorize trusted check"]
    return []


def leg_trust_violations(leg: str, job: YamlValue) -> list[str]:
    """List why a leg can run without the ``authorize`` job's trusted output.

    Returns:
        One message per violation; empty when the leg needs ``authorize`` and tests its output.
    """
    violations: list[str] = []
    if "authorize" not in needs_list(job):
        violations.append(f"{WORKFLOW}: leg {leg!r} does not list 'authorize' in needs")
    value = job.get("if") if isinstance(job, dict) else None
    return violations + _trust_condition_violations(leg, value)
