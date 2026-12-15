"""Trust condition and reporter step checks of the host tier matrix gate."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.validation.host_tier_matrix_helpers import (
    EXIT_OK,
    TRUSTED_IF,
    expect_exit,
    expect_in,
    failures,
    job_of,
    make_repo,
    mutate,
    step_of,
)

if TYPE_CHECKING:
    from pathlib import Path

    from tests.validation.host_tier_matrix_helpers import YamlValue

_REPORTER = "python -I smoke_result.py --preset plugin-cli-smoke"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return make_repo(tmp_path, monkeypatch)


def test_trusted_leg_passes(repo: Path) -> None:
    """Positive: the fixture legs carry the trust condition and need authorize."""
    expect_exit(repo, EXIT_OK)


def test_leg_without_the_trusted_condition(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative: a leg whose if: drops the trusted output is a violation."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-pi")["if"] = "needs.changes.outputs.run == 'true'"

    mutate(repo, change)
    expect_in("leg 'smoke-pi' if: lacks the authorize trusted check", failures(repo, capsys))


def test_leg_without_an_if(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Edge: a leg with no if: key is a violation."""

    def change(jobs: dict[str, YamlValue]) -> None:
        del job_of(jobs, "smoke-codex")["if"]

    mutate(repo, change)
    expect_in("leg 'smoke-codex' if: lacks", failures(repo, capsys))


@pytest.mark.parametrize("needs", [["changes"], "changes", []])
def test_leg_without_authorize_in_needs(
    repo: Path, capsys: pytest.CaptureFixture[str], needs: YamlValue
) -> None:
    """Negative: a leg that does not need authorize is a violation, in any needs form."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-pi")["needs"] = needs

    mutate(repo, change)
    expect_in("leg 'smoke-pi' does not list 'authorize' in needs", failures(repo, capsys))


def test_leg_with_authorize_as_a_string_needs(repo: Path) -> None:
    """Edge: a single string needs value naming authorize is accepted for that part."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-pi")["needs"] = "authorize"
        job_of(jobs, "smoke-pi")["if"] = TRUSTED_IF

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)


