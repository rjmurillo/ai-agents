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
_LEG = "leg 'smoke-pi'"
_LACKS = f"{_LEG} if: lacks the authorize trusted check"
_CHAIN = (
    f"{_LEG} if: must be an && chain with no ||, so the authorize trusted check cannot be bypassed"
)
_MIXED = f"{_LEG} if: has a ${{{{ }}}} that is not the whole value"


def _wrap(text: str) -> str:
    return "${{ " + text + " }}"


# Each group maps a violation message to the if: values that must raise it.
_VIOLATING_IFS: dict[str, list[str]] = {
    # An if: that is not a top-level AND chain can run without the trusted term.
    _CHAIN: [
        f"always() && ({_TRUSTED} || true)",
        f"{_TRUSTED} || true",
        f"({_CHANGES} && {_TRUSTED} && true) == false",
        _wrap(f"{_TRUSTED} || {_CHANGES}"),
        # A literal that holds a paren or an operator does not hide the real one.
        f"!(needs.changes.outputs.run == ')' && {_TRUSTED} && '(' == 'x')",
        f"{_CHANGES} && {_TRUSTED} || 'a&&b' == 'c'",
        f"x == 'a||b' && {_TRUSTED} || true",
        f"(x == '(' && {_TRUSTED}",
        # An index holds a full expression, so an && inside [ ] is not a top-level term.
        f"fromJSON('[true]')[0 && {_TRUSTED} && 0]",
        f"fromJSON('[true,true]')[true && {_TRUSTED} && true]",
        f"{_CHANGES} && x[{_TRUSTED} || true] && y",
    ],
    # A term that is not exactly the trusted comparison does not count.
    _LACKS: [
        f"!({_TRUSTED})",
        f"{_CHANGES} && !({_TRUSTED}) && true",
        "needs.authorize.outputs.trusted == 'true ' && true",
        "needs.authorize.outputs.trusted != 'true'",
        f"{_CHANGES} && needs.authorize.outputs.trusted == 'false'",
        f"{_CHANGES} && needs.authorize.outputs.trusted",
        # The trusted comparison inside an index is not a term of the chain.
        f"x[{_TRUSTED}]",
    ],
    # Text mixed with ${{ }} reads as a non-empty string, so the leg always runs. The gate
    # does not strip the value (a strict choice), so a trailing newline or a leading
    # space is also a format string. It reads ${{ }} before it knows about quotes (also
    # strict), so a wrapper inside a quoted literal of an unwrapped value is still mixed.
    _MIXED: [
        f"{_TRUSTED} && ${{{{ false }}}}",
        f"${{{{ 'a' }}}} && {_TRUSTED} && ${{{{ 'b' }}}}",
        f"${{{{ 'a' }}}} && {_TRUSTED}",
        f"${{{{ {_CHANGES} }}}}${{{{ {_TRUSTED} }}}}",
        f"{_TRUSTED} && {_CHANGES} }}}}",
        _wrap(f"{_CHANGES} && {_TRUSTED}") + "\n",
        " " + _wrap(f"{_CHANGES} && {_TRUSTED}"),
        f"{_TRUSTED} && 'x' == '${{{{ github.sha }}}}'",
        f"needs.changes.outputs.run == '${{{{ false }}}}' && {_TRUSTED}",
        f"needs.changes.outputs.run == '${{{{ }}}}' && {_TRUSTED}",
    ],
}

# An AND chain with the trusted term: the real text, wrapped, reordered, or with extra spaces.
# ||, &&, parentheses, and a quoted ${{ or }} inside a literal are data, not operators.
_PASSING_IFS: list[str] = [
    f"{_CHANGES} && {_TRUSTED}",
    _wrap(f"{_CHANGES} && {_TRUSTED}"),
    f"{_TRUSTED} && {_CHANGES}",
    _TRUSTED,
    "needs.changes.outputs.run == 'true'   &&   needs.authorize.outputs.trusted  ==  'true'",
    f"always() && ({_CHANGES}) && {_TRUSTED}",
    _wrap(f"needs.changes.outputs.run != '${{{{' && {_TRUSTED}"),
    f"{_TRUSTED} && 'a' != '}}}}'",
    f"needs.changes.outputs.run == 'a||b' && {_TRUSTED}",
    f"needs.changes.outputs.run == 'a&&b' && {_TRUSTED}",
    f"needs.changes.outputs.run == ')' && {_TRUSTED}",
    f"needs.changes.outputs.run == '(' && {_TRUSTED}",
    f"needs.changes.outputs.run == 'it''s || (' && {_TRUSTED}",
    f"{_TRUSTED} && needs.changes.outputs.run == 'a && b'",
    # A balanced index in another term is data, and a bracket in a literal is not an index.
    f"{_TRUSTED} && fromJSON('[1]')[0] == 1",
    f"{_TRUSTED} && x == '['",
    f"{_TRUSTED} && x == ']' && y == '['",
]


def _set_if(repo: Path, condition: str) -> None:
    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-pi")["if"] = condition

    mutate(repo, change)


@pytest.mark.parametrize(
    ("message", "condition"),
    [(message, value) for message, values in _VIOLATING_IFS.items() for value in values],
)
def test_if_that_is_not_a_trusted_and_chain(
    repo: Path, capsys: pytest.CaptureFixture[str], message: str, condition: str
) -> None:
    """Negative: each if: shape that skips or bypasses the trusted term reports its message."""
    _set_if(repo, condition)
    expect_in(message, failures(repo, capsys))


@pytest.mark.parametrize("condition", _PASSING_IFS)
def test_if_that_is_a_trusted_and_chain_passes(repo: Path, condition: str) -> None:
    """Positive: a whole-value or bare AND chain that holds the trusted term."""
    _set_if(repo, condition)
    expect_exit(repo, EXIT_OK)
