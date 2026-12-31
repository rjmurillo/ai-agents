"""collect_groups collects the pool once, then each split group (issues #6892, #6846).

The pool test timed out at 300s on a loaded CI runner when every group collected
the whole pool. A group now collects only its own modules, because the plugin
skips other legs' test files before import. `collect_groups` therefore runs one
pool collection plus one real collection per group. These tests replace the child
process with a fake that honours `--module-group` by routing each module through
the plugin's `leg_of`, so they pin the call shape and the split contract without
paying for a collection.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from scripts.ci import pytest_module_split as module_split
from scripts.ci import run_pytest_partition as runner
from tests.ci import pytest_split_group_collection as group_collection

_FAILURE = "collection failed"


def _pool(modules: int, tests_per_module: int) -> list[str]:
    return [
        f"tests/mod_{module:02d}.py::test_{test}"
        for module in range(modules)
        for test in range(tests_per_module)
    ]


def _flag_value(args: list[str], flag: str) -> str:
    return args[args.index(flag) + 1]


def _leg_selection(pool: list[str], durations: dict[str, float], group: int) -> list[str]:
    """What leg ``group`` of the real plugin keeps, with every module treated as present."""
    costs = module_split.recorded_module_costs(durations)
    homes = module_split.assign_modules(costs, runner.SPLIT_COUNT)
    return [
        node_id
        for node_id in pool
        if module_split.leg_of(module_split.module_of(node_id), homes, runner.SPLIT_COUNT)
        == group - 1
    ]


class _FakeCollect:
    """Stands in for the child-process collection and records each call.

    A call without ``--module-group`` returns the whole pool. A call with it reads
    the durations file named by ``--durations-path`` and returns that leg's share.
    """

    def __init__(self, pool: list[str]) -> None:
        self.pool = pool
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> list[str]:
        self.calls.append(args)
        if "--module-group" not in args:
            return list(self.pool)
        group = int(_flag_value(args, "--module-group"))
        durations = json.loads(Path(_flag_value(args, "--durations-path")).read_text("utf-8"))
        return _leg_selection(self.pool, durations, group)


@pytest.fixture
def fake_collect(monkeypatch: pytest.MonkeyPatch) -> _FakeCollect:
    fake = _FakeCollect(_pool(modules=23, tests_per_module=4))
    monkeypatch.setattr(group_collection, "collect", fake)
    return fake


def _group_of(collected: dict[str, list[str]]) -> dict[str, list[str]]:
    return {name: collected[name] for name in runner.split_names()}


def test_collects_the_pool_once_then_each_group_once(
    fake_collect: _FakeCollect, tmp_path: Path
) -> None:
    group_collection.collect_groups(tmp_path / "durations.json")
    pool_calls = [call for call in fake_collect.calls if "--module-group" not in call]
    groups = Counter(
        _flag_value(call, "--module-group")
        for call in fake_collect.calls
        if "--module-group" in call
    )
    every_group = Counter(str(group) for group in range(1, runner.SPLIT_COUNT + 1))
    assert (pool_calls, groups) == ([group_collection.pool_args()], every_group)


def test_every_split_group_is_returned_beside_the_pool(
    fake_collect: _FakeCollect, tmp_path: Path
) -> None:
    collected = group_collection.collect_groups(tmp_path / "durations.json")
    assert list(collected) == ["pool", *runner.split_names()]
    assert collected["pool"] == fake_collect.pool


def test_the_groups_cover_the_pool_exactly_once(fake_collect: _FakeCollect, tmp_path: Path) -> None:
    collected = group_collection.collect_groups(tmp_path / "durations.json")
    union = [node_id for name in runner.split_names() for node_id in collected[name]]
    assert Counter(union) == Counter(fake_collect.pool)


def test_no_module_spans_two_groups(fake_collect: _FakeCollect, tmp_path: Path) -> None:
    collected = group_collection.collect_groups(tmp_path / "durations.json")
    homes: dict[str, set[str]] = {}
    for name in runner.split_names():
        for node_id in collected[name]:
            homes.setdefault(module_split.module_of(node_id), set()).add(name)
    assert {module for module, groups in homes.items() if len(groups) > 1} == set()


def test_the_fixture_map_times_two_thirds_of_the_pool(
    fake_collect: _FakeCollect, tmp_path: Path
) -> None:
    path = tmp_path / "durations.json"
    group_collection.collect_groups(path)
    recorded = json.loads(path.read_text(encoding="utf-8"))
    assert set(recorded) < set(fake_collect.pool)
    assert len(recorded) == sum(1 for index in range(len(fake_collect.pool)) if index % 3)


def test_split_n_is_leg_n_of_the_split_read_from_the_fixture_map(
    fake_collect: _FakeCollect, tmp_path: Path
) -> None:
    path = tmp_path / "durations.json"
    collected = group_collection.collect_groups(path)
    durations = json.loads(path.read_text(encoding="utf-8"))
    expected = {
        name: _leg_selection(fake_collect.pool, durations, group)
        for group, name in enumerate(runner.split_names(), start=1)
    }
    assert _group_of(collected) == expected


def test_the_fixture_map_changes_the_split(fake_collect: _FakeCollect, tmp_path: Path) -> None:
    """Guards the test above: with no timings the legs differ, so a dropped map is caught."""
    collected = group_collection.collect_groups(tmp_path / "durations.json")
    unrecorded = {
        name: _leg_selection(fake_collect.pool, {}, group)
        for group, name in enumerate(runner.split_names(), start=1)
    }
    assert _group_of(collected) != unrecorded


def test_a_single_module_pool_fills_one_group_and_leaves_the_rest_empty(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _FakeCollect(_pool(modules=1, tests_per_module=6))
    monkeypatch.setattr(group_collection, "collect", fake)
    collected = group_collection.collect_groups(tmp_path / "durations.json")
    sizes = sorted(len(collected[name]) for name in runner.split_names())
    assert sizes == [*[0] * (runner.SPLIT_COUNT - 1), 6]


def test_an_empty_pool_gives_empty_groups(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(group_collection, "collect", _FakeCollect([]))
    collected = group_collection.collect_groups(tmp_path / "durations.json")
    assert collected == {"pool": [], **{name: [] for name in runner.split_names()}}


def test_a_collection_failure_propagates_instead_of_yielding_empty_groups(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def failing(args: list[str]) -> list[str]:
        raise AssertionError(_FAILURE)

    monkeypatch.setattr(group_collection, "collect", failing)
    with pytest.raises(AssertionError, match=_FAILURE):
        group_collection.collect_groups(tmp_path / "durations.json")


def test_a_group_collection_failure_propagates(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pool = _pool(modules=3, tests_per_module=1)

    def failing_group(args: list[str]) -> list[str]:
        if "--module-group" in args:
            raise AssertionError(_FAILURE)
        return pool

    monkeypatch.setattr(group_collection, "collect", failing_group)
    with pytest.raises(AssertionError, match=_FAILURE):
        group_collection.collect_groups(tmp_path / "durations.json")
