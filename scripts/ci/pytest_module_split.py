"""Split the CI pytest pool into legs that keep each test module whole (issue #6846).

`scripts/ci/run_pytest_partition.py` loads this as a pytest plugin on every
split leg. The plugin picks each leg's modules from the durations map before
collection, and `pytest_ignore_collect` skips every other leg's test file, so a
leg imports and collects only its own share. The earlier version collected the
whole pool on every worker and deselected five sixths of it: on run 47361665732
(2026-12-04) split-5 spent 165s of its 525s session in collection before the
first test ran.

A module with recorded durations takes part in the longest-first balance below.
A module with no recorded duration (a new file) goes to the leg its path hash
picks. Every leg reads the same map and hashes the same path, so each test file
lands on exactly one leg whatever the map holds. Legs that read different maps
break that: some files land on no leg. `scripts/ci/split_durations_map.py` picks
one map per run and fails the run when the legs disagree (issue #7835).

pytest-split's `least_duration` places single tests, so it spread the tests of
1835 of 1984 modules across the five legs (run 39886538175, 2026-10-23). Tests
that share a cached whole-repository scan then paid for that scan on every leg
they landed on: `tests/test_guard_diff.py` ran its 14s scan three times and
breached its slow-test budget.

This plugin balances whole modules instead. It takes the longest module first
and gives it to the least loaded leg, so the slowest modules still land on
different legs, the property issue #6828 needed. A module's cost is the sum of
its tests' recorded durations.

Each leg then runs its longest module first. xdist hands each worker a run of
the leg's items in order, so a long test placed late sets the leg's tail: on
run 39922254198 a 209s test started 270s in and split-1 took 487.6s.

pytest-split still records the durations: the legs keep `--store-durations`
and `--durations-path`, and this plugin reads the same `--durations-path`.
"""

from __future__ import annotations

import fnmatch
import hashlib
import heapq
import json
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from _pytest.config import Config
    from _pytest.config.argparsing import Parser

SPLITS_OPTION = "--module-splits"
GROUP_OPTION = "--module-group"

_HOMES_KEY = pytest.StashKey[dict[str, int]]()
_COSTS_KEY = pytest.StashKey[dict[str, float]]()


def module_of(nodeid: str) -> str:
    """The test file a node ID belongs to: ``tests/a.py::T::t[x]`` is ``tests/a.py``."""
    return nodeid.split("::", 1)[0]


def recorded_module_costs(durations: Mapping[str, float]) -> dict[str, float]:
    """Recorded seconds per module, keyed in sorted module order.

    Returns:
        The summed recorded seconds of each module's tests.
    """
    costs: dict[str, float] = {}
    for nodeid in sorted(durations):
        module = module_of(nodeid)
        costs[module] = costs.get(module, 0.0) + durations[nodeid]
    return costs


def assign_modules(costs: Mapping[str, float], splits: int) -> dict[str, int]:
    """Each module's zero-based leg: longest first, onto the least loaded leg.

    Ties on cost keep the key order of ``costs``. Ties on load go to the leg holding
    fewer modules, then to the lower leg, so modules recorded at zero seconds
    still spread out, and every leg computes the same assignment.
    """
    if splits < 1:
        raise ValueError(f"splits must be at least 1, got {splits}")
    order = sorted(costs, key=lambda module: -costs[module])
    loads = [(0.0, 0, leg) for leg in range(splits)]
    homes: dict[str, int] = {}
    for module in order:
        load, count, leg = heapq.heappop(loads)
        homes[module] = leg
        heapq.heappush(loads, (load + costs[module], count + 1, leg))
    return homes


