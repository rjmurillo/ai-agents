"""A worker gives the pytest runs of its gates a temp root of its own.

With no root of its own, each pytest run of one user works in
``pytest-of-<user>`` in the temp directory, and two runs at the same time can
end one of them with ``FileNotFoundError`` on the ``pytest-current`` link
there (``pre_pr_pool_stop.own_pytest_root``). Two workers can run two gates
that start pytest at the same time.

Coverage:

- positive: a gate that starts pytest in a worker passes and leaves no
  ``pytest-of-<user>`` directory in the temp directory; a worker start with a
  pool directory names a root in it that holds the worker's pid.
- negative: the same gate in the caller makes that directory, which is the
  control for the check above.
- edge: a worker start with no pool directory leaves the variable alone.
"""

from __future__ import annotations

import argparse
import os
from operator import is_
from typing import TYPE_CHECKING

import pytest

from scripts.validation import pre_pr_pool, pre_pr_pool_stop
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates
from tests.validation.pre_pr_pool_helpers import POOL_STARTS

if TYPE_CHECKING:
    from pathlib import Path

_WORKERS = pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
_BEFORE = "the value before the worker start"


def _never_inline() -> bool:
    pytest.fail("The pool must run this gate in a worker")


def _a_suite(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> argparse.Namespace:
    """Make one test that asks for ``tmp_path`` and set the temp directory.

    Returns:
        Gate arguments that point to the new suite.
    """
    for name in ("suite", "temp"):
        (tmp_path / name).mkdir()
    test = "def test_one(tmp_path):\n    assert tmp_path.is_dir()\n"
    (tmp_path / "suite" / "test_one.py").write_text(test, encoding="utf-8")
    for variable in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(variable, str(tmp_path / "temp"))
    monkeypatch.delenv(pre_pr_pool_stop.PYTEST_ROOT_ENV, raising=False)
    return argparse.Namespace(quick=False, pytest_dir=str(tmp_path / "suite"))


def _shared_roots(tmp_path: Path) -> list[str]:
    return sorted(path.name for path in (tmp_path / "temp").glob("pytest-of-*"))


@_WORKERS
def test_a_gate_that_starts_pytest_in_a_worker_leaves_no_shared_temp_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _a_suite(tmp_path, monkeypatch)

    with pre_pr_pool.open_gate_pool(gates.REGISTRY, tmp_path, args, 2) as opened:
        if opened is None:
            pytest.fail("Expected a worker pool")
        passed = opened.submit(gates.STARTS_PYTEST, _never_inline)()

    expect(is_(passed, True), "The gate that starts pytest did not pass")
    expect_equal(_shared_roots(tmp_path), [])


def test_the_same_gate_in_the_caller_makes_the_shared_temp_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _a_suite(tmp_path, monkeypatch)

    passed = gates.GATES[gates.STARTS_PYTEST].run(tmp_path, args)

    expect(is_(passed, True), "The gate that starts pytest did not pass")
    expect_equal(len(_shared_roots(tmp_path)), 1)


def test_a_worker_start_names_a_root_of_its_own_in_the_pool_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # ``start_worker`` sets both variables and ``renamed``; the fixture puts the old values back.
    monkeypatch.setenv("SKIP_AUTOFIX", "1")
    monkeypatch.setenv(pre_pr_pool_stop.PYTEST_ROOT_ENV, _BEFORE)
    monkeypatch.setattr(vars(pre_pr_pool_stop)["_stop"], "renamed", None)

    pre_pr_pool_stop.start_worker(None, (), tmp_path)

    root = tmp_path / f"pytest-{os.getpid()}"
    expect_equal(os.environ[pre_pr_pool_stop.PYTEST_ROOT_ENV], str(root))
    expect(root.is_dir(), "The worker did not make its pytest root")


def test_a_worker_start_with_no_pool_directory_leaves_the_variable_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SKIP_AUTOFIX", "1")
    monkeypatch.setenv(pre_pr_pool_stop.PYTEST_ROOT_ENV, _BEFORE)

    pre_pr_pool_stop.start_worker(None, ())

    expect_equal(os.environ[pre_pr_pool_stop.PYTEST_ROOT_ENV], _BEFORE)
