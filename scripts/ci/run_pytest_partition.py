#!/usr/bin/env python3
"""Run one CI pytest partition in full.

Each leg in `.github/workflows/pytest.yml` calls this with its partition name
(`split-1` through `split-6`, `safe-push`, `pr-autofix`).
The partition's argument list lives here (Python, not YAML) per ADR-006. Every
leg runs its whole share on every event, so coverage combine always receives
data from every partition.

Exit codes follow the repository contract: 0 ok, 2 config (an unknown or
missing partition), otherwise the pytest runner's own code.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]

try:
    from scripts.ci import run_pytest_non_tmp
except ModuleNotFoundError:  # pragma: no cover - exercised via direct file execution
    sys.path.insert(0, str(_PROJECT_ROOT))
    from scripts.ci import run_pytest_non_tmp

# `worksteal` starts each worker on an even share of the tests and lets an idle
# worker take tests from a busy one, so one slow file no longer pins a worker
# while the rest sit idle. The owner chose it over `loadfile` on 2026-10-09 (see
# SPEC-6211): seven full-suite runs produced identical failure sets, speed at
# CI's 4 workers was unchanged, and 16 workers ran about 20 percent faster.
# CI partitions and the local pre-push hook (scripts/validation/git_hook_policy.py)
# both read this one value.
PYTEST_DIST_MODE = "worksteal"

_PARALLEL = ["-n", "auto", "--dist", PYTEST_DIST_MODE]

# The pool is every test file outside the dedicated legs and the unpartitioned
# pins, split into SPLIT_COUNT groups of whole modules by recorded duration
# (scripts/ci/pytest_module_split.py, loaded with `-p`).
#
# Nobody maintains a durations file. Timings ride in the Actions cache:
# pytest.yml restores the newest map saved before the run was created
# (scripts/ci/split_durations_map.py) to DURATIONS_RESTORE_PATH on every split
# leg, and the test-durations job saves a fresh one only on a push to main.
# pytest-split records the timings, and its single `--durations-path` is both
# what the split reads and what `--store-durations` writes, so this runner
# copies the restored map to a per-leg file (_leg_durations_path) and points
# both at the copy. The leg then reads the restored timings, and
# `--store-durations --clean-durations` rewrites the copy with only the tests
# that leg ran. The split legs run disjoint groups, so their files union into the
# full map (scripts/testing/duration_split_merge.py) and a deleted test drops out
# of the cache on the next main run. The restored file is never written.
#
# When nothing restored, no module has a recorded cost, so each module goes to
# the leg its path hash picks, and this runner emits a CI warning annotation. A
# module missing from the map goes to its hashed leg with no cost. Either way
# every test still runs, as long as all legs read the same map; only the balance
# degrades. scripts/ci/split_durations_map.py keeps the maps equal (issue #7835).
#
# Each group must stay under the ten minute job contract of issue #4854.
# split-1 is the `primary` matrix leg and carries the extra pin, lint, and
# ratchet steps in pytest.yml, so its share must leave room for them.
#
# The split places the longest module first, each on the least loaded group,
# then runs each group longest module first, so a long test cannot start late
# and set the leg's tail (issue #6846). Two earlier choices failed.
# pytest-split `duration_based_chunks` cut the pool into contiguous runs, so the
# whole-repo scans clustered under tests/ci/ (180s, 116s, and 71s alone) all
# landed on split-1 and pushed it past the job timeout; a cancelled leg never
# saves a new map, so every later main run restored the same split (issue
# #6828). pytest-split `least_duration` fixed that but places single tests, so
# it spread 1835 of 1984 modules across legs, and tests that share a cached
# whole-repo scan ran that scan once per leg (issue #6846).
#
# Both paths stay relative on purpose: run_pytest_non_tmp starts pytest with
# cwd=PROJECT_ROOT, so pytest resolves them against the repo root whatever
# directory this script is launched from (a test pins that).
SPLIT_COUNT = 6
DURATIONS_RESTORE_PATH = ".pytest-split/durations.json"
LEG_DURATIONS_DIR = "artifacts"
MODULE_SPLIT_PLUGIN = "scripts.ci.pytest_module_split"
_SPLIT_PREFIX = "split-"

_SAFE_PUSH_ARGS = [
    "tests/test_safe_push_pr_branch.py",
    "tests/test_mutation_workspace_signals.py",
]
_PR_AUTOFIX_ARGS = ["tests/test_pr_autofix_late_live_state_gate.py"]
_SAFE_PUSH_TESTS = frozenset(_SAFE_PUSH_ARGS)
_PR_AUTOFIX_TESTS = frozenset(_PR_AUTOFIX_ARGS)

# Test files no split group runs: dedicated pin steps cover the first four.
_UNPARTITIONED_TESTS = frozenset(
    {
        "tests/test_ai_review.py",
        "tests/test_verdict.py",
        "tests/test_quality_gate.py",
        "tests/skills/github/test_wait_for_unresolved_zero.py",
    }
)

_POOL_IGNORES = [
    f"--ignore={path}"
    for path in sorted(_UNPARTITIONED_TESTS | _SAFE_PUSH_TESTS | _PR_AUTOFIX_TESTS)
]


def split_names() -> list[str]:
    """The split group partition names, ``split-1`` through ``split-N``."""
    return [f"{_SPLIT_PREFIX}{index}" for index in range(1, SPLIT_COUNT + 1)]


def _leg_durations_path(partition: str) -> str:
    """Where one split leg stores its timings, uploaded with that leg's artifacts."""
    return f"{LEG_DURATIONS_DIR}/durations-{partition}.json"


