"""Cost check for the shim timeout in .claude/lib/hook_dispatch_timeout.py (issue #8031).

A wall clock on a real hung shim used to hold one fact: the dispatcher gives the shim timeout to
the child process, so a hung shim ends at its bound. A fake subprocess.run holds it now. It records
the timeout it receives and spawns nothing, so a loaded runner cannot change the answer. The
negative control runs the same check on a copy of run_timed_shim that drops the timeout.
"""

from __future__ import annotations

import re
from types import FunctionType, SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.require_support import require
from tests.step_mutants import mutant_of
from tests.test_hook_dispatch import hook_dispatch

# The import above puts .claude/lib on sys.path, as hook_dispatch.py does for its own imports.
import hook_dispatch_timeout  # isort: skip
from hook_dispatch_timeout import run_timed_shim  # isort: skip

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

_SHIM = "shim.py"
_TIMEOUT = 0.1
_KEYWORDS = {"input", "stdout", "stderr", "check", "timeout"}
_ENTRY_POINTS = [
    pytest.param(hook_dispatch.run_dispatch, id="run_dispatch"),
    pytest.param(hook_dispatch.run_permission_dispatch, id="run_permission_dispatch"),
]


def _assert_the_timeout_reaches_the_child(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    entry_point: Callable[..., int],
    run_timed: FunctionType,
) -> None:
    """Dispatch one timed shim through ``entry_point`` and read the timeout the child gets."""
    (tmp_path / _SHIM).write_text("pass\n", encoding="utf-8")
    seen: list[bytes | float | None] = []

    def fake_run(argv: list[str], **kwargs: bytes | float | None) -> SimpleNamespace:
        require(
            set(kwargs) == _KEYWORDS,
            f"subprocess.run({argv[-1]}) got the keywords {sorted(kwargs)}, "
            f"the shim launcher passes {sorted(_KEYWORDS)}",
        )
        seen.append(kwargs["timeout"])
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    monkeypatch.setattr("subprocess.run", fake_run)
    monkeypatch.setattr(hook_dispatch, "_run_timed_shim", run_timed)

    entry_point(tmp_path, [_SHIM], b"{}", {_SHIM: _TIMEOUT})

    require(seen == [_TIMEOUT], f"the child must get a {_TIMEOUT}s shim timeout, it got {seen}")


@pytest.mark.parametrize("entry_point", _ENTRY_POINTS)
def test_the_shim_timeout_reaches_the_child_process(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, entry_point: Callable[..., int]
) -> None:
    _assert_the_timeout_reaches_the_child(monkeypatch, tmp_path, entry_point, run_timed_shim)


@pytest.mark.parametrize("entry_point", _ENTRY_POINTS)
def test_the_timeout_check_fails_when_the_child_gets_no_timeout(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, entry_point: Callable[..., int]
) -> None:
    """Negative control: the same check on a launcher that runs the child without a bound."""
    unbounded = mutant_of(
        hook_dispatch_timeout,
        "run_timed_shim",
        "timeout=timeout_sec,",
        "timeout=None,",
    )
    if not isinstance(unbounded, FunctionType):
        pytest.fail("the changed run_timed_shim is not a function")
    reported = f"the child must get a {_TIMEOUT}s shim timeout, it got [None]"

    with pytest.raises(AssertionError, match=re.escape(reported)):
        _assert_the_timeout_reaches_the_child(monkeypatch, tmp_path, entry_point, unbounded)