def hashed_leg(module: str, splits: int) -> int:
    """The zero-based leg of a module with no recorded duration, from its path alone.

    Returns:
        A leg index from 0 to ``splits - 1``.
    """
    digest = hashlib.sha256(module.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % splits


def leg_of(module: str, homes: Mapping[str, int], splits: int) -> int:
    """The zero-based leg that collects ``module``.

    Returns:
        The module's balanced home, or its hashed leg when it has none.
    """
    home = homes.get(module)
    return home if home is not None else hashed_leg(module, splits)


def load_durations(path: Path) -> dict[str, float]:
    """The recorded durations at ``path``, or an empty map when the file is absent.

    Raises:
        pytest.UsageError: the file cannot be read or decoded as UTF-8, is not
            JSON, is not a map of node IDs, or holds a duration that is not a
            number.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError) as exc:
        raise pytest.UsageError(f"{path}: cannot read durations file: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise pytest.UsageError(f"{path}: durations file is not JSON: {exc}") from exc
    # pytest-split wrote a list of pairs before it switched to a map; read both.
    if isinstance(data, list):
        try:
            data = dict(data)
        except (TypeError, ValueError) as exc:
            raise pytest.UsageError(f"{path}: durations list is not node ID pairs") from exc
    if not isinstance(data, dict):
        raise pytest.UsageError(f"{path}: durations file is not a map of node IDs")
    for nodeid, seconds in data.items():
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
            raise pytest.UsageError(f"{path}: duration of {nodeid!r} is not a number")
    return data


def pytest_addoption(parser: Parser) -> None:
    group = parser.getgroup("module split", "Split the pool into legs of whole modules.")
    group.addoption(
        SPLITS_OPTION,
        dest="module_splits",
        type=int,
        help="How many legs to split the pool into, keeping each module whole.",
    )
    group.addoption(
        GROUP_OPTION,
        dest="module_group",
        type=int,
        help="Which leg this run collects, from 1.",
    )


def pytest_configure(config: Config) -> None:
    splits = config.getoption("module_splits")
    group = config.getoption("module_group")
    if splits is None and group is None:
        return
    if splits is None or group is None:
        raise pytest.UsageError(f"{SPLITS_OPTION} and {GROUP_OPTION} go together")
    if splits < 1:
        raise pytest.UsageError(f"{SPLITS_OPTION} must be at least 1, got {splits}")
    if not 1 <= group <= splits:
        raise pytest.UsageError(f"{GROUP_OPTION} must be from 1 to {splits}, got {group}")
    durations = load_durations(Path(config.getoption("durations_path")))
    # A deleted or renamed module is still in the map, but no leg collects it, so
    # it must not take a leg's share of the balance.
    costs = {
        module: cost
        for module, cost in recorded_module_costs(durations).items()
        if (config.rootpath / module).is_file()
    }
    config.stash[_COSTS_KEY] = costs
    config.stash[_HOMES_KEY] = assign_modules(costs, splits)


def _is_test_file(config: Config, path: Path) -> bool:
    patterns = config.getini("python_files")
    return path.suffix == ".py" and any(fnmatch.fnmatch(path.name, pattern) for pattern in patterns)


@pytest.hookimpl(tryfirst=True)
def pytest_ignore_collect(collection_path: Path, config: Config) -> bool | None:
    """Skip a test file that belongs to another leg, before pytest imports it.

    Returns:
        True for another leg's test module, None to leave the decision to pytest.
    """
    if (
        _HOMES_KEY not in config.stash
        or not _is_test_file(config, collection_path)
        or not collection_path.is_relative_to(config.rootpath)
    ):
        return None
    module = collection_path.relative_to(config.rootpath).as_posix()
    splits = config.getoption("module_splits")
    homes: dict[str, int] = config.stash[_HOMES_KEY]
    other_leg = leg_of(module, homes, splits) != config.getoption("module_group") - 1
    return True if other_leg else None


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config: Config, items: list[pytest.Item]) -> None:
    """Drop another leg's items, then run the leg's longest module first.

    pytest does not call ``pytest_ignore_collect`` for a path given on the command
    line, so such a module can reach this hook from another leg. Deselecting it
    here keeps a leg from running a module the balance gave elsewhere.
    """
    if _HOMES_KEY not in config.stash:
        return
    homes = config.stash[_HOMES_KEY]
    costs = config.stash[_COSTS_KEY]
    group = config.getoption("module_group")
    splits = config.getoption("module_splits")
    kept: list[pytest.Item] = []
    deselected: list[pytest.Item] = []
    for item in items:
        own = leg_of(module_of(item.nodeid), homes, splits) == group - 1
        (kept if own else deselected).append(item)
    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = kept
    items.sort(key=lambda item: -costs.get(module_of(item.nodeid), 0.0))
    estimate = sum(cost for module, cost in costs.items() if homes[module] == group - 1)
    reporter = config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(
            f"[module-split] leg {group}/{splits}: {len(items)} tests, "
            f"estimated {estimate:.1f}s from recorded modules"
        )
