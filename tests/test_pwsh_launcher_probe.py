"""The pwsh probe skips a launcher that cannot start and nothing else (issues #7215, #7812)."""

from __future__ import annotations

import stat
from pathlib import Path

import pytest

from tests import pwsh_launcher_probe as probe
from tests.lib.expectations import expect, expect_equal


def _stub_pwsh(directory: Path, body: str) -> None:
    stub = directory / "pwsh"
    stub.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)


@pytest.fixture
def path_with(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Point PATH at a directory that holds only the stub under test."""
    probe.pwsh_skip_reason.cache_clear()
    monkeypatch.setattr(probe, "_ON_CI", False)
    monkeypatch.setenv("PATH", str(tmp_path))
    yield tmp_path
    probe.pwsh_skip_reason.cache_clear()


def test_absent_launcher_skips_as_not_installed(path_with: Path) -> None:
    assert probe.pwsh_skip_reason() == "pwsh not installed"


def test_launcher_that_cannot_start_skips_with_its_own_message(path_with: Path) -> None:
    _stub_pwsh(
        path_with, "echo 'snap-confine is packaged without necessary permissions' >&2; exit 1"
    )

    reason = probe.pwsh_skip_reason()

    assert reason is not None
    assert "snap-confine is packaged without necessary permissions" in reason
    assert "issue #7215" in reason


@pytest.mark.parametrize(
    ("message", "exit_code"),
    [
        ("You must install or update .NET to run this application.", 150),
        ("You must install .NET to run this application.", 131),
    ],
)
def test_dotnet_shim_without_a_runtime_skips_and_names_dotnet_root(
    path_with: Path, message: str, exit_code: int
) -> None:
    _stub_pwsh(path_with, f"echo '{message}' >&2; exit {exit_code}")

    reason = probe.pwsh_skip_reason() or ""

    expect(message in reason, reason)
    expect("DOTNET_ROOT" in reason, reason)
    expect("issue #7812" in reason, reason)


def test_dotnet_skip_reason_quotes_the_host_line_and_not_earlier_output(path_with: Path) -> None:
    _stub_pwsh(
        path_with,
        "echo 'shim: preparing environment' >&2; "
        "echo 'You must install or update .NET to run this application.' >&2; exit 150",
    )

    reason = probe.pwsh_skip_reason() or ""

    expect("You must install or update .NET to run this application." in reason, reason)
    expect("preparing environment" not in reason, reason)


@pytest.mark.parametrize(
    "body",
    [
        "echo 'Write-Error: docs say You must install .NET first' >&2; exit 1",
        "echo 'You must install .NET to run this application.' >&2; exit 0",
    ],
    ids=["quoted-mid-line", "exit-zero"],
)
def test_the_dotnet_text_without_a_host_fault_runs_the_test(path_with: Path, body: str) -> None:
    _stub_pwsh(path_with, body)

    expect_equal(probe.pwsh_skip_reason(), None)


def test_ci_never_skips_the_dotnet_shim_fault(
    path_with: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(probe, "_ON_CI", True)
    _stub_pwsh(path_with, "echo 'You must install or update .NET' >&2; exit 150")

    expect_equal(probe.pwsh_skip_reason(), None)


def test_exit_150_without_the_host_message_runs_the_test(path_with: Path) -> None:
    _stub_pwsh(path_with, "echo 'some other failure' >&2; exit 150")

    expect_equal(probe.pwsh_skip_reason(), None)


def test_launcher_that_starts_runs_the_test(path_with: Path) -> None:
    _stub_pwsh(path_with, "echo pwsh-probe-ok")

    assert probe.pwsh_skip_reason() is None


def test_launcher_that_starts_and_rejects_the_probe_runs_the_test(path_with: Path) -> None:
    _stub_pwsh(path_with, "echo 'Unknown parameter: -NonInteractive' >&2; exit 64")

    assert probe.pwsh_skip_reason() is None


def test_launcher_that_exits_zero_without_the_marker_runs_the_test(path_with: Path) -> None:
    _stub_pwsh(path_with, "exit 0")

    assert probe.pwsh_skip_reason() is None


def test_ci_never_skips_a_present_launcher(
    path_with: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(probe, "_ON_CI", True)
    _stub_pwsh(path_with, "exit 1")

    assert probe.pwsh_skip_reason() is None


def test_require_working_pwsh_skips_through_pytest(path_with: Path) -> None:
    _stub_pwsh(
        path_with, "echo 'snap-confine is packaged without necessary permissions' >&2; exit 1"
    )

    with pytest.raises(pytest.skip.Exception):
        probe.require_working_pwsh()
