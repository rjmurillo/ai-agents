"""Tests for measure_workflow_coalescing.py."""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
import yaml

from scripts.github_core.api import GhAuthResult, GhAuthStatus, RepoInfo

# ---------------------------------------------------------------------------
# Import the script via importlib (same pattern as test_invoke_pr_maintenance.py)
# ---------------------------------------------------------------------------
_SCRIPTS_DIR = Path(__file__).resolve().parents[1] / ".github" / "scripts"


def _import_script(name: str):
    spec = importlib.util.spec_from_file_location(name, _SCRIPTS_DIR / f"{name}.py")
    assert spec is not None, f"Could not load spec for {name}"
    assert spec.loader is not None, f"Spec for {name} has no loader"
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_mod = _import_script("measure_workflow_coalescing")
WorkflowRun = _mod.WorkflowRun
RunOverlap = _mod.RunOverlap
CoalescingMetrics = _mod.CoalescingMetrics
check_runs_overlap = _mod.check_runs_overlap
get_overlapping_runs = _mod.get_overlapping_runs
get_coalescing_metrics = _mod.get_coalescing_metrics
get_concurrency_group = _mod.get_concurrency_group
format_markdown_report = _mod.format_markdown_report
main = _mod.main
DEFAULT_WORKFLOWS = _mod.DEFAULT_WORKFLOWS
find_unmatched_workflows = _mod.find_unmatched_workflows
load_workflow_names = _mod.load_workflow_names

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_run(
    id: int = 1,
    name: str = "Spec-to-Implementation Validation",
    created_at: str = "2026-01-01T10:00:00Z",
    updated_at: str = "2026-01-01T10:05:00Z",
    conclusion: str | None = "success",
    event: str = "pull_request",
    head_branch: str = "feature-branch",
    pull_requests: list[dict] | None = None,
) -> Any:
    if pull_requests is None:
        pull_requests = [{"number": 123}]
    return WorkflowRun(
        id=id,
        name=name,
        created_at=created_at,
        updated_at=updated_at,
        conclusion=conclusion,
        event=event,
        head_branch=head_branch,
        pull_requests=pull_requests,
    )


# ---------------------------------------------------------------------------
# Tests: Overlap Detection
# ---------------------------------------------------------------------------


class TestOverlapDetection:
    def test_detects_overlapping_runs(self):
        run1 = _make_run(id=1, created_at="2026-01-01T10:00:00Z", updated_at="2026-01-01T10:05:00Z")
        run2 = _make_run(id=2, created_at="2026-01-01T10:03:00Z", updated_at="2026-01-01T10:08:00Z")
        assert check_runs_overlap(run1, run2) is True

    def test_treats_equal_start_time_as_overlap(self):
        run1 = _make_run(id=1, created_at="2026-01-01T10:00:00Z", updated_at="2026-01-01T10:05:00Z")
        run2 = _make_run(id=2, created_at="2026-01-01T10:00:00Z", updated_at="2026-01-01T10:06:00Z")
        assert check_runs_overlap(run1, run2) is True

    def test_does_not_detect_non_overlapping_runs(self):
        run1 = _make_run(id=1, created_at="2026-01-01T10:00:00Z", updated_at="2026-01-01T10:05:00Z")
        run2 = _make_run(id=2, created_at="2026-01-01T10:06:00Z", updated_at="2026-01-01T10:10:00Z")
        assert check_runs_overlap(run1, run2) is False

    def test_run2_starts_before_run1_finishes(self):
        run1 = _make_run(
            id=1,
            created_at="2026-01-01T10:00:00Z",
            updated_at="2026-01-01T10:10:00Z",
            conclusion="cancelled",
        )
        run2 = _make_run(
            id=2,
            created_at="2026-01-01T10:02:00Z",
            updated_at="2026-01-01T10:12:00Z",
            conclusion="success",
        )
        assert check_runs_overlap(run1, run2) is True


# ---------------------------------------------------------------------------
# Tests: Cancellation Detection
# ---------------------------------------------------------------------------


