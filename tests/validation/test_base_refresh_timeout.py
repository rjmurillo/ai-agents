"""Every pre-PR gate gives a base-refresh timeout one outcome (issue #7863).

The same slow remote used to FAIL some gates, while others warned or said nothing
and then judged the stale local ref. Each path below now retries once with a longer
limit and then reports BLOCKED with reason ``timeout``, which exits 3.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import base_refresh
import check_adr_lifecycle
import check_nl_structural_debt
import checks_ci_parity
import checks_common
import checks_plugin
import checks_ratchet
import pre_pr

from scripts.validation.evidence import (
    REASON_TIMEOUT,
    EvidenceState,
    aggregate,
    exit_code_for,
    pre_pr_policy,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    Gate = Callable[[Path], bool]

_SHA = "a" * 40
_EXIT_BLOCKED = 3
_FIRST_LIMIT, _RETRY_LIMIT = base_refresh.REFRESH_TIMEOUTS_SECONDS
_BOTH_LIMITS = [_FIRST_LIMIT, _RETRY_LIMIT]
_REFUSED = (128, "", "fatal: repository not found")

#: (gate, base ref). A slash base is never fetched, so it takes the ls-remote path.
_PATHS = [
    pytest.param(checks_ci_parity.validate_agent_skill_doc_review, "origin/main", id="parity"),
    pytest.param(
        checks_ci_parity.validate_agent_skill_doc_review, "origin/release/1.0", id="ls-remote"
    ),
    pytest.param(checks_plugin.validate_install_parity, "origin/main", id="build-script"),
    pytest.param(checks_ratchet.validate_count_ratchets, "origin/main", id="ratchet"),
]

#: Gates that read real files, so only their timeout path runs on the fake runner.
_FILE_GATES = [
    pytest.param(check_adr_lifecycle.validate_adr_lifecycle, "origin/main", id="adr-lifecycle"),
    pytest.param(check_nl_structural_debt.validate_nl_structural_debt, "origin/main", id="nl-debt"),
]


class _Git:
    """Fake runner: answers remote calls from ``script``, then succeeds."""

    def __init__(self, *script: tuple[int, str, str] | None) -> None:
        self.script = list(script)
        self.limits: list[int] = []
        self.others: list[list[str]] = []

    def __call__(
        self,
        cmd: list[str],
        timeout: int = 300,
        **_kwargs: Path | dict[str, str] | None,
    ) -> tuple[int, str, str]:
        if "fetch" not in cmd and "ls-remote" not in cmd:
            self.others.append(cmd)
            return 0, _SHA, ""
        self.limits.append(timeout)
        if not self.script:
            return 0, f"{_SHA}\trefs/heads/x", ""
        return self.script.pop(0) or (-1, "", f"Command timed out after {timeout}s")


@pytest.fixture(autouse=True)
def _local_run(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in ("CI", "GITHUB_ACTIONS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(checks_ratchet.shutil, "which", lambda _name: "/usr/bin/uv")
    base_refresh.reset_refresh_timeouts()
    yield
    base_refresh.reset_refresh_timeouts()


def _install(monkeypatch: pytest.MonkeyPatch, git: _Git, base: str = "origin/main") -> None:
    for module in (checks_common, checks_ci_parity, checks_ratchet, check_adr_lifecycle):
        monkeypatch.setattr(module, "_run_subprocess", git)
        monkeypatch.setattr(module, "_resolve_default_base_ref", lambda _root: base)
    monkeypatch.setattr(checks_common, "_resolve_branch_base_ref", lambda _root: base)


def _expect_status(gate: Gate, expected: str) -> pre_pr.ValidationState:
    state = pre_pr.ValidationState()
    pre_pr.run_validation("gate", state, lambda: gate(REPO_ROOT))
    record = state.results[0]
    if record.status != expected:
        pytest.fail(f"expected {expected}, got {record.status}: {record.message}")
    return state


def _expect_limits(git: _Git, expected: list[int]) -> None:
    if git.limits != expected:
        pytest.fail(f"expected remote calls with limits {expected}, got {git.limits}")


@pytest.mark.parametrize(("gate", "base"), [*_PATHS, *_FILE_GATES])
def test_two_timeouts_block_with_exit_3_and_run_no_validator(
    monkeypatch: pytest.MonkeyPatch, gate: Gate, base: str
) -> None:
    git = _Git(None, None)
    _install(monkeypatch, git, base)

    state = _expect_status(gate, EvidenceState.BLOCKED.value)

    _expect_limits(git, _BOTH_LIMITS)
    (outcome,) = state.outcomes()
    if outcome.reason != REASON_TIMEOUT or f"could not refresh {base}" not in outcome.detail:
        pytest.fail(f"the outcome must name the timeout and the base: {outcome}")
    exit_code = exit_code_for(aggregate("pre_pr", state.outcomes(), pre_pr_policy(), 0.0))
    if exit_code != _EXIT_BLOCKED:
        pytest.fail(f"expected exit {_EXIT_BLOCKED}, got {exit_code}")
    if git.others:
        pytest.fail(f"nothing may run on a base that was not refreshed: {git.others}")


@pytest.mark.parametrize(("gate", "base"), _PATHS)
def test_one_timeout_then_an_answer_passes(
    monkeypatch: pytest.MonkeyPatch, gate: Gate, base: str
) -> None:
    git = _Git(None)
    _install(monkeypatch, git, base)

    _expect_status(gate, "PASS")

    _expect_limits(git, _BOTH_LIMITS)


@pytest.mark.parametrize(
    ("gate", "base", "status"),
    [
        (checks_ci_parity.validate_agent_skill_doc_review, "origin/main", "FAIL"),
        (checks_ci_parity.validate_agent_skill_doc_review, "origin/release/1.0", "FAIL"),
        (checks_plugin.validate_install_parity, "origin/main", "PASS"),
        (checks_ratchet.validate_count_ratchets, "origin/main", "FAIL"),
    ],
)
def test_a_refusal_is_not_retried_and_keeps_each_gates_own_handling(
    monkeypatch: pytest.MonkeyPatch, gate: Gate, base: str, status: str
) -> None:
    git = _Git(_REFUSED)
    _install(monkeypatch, git, base)

    _expect_status(gate, status)

    _expect_limits(git, [_FIRST_LIMIT])


def test_the_adr_lifecycle_gate_still_ignores_a_refusal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check_adr_lifecycle, "_resolve_default_base_ref", lambda _root: "HEAD")
    monkeypatch.setattr(check_adr_lifecycle, "_refresh_remote_base", lambda *_args: _REFUSED[2])

    _expect_status(check_adr_lifecycle.validate_adr_lifecycle, "PASS")


@pytest.mark.parametrize(("script", "status"), [((None, None), "BLOCKED"), ((None,), "PASS")])
def test_later_gates_reuse_the_retry_until_the_run_resets(
    monkeypatch: pytest.MonkeyPatch, script: tuple[None, ...], status: str
) -> None:
    """Ten gates share one base, so a minute each would outlast the hook's limit."""
    git = _Git(*script)
    _install(monkeypatch, git)

    _expect_status(checks_plugin.validate_install_parity, status)
    _expect_status(checks_ratchet.validate_count_ratchets, status)
    _expect_limits(git, _BOTH_LIMITS)

    base_refresh.reset_refresh_timeouts()
    _expect_status(checks_plugin.validate_install_parity, "PASS")
    _expect_limits(git, [*_BOTH_LIMITS, _FIRST_LIMIT])


