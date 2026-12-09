"""Pin which stderr the hook command runners keep after a timeout."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest import mock

import pytest

from scripts.validation import git_hook_policy as policy

if TYPE_CHECKING:
    from pathlib import Path

EXIT_TIMEOUT = 3


@pytest.mark.parametrize(
    ("runner_name", "drained_streams", "expected_stderr"),
    [
        pytest.param("_run_command", ("", "early\nlate\n"), "early\nlate", id="text-drain"),
        pytest.param("_run_command", ("", ""), "early", id="text-fallback"),
        pytest.param(
            "_run_command_bytes", (b"", b"early\nlate\n"), b"early\nlate", id="bytes-drain"
        ),
        pytest.param("_run_command_bytes", (b"", b""), b"early", id="bytes-fallback"),
    ],
)
def test_timeout_stderr_prefers_the_drain(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    runner_name: str,
    drained_streams: tuple[str, str] | tuple[bytes, bytes],
    expected_stderr: str | bytes,
) -> None:
    command = ["test-command"]
    proc = mock.Mock()
    # TimeoutExpired carries bytes even when Popen runs in text mode.
    proc.communicate.side_effect = [
        policy.subprocess.TimeoutExpired(command, timeout=0.5, stderr=b"early\n"),
        drained_streams,
    ]
    monkeypatch.setattr(policy.subprocess, "Popen", mock.Mock(return_value=proc))
    monkeypatch.setattr(policy, "_killpg_safe", mock.Mock())

    result = vars(policy)[runner_name](command, tmp_path, timeout_seconds=0.5)

    if result.returncode != EXIT_TIMEOUT:
        pytest.fail(f"expected a timeout, got exit {result.returncode}")
    stderr_lines = result.stderr.splitlines()
    marker = (
        policy.TIMEOUT_MARKER.encode()
        if isinstance(expected_stderr, bytes)
        else policy.TIMEOUT_MARKER
    )
    if not stderr_lines or marker not in stderr_lines[-1]:
        pytest.fail(f"missing timeout diagnostic in {result.stderr!r}")
    if stderr_lines[:-1] != expected_stderr.splitlines():
        pytest.fail(f"expected {expected_stderr!r} before the diagnostic, got {result.stderr!r}")
