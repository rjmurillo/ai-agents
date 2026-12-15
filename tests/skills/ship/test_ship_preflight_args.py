"""Argument and draft-exemption tests for ship_preflight.py, split from test_ship_preflight.py."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from tests.require_support import require, require_equal
from tests.skills.ship.ship_helpers import invoke


def _preflight(scripts, capsys, *argv):
    return invoke(scripts[2], list(argv), capsys)


@pytest.mark.parametrize(
    ("draft", "pr", "pr_draft", "exempt"),
    [
        (False, None, None, False),
        (False, 7, True, False),
        (True, None, None, True),
        (True, None, False, True),
        (True, 7, True, True),
        (True, 7, False, False),
        (True, 7, None, False),
    ],
)
def test_draft_exemption_needs_a_new_or_host_reported_draft(scripts, draft, pr, pr_draft, exempt):
    ctx = SimpleNamespace(pr=pr, pr_draft=pr_draft)
    require(scripts[2].draft_exempt(ctx, draft=draft) is exempt, "draft_exempt must return a bool")


@pytest.mark.parametrize(
    ("argv", "problem"),
    [
        (["--check=tree", "--base=-x", "--pr=0"], "--base is not a plain ref"),
        (["--check=tree", "--pr=0", "--wait-seconds=999"], "--pr must be a positive integer"),
        (
            ["--check=tree", f"--deadline={2**40}", "--wait-seconds=999"],
            "--deadline must be the PIPELINE_DEADLINE value a PENDING run printed",
        ),
        (
            ["--check=tree", "--wait-seconds=999", "--require-axis=BAD"],
            "--wait-seconds must be 0 to 540",
        ),
        (
            ["--check=tree", "--check=tree", "--require-axis=BAD"],
            "--require-axis must be a lowercase axis name",
        ),
        (
            ["--check=tree", "--require-axis=security", "--require-axis=BAD"],
            "--require-axis must be a lowercase axis name",
        ),
        (["--check=tree", "--check=reviewed", "--check=tree"], "--check repeats a check"),
    ],
)
def test_bad_arguments_name_the_first_failing_rule(scripts, capsys, argv, problem):
    code, lines = _preflight(scripts, capsys, *argv)
    require_equal(code, 2)
    require_equal(lines[-1], f"STOP: bad-arguments {problem}")
