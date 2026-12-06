"""The whole-tree collect-only subprocesses skip assertion rewriting (issue #8038).

Since #8017 a split leg imports only its own modules, so it writes pytest's
rewritten-assertion bytecode for about one sixth of the pool. The two tests that
collect the whole tree in a child process then start cold. Measured 2026-12-06 on
85,381 node IDs: 81.6 s cold with rewriting, 36.5 s cold with ``--assert=plain``,
and the same node IDs either way. A collect-only run never evaluates an assert, so
rewriting buys it nothing.

These tests run no child process. They read the command each helper builds, with
``subprocess.run`` replaced by a function that returns a real ``CompletedProcess``.
"""

from __future__ import annotations

import subprocess

import pytest

from tests.ci import pytest_split_collect_helpers as helpers
from tests.ci import test_run_pytest_windows as windows

NODE_ID = "tests/test_sample.py::test_one"


class _Recorder:
    """A stand-in for ``subprocess.run`` that records its command."""

    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def __call__(self, command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        self.commands.append(command)
        return subprocess.CompletedProcess(command, 0, stdout=f"{NODE_ID}\n", stderr="")


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> _Recorder:
    fake = _Recorder()
    monkeypatch.setattr(subprocess, "run", fake)
    return fake


def test_split_helper_collects_without_assertion_rewriting(recorder: _Recorder) -> None:
    node_ids, returncode, _ = helpers.collect_with_code(["tests/"])

    assert node_ids == [NODE_ID]
    assert returncode == 0
    (command,) = recorder.commands
    assert "--collect-only" in command
    assert "--assert=plain" in command


def test_windows_gate_collects_without_assertion_rewriting(recorder: _Recorder) -> None:
    assert windows._collect([]) == {NODE_ID}

    (command,) = recorder.commands
    assert "--collect-only" in command
    assert "--assert=plain" in command
    assert command.index("--assert=plain") < command.index(windows._rpw.MARKER)


def test_windows_gate_keeps_the_marker_expression(recorder: _Recorder) -> None:
    windows._collect(["tests/ci/test_x.py"])

    (command,) = recorder.commands
    assert command[command.index(windows._rpw.MARKER) - 1] == "-m"
    assert command[-1] == "tests/ci/test_x.py"
