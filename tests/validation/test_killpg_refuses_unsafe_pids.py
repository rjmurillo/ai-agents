"""Group-kill sites in ``scripts/validation`` refuse a pid or pgid that is not an int above 1.

``kill(-1, SIGKILL)`` ends every process the user owns (issue #7907). Each test
replaces ``os.killpg``, ``os.kill`` and ``os.getpgid`` with recorders, so no real
signal function runs on a pid or group the test did not create.
"""

from __future__ import annotations

import contextlib
import signal
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

_VALIDATION_DIR = Path(__file__).resolve().parents[2] / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))

import check_plugin_scanner_score as scanner
import run_workflow_local_test as workflow

from scripts.validation import pre_pr_pool_children, subprocess_runner
from tests.lib.expectations import expect_equal

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="process groups are POSIX only")

UNSAFE = [1, 0, -1, mock.MagicMock(), True]


def _record(monkeypatch, module) -> list[tuple]:
    calls: list[tuple] = []
    monkeypatch.setattr(module.os, "killpg", lambda *a: calls.append(("killpg", *a)))
    monkeypatch.setattr(module.os, "kill", lambda *a: calls.append(("kill", *a)))
    monkeypatch.setattr(module.os, "getpgid", lambda pid: pid)
    return calls


@pytest.mark.parametrize("module", [subprocess_runner, workflow])
@pytest.mark.parametrize("pgid", UNSAFE)
def test_signal_group_refuses_an_unsafe_group(monkeypatch, module, pgid):
    calls = _record(monkeypatch, module)
    module._signal_group(pgid, signal.SIGKILL)
    assert calls == []


@pytest.mark.parametrize("module", [subprocess_runner, workflow])
def test_signal_group_still_signals_a_real_group(monkeypatch, module):
    calls = _record(monkeypatch, module)
    module._signal_group(424242, signal.SIGKILL)
    assert calls == [("killpg", 424242, signal.SIGKILL)]


@pytest.mark.parametrize("pid", UNSAFE)
def test_scanner_timeout_never_group_kills_an_unsafe_pid(monkeypatch, tmp_path, pid):
    calls = _record(monkeypatch, scanner)
    killed: list[bool] = []
    proc = mock.MagicMock()
    proc.pid = pid
    proc.communicate.side_effect = [
        subprocess.TimeoutExpired("x", 1),
        subprocess.TimeoutExpired("x", 1),
        (b"", b""),
        (b"", b""),
    ]
    proc.kill.side_effect = lambda: killed.append(True)
    proc.__enter__.return_value = proc
    monkeypatch.setattr(scanner.subprocess, "Popen", lambda *a, **k: proc)
    with contextlib.suppress(Exception):
        scanner._run(["x"], tmp_path, 1)
    assert calls == []
    assert killed == [True]


def test_scanner_timeout_group_kills_a_real_pid(monkeypatch, tmp_path):
    calls = _record(monkeypatch, scanner)
    proc = mock.MagicMock()
    proc.pid = 424242
    proc.communicate.side_effect = [subprocess.TimeoutExpired("x", 1), (b"", b"")]
    proc.__enter__.return_value = proc
    monkeypatch.setattr(scanner.subprocess, "Popen", lambda *a, **k: proc)
    with contextlib.suppress(Exception):
        scanner._run(["x"], tmp_path, 1)
    assert calls == [("killpg", 424242, signal.SIGKILL)]


@pytest.mark.parametrize("pid", UNSAFE)
def test_the_pool_child_signal_refuses_an_unsafe_pid(monkeypatch, pid):
    calls = _record(monkeypatch, pre_pr_pool_children)
    pre_pr_pool_children.signal_child(pid, signal.SIGKILL)
    expect_equal(calls, [])


def test_the_pool_child_signal_still_signals_a_real_session(monkeypatch):
    calls = _record(monkeypatch, pre_pr_pool_children)
    pre_pr_pool_children.signal_child(424242, signal.SIGKILL)
    expect_equal(calls, [("killpg", 424242, signal.SIGKILL)])
