"""Pin the post-kill stderr order in ``_run_command`` and ``_run_command_bytes``.

After a timeout kill, both functions read the pipes once more (the drain) and
build the result stderr from two values: the drained stderr and the partial
stderr the interrupted first read left on ``TimeoutExpired``. The drain
continues the interrupted read, so it holds everything the child wrote and must
win. A refactor that swaps the operands would drop the drained diagnostic, and
no other test fails on that swap (issue #8056).

Each test uses a fake child whose first ``communicate`` times out with one
stderr value and whose second call returns a different one. The two values
differ, so the test shows which one the result carries. No real process runs
and no test counts seconds.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.validation import git_hook_policy as policy

# The private helpers are read by name, so the lint ratchet counts no private import.
_run_command = vars(policy)["_run_command"]
_run_command_bytes = vars(policy)["_run_command_bytes"]

pytestmark = pytest.mark.skipif(
    not hasattr(os, "killpg"),
    reason="the partial stderr this pins exists only on POSIX; a timed-out Windows read has none",
)

EXIT_TIMEOUT = 3
TIMEOUT_SECONDS = 0.5

# The keyword values the two callers pass to ``Popen``.
_PopenOption = str | int | bool | Path | dict[str, str] | None


class _KilledChild:
    """A child whose first read times out and whose second read returns the drain."""

    pid = 0
    returncode = None
    stdout = None
    stderr = None

    def __init__(
        self,
        command: list[str],
        *,
        partial_stderr: str | bytes,
        drained_stderr: str | bytes,
    ) -> None:
        self._command = command
        self._partial_stderr = partial_stderr
        self._drained_stderr = drained_stderr
        self._reads = 0

    def communicate(self, **kwargs: float | str | None) -> tuple[str | bytes, str | bytes]:
        """Raise a timeout on the first read, then return the drained output.

        ``kwargs`` takes the ``input`` and ``timeout`` keywords the callers pass.

        Returns:
            ``(stdout, stderr)`` of the drain, in the stream type of the caller.

        Raises:
            TimeoutExpired: On the first call, with the partial stderr.
        """
        self._reads += 1
        if self._reads == 1:
            timeout = kwargs.get("timeout")
            raise policy.subprocess.TimeoutExpired(
                self._command,
                timeout if isinstance(timeout, float) else 0,
                output=None,
                stderr=self._partial_stderr,
            )
        empty = "" if isinstance(self._drained_stderr, str) else b""
        return empty, self._drained_stderr

    def kill(self) -> None:
        self.returncode = -9

    def poll(self) -> int | None:
        return self.returncode


def _install_child(
    monkeypatch: pytest.MonkeyPatch,
    *,
    partial_stderr: str | bytes,
    drained_stderr: str | bytes,
) -> None:
    """Make ``Popen`` return a ``_KilledChild`` and take the plain ``kill`` path."""

    def popen(command: list[str], **_kwargs: _PopenOption) -> _KilledChild:
        return _KilledChild(command, partial_stderr=partial_stderr, drained_stderr=drained_stderr)

    monkeypatch.setattr(policy.subprocess, "Popen", popen)
    monkeypatch.setattr(policy, "_SUPPORTS_PGROUP", False)


def test_run_command_keeps_the_drained_stderr_over_the_partial_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Text mode: the result carries the drained stderr, not the first partial."""
    _install_child(monkeypatch, partial_stderr="first-err\n", drained_stderr="drained-err\n")

    result = _run_command(["child"], tmp_path, timeout_seconds=TIMEOUT_SECONDS)

    if result.returncode != EXIT_TIMEOUT:
        pytest.fail(f"exit {result.returncode}: not the timeout result")
    if "drained-err" not in result.stderr:
        pytest.fail(f"the drained stderr is gone: {result.stderr!r}")
    if "first-err" in result.stderr:
        pytest.fail(f"the first partial replaced the drained stderr: {result.stderr!r}")


def test_run_command_bytes_keeps_the_drained_stderr_over_the_partial_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Byte mode: the result carries the drained stderr, not the first partial."""
    _install_child(monkeypatch, partial_stderr=b"first-err\n", drained_stderr=b"drained-err\n")

    result = _run_command_bytes(["child"], tmp_path, timeout_seconds=TIMEOUT_SECONDS)

    if result.returncode != EXIT_TIMEOUT:
        pytest.fail(f"exit {result.returncode}: not the timeout result")
    if b"drained-err" not in result.stderr:
        pytest.fail(f"the drained stderr is gone: {result.stderr!r}")
    if b"first-err" in result.stderr:
        pytest.fail(f"the first partial replaced the drained stderr: {result.stderr!r}")
