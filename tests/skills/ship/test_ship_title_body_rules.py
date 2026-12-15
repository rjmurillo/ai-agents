"""Rule-order tests for the PR title and body checks of the ship scripts."""

from __future__ import annotations

import pytest

from tests.require_support import require_equal

_EM = chr(0x2014)
_EN = chr(0x2013)
# The first failing rule names the problem, so the order of the rules is part of the contract.
_TITLE_CASES = [
    ("", "title is empty or padded"),
    (" feat: a", "title is empty or padded"),
    (f" feat: a{_EM}b", "title is empty or padded"),
    ("@feat: a", "title must not start with @ or -"),
    (f"-feat: a{_EM}b", "title must not start with @ or -"),
    (f"feat: a{_EM}b", "title has an em or en dash"),
    (f"feat: a{_EN}b", "title has an em or en dash"),
    (f'feat: say "hi"{_EM}', "title has an em or en dash"),
    ('feat: say "hi"', "title has a quote, dollar sign, or backtick"),
    ("feat: cost $5", "title has a quote, dollar sign, or backtick"),
    ("feat: use `x`", "title has a quote, dollar sign, or backtick"),
    ('fix: "a"\rb', "title has a quote, dollar sign, or backtick"),
    ("fix: a\rb", "title has a control character"),
    ("x\rb", "title has a control character"),
    ("update the readme", "title is not a conventional commit"),
    ("feat(ship): add the driver", None),
]
_BODY_MARKER_PROBLEM = "body still holds the replace-with-PR-body marker"
_BODY_CASES = [
    ("<!-- replace with PR body -->", _BODY_MARKER_PROBLEM),
    (f"<!-- replace with PR body -->{_EM}", _BODY_MARKER_PROBLEM),
    (f"a{_EM}b\n", "body has an em or en dash"),
    (f"a\\n{_EN}", "body has an em or en dash"),
    ("one\\ntwo", "body has an escaped newline"),
    ("\\n", "body has an escaped newline"),
    ("", "body is empty"),
    ("  \n ", "body is empty"),
    ("## Summary\n\nSplits on `\\n` in the parser.\n", None),
]


@pytest.mark.parametrize(("title", "problem"), _TITLE_CASES)
def test_title_problem_names_the_first_failing_rule(scripts, title, problem):
    require_equal(scripts[3].checks_mod.title_problem(title), problem)


@pytest.mark.parametrize(("text", "problem"), _BODY_CASES)
def test_body_problem_names_the_first_failing_rule(scripts, text, problem):
    require_equal(scripts[3].checks_mod.body_problem(text), problem)