class TestCancellationDetection:
    def test_identifies_cancelled_runs_in_overlap(self):
        run1 = _make_run(
            id=1,
            created_at="2026-01-01T10:00:00Z",
            updated_at="2026-01-01T10:05:00Z",
            conclusion="cancelled",
        )
        run2 = _make_run(
            id=2,
            created_at="2026-01-01T10:03:00Z",
            updated_at="2026-01-01T10:08:00Z",
            conclusion="success",
        )

        overlaps = get_overlapping_runs([run1, run2])

        assert len(overlaps) == 1
        assert overlaps[0].run1_cancelled is True
        assert overlaps[0].is_race_condition is False

    def test_identifies_race_condition(self):
        run1 = _make_run(
            id=1,
            created_at="2026-01-01T10:00:00Z",
            updated_at="2026-01-01T10:05:00Z",
            conclusion="success",
        )
        run2 = _make_run(
            id=2,
            created_at="2026-01-01T10:03:00Z",
            updated_at="2026-01-01T10:08:00Z",
            conclusion="success",
        )

        overlaps = get_overlapping_runs([run1, run2])

        assert len(overlaps) == 1
        assert overlaps[0].run1_cancelled is False
        assert overlaps[0].run2_cancelled is False
        assert overlaps[0].is_race_condition is True


# ---------------------------------------------------------------------------
# Tests: Metrics Calculation
# ---------------------------------------------------------------------------


class TestMetricsCalculation:
    def test_90_percent_effectiveness(self):
        runs = [_make_run(id=i, conclusion="cancelled") for i in range(1, 10)] + [
            _make_run(id=10, conclusion="success")
        ]

        overlaps = [
            RunOverlap(
                concurrency_group="g",
                run1=_make_run(id=i),
                run2=_make_run(id=i + 1),
                run1_cancelled=True,
                run2_cancelled=False,
                is_race_condition=False,
            )
            for i in range(1, 10)
        ] + [
            RunOverlap(
                concurrency_group="g",
                run1=_make_run(id=10),
                run2=_make_run(id=11),
                run1_cancelled=False,
                run2_cancelled=False,
                is_race_condition=True,
            )
        ]

        metrics = get_coalescing_metrics(runs, overlaps)

        assert metrics.coalescing_effectiveness == 90.0
        assert metrics.successful_coalescing == 9
        assert metrics.race_conditions == 1

    def test_zero_runs_gracefully(self):
        metrics = get_coalescing_metrics([], [])

        assert metrics.total_runs == 0
        assert metrics.coalescing_effectiveness == 0.0
        assert metrics.race_condition_rate == 0.0

    def test_100_percent_effectiveness(self):
        runs = [
            _make_run(id=1, conclusion="cancelled"),
            _make_run(id=2, conclusion="success"),
        ]

        overlaps = [
            RunOverlap(
                concurrency_group="g",
                run1=_make_run(id=1),
                run2=_make_run(id=2),
                run1_cancelled=True,
                run2_cancelled=False,
                is_race_condition=False,
            )
        ]

        metrics = get_coalescing_metrics(runs, overlaps)

        assert metrics.coalescing_effectiveness == 100.0
        assert metrics.race_conditions == 0


# ---------------------------------------------------------------------------
# Tests: Concurrency Group Extraction
# ---------------------------------------------------------------------------


class TestConcurrencyGroupExtraction:
    @pytest.mark.parametrize(
        "name", ["Spec-to-Implementation Validation", "Label PR", "PR Validation"]
    )
    def test_pr_run_keys_on_name_and_pr_number(self, name):
        run = _make_run(name=name, event="pull_request", pull_requests=[{"number": 456}])
        assert get_concurrency_group(run) == f"{name}-456"

    def test_distinct_workflows_on_one_pr_get_distinct_groups(self):
        pr = [{"number": 9}]
        groups = {
            get_concurrency_group(_make_run(name=n, event="pull_request", pull_requests=pr))
            for n in DEFAULT_WORKFLOWS
        }
        assert len(groups) == len(DEFAULT_WORKFLOWS)

    def test_non_pr_fallback(self):
        run = _make_run(event="push", pull_requests=[], head_branch="main")
        assert get_concurrency_group(run) == "Spec-to-Implementation Validation-main"

    def test_pull_request_event_without_pr_falls_back_to_branch(self):
        run = _make_run(event="pull_request", pull_requests=[], head_branch="topic")
        assert get_concurrency_group(run) == "Spec-to-Implementation Validation-topic"

    def test_pr_entry_without_number_falls_back_to_branch(self):
        run = _make_run(event="pull_request", pull_requests=[{}], head_branch="topic")
        assert get_concurrency_group(run) == "Spec-to-Implementation Validation-topic"


