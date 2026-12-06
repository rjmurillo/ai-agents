"""Unit tests for the whole-module split plugin (issue #6846).

The end-to-end checks live beside the pool: test_pytest_split_pool.py proves the
real groups cover the pool once with no module on two legs, and
test_pytest_split_hostile_durations.py feeds the plugin hostile timings.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

if TYPE_CHECKING:
    from collections.abc import Mapping

    from _pytest.config import Config

from scripts.ci import pytest_module_split as split


class _Item:
    """The one attribute the split reads from a collected item."""

    def __init__(self, nodeid: str) -> None:
        self.nodeid = nodeid

    def __repr__(self) -> str:
        return self.nodeid


class _PluginManager:
    @staticmethod
    def get_plugin(_name: str) -> None:
        """The terminal reporter is absent."""


class _Hook:
    """Records what the plugin reports through ``config.hook.pytest_deselected``."""

    def __init__(self) -> None:
        self.deselected: list[str] = []

    def pytest_deselected(self, items: list[_Item]) -> None:
        self.deselected.extend(item.nodeid for item in items)


class _Config:
    """The lookups the plugin hooks make on a pytest config."""

    def __init__(
        self,
        splits: int | None,
        group: int | None,
        durations: Path | None = None,
        rootpath: Path | None = None,
    ) -> None:
        self._options = {
            "module_splits": splits,
            "module_group": group,
            "durations_path": str(durations or Path("/nonexistent/durations.json")),
        }
        self.stash: dict[pytest.StashKey[Mapping[str, float]], Mapping[str, float]] = {}
        self.rootpath: Path = rootpath or Path("/repo")
        self.pluginmanager: _PluginManager = _PluginManager()
        self.hook: _Hook = _Hook()

    def getoption(self, name: str) -> int | str | None:
        return self._options[name]

    @staticmethod
    def getini(_name: str) -> list[str]:
        return ["test_*.py"]


def _configure(splits: int | None, group: int | None) -> _Config:
    config = _Config(splits, group)
    split.pytest_configure(cast("Config", config))
    return config


def _items(*nodeids: str) -> list[_Item]:
    return [_Item(nodeid) for nodeid in nodeids]


@pytest.mark.parametrize(
    ("nodeid", "module"),
    [
        ("tests/a.py::test_x", "tests/a.py"),
        ("tests/a.py::TestA::test_x[p::q]", "tests/a.py"),
        ("tests/a.py", "tests/a.py"),
    ],
)
def test_module_of_takes_the_file_part_of_a_node_id(nodeid: str, module: str) -> None:
    assert split.module_of(nodeid) == module


def test_recorded_module_costs_sum_each_modules_durations_in_sorted_order() -> None:
    durations = {"tests/z.py::x": 3.0, "tests/a.py::y": 4.0, "tests/z.py::w": 2.0}

    costs = split.recorded_module_costs(durations)

    assert list(costs.items()) == [("tests/a.py", 4.0), ("tests/z.py", 5.0)]


def test_a_module_with_no_recorded_duration_takes_its_hashed_leg() -> None:
    homes = {"tests/a.py": 2}

    legs = (split.leg_of("tests/a.py", homes, 3), split.leg_of("tests/new.py", homes, 3))
    assert legs == (2, split.hashed_leg("tests/new.py", 3))


def test_hashed_legs_are_stable_and_reach_every_leg() -> None:
    modules = [f"tests/m{i}.py" for i in range(600)]

    legs = [split.hashed_leg(module, 6) for module in modules]

    assert (legs, set(legs)) == ([split.hashed_leg(m, 6) for m in modules], set(range(6)))


def test_assign_modules_puts_the_longest_modules_on_different_legs() -> None:
    costs = {"tests/a.py": 180.0, "tests/b.py": 116.0, "tests/c.py": 71.0, "tests/d.py": 5.0}

    homes = split.assign_modules(costs, 3)

    assert len({homes["tests/a.py"], homes["tests/b.py"], homes["tests/c.py"]}) == 3
    assert homes["tests/d.py"] == homes["tests/c.py"], "the small module joins the lightest leg"


def test_assign_modules_breaks_ties_by_key_order_and_lower_leg() -> None:
    costs = {"tests/a.py": 1.0, "tests/b.py": 1.0, "tests/c.py": 1.0}

    assert split.assign_modules(costs, 2) == {"tests/a.py": 0, "tests/b.py": 1, "tests/c.py": 0}


def test_assign_modules_with_more_legs_than_modules_leaves_legs_empty() -> None:
    homes = split.assign_modules({"tests/a.py": 1.0}, 3)

    assert homes == {"tests/a.py": 0}


def test_assign_modules_spreads_modules_recorded_at_zero_seconds() -> None:
    costs = {"tests/big.py": 1e9, **{f"tests/z{i}.py": 0.0 for i in range(8)}}

    homes = split.assign_modules(costs, 5)

    assert set(homes.values()) == {0, 1, 2, 3, 4}, "no leg may be left empty"


def test_assign_modules_rejects_fewer_than_one_leg() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        split.assign_modules({"tests/a.py": 1.0}, 0)


def _touch(root: Path, *modules: str) -> None:
    for module in modules:
        path = root / module
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()


def _configured(tmp_path: Path, splits: int, group: int, durations: dict[str, float]) -> _Config:
    """A configured leg; every module in ``durations`` exists under the root."""
    path = tmp_path / "durations.json"
    path.write_text(json.dumps(durations), encoding="utf-8")
    _touch(tmp_path, *split.recorded_module_costs(durations))
    config = _Config(splits, group, path, rootpath=tmp_path)
    split.pytest_configure(cast("Config", config))
    return config


def _kept_by(configs: list[_Config], path: Path) -> list[int]:
    return [
        group
        for group, config in enumerate(configs, start=1)
        if not split.pytest_ignore_collect(path, cast("Config", config))
    ]


def test_each_test_file_is_collected_by_exactly_one_leg(tmp_path: Path) -> None:
    durations = {"tests/test_a.py::1": 10.0, "tests/test_b.py::1": 6.0}
    configs = [_configured(tmp_path, 3, group, durations) for group in (1, 2, 3)]
    modules = [f"tests/test_{name}.py" for name in "abcdefgh"]
    helper = tmp_path / "tests" / "helper.py"

    counts = [len(_kept_by(configs, tmp_path / module)) for module in modules]

    # A file that is not a test module is never skipped, so every leg keeps it.
    assert (counts, _kept_by(configs, helper)) == ([1] * len(modules), [1, 2, 3])


def test_a_recorded_module_is_placed_by_the_balance_not_the_hash(tmp_path: Path) -> None:
    """test_a and test_b hash to legs 2 and 3, but the balance gives them legs 1 and 2."""
    durations = {"tests/test_a.py::1": 10.0, "tests/test_b.py::1": 6.0}
    configs = [_configured(tmp_path, 3, group, durations) for group in (1, 2, 3)]

    placed = (
        split.hashed_leg("tests/test_a.py", 3) != 0,
        split.hashed_leg("tests/test_b.py", 3) != 1,
        _kept_by(configs, tmp_path / "tests/test_a.py"),
        _kept_by(configs, tmp_path / "tests/test_b.py"),
    )

    assert placed == (True, True, [1], [2])


def test_a_recorded_module_whose_file_is_gone_takes_no_share(tmp_path: Path) -> None:
    """Counted, the 99s ghost would take leg 1 and push test_a to leg 2."""
    path = tmp_path / "durations.json"
    path.write_text(
        json.dumps({"tests/test_a.py::1": 10.0, "tests/test_gone.py::1": 99.0}), encoding="utf-8"
    )
    _touch(tmp_path, "tests/test_a.py")
    configs = [_Config(2, group, path, rootpath=tmp_path) for group in (1, 2)]
    for config in configs:
        split.pytest_configure(cast("Config", config))

    assert _kept_by(configs, tmp_path / "tests/test_a.py") == [1]


def test_another_legs_items_are_deselected_and_reported(tmp_path: Path) -> None:
    """pytest skips pytest_ignore_collect for a path named on the command line."""
    durations = {"tests/test_a.py::1": 10.0, "tests/test_b.py::1": 6.0}
    config = _configured(tmp_path, 3, 1, durations)
    new_leg = split.hashed_leg("tests/test_new.py", 3)
    items = _items("tests/test_a.py::1", "tests/test_b.py::1", "tests/test_new.py::1")

    split.pytest_collection_modifyitems(cast("Config", config), cast("list[pytest.Item]", items))

    new_kept = ["tests/test_new.py::1"] if new_leg == 0 else []
    new_out = [] if new_leg == 0 else ["tests/test_new.py::1"]
    result = ([item.nodeid for item in items], config.hook.deselected)
    assert result == (["tests/test_a.py::1", *new_kept], ["tests/test_b.py::1", *new_out])


def test_a_leg_that_owns_every_item_reports_nothing_deselected(tmp_path: Path) -> None:
    config = _configured(tmp_path, 1, 1, {"tests/test_a.py::1": 1.0})
    items = _items("tests/test_a.py::1", "tests/test_new.py::1")

    split.pytest_collection_modifyitems(cast("Config", config), cast("list[pytest.Item]", items))

    result = ([item.nodeid for item in items], config.hook.deselected)
    assert result == (["tests/test_a.py::1", "tests/test_new.py::1"], [])


def test_a_directory_outside_the_root_is_left_to_pytest(tmp_path: Path) -> None:
    config = _configured(tmp_path, 3, 1, {})

    outside = Path("/elsewhere/tests/test_x.py")

    assert split.pytest_ignore_collect(outside, cast("Config", config)) is None


def test_without_split_options_the_plugin_skips_nothing(tmp_path: Path) -> None:
    config = _Config(None, None, rootpath=tmp_path)
    split.pytest_configure(cast("Config", config))

    assert split.pytest_ignore_collect(tmp_path / "test_a.py", cast("Config", config)) is None


def test_the_leg_runs_its_longest_module_first(tmp_path: Path) -> None:
    """Issue #6846: a 209s test collected late started 270s in and set the leg's tail."""
    durations = {"tests/long.py::1": 200.0, "tests/long.py::2": 9.0, "tests/b.py::1": 5.0}
    durations |= {"tests/a.py::1": 1.0, "tests/a.py::2": 1.0}
    config = _configured(tmp_path, 1, 1, durations)
    items = _items(
        "tests/a.py::1", "tests/a.py::2", "tests/b.py::1", "tests/long.py::1", "tests/long.py::2"
    )

    split.pytest_collection_modifyitems(cast("Config", config), cast("list[pytest.Item]", items))

    assert [item.nodeid for item in items] == [
        "tests/long.py::1",
        "tests/long.py::2",
        "tests/b.py::1",
        "tests/a.py::1",
        "tests/a.py::2",
    ]


