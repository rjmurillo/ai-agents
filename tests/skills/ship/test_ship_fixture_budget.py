"""Ship tests need a new call budget even after the cached module expires."""

from __future__ import annotations

import sys

import pytest

from tests.require_support import require_equal as verify_equal
from tests.skills.ship.ship_helpers import load_scripts

common = load_scripts()[0]
_NOOP = [sys.executable, "-c", "pass"]


@pytest.fixture(scope="module", autouse=True)
def expired_cached_deadline():
    """Expire the cached module before any function-scoped fixture runs."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(common.run_budget, "_deadline", 0.0)
        yield


def test_module_level_common_gets_a_fresh_budget():
    verify_equal(common.run(_NOOP).returncode, 0)


def test_scripts_fixture_gets_a_fresh_budget(scripts):
    verify_equal(scripts[0].run(_NOOP).returncode, 0)
