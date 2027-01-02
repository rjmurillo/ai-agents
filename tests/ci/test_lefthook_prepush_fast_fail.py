"""Fast-fail staging tests for the pre-push hook (issue #5066).

The pre-push hook declares ``piped: true``, so lefthook runs its top-level
entries in order and a failing entry (job or group) skips everything after
it. The ref guards run first. One parallel group holds the rest: mypy on the
pushed files, ``act`` for a workflow no pull request runs, and the advisories.
CI runs every heavier check (ADR-104, amended 2027-01-01), so a job from
``CI_ONLY_JOBS`` may not come back to the hook.

Structural tests parse ``lefthook.yml`` and assert on the object graph
(testing.md MUST 9: never substring a structured file). The runtime
counterpart lives in ``test_lefthook_prepush_fast_fail_runtime.py``, which
drives the real lefthook binary against a fixture repository to pin the
scheduling semantics the staging relies on.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[2]
_LEFTHOOK = _REPO_ROOT / "lefthook.yml"

# The singleton guards that run ahead of both groups, in order.
SINGLETON_GUARDS = (
    "repo-health",
    "repair-packed-refs",
    "mutation-safety",
    "push-ref-staleness",
)

FAST_STDIN_GATES = (
    "push-ref-policy",
    "security-suppression-policy",
    "placeholder-identity",
)

# The last parallel group: nothing here may start until every ref guard passed.
# BLOCKING_JOBS can fail a push. LAST_STAGE_ROSTER is the exact membership, so
# adding any pre-push job anywhere requires editing a roster in this module.
BLOCKING_JOBS = frozenset({"python-type-check", "workflow-local-run"})
LAST_STAGE_ROSTER = BLOCKING_JOBS | frozenset(
    {
        "branch-context-policy",
        "branch-config-prune-report",
        "additions-advisory",
        "bot-cascade-advisory",
    }
)

# CI owns these. Owner rulings: 2026-11-26 (pytest), 2026-11-27 (count ratchets and
# the plugin scanner), 2027-01-01 (the rest).
CI_ONLY_JOBS = (
    "count-ratchets",
    "dash-prohibition",
    "hook-anchoring-e2e",
    "import-boundaries",
    "plugin-load-e2e",
    "plugin-scanner",
    "pre-pr-validation",
    "python-lint-advisory",
    "python-tests",
    "python-unreachable-statements",
    "python-unused-arguments",
    "security-scan",
    "zero-collection-tests",
)

# The ceiling for a job ahead of the last group. Job caps are sized for a loaded
# machine (ci-scripts.md MUST-16), so this pins "no slower job class runs first"
# and not a run time.
_GUARD_TIMEOUT_CEILING_SECONDS = 120.0


def _load_config(path: Path = _LEFTHOOK) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), "lefthook.yml must parse to a YAML mapping."
    return data


def _top_level_entries(config: dict[str, Any]) -> list[dict[str, Any]]:
    pre_push = config.get("pre-push")
    assert isinstance(pre_push, dict), "config must declare a pre-push mapping."
    jobs = pre_push.get("jobs")
    assert isinstance(jobs, list), "pre-push must declare a jobs list."
    return [entry for entry in jobs if isinstance(entry, dict)]


def _jobs_in_entry(entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the job mappings a top-level entry schedules, groups descended."""
    group = entry.get("group")
    if not isinstance(group, dict):
        return [entry]
    out: list[dict[str, Any]] = []
    for job in group.get("jobs", []):
        if isinstance(job, dict):
            out.extend(_jobs_in_entry(job))
    return out


def _entry_index_of(config: dict[str, Any], job_name: str) -> int | None:
    """Return the top-level position of the entry that schedules ``job_name``."""
    for index, entry in enumerate(_top_level_entries(config)):
        if any(job.get("name") == job_name for job in _jobs_in_entry(entry)):
            return index
    return None


def _duration_seconds(value: str) -> float:
    units = {"h": 3600.0, "m": 60.0, "s": 1.0}
    if value and value[-1] in units:
        return float(value[:-1]) * units[value[-1]]
    return float(value)


class TestStageOrdering:
    """Every ref guard must be scheduled before every blocking heavy job."""

    def test_pre_push_hook_is_piped(self) -> None:
        # The staging only fails fast because the hook is piped; flipping
        # this to parallel would run both stages at once.
        config = _load_config()
        assert config["pre-push"].get("piped") is True

    @pytest.mark.parametrize("gate", SINGLETON_GUARDS + FAST_STDIN_GATES)
    def test_every_guard_exists_and_precedes_the_last_stage(self, gate: str) -> None:
        config = _load_config()
        gate_index = _entry_index_of(config, gate)
        assert gate_index is not None, (
            f"Guard {gate!r} is missing from pre-push. If it was renamed "
            "or removed on purpose, update this test's stage roster."
        )
        for heavy in sorted(BLOCKING_JOBS):
            heavy_index = _entry_index_of(config, heavy)
            assert heavy_index is not None, f"{heavy!r} missing from pre-push."
            assert gate_index < heavy_index, (
                f"{gate!r} (entry {gate_index}) no longer precedes "
                f"{heavy!r} (entry {heavy_index}), so a cheap failure would "
                "surface only after the heavy job ran (issue #5066)."
            )

    def test_the_last_stage_is_one_flat_parallel_group_with_the_exact_roster(self) -> None:
        stage = _top_level_entries(_load_config())[-1]
        assert stage["group"].get("parallel") is True
        assert not stage["group"].get("piped")
        jobs = stage["group"]["jobs"]
        assert all("group" not in job for job in jobs)
        assert sorted(job["name"] for job in jobs) == sorted(LAST_STAGE_ROSTER)

    @pytest.mark.parametrize("removed", CI_ONLY_JOBS)
    def test_a_ci_only_job_stays_out_of_the_hook(self, removed: str) -> None:
        assert _entry_index_of(_load_config(), removed) is None

    def test_detector_flags_a_fast_gate_scheduled_after_the_expensive_stage(self) -> None:
        # Negative control: the index comparison must actually invert on a
        # misordered config, or every assertion above is vacuous.
        misordered = yaml.safe_load(
            """
            pre-push:
              jobs:
                - group:
                    parallel: true
                    jobs:
                      - name: python-tests
                        run: pytest
                - name: count-ratchets
                  run: ratchet
            """
        )
        gate = _entry_index_of(misordered, "count-ratchets")
        expensive = _entry_index_of(misordered, "python-tests")
        assert gate is not None and expensive is not None
        assert not gate < expensive

    def test_entry_index_returns_none_for_an_unknown_job(self) -> None:
        assert _entry_index_of(_load_config(), "no-such-job") is None

    def test_entry_index_rejects_a_config_without_pre_push(self) -> None:
        with pytest.raises(AssertionError, match="pre-push"):
            _entry_index_of({"pre-commit": {"jobs": []}}, "python-tests")