# ---------------------------------------------------------------------------
# Tests: Report Generation
# ---------------------------------------------------------------------------


class TestReportGeneration:
    def test_generates_valid_markdown_structure(self):
        from datetime import datetime

        metrics = CoalescingMetrics(
            total_runs=100,
            cancelled_runs=45,
            race_conditions=5,
            successful_coalescing=40,
            coalescing_effectiveness=88.89,
            race_condition_rate=5.0,
            avg_cancellation_time=3.5,
        )

        runs = [
            _make_run(
                name="Spec-to-Implementation Validation",
                conclusion="success",
                created_at="2026-01-01T10:00:00Z",
                updated_at="2026-01-01T10:05:00Z",
            )
        ]

        overlaps: list[Any] = []
        workflows = ["Spec-to-Implementation Validation", "PR Validation"]
        start_date = datetime(2026, 1, 1, tzinfo=UTC)
        end_date = datetime(2026, 1, 31, tzinfo=UTC)

        report = format_markdown_report(
            metrics,
            runs,
            overlaps,
            start_date,
            end_date,
            workflows,
        )

        assert "# Workflow Run Coalescing Metrics" in report
        assert "## Report Period" in report
        assert "## Executive Summary" in report
        assert "Coalescing Effectiveness" in report
        assert "88.89%" in report

    def test_race_condition_details_included(self):
        from datetime import datetime

        metrics = CoalescingMetrics(
            total_runs=10,
            cancelled_runs=3,
            race_conditions=2,
            successful_coalescing=3,
            coalescing_effectiveness=60.0,
            race_condition_rate=20.0,
            avg_cancellation_time=2.0,
        )

        r1 = _make_run(id=100)
        r2 = _make_run(id=200)
        overlaps = [
            RunOverlap(
                concurrency_group="test-group",
                run1=r1,
                run2=r2,
                run1_cancelled=False,
                run2_cancelled=False,
                is_race_condition=True,
            )
        ]

        report = format_markdown_report(
            metrics,
            [r1, r2],
            overlaps,
            datetime(2026, 1, 1, tzinfo=UTC),
            datetime(2026, 1, 31, tzinfo=UTC),
            ["test-workflow"],
        )

        assert "## Race Condition Details" in report
        assert "100" in report
        assert "200" in report

    def test_recommendations_high_race_rate(self):
        from datetime import datetime

        metrics = CoalescingMetrics(
            total_runs=10,
            cancelled_runs=2,
            race_conditions=5,
            successful_coalescing=2,
            coalescing_effectiveness=28.57,
            race_condition_rate=50.0,
            avg_cancellation_time=2.0,
        )

        report = format_markdown_report(
            metrics,
            [],
            [],
            datetime(2026, 1, 1, tzinfo=UTC),
            datetime(2026, 1, 31, tzinfo=UTC),
            ["test"],
        )

        assert "HIGH PRIORITY" in report
        assert "50.0%" in report

    def test_recommendations_all_on_track(self):
        from datetime import datetime

        metrics = CoalescingMetrics(
            total_runs=100,
            cancelled_runs=50,
            race_conditions=2,
            successful_coalescing=48,
            coalescing_effectiveness=96.0,
            race_condition_rate=2.0,
            avg_cancellation_time=3.0,
        )

        report = format_markdown_report(
            metrics,
            [],
            [],
            datetime(2026, 1, 1, tzinfo=UTC),
            datetime(2026, 1, 31, tzinfo=UTC),
            ["test"],
        )

        assert "All metrics are within target thresholds" in report

    def test_generated_by_line(self):
        from datetime import datetime

        metrics = CoalescingMetrics(
            total_runs=0,
            cancelled_runs=0,
            race_conditions=0,
            successful_coalescing=0,
            coalescing_effectiveness=0.0,
            race_condition_rate=0.0,
            avg_cancellation_time=0.0,
        )

        report = format_markdown_report(
            metrics,
            [],
            [],
            datetime(2026, 1, 1, tzinfo=UTC),
            datetime(2026, 1, 31, tzinfo=UTC),
            [],
        )

        assert "measure_workflow_coalescing.py" in report


# ---------------------------------------------------------------------------
# Tests: WorkflowRun dataclass
# ---------------------------------------------------------------------------