def test_a_refusal_on_the_retry_is_reused_and_the_retry_is_announced(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A slow refusal must not cost every later gate the full wait again."""
    git = _Git(None, _REFUSED)
    _install(monkeypatch, git)

    _expect_status(checks_ratchet.validate_count_ratchets, "FAIL")
    _expect_status(checks_ratchet.validate_count_ratchets, "FAIL")

    _expect_limits(git, _BOTH_LIMITS)
    if capsys.readouterr().err.count("retrying once with") != 1:
        pytest.fail("the one retry must print one line")


@pytest.mark.parametrize(
    ("command", "label"),
    [
        (lambda: checks_ratchet.main(REPO_ROOT), "count ratchets"),
        (lambda: check_adr_lifecycle.cli(["--repo-root", str(REPO_ROOT)]), "ADR lifecycle"),
    ],
)
def test_the_standalone_commands_exit_3_on_a_timeout(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: Callable[[], int],
    label: str,
) -> None:
    _install(monkeypatch, _Git(None, None))

    exit_code = command()

    stderr = capsys.readouterr().err
    if exit_code != _EXIT_BLOCKED or f"[BLOCKED] {label}: could not refresh" not in stderr:
        pytest.fail(f"expected exit {_EXIT_BLOCKED} and a BLOCKED line, got {exit_code}: {stderr}")