def test_reporter_command_only_in_a_comment(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative: a commented-out reporter command is not the reporter step."""

    def change(jobs: dict[str, YamlValue]) -> None:
        step_of(jobs, "smoke-result")["run"] = f"# {_REPORTER}\necho done"

    mutate(repo, change)
    expect_in("'smoke-result' has no step that runs smoke_result.py", failures(repo, capsys))


def test_reporter_command_after_a_comment_line(repo: Path) -> None:
    """Positive: a live reporter command below a comment line still counts."""

    def change(jobs: dict[str, YamlValue]) -> None:
        step_of(jobs, "smoke-result")["run"] = f"# report the matrix\n{_REPORTER}"

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)


_CHANGES = "needs.changes.outputs.run == 'true'"
_TRUSTED = "needs.authorize.outputs.trusted == 'true'"
_CHAIN_MESSAGE = (
    "if: must be an && chain with no ||, so the authorize trusted check cannot be bypassed"
)


def _wrap(text: str) -> str:
    return "${{ " + text + " }}"


def _set_if(repo: Path, condition: str) -> None:
    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-pi")["if"] = condition

    mutate(repo, change)


@pytest.mark.parametrize(
    "condition",
    [
        f"always() && ({_TRUSTED} || true)",
        f"{_TRUSTED} || true",
        f"({_CHANGES} && {_TRUSTED} && true) == false",
        _wrap(f"{_TRUSTED} || {_CHANGES}"),
    ],
)
def test_if_that_can_bypass_the_trusted_term(
    repo: Path, capsys: pytest.CaptureFixture[str], condition: str
) -> None:
    """Negative: an if: that is not a top-level AND chain can run without the trusted term."""
    _set_if(repo, condition)
    expect_in(f"leg 'smoke-pi' {_CHAIN_MESSAGE}", failures(repo, capsys))


@pytest.mark.parametrize(
    "condition",
    [
        f"!({_TRUSTED})",
        f"{_CHANGES} && !({_TRUSTED}) && true",
        "needs.authorize.outputs.trusted == 'true ' && true",
        "needs.authorize.outputs.trusted != 'true'",
        f"{_CHANGES} && needs.authorize.outputs.trusted == 'false'",
        f"{_CHANGES} && needs.authorize.outputs.trusted",
    ],
)
def test_if_with_the_wrong_trusted_term(
    repo: Path, capsys: pytest.CaptureFixture[str], condition: str
) -> None:
    """Negative: a term that is not exactly the trusted comparison does not count."""
    _set_if(repo, condition)
    expect_in("leg 'smoke-pi' if: lacks the authorize trusted check", failures(repo, capsys))


@pytest.mark.parametrize(
    "condition",
    [
        f"{_CHANGES} && {_TRUSTED}",
        _wrap(f"{_CHANGES} && {_TRUSTED}"),
        f"{_TRUSTED} && {_CHANGES}",
        _TRUSTED,
        "needs.changes.outputs.run == 'true'   &&   needs.authorize.outputs.trusted  ==  'true'",
        f"always() && ({_CHANGES}) && {_TRUSTED}",
    ],
)
def test_if_that_is_an_and_chain_with_the_trusted_term_passes(repo: Path, condition: str) -> None:
    """Positive: the real text, wrapped, reordered, or with extra spaces."""
    _set_if(repo, condition)
    expect_exit(repo, EXIT_OK)


_MIXED_MESSAGE = "if: has a ${{ }} that is not the whole value"


@pytest.mark.parametrize(
    "condition",
    [
        f"{_TRUSTED} && ${{{{ false }}}}",
        f"${{{{ 'a' }}}} && {_TRUSTED} && ${{{{ 'b' }}}}",
        f"${{{{ 'a' }}}} && {_TRUSTED}",
        f"${{{{ {_CHANGES} }}}}${{{{ {_TRUSTED} }}}}",
        f"{_TRUSTED} && {_CHANGES} }}}}",
    ],
)
def test_if_with_a_wrapper_that_is_not_the_whole_value(
    repo: Path, capsys: pytest.CaptureFixture[str], condition: str
) -> None:
    """Negative: text mixed with ${{ }} reads as a non-empty string, so the leg always runs."""
    _set_if(repo, condition)
    expect_in(f"leg 'smoke-pi' {_MIXED_MESSAGE}", failures(repo, capsys))


@pytest.mark.parametrize(
    "condition",
    [
        _wrap(f"{_CHANGES} && {_TRUSTED}") + "\n",
        " " + _wrap(f"{_CHANGES} && {_TRUSTED}"),
    ],
)
def test_if_wrapper_with_outside_whitespace_is_mixed(
    repo: Path, capsys: pytest.CaptureFixture[str], condition: str
) -> None:
    """Negative: a block scalar's trailing newline or a leading space makes a format string.

    The runner does not strip the value, so the leg always runs although the body is a
    valid trusted chain.
    """
    _set_if(repo, condition)
    expect_in(f"leg 'smoke-pi' {_MIXED_MESSAGE}", failures(repo, capsys))


@pytest.mark.parametrize(
    "condition",
    [
        f"{_TRUSTED} && 'x' == '${{{{ github.sha }}}}'",
        f"needs.changes.outputs.run == '${{{{ false }}}}' && {_TRUSTED}",
        f"needs.changes.outputs.run == '${{{{ }}}}' && {_TRUSTED}",
    ],
)
def test_unwrapped_if_with_a_wrapper_inside_quotes_is_still_mixed(
    repo: Path, capsys: pytest.CaptureFixture[str], condition: str
) -> None:
    """Negative: the runner reads ${{ }} in the YAML string before it knows about quotes.

    Outside a whole-value wrapper a single quote is plain text, so the value is text plus
    an expression, a non-empty string, and the leg always runs.
    """
    _set_if(repo, condition)
    expect_in(f"leg 'smoke-pi' {_MIXED_MESSAGE}", failures(repo, capsys))


def test_wrapped_if_with_an_open_marker_inside_a_literal_passes(repo: Path) -> None:
    """Positive: inside the one whole-value expression, a quoted ${{ is string content."""
    _set_if(repo, _wrap(f"needs.changes.outputs.run != '${{{{' && {_TRUSTED}"))
    expect_exit(repo, EXIT_OK)


def test_bare_if_with_a_close_marker_inside_a_literal_passes(repo: Path) -> None:
    """Edge: a bare value with no ${{ is one expression; a quoted }} in it is string content.

    The runner wraps a value that has no ${{ as the condition itself, so the literal '}}'
    stays inside the expression and the chain check still needs the trusted term.
    """
    _set_if(repo, f"{_TRUSTED} && 'a' != '}}}}'")
    expect_exit(repo, EXIT_OK)


@pytest.mark.parametrize(
    "condition",
    [
        f"!(needs.changes.outputs.run == ')' && {_TRUSTED} && '(' == 'x')",
        f"{_CHANGES} && {_TRUSTED} || 'a&&b' == 'c'",
        f"x == 'a||b' && {_TRUSTED} || true",
        f"(x == '(' && {_TRUSTED}",
    ],
)
def test_if_that_hides_a_bypass_next_to_string_literals(
    repo: Path, capsys: pytest.CaptureFixture[str], condition: str
) -> None:
    """Negative: a literal that holds a paren or an operator does not hide the real one."""
    _set_if(repo, condition)
    expect_in(f"leg 'smoke-pi' {_CHAIN_MESSAGE}", failures(repo, capsys))


@pytest.mark.parametrize(
    "condition",
    [
        f"needs.changes.outputs.run == 'a||b' && {_TRUSTED}",
        f"needs.changes.outputs.run == 'a&&b' && {_TRUSTED}",
        f"needs.changes.outputs.run == ')' && {_TRUSTED}",
        f"needs.changes.outputs.run == '(' && {_TRUSTED}",
        f"needs.changes.outputs.run == 'it''s || (' && {_TRUSTED}",
        f"{_TRUSTED} && needs.changes.outputs.run == 'a && b'",
    ],
)
def test_if_with_operators_inside_string_literals_passes(repo: Path, condition: str) -> None:
    """Positive: ||, &&, and parentheses inside a literal are data, not operators."""
    _set_if(repo, condition)
    expect_exit(repo, EXIT_OK)