class TestWorkflowRun:
    def test_from_api(self):
        data = {
            "id": 42,
            "name": "test-workflow",
            "created_at": "2026-01-01T10:00:00Z",
            "updated_at": "2026-01-01T10:05:00Z",
            "conclusion": "success",
            "event": "push",
            "head_branch": "main",
            "pull_requests": [{"number": 1}],
        }
        run = WorkflowRun.from_api(data)
        assert run.id == 42
        assert run.name == "test-workflow"
        assert run.conclusion == "success"
        assert run.event == "push"
        assert run.head_branch == "main"
        assert len(run.pull_requests) == 1

    def test_from_api_missing_fields(self):
        run = WorkflowRun.from_api({})
        assert run.id == 0
        assert run.name == ""
        assert run.conclusion is None
        assert run.pull_requests == []

    def test_datetime_parsing(self):
        run = _make_run(
            created_at="2026-01-15T08:30:00Z",
            updated_at="2026-01-15T08:35:00Z",
        )
        assert run.created_dt.year == 2026
        assert run.created_dt.month == 1
        assert run.created_dt.day == 15
        assert run.created_dt.hour == 8
        assert run.created_dt.minute == 30
        elapsed = (run.updated_dt - run.created_dt).total_seconds()
        assert elapsed == 300.0


# ---------------------------------------------------------------------------
# Tests: Main function
# ---------------------------------------------------------------------------


class TestMain:
    def test_main_no_runs_exits_0(self):
        with (
            patch(
                "measure_workflow_coalescing.test_prerequisites",
            ),
            patch(
                "measure_workflow_coalescing.get_repository_context",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "measure_workflow_coalescing.get_workflow_runs",
                return_value=[],
            ),
        ):
            rc = main(["--since", "7", "--repository", "o/r"])
        assert rc == 0

    def test_main_json_output(self, tmp_path):
        runs = [_make_run(id=1, conclusion="success")]
        output_file = tmp_path / "out.json"

        with (
            patch(
                "measure_workflow_coalescing.test_prerequisites",
            ),
            patch(
                "measure_workflow_coalescing.get_repository_context",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "measure_workflow_coalescing.get_workflow_runs",
                return_value=runs,
            ),
        ):
            rc = main(
                [
                    "--since",
                    "7",
                    "--repository",
                    "o/r",
                    "--output",
                    "json",
                    "--output-path",
                    str(output_file),
                ]
            )

        assert rc == 0
        assert output_file.exists()
        import json

        data = json.loads(output_file.read_text())
        assert "Metrics" in data
        assert data["Runs"] == 1

    def test_main_markdown_output(self, tmp_path):
        runs = [_make_run(id=1, conclusion="cancelled")]
        output_file = tmp_path / "report.md"

        with (
            patch(
                "measure_workflow_coalescing.test_prerequisites",
            ),
            patch(
                "measure_workflow_coalescing.get_repository_context",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "measure_workflow_coalescing.get_workflow_runs",
                return_value=runs,
            ),
        ):
            rc = main(
                [
                    "--since",
                    "7",
                    "--repository",
                    "o/r",
                    "--output",
                    "markdown",
                    "--output-path",
                    str(output_file),
                ]
            )

        assert rc == 0
        assert output_file.exists()
        content = output_file.read_text()
        assert "# Workflow Run Coalescing Metrics" in content

    def test_main_error_exits_1(self):
        with patch(
            "measure_workflow_coalescing.test_prerequisites",
            side_effect=RuntimeError("gh not found"),
        ):
            rc = main(["--repository", "o/r"])
        assert rc == 1

    def test_main_summary_output(self):
        runs = [_make_run(id=1, conclusion="success")]

        with (
            patch(
                "measure_workflow_coalescing.test_prerequisites",
            ),
            patch(
                "measure_workflow_coalescing.get_repository_context",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "measure_workflow_coalescing.get_workflow_runs",
                return_value=runs,
            ),
        ):
            rc = main(
                [
                    "--since",
                    "7",
                    "--repository",
                    "o/r",
                    "--output",
                    "summary",
                ]
            )

        assert rc == 0


# ---------------------------------------------------------------------------
# Tests: Default workflows list
# ---------------------------------------------------------------------------


