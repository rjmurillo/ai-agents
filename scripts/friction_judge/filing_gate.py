"""The filing gate: friction schema v1 decides whether the judge may create an issue.

The schema and the validator live in the friction skill
(``src/claude/skills/friction/``). This module loads the skill's
``validate_issue.py`` by path, runs it on every body, and returns the labels it
requires. The judge creates nothing when one body fails.
"""

from __future__ import annotations

import runpy
from collections import Counter
from functools import cache
from typing import TYPE_CHECKING, NamedTuple, Protocol

from scripts.friction_judge.github_io import REPO_ROOT

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

VALIDATOR_PATH = (
    REPO_ROOT / "src" / "claude" / "skills" / "friction" / "scripts" / "validate_issue.py"
)


class _SkillResult(Protocol):
    """The fields of the validator's ``Result`` that the gate reads."""

    valid: bool
    errors: list[str]
    labels: list[str]


class GateResult(NamedTuple):
    """The validator's verdict on one body."""

    valid: bool
    errors: list[str]
    labels: list[str]


class FilingGateError(RuntimeError):
    """At least one body breaks schema v1. ``problems`` maps each finding key to its errors."""

    def __init__(self, problems: dict[str, list[str]]) -> None:
        detail = "; ".join(f"{key}: {' | '.join(errors)}" for key, errors in problems.items())
        super().__init__(f"filing gate refused, nothing was created. {detail}")
        self.problems = problems


class _Skill(NamedTuple):
    validate: Callable[[str], _SkillResult]
    fix_targets: tuple[str, ...]


@cache
def _skill() -> _Skill:
    # Run the skill's file by path. It imports only the standard library, and its
    # ``__main__`` block does not run under ``run_path``.
    namespace = runpy.run_path(str(VALIDATOR_PATH))
    return _Skill(namespace["validate"], namespace["FIX_TARGETS"])


def skill_fix_targets() -> tuple[str, ...]:
    """The fix targets the friction skill's schema v1 lists.

    Returns:
        The validator's ``FIX_TARGETS``.
    """
    return _skill().fix_targets


def check_body(body: str) -> GateResult:
    """Run the friction skill's ``validate`` on ``body``.

    Returns:
        Whether the body is valid, its errors, and the labels schema v1 requires.
    """
    result = _skill().validate(body)
    return GateResult(bool(result.valid), list(result.errors), list(result.labels))


def required_labels(base: str, body: str) -> list[str]:
    """The labels an issue with ``body`` carries: the configured label, then the schema's.

    Returns:
        Each label once, ``base`` first.
    """
    return list(dict.fromkeys([base, *check_body(body).labels]))


def gate(bodies: Mapping[str, str]) -> None:
    """Refuse the whole set when any body breaks schema v1.

    ``bodies`` maps a finding key to its rendered body. Every body is checked,
    so the error names each failing finding at once.

    Raises:
        FilingGateError: One or more bodies are invalid.
    """
    results = {key: check_body(body) for key, body in bodies.items()}
    problems = {key: r.errors for key, r in results.items() if not r.valid}
    if problems:
        raise FilingGateError(problems)


def refuse_duplicate_keys(keys: Iterable[str]) -> None:
    """Refuse a plan in which two findings share one key.

    The key is the identity of an issue. Two findings with one key would file two
    issues with one ``friction-key`` marker, and every later cycle would see one
    of them as the duplicate of the other.

    Raises:
        FilingGateError: A key appears more than once. Nothing is created.
    """
    problems = {
        key: [f"key appears {count} times in findings.json, one issue per key"]
        for key, count in Counter(keys).items()
        if count > 1
    }
    if problems:
        raise FilingGateError(problems)
