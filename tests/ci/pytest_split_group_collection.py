"""Collect the pool and every split group with the real plugin (issues #6239, #6892).

Not named `test_*.py`, so pytest never collects it. Real legs each get the same
restored map, but a test that collected each group with that leg's own
``--durations-path`` read different files in CI, where only the current leg's
copy exists: group 1 split by timings and groups 2 to 4 split evenly, so the
union missed and doubled tests (PR #6261). Here every group reads one fixture
map, so the result does not depend on whether a cache was restored.

The plugin skips another leg's test files before import, so each group's
collection reads only its share, and the groups run as parallel child
processes. The checks therefore exercise the real ``pytest_ignore_collect``
path that CI runs, not a model of it.
"""

from __future__ import annotations

import json
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.ci import run_pytest_partition as runner
from tests.ci.pytest_split_collect_helpers import collect, pool_args


def _write_fixture_durations(pool: list[str], path: Path) -> None:
    """Deterministic timings for two thirds of the pool; the rest take the unknown path."""
    durations = {
        node_id: (zlib.crc32(node_id.encode()) % 900) / 10 + 0.1
        for index, node_id in enumerate(pool)
        if index % 3
    }
    path.write_text(json.dumps(durations), encoding="utf-8")


def collect_groups(durations_path: Path) -> dict[str, list[str]]:
    """The pool's node IDs, and each split group's, all split by one fixture map.

    Returns:
        ``pool`` and one entry per split group name, each a list of node IDs.
    """
    pool = collect(pool_args())
    _write_fixture_durations(pool, durations_path)
    with ThreadPoolExecutor(max_workers=runner.SPLIT_COUNT) as executor:
        results = executor.map(
            lambda group: collect([*runner.split_flags(group, str(durations_path)), *pool_args()]),
            range(1, runner.SPLIT_COUNT + 1),
        )
        groups = dict(zip(runner.split_names(), results, strict=True))
    return {"pool": pool, **groups}
