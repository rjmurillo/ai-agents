"""Helpers shared by the ``test_pre_pr_jobs_fetch_turn*.py`` files.

The lock behind the base-ref fetch is an ``fcntl.flock``. This module takes
``fcntl`` with ``pytest.importorskip``, so a test file that imports it skips on
a platform without that module.

``cache`` is an autouse fixture. A test file binds it to its own name, so
pytest finds it there.

``refresh_remote_base`` is the fetch that takes the lock. ``checks_common``
keeps it private, and these tests call it directly.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

fcntl = pytest.importorskip("fcntl", reason="the lock is an fcntl.flock")

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))

import checks_common

if TYPE_CHECKING:
    from collections.abc import Callable

# Read by name, once, as ``tests/run_with_receipt_helpers.py`` reads a private
# name of its module. The object is the one of the bare module (issue #2223).
refresh_remote_base: Callable[[str, Path], str | None] = vars(checks_common)["_refresh_remote_base"]


@pytest.fixture(autouse=True)
def cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Keep lock files out of the user's cache directory; start with no lock factory.

    Returns:
        The temporary cache directory for this test.
    """
    directory = tmp_path / "cache"
    monkeypatch.setenv("XDG_CACHE_HOME", str(directory))
    monkeypatch.setattr(checks_common, "fetch_lock", None)
    # Under CI the function returns before the fetch.
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    return directory


def is_held(path: Path) -> bool:
    """True when another open file holds the lock on ``path``.

    Returns:
        True if a nonblocking acquisition failed because the lock was held.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(descriptor)
    return False
