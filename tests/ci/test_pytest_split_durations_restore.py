"""Every split leg restores its run's pytest-split durations cache before pytest.

Nobody maintains a durations file; the Actions cache carries the map.
"""

from __future__ import annotations

from scripts.ci import run_pytest_partition as runner
from tests.ci.pytest_split_workflow_helpers import steps_using, workflow_jobs


def _restore() -> dict:
    (step,) = steps_using("test", "actions/cache/restore")
    return step


class TestRestoreOnEverySplitLeg:
    def test_restores_to_the_path_the_runner_reads(self) -> None:
        assert _restore()["with"]["path"] == runner.DURATIONS_RESTORE_PATH

    def test_the_key_is_exact_so_every_leg_restores_the_same_map(self) -> None:
        """A restore-keys prefix gives a late leg a newer map (issue #7835)."""
        assert _restore()["with"]["key"] == "${{ steps.durations-map.outputs.key }}"
        assert "restore-keys" not in _restore()["with"]

    def test_the_condition_selects_the_split_legs_and_no_other(self) -> None:
        assert _restore()["if"] == (
            "startsWith(matrix.partition, 'split-') && steps.durations-map.outputs.key != ''"
        )
        matrix = workflow_jobs()["test"]["strategy"]["matrix"]["include"]
        split_legs = [leg["partition"] for leg in matrix if leg["partition"].startswith("split-")]
        assert split_legs == runner.split_names()

    def test_the_restore_runs_before_pytest(self) -> None:
        names = [s.get("name") for s in workflow_jobs()["test"]["steps"]]
        assert names.index("Restore pytest-split durations") < names.index("Run pytest")

    def test_no_split_leg_job_saves_any_cache(self) -> None:
        assert steps_using("test", "actions/cache/save") == []
