"""The ruff ratchet ``Popen`` stand-ins have no process, so nothing may signal them."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable

import pytest

from scripts.validation import subprocess_runner
from tests.ci.ruff_ratchet_test_helpers import (
    _HungPopen,
    _install_hung_popen,
    _MissingModulePopen,
    _NoProcessChild,
)
from tests.validation.subprocess_runner_helpers import POSIX_ONLY

_REFUSAL = "nothing may signal it"


class _FailedCommunicateChild(_NoProcessChild):
    """A stand-in whose ``communicate`` fails, which sends the runner to its stop path."""

    returncode = None

    def communicate(self, timeout: float | None = None) -> tuple[str, str]:
        raise RuntimeError("communicate failed")


def _record_kernel_calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[object, ...]]:
    """Replace the three calls that take a pid, so a regression records and sends no signal.

    ``getpgid`` answers as the host does for a group leader: the pid is its own
    group. A stand-in that gives pid 1 again then records ``killpg`` on group 1.
    """
    calls: list[tuple[object, ...]] = []

    def recorder(name: str) -> Callable[..., object]:
        def call(target: object, *args: object) -> object:
            calls.append((name, target, *args))
            return target if name == "getpgid" else None

        return call

    for name in ("kill", "killpg", "getpgid"):
        monkeypatch.setattr(os, name, recorder(name))
    return calls


@pytest.mark.parametrize(
    "child",
    [_NoProcessChild(), _HungPopen(b"", b""), _MissingModulePopen(), _FailedCommunicateChild()],
    ids=lambda child: type(child).__name__,
)
def test_the_stand_in_gives_no_pid(child: _NoProcessChild) -> None:
    with pytest.raises(AssertionError, match=_REFUSAL) as refusal:
        _ = child.pid

    assert type(child).__name__ in str(refusal.value)


class _PidMixin:
    pid = 1


class _PlainMixin:
    label = "no pid here"


@pytest.mark.parametrize(
    ("bases", "body"),
    [
        ((_NoProcessChild,), {"pid": 1}),
        ((_HungPopen,), {"pid": 1}),
        ((_PidMixin, _NoProcessChild), {}),
    ],
    ids=["class body", "body of a grandchild", "mixin ahead of the base"],
)
def test_a_subclass_cannot_bring_a_pid_back(
    bases: tuple[type, ...], body: dict[str, object]
) -> None:
    """Negative: a class-level ``pid`` would hide the refusal, so the class itself is refused."""
    with pytest.raises(TypeError, match="_WithPid must not define or inherit pid"):
        type("_WithPid", bases, body)


def test_a_mixin_without_a_pid_is_accepted() -> None:
    """Edge: the class guard refuses a pid, not a second base."""
    child = type("_Mixed", (_PlainMixin, _NoProcessChild), {})()

    with pytest.raises(AssertionError, match=_REFUSAL):
        _ = child.pid


@POSIX_ONLY
def test_a_failed_communicate_cannot_signal_the_stand_in_child(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative: the runner's stop path ends on the refusal, not on a signal to group 1."""
    calls = _record_kernel_calls(monkeypatch)
    child = _FailedCommunicateChild()
    monkeypatch.setattr(subprocess_runner.subprocess, "Popen", lambda *_a, **_k: child)

    with pytest.raises(AssertionError, match=_REFUSAL) as refusal:
        subprocess_runner._run_subprocess([sys.executable, "--version"])

    assert isinstance(refusal.value.__context__, RuntimeError)
    assert calls == []


@POSIX_ONLY
def test_a_timeout_without_the_stop_stub_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Edge: ``_install_hung_popen`` stubs ``_terminate``. Without that stub the test must fail."""
    real_terminate = subprocess_runner._terminate
    calls = _record_kernel_calls(monkeypatch)
    child = _install_hung_popen(monkeypatch, b"", b"")
    monkeypatch.setattr(subprocess_runner, "_terminate", real_terminate)

    with pytest.raises(AssertionError, match=_REFUSAL):
        subprocess_runner._run_subprocess([sys.executable, "--version"], timeout=1)

    assert calls == []
    assert not child.killed