def leg_digest_name(partition: str) -> str:
    """The artifact that names the durations map one split leg partitioned from.

    Returns:
        A file name inside LEG_DURATIONS_DIR.
    """
    return f"durations-map-{partition}.txt"


def split_flags(group: int, durations_path: str) -> list[str]:
    """The flags that pick split group ``group`` of SPLIT_COUNT whole-module groups."""
    return [
        "-p",
        MODULE_SPLIT_PLUGIN,
        "--module-splits",
        str(SPLIT_COUNT),
        "--module-group",
        str(group),
        "--durations-path",
        durations_path,
    ]


def _split_group_args(index: int) -> list[str]:
    return [
        *_PARALLEL,
        *split_flags(index, _leg_durations_path(f"{_SPLIT_PREFIX}{index}")),
        "--store-durations",
        "--clean-durations",
        *_POOL_IGNORES,
        "tests/",
    ]


# Full argument lists per partition. These are the single source of truth; the
# pytest.yml matrix carries only the partition name.
_PARTITION_FULL_ARGS: dict[str, list[str]] = {
    **{name: _split_group_args(i) for i, name in enumerate(split_names(), start=1)},
    "safe-push": list(_SAFE_PUSH_ARGS),
    "pr-autofix": list(_PR_AUTOFIX_ARGS),
}

_PARALLEL_PARTITIONS = frozenset(split_names())

_DIGEST_PREFIX_CHARS = 12


def _durations_digest() -> str:
    """First 12 hex chars of the restored map's SHA-256, or ``missing``."""
    path = _PROJECT_ROOT / DURATIONS_RESTORE_PATH
    if not path.is_file():
        return "missing"
    return hashlib.sha256(path.read_bytes()).hexdigest()[:_DIGEST_PREFIX_CHARS]


def _seed_leg_durations(partition: str) -> None:
    """Give this leg its durations file: a copy of the restored map, or nothing.

    The module split reads the file to pick the leg's modules, and pytest-split
    rewrites it with the leg's own timings at session end.

    A stale leg file from an earlier local run is removed when nothing restored,
    so a leg never reads timings the missing-file warning says it lacks.
    """
    leg_file = _PROJECT_ROOT / _leg_durations_path(partition)
    leg_file.parent.mkdir(parents=True, exist_ok=True)
    restored = _PROJECT_ROOT / DURATIONS_RESTORE_PATH
    if restored.is_file():
        leg_file.write_bytes(restored.read_bytes())
    else:
        leg_file.unlink(missing_ok=True)
    # The coverage job compares these across legs: two maps in one run mean
    # some modules ran on no leg (issue #7835).
    leg_file.with_name(leg_digest_name(partition)).write_text(
        f"{_durations_digest()}\n", encoding="utf-8"
    )


def _summary_line(partition: str) -> str:
    """The stderr line that says which share and which timings this leg used."""
    line = f"partition={partition} mode=full"
    if partition not in _PARALLEL_PARTITIONS:
        return line
    group = partition.removeprefix(_SPLIT_PREFIX)
    return (
        f"{line} splits={SPLIT_COUNT} group={group} durations={DURATIONS_RESTORE_PATH} "
        f"durations_sha256={_durations_digest()}"
    )


def classify_partition(rel: str) -> str | None:
    """Which CI leg kind runs ``rel``: ``split``, ``safe-push``, ``pr-autofix``, or None.

    The split groups share one pool, so any pool member classifies as ``split``;
    which group runs it depends on the durations file.
    """
    if rel in _UNPARTITIONED_TESTS:
        return None
    if rel in _SAFE_PUSH_TESTS:
        return "safe-push"
    if rel in _PR_AUTOFIX_TESTS:
        return "pr-autofix"
    return "split"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partition", choices=sorted(_PARTITION_FULL_ARGS), required=True)
    known, passthrough = parser.parse_known_args(argv)

    print(_summary_line(known.partition), file=sys.stderr)
    if known.partition in _PARALLEL_PARTITIONS:
        if _durations_digest() == "missing":
            print(
                f"::warning title=pytest-split::{DURATIONS_RESTORE_PATH} did not restore "
                "from the Actions cache; this leg placed modules by path hash, so leg "
                "times may be unbalanced."
            )
        _seed_leg_durations(known.partition)
    return run_pytest_non_tmp.main([*passthrough, *_PARTITION_FULL_ARGS[known.partition]])


if __name__ == "__main__":
    raise SystemExit(main())
