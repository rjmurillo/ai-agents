"""Regression controls for the CI cost eval graders.

Each control in ``evals/ci-cost-guidance/fixtures/grader-controls.json`` is a
response text and the result one regex check must give for it. Review found
grader holes (for example a test name in a shell comment); each control pins
one fix, so a later regex edit cannot reopen it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parents[2] / "evals" / "ci-cost-guidance" / "fixtures"
FLAGS = re.I | re.S | re.M
CONTROLS = json.loads((FIXTURES / "grader-controls.json").read_text(encoding="utf-8"))


def _check(checks_file: str, name: str) -> dict[str, object]:
    checks = json.loads((FIXTURES / checks_file).read_text(encoding="utf-8"))
    matches = [c for c in checks if c["name"] == name]
    assert len(matches) == 1, f"{checks_file} has {len(matches)} checks named {name}"
    return matches[0]


def _passes(check: dict[str, object], text: str) -> bool:
    return bool(re.search(str(check["regex"]), text, FLAGS)) == bool(check["want"])


@pytest.mark.parametrize("control", CONTROLS, ids=lambda c: f"{c['check']}-{c['passes']}")
def test_grader_control(control: dict[str, object]) -> None:
    check = _check(str(control["checks"]), str(control["check"]))
    assert _passes(check, str(control["text"])) is control["passes"]


def test_controls_cover_both_outcomes() -> None:
    outcomes = {bool(c["passes"]) for c in CONTROLS}
    assert outcomes == {True, False}


def test_unknown_check_name_fails() -> None:
    with pytest.raises(AssertionError):
        _check("flake-checks.json", "no_such_check")