class TestDefaultWorkflows:
    def test_default_workflows_pin_real_run_names(self):
        assert DEFAULT_WORKFLOWS == [
            "Duplicate Code Detection",
            "Dependency Hygiene",
            "Workflow Failure Alert",
            "Spec-to-Implementation Validation",
            "PR Validation",
            "Label PR",
            "Memory Health",
            "CodeQL Analysis",
            "Vernacular Gate",
            "Vernacular Suggestions",
            "Cradle Sandbox",
            "Serena Start",
        ]

    def test_default_workflows_count(self):
        assert len(DEFAULT_WORKFLOWS) == 12

    def test_each_default_matches_exactly_one_real_workflow(self):
        workflows_dir = _SCRIPTS_DIR.parent / "workflows"
        names = []
        for path in sorted(workflows_dir.glob("*.yml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            names.append(data.get("name"))
        for entry in DEFAULT_WORKFLOWS:
            assert names.count(entry) == 1, f"{entry!r} matches {names.count(entry)} workflows"

    def test_find_unmatched_reports_stems_and_missing(self, tmp_path):
        (tmp_path / "a.yml").write_text("name: Alpha\non: push\n", encoding="utf-8")
        (tmp_path / "b.yml").write_text("name: Dup\non: push\n", encoding="utf-8")
        (tmp_path / "c.yaml").write_text("name: Dup\non: push\n", encoding="utf-8")
        (tmp_path / "d.yml").write_text("on: push\n", encoding="utf-8")
        (tmp_path / "e.yml").write_text("- not\n- a mapping\n", encoding="utf-8")
        result = find_unmatched_workflows(["Alpha", "alpha", "a", "Dup", ""], tmp_path)
        assert result == ["alpha", "a", "Dup", ""]

    def test_load_workflow_names_agrees_with_yaml_for_every_real_workflow(self):
        workflows_dir = _SCRIPTS_DIR.parent / "workflows"
        expected = []
        for path in sorted(workflows_dir.glob("*.y*ml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            expected.append(data.get("name") or f".github/workflows/{path.name}")
        assert load_workflow_names(workflows_dir) == expected

    def test_load_workflow_names_strips_quotes(self, tmp_path):
        (tmp_path / "q.yml").write_text('name: "Quoted One"\n', encoding="utf-8")
        (tmp_path / "s.yml").write_text("name: 'Single'\n", encoding="utf-8")
        (tmp_path / "e.yml").write_text('name: ""\n', encoding="utf-8")
        assert load_workflow_names(tmp_path) == [
            ".github/workflows/e.yml",
            "Quoted One",
            "Single",
        ]

    def test_load_workflow_names_falls_back_to_path_without_name(self, tmp_path):
        (tmp_path / "d.yml").write_text("on: push\n", encoding="utf-8")
        assert load_workflow_names(tmp_path) == [".github/workflows/d.yml"]

    def test_main_unmatched_default_exits_2(self, capsys):
        with patch.object(_mod, "DEFAULT_WORKFLOWS", ["pr-validation"]):
            rc = main(["--repository", "o/r"])
        assert rc == 2
        err = capsys.readouterr().err
        assert "Examined 1 default workflow names, 1 unmatched" in err
        assert "pr-validation" in err

    def test_main_prints_examined_count_for_defaults(self, capsys):
        with patch.object(_mod, "test_prerequisites", side_effect=RuntimeError("stop")):
            rc = main(["--repository", "o/r"])
        assert rc == 1
        assert "Examined 12 default workflow names, 0 unmatched" in capsys.readouterr().err

    def test_explicit_workflows_skip_default_validation(self, capsys):
        with patch.object(_mod, "test_prerequisites", side_effect=RuntimeError("stop")):
            rc = main(["--repository", "o/r", "--workflows", "anything"])
        assert rc == 1
        assert "Examined" not in capsys.readouterr().err


class TestGetWorkflowRunsMatching:
    def _run_json(self, names):
        import json

        return json.dumps(
            [
                {
                    "id": i,
                    "name": n,
                    "created_at": "2026-01-02T00:00:00Z",
                    "updated_at": "2026-01-02T00:01:00Z",
                    "conclusion": "success",
                    "event": "push",
                    "head_branch": "main",
                    "pull_requests": [],
                }
                for i, n in enumerate(names)
            ]
        )

    def test_exact_match_only(self):
        from datetime import datetime

        payload = self._run_json(["PR Validation", "Validate PR Validation x", "pr-validation"])
        fake = SimpleNamespace(returncode=0, stdout=payload, stderr="")
        with patch.object(_mod.subprocess, "run", return_value=fake) as run:
            runs = _mod.get_workflow_runs(
                "o", "r", datetime(2026, 1, 1, tzinfo=UTC), ["PR Validation"]
            )
        assert [r.name for r in runs] == ["PR Validation"]
        assert run.call_args.kwargs["encoding"] == "utf-8"
        assert run.call_args.kwargs["errors"] == "replace"


# ---------------------------------------------------------------------------
# Tests: prerequisite check classification (issue #3139)
# ---------------------------------------------------------------------------


_CHECK_PREREQUISITES = _mod.test_prerequisites
# Imported from the library rather than read off the module. The script no
# longer names individual statuses: it delegates the remedy to
# describe_gh_auth_failure, so a status added to the enum later arrives with
# its own wording instead of a local denylist's fallback
# (Copilot review on PR #5509).
_GhAuthStatus = GhAuthStatus


class TestPrerequisiteAuthClassification:
    """`gh auth status` exits nonzero for far more than a bad token.

    Collapsing that to "GitHub CLI is not authenticated. Run: gh auth login"
    tells an operator to rotate a working secret during a GitHub outage or a
    quota window, which is verbatim the issue #3139 misdiagnosis.
    """

    def _run(self, status, detail=""):
        with (
            patch(
                "measure_workflow_coalescing.subprocess.run",
                return_value=SimpleNamespace(returncode=0, stdout="", stderr=""),
            ),
            patch(
                "measure_workflow_coalescing.check_gh_auth",
                return_value=GhAuthResult(status, detail),
            ),
        ):
            _CHECK_PREREQUISITES()

    def test_authenticated_passes(self):
        self._run(_GhAuthStatus.AUTHENTICATED)

    def test_bad_credentials_still_name_gh_auth_login(self):
        with pytest.raises(RuntimeError, match="gh auth login"):
            self._run(_GhAuthStatus.INVALID_CREDENTIALS)

    @pytest.mark.parametrize(
        "status",
        [
            _GhAuthStatus.RATE_LIMITED,
            _GhAuthStatus.SECONDARY_RATE_LIMITED,
            _GhAuthStatus.TRANSIENT_ERROR,
        ],
    )
    def test_upstream_conditions_never_blame_the_token(self, status):
        with pytest.raises(RuntimeError) as exc:
            self._run(status, "gh: API rate limit exceeded (HTTP 403)")

        assert "gh auth login" not in str(exc.value)
        assert "not an authentication failure" in str(exc.value)

    def test_a_session_refusal_is_not_offered_as_retryable(self):
        """TRANSPORT_BLOCKED reached the retry arm of a denylist.

        The previous shape named MISSING_GH and INVALID_CREDENTIALS and sent
        everything else to "Retry shortly", so a status added to the enum after
        that branch was written inherited the wrong remedy. A refused session
        has no reset, and telling an operator to wait it out is the
        misdiagnosis this whole change exists to stop
        (Copilot review on PR #5509).
        """
        with pytest.raises(RuntimeError) as exc:
            self._run(_GhAuthStatus.TRANSPORT_BLOCKED, "HTTP 403")

        message = str(exc.value)
        assert "Retry shortly" not in message
        # Not a bare absence check on "gh auth login": this message names that
        # command deliberately, to say it is the wrong remedy. Asserting the
        # phrase is missing would fail on correct wording and pass on a message
        # that simply omitted the guidance.
        assert "Repairing the credential cannot clear it" in message
        assert "mcp__github__" in message

    def test_a_missing_cli_is_not_told_to_authenticate(self):
        """Control: delegating the wording must not flatten the statuses.

        The earlier form asserted only that "not installed" appeared, which
        the shared describer satisfies while also saying "Run 'gh auth login'
        first". Both of that sentence's clauses are wrong for an absent
        binary: it is not "not authenticated", and logging in cannot install
        it. Asserting the substring passed straight through the regression,
        so this asserts the remedy instead (Copilot review on PR #5509).
        """
        with pytest.raises(RuntimeError) as exc:
            self._run(_GhAuthStatus.MISSING_GH)

        message = str(exc.value)
        assert "not installed" in message
        assert "gh auth login" not in message
        assert "not authenticated" not in message