class TestStdinPlacement:
    """ci-scripts.md MUST-21: stdin consumers stay serialized."""

    def test_no_new_stdin_job_inside_a_parallel_group(self) -> None:
        config = _load_config()
        offenders: list[str] = []
        for entry in _top_level_entries(config):
            group = entry.get("group")
            if not isinstance(group, dict) or group.get("parallel") is not True:
                continue
            for job in _jobs_in_entry(entry):
                name = str(job.get("name"))
                if job.get("use_stdin") is True:
                    offenders.append(name)
        assert offenders == [], (
            f"{offenders} declare use_stdin inside a parallel group. Parallel "
            "stdin consumers race the shared stream and can read a truncated "
            "payload (ci-scripts.md MUST-21). Put the job in the piped group "
            "or at the top level of the piped hook."
        )

    def test_detector_flags_a_stdin_job_added_to_a_parallel_group(self) -> None:
        # Negative control for the offender scan above.
        bad = yaml.safe_load(
            """
            pre-push:
              jobs:
                - group:
                    parallel: true
                    jobs:
                      - name: new-scanner
                        run: scan
                        use_stdin: true
            """
        )
        offenders = [
            str(job.get("name"))
            for entry in _top_level_entries(bad)
            if isinstance(entry.get("group"), dict) and entry["group"].get("parallel") is True
            for job in _jobs_in_entry(entry)
            if job.get("use_stdin") is True
        ]
        assert offenders == ["new-scanner"]


class TestGuardsStayFast:
    """No job ahead of the last stage may carry a heavy timeout."""

    def test_every_guard_fits_the_ceiling(self) -> None:
        offenders = [
            (str(job.get("name")), str(job.get("timeout")))
            for entry in _top_level_entries(_load_config())[:-1]
            for job in _jobs_in_entry(entry)
            if _duration_seconds(str(job.get("timeout"))) > _GUARD_TIMEOUT_CEILING_SECONDS
        ]
        assert offenders == [], (
            f"{offenders} sit ahead of the last stage with a timeout above "
            f"{_GUARD_TIMEOUT_CEILING_SECONDS:g}s. The guards exist so failures "
            "surface in seconds (issue #5066)."
        )

    def test_duration_parser_handles_each_unit(self) -> None:
        assert _duration_seconds("30s") == 30.0
        assert _duration_seconds("5m") == 300.0
        assert _duration_seconds("1h") == 3600.0


class TestStageMembershipIsExact:
    """The stage rosters are two-way pins (spec-validation gap, PR #5083).

    Exact membership forces every added, removed, or moved pre-push job
    through a conscious roster decision in this module.
    """

    def test_stdin_group_membership_matches_the_roster(self) -> None:
        stdin_groups = [
            entry
            for entry in _top_level_entries(_load_config())
            if isinstance(entry.get("group"), dict) and entry["group"].get("piped") is True
        ]
        assert len(stdin_groups) == 1
        names = [str(job.get("name")) for job in _jobs_in_entry(stdin_groups[0])]
        assert names == list(FAST_STDIN_GATES), (
            f"Stdin group order is {names}, roster is {list(FAST_STDIN_GATES)}. "
            "Order is part of the pin: the group is piped, so members run in sequence."
        )

    def test_singleton_guards_match_the_roster_in_order(self) -> None:
        # Deriving the singleton set from the config would auto-account any
        # new top-level job (flagged by Copilot review on PR #5083); the
        # roster is explicit so a new singleton is a decision too.
        config = _load_config()
        names = [str(e.get("name")) for e in _top_level_entries(config) if "group" not in e]
        assert names == list(SINGLETON_GUARDS), (
            f"Top-level singleton guards are {names}, roster is "
            f"{list(SINGLETON_GUARDS)}. Update SINGLETON_GUARDS deliberately "
            "(issue #5066)."
        )

    def test_every_pre_push_job_is_accounted_for_by_exactly_one_stage(self) -> None:
        # The complement pin: a new pre-push job cannot land without a roster decision.
        config = _load_config()
        entries = _top_level_entries(config)
        all_names = {str(job.get("name")) for entry in entries for job in _jobs_in_entry(entry)}
        accounted = {*SINGLETON_GUARDS, *FAST_STDIN_GATES, *LAST_STAGE_ROSTER}
        unaccounted = all_names - accounted
        assert unaccounted == set(), (
            f"{sorted(unaccounted)} are pre-push jobs outside every pinned "
            "stage. Add each to a roster in this module so its scheduling is "
            "a decision, not an accident (issue #5066)."
        )
