"""Expressions are split the way the runner does: a ``}}`` inside a string does not end one."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import yaml

from scripts.validation.host_tier_matrix_expressions import scan_expressions, unwrap_whole_value
from tests.lib.expectations import expect_equal
from tests.validation.host_tier_matrix_helpers import (
    EXIT_OK,
    expect_exit,
    expect_in,
    failures,
    gate,
    leg,
    make_repo,
    mutate,
    write_workflow,
)

if TYPE_CHECKING:
    from pathlib import Path

    from tests.validation.host_tier_matrix_helpers import YamlValue

_NO_END = "expression with no end"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return make_repo(tmp_path, monkeypatch)


def _set_env(repo: Path, value: str) -> None:
    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"env": {"VALUE": value}})

    mutate(repo, change)


@pytest.mark.parametrize(
    ("text", "bodies", "open_end"),
    [
        ("${{ github.sha }}", [" github.sha "], False),
        ("${{ a }}-${{ b }}", [" a ", " b "], False),
        ("${{ format('}}') == x }}", [" format('}}') == x "], False),
        ("${{ 'it''s }}' == x }}", [" 'it''s }}' == x "], False),
        ("${{ '}}' }}", [" '}}' "], False),
        ("no expression", [], False),
        ("${{ github.sha", [" github.sha"], True),
        ("${{ 'abc }}", [" 'abc }}"], True),
        ("${{ a }} ${{ b", [" a ", " b"], True),
    ],
)
def test_scan_expressions(text: str, bodies: list[str], *, open_end: bool) -> None:
    expect_equal(scan_expressions(text), (bodies, open_end))


@pytest.mark.parametrize(
    "expression",
    [
        "${{ format('}}') == github.token }}",
        "${{ 'it''s }}' == github.token }}",
        "${{ '}}' != toJSON(github.*) }}",
    ],
)
def test_github_token_after_a_closing_pair_in_a_string(
    repo: Path, capsys: pytest.CaptureFixture[str], expression: str
) -> None:
    """Negative: the body runs to the real end, so the token read is seen."""
    _set_env(repo, expression)
    expect_in(
        "leg 'smoke-codex' uses the github context in an expression other than a property",
        failures(repo, capsys),
    )


@pytest.mark.parametrize(
    "expression", ["${{ '}}' != secrets.TOKEN }}", "${{ format('}}', secrets.TOKEN) }}"]
)
def test_secret_after_a_closing_pair_in_a_string(
    repo: Path, capsys: pytest.CaptureFixture[str], expression: str
) -> None:
    """Negative: a secret read after a string that holds a closing pair is seen."""
    _set_env(repo, expression)
    expect_in("leg 'smoke-codex' uses secrets in an expression", failures(repo, capsys))


@pytest.mark.parametrize("expression", ["${{ github.sha", "${{ 'github.sha }}", "x ${{ a }} ${{ b"])
def test_unterminated_expression_in_a_leg_is_a_violation(
    repo: Path, capsys: pytest.CaptureFixture[str], expression: str
) -> None:
    """Negative: an expression with no end is reported, not passed silently."""
    _set_env(repo, expression)
    expect_in(f"leg 'smoke-codex' has a ${{{{ {_NO_END}", failures(repo, capsys))


def test_secret_in_an_unterminated_expression_is_still_seen(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: the rest of an open expression is scanned, so a secret in it is found."""
    _set_env(repo, "${{ secrets.TOKEN")
    expect_in("leg 'smoke-codex' uses secrets in an expression", failures(repo, capsys))


def test_workflow_env_secret_after_a_closing_pair_in_a_string(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: the workflow level env uses the same scanner."""
    data = yaml.safe_load((repo / gate.WORKFLOW).read_text(encoding="utf-8"))
    data["env"] = {"VALUE": "${{ '}}' != secrets.TOKEN }}"}
    write_workflow(repo, data)
    expect_in("workflow-level env uses secrets in an expression", failures(repo, capsys))


def test_workflow_env_unterminated_expression(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: an unterminated expression in the workflow env is a violation."""
    data = yaml.safe_load((repo / gate.WORKFLOW).read_text(encoding="utf-8"))
    data["env"] = {"VALUE": "${{ github.sha"}
    write_workflow(repo, data)
    expect_in(f"workflow-level env has a ${{{{ {_NO_END}", failures(repo, capsys))


@pytest.mark.parametrize(
    "expression",
    [
        "${{ format('}}') == github.sha }}",
        "${{ github.sha }}-${{ github.ref }}",
        "${{ 'it''s }}' == github.sha }}",
        "plain text with }} and no expression",
    ],
)
def test_valid_expressions_pass(repo: Path, expression: str) -> None:
    """Positive: a closing pair inside a string, or two expressions, is fine."""
    _set_env(repo, expression)
    expect_exit(repo, EXIT_OK)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a == 'b'", "a == 'b'"),
        ("  a  ", "a"),
        ("", ""),
        ("${{ a }}", " a "),
        ("${{ a != '${{' }}", " a != '${{' "),
        ("${{ x }}\n", None),
        (" ${{ x }}", None),
        ("${{ x }} ", None),
        ("\t${{ x }}", None),
        ("  ${{ a != '${{' }}  ", None),
        ("\n  plain\n", "plain"),
        ("a == '${{ b }}'", None),
        ("${{ a }} && ${{ b }}", None),
        ("${{ a }} x", None),
        ("x ${{ a }}", None),
        ("${{ a", None),
        ("${{ a }} }}", None),
    ],
)
def test_unwrap_whole_value(text: str, expected: str | None) -> None:
    """The one whole-value expression unwraps; any other mix of text and expressions is None."""
    expect_equal(unwrap_whole_value(text), expected)
