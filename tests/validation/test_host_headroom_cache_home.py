"""``host_headroom.cache_home``: one rule for this project's directory in the user's cache.

The heavy-stage slots and the base-fetch locks both sit under it.

Coverage:

- positive: ``XDG_CACHE_HOME`` names the cache root when it is set; the slots
  and a clone's fetch lock sit under the same directory.
- negative: an empty ``XDG_CACHE_HOME`` is not a cache root.
- edge: with no ``XDG_CACHE_HOME`` the root is ``HOME/.cache``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.validation import base_fetch_lock, host_headroom
from tests.lib.expectations import expect_equal


@pytest.mark.parametrize(
    ("environ", "home"),
    [
        ({"XDG_CACHE_HOME": "/cache", "HOME": "/home/u"}, "/cache/ai-agents"),
        ({"HOME": "/home/u"}, "/home/u/.cache/ai-agents"),
        ({"XDG_CACHE_HOME": "", "HOME": "/home/u"}, "/home/u/.cache/ai-agents"),
    ],
)
def test_the_cache_home_follows_the_cache_root(environ: dict[str, str], home: str) -> None:
    expect_equal(host_headroom.cache_home(environ), Path(home))


def test_the_slots_and_the_fetch_locks_share_the_cache_home(tmp_path: Path) -> None:
    environ = {"XDG_CACHE_HOME": str(tmp_path / "cache")}
    home = host_headroom.cache_home(environ)

    expect_equal(host_headroom.read_settings(environ).slot_dir.parent, home)
    expect_equal(base_fetch_lock.lock_path(tmp_path, environ).parent.parent, home)