def test_load_durations_reads_a_map(tmp_path: Path) -> None:
    path = tmp_path / "durations.json"
    path.write_text(json.dumps({"tests/a.py::x": 1.5}), encoding="utf-8")

    assert split.load_durations(path) == {"tests/a.py::x": 1.5}


def test_load_durations_of_a_missing_file_is_empty(tmp_path: Path) -> None:
    assert split.load_durations(tmp_path / "absent.json") == {}


def test_load_durations_reads_the_old_list_of_pairs(tmp_path: Path) -> None:
    path = tmp_path / "durations.json"
    path.write_text(json.dumps([["tests/a.py::x", 2.0]]), encoding="utf-8")

    assert split.load_durations(path) == {"tests/a.py::x": 2.0}


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("{", "not JSON"),
        ("42", "not a map"),
        ('"text"', "not a map"),
        ("[1, 2]", "not node ID pairs"),
        ('{"tests/a.py::x": null}', "not a number"),
        ('{"tests/a.py::x": "1.5"}', "not a number"),
        ('{"tests/a.py::x": true}', "not a number"),
    ],
)
def test_load_durations_refuses_a_malformed_file(
    tmp_path: Path, content: str, message: str
) -> None:
    path = tmp_path / "durations.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(pytest.UsageError, match=message):
        split.load_durations(path)


def test_load_durations_refuses_a_file_that_is_not_utf8(tmp_path: Path) -> None:
    path = tmp_path / "durations.json"
    path.write_bytes(b'{"tests/a.py::x": 1.0, "\xff": 2.0}')

    with pytest.raises(pytest.UsageError, match="cannot read"):
        split.load_durations(path)


def test_load_durations_refuses_a_path_it_cannot_read(tmp_path: Path) -> None:
    with pytest.raises(pytest.UsageError, match="cannot read"):
        split.load_durations(tmp_path)


def test_configure_without_split_options_plans_no_split() -> None:
    assert _configure(None, None).stash == {}


def test_configure_plans_a_split_for_a_group_within_the_splits() -> None:
    assert _configure(5, 5).stash != {}


@pytest.mark.parametrize(
    ("splits", "group", "message"),
    [
        (5, None, "go together"),
        (None, 1, "go together"),
        (0, 1, "at least 1"),
        (5, 0, "from 1 to 5"),
        (5, 6, "from 1 to 5"),
    ],
)
def test_configure_refuses_a_bad_split_request(
    splits: int | None, group: int | None, message: str
) -> None:
    with pytest.raises(pytest.UsageError, match=message):
        _configure(splits, group)
