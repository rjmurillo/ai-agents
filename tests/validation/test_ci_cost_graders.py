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
from typing import TypedDict

import pytest

FIXTURES = Path(__file__).resolve().parents[2] / "evals" / "ci-cost-guidance" / "fixtures"
FLAGS = re.IGNORECASE | re.DOTALL | re.MULTILINE


class Check(TypedDict):
    name: str
    regex: str
    want: bool


class Control(TypedDict):
    checks: str
    check: str
    text: str
    passes: bool


CONTROLS: list[Control] = json.loads(
    (FIXTURES / "grader-controls.json").read_text(encoding="utf-8")
)


def _check(checks_file: str, name: str) -> Check:
    checks: list[Check] = json.loads((FIXTURES / checks_file).read_text(encoding="utf-8"))
    return {c["name"]: c for c in checks}[name]


def _passes(check: Check, text: str) -> bool:
    return bool(re.search(check["regex"], text, FLAGS)) == check["want"]


@pytest.mark.parametrize("control", CONTROLS, ids=lambda c: f"{c['check']}-{c['passes']}")
def test_grader_control(control: Control) -> None:
    check = _check(control["checks"], control["check"])
    if _passes(check, control["text"]) is not control["passes"]:
        pytest.fail(f"{control['check']} gave the wrong result for: {control['text']!r}")


def test_controls_cover_both_outcomes() -> None:
    if {c["passes"] for c in CONTROLS} != {True, False}:
        pytest.fail("grader-controls.json needs positive and negative controls")


def test_unknown_check_name_fails() -> None:
    with pytest.raises(KeyError):
        _check("flake-checks.json", "no_such_check")
