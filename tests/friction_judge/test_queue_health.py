"""Queue health: counts, drift, orphan candidates, truncation, and the CLI exit codes."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING, NamedTuple, cast

import pytest

from scripts.friction_judge import __main__ as cli
from scripts.friction_judge import cycle, queue_health
from scripts.friction_judge.github_io import GitHub, GitHubError
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from scripts.friction_judge.github_io import Runner
    from scripts.friction_judge.queue_health import Counts
    from scripts.friction_judge.review_rate import MonthRate
    from scripts.friction_judge.schema import IssueRow

NOW = datetime(2026, 12, 18, 16, 30, tzinfo=UTC)
LIST = "list_issues.py"
PR_CHECK = "check_existing_pr_for_issue.py"


@pytest.fixture(autouse=True)
def _no_merged_pull_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the pull request search off the network. ``test_review_rate.py`` covers it."""
    monkeypatch.setattr(queue_health, "monthly_rates", lambda _owner, _repo, _now: [])


class Completed(NamedTuple):
    returncode: int
    stdout: str
    stderr: str = ""


def issue(number: int, age_days: float = 1, assignees: Sequence[str] = ()) -> IssueRow:
    created = NOW.timestamp() - age_days * 86400
    return {
        "number": number,
        "title": f"issue {number}",
        "url": f"https://example.test/{number}",
        "assignees": list(assignees),
        "createdAt": datetime.fromtimestamp(created, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


class FakeQueue:
    """A runner that answers each github skill script from a table, and records the calls."""

    def __init__(self) -> None:
        self.open: list[IssueRow] = []
        self.unmilestoned: list[IssueRow] = []
        self.release: list[IssueRow] = []
        self.opened: list[IssueRow] = []
        self.closed: list[IssueRow] = []
        self.truncated: set[str] = set()
        self.with_pr: set[int] = set()
        self.pr_check_fails = False
        self.pr_exit = 3
        self.pr_error = "api down"
        self.list_fails = False
        self.list_exit = 3
        self.calls: list[list[str]] = []

    def _list(self, args: list[str]) -> Completed:
        if self.list_fails:
            return Completed(self.list_exit, json.dumps({"Success": False, "Error": "api down"}))
        search = args[args.index("--search") + 1] if "--search" in args else ""
        if search.startswith("is:issue is:open milestone:"):
            name, rows = "release", self.release
        elif "no:milestone" in search:
            name, rows = "unmilestoned", self.unmilestoned
        elif "created:>=" in search:
            name, rows = "opened", self.opened
        elif "closed:>=" in search:
            name, rows = "closed", self.closed
        else:
            name, rows = "open", self.open
        data = {"issues": rows, "count": len(rows), "truncated": name in self.truncated}
        return Completed(0, json.dumps({"Success": True, "Data": data, "Error": None}))

    def _pr(self, args: list[str]) -> Completed:
        number = int(args[args.index("--issue") + 1])
        claimed = {"existing_pr_count": 1, "existing_prs": [{"number": 9}]}
        clear = {"existing_pr_count": 0, "existing_prs": []}
        code, envelope = 0, {"Success": True, "Data": clear, "Error": None}
        if self.pr_check_fails:
            code, envelope = self.pr_exit, {"Success": False, "Error": self.pr_error}
        elif number in self.with_pr:
            code, envelope = 1, {"Success": False, "Error": "has PR", "Data": claimed}
        return Completed(code, json.dumps(envelope))

    def __call__(self, argv: Sequence[str]) -> Completed:
        args = list(argv)
        self.calls.append(args)
        return self._list(args) if args[1].endswith(LIST) else self._pr(args)

    def github(self) -> GitHub:
        return GitHub("o", "r", cast("Runner", self))


def counts(**fields: float | None) -> Counts:
    base: Counts = {
        "open": 10,
        "unmilestoned": 0,
        "opened_7d": 3,
        "closed_7d": 3,
        "median_age_days": 5.0,
        "release": 2,
    }
    base.update(cast("Counts", fields))
    return base


# median age


def test_median_age_of_an_odd_list_is_the_middle_age() -> None:
    rows = [issue(1, 1), issue(2, 10), issue(3, 4)]
    expect_equal(queue_health.median_age_days(rows, NOW), 4.0)


def test_median_age_of_an_even_list_averages_the_middle_two() -> None:
    rows = [issue(1, 2), issue(2, 4), issue(3, 6), issue(4, 100)]
    expect_equal(queue_health.median_age_days(rows, NOW), 5.0)


def test_median_age_ignores_a_row_without_a_creation_time() -> None:
    rows: list[IssueRow] = [issue(1, 2), {"number": 2}, issue(3, 4)]
    expect_equal(queue_health.median_age_days(rows, NOW), 3.0)


def test_median_age_is_none_for_an_empty_queue() -> None:
    expect_equal(queue_health.median_age_days([], NOW), None)


# drift


def test_drift_flags_a_growing_queue_when_opened_exceeds_closed() -> None:
    found = queue_health.drift(counts(opened_7d=41, closed_7d=11), closed_truncated=False)
    expect_equal(found, ["growing_queue"])


def test_drift_is_clear_when_opened_equals_closed_and_nothing_is_unmilestoned() -> None:
    expect_equal(queue_health.drift(counts(opened_7d=5, closed_7d=5), closed_truncated=False), [])


def test_drift_is_clear_when_the_queue_shrinks() -> None:
    expect_equal(queue_health.drift(counts(opened_7d=2, closed_7d=9), closed_truncated=False), [])


def test_drift_flags_any_unmilestoned_issue() -> None:
    found = queue_health.drift(counts(unmilestoned=1), closed_truncated=False)
    expect_equal(found, ["unmilestoned"])


def test_drift_reports_both_findings() -> None:
    found = queue_health.drift(
        counts(opened_7d=9, closed_7d=1, unmilestoned=4), closed_truncated=False
    )
    expect_equal(found, ["growing_queue", "unmilestoned"])


def test_a_truncated_closed_list_cannot_prove_growth() -> None:
    found = queue_health.drift(counts(opened_7d=1000, closed_7d=999), closed_truncated=True)
    expect_equal(found, [])


# the report


def test_report_builds_the_health_line_and_counts() -> None:
    queue = FakeQueue()
    queue.open = [issue(1, 2), issue(2, 4), issue(3, 9)]
    queue.release = [issue(1, 2, ["alice"]), issue(2, 4, ["bob"])]
    queue.opened = [issue(n) for n in range(10, 15)]
    queue.closed = [issue(n) for n in range(20, 22)]
    result = queue_health.report(queue.github(), NOW)
    expect_equal(
        result["health_line"],
        "queue 2026-12-18T16:30Z: open=3 unmilestoned=0 opened_7d=5 closed_7d=2 "
        "median_age_days=4.0 v0.7.0=2 DRIFT=growing_queue",
    )
    expect_equal(result["drift"], ["growing_queue"])
    expect_equal(result["counts"]["release"], 2)
    expect_equal(result["generated_at"], "2026-12-18T16:30:00Z")


def test_a_clean_queue_has_no_drift_suffix_and_no_unmilestoned_list() -> None:
    queue = FakeQueue()
    queue.open = [issue(1, 3)]
    queue.opened = [issue(2)]
    queue.closed = [issue(3), issue(4)]
    result = queue_health.report(queue.github(), NOW)
    expect_equal(
        result["health_line"],
        "queue 2026-12-18T16:30Z: open=1 unmilestoned=0 opened_7d=1 closed_7d=2 "
        "median_age_days=3.0 v0.7.0=0",
    )
    expect_equal(result["drift"], [])
    expect_equal(result["unmilestoned"], [])


def test_unmilestoned_issues_are_listed_by_number_without_title() -> None:
    queue = FakeQueue()
    queue.unmilestoned = [issue(7), issue(8)]
    result = queue_health.report(queue.github(), NOW)
    expect_equal([i["number"] for i in result["unmilestoned"]], [7, 8])
    expect_equal(sorted(result["unmilestoned"][0]), ["number", "url"])
    expect_equal(result["drift"], ["unmilestoned"])
    expect("unmilestoned=2" in result["health_line"], "the health line misses the count")


def test_the_window_searches_use_a_timestamp_seven_days_back() -> None:
    queue = FakeQueue()
    queue_health.report(queue.github(), NOW)
    searches = [c[c.index("--search") + 1] for c in queue.calls if "--search" in c]
    expect("is:issue created:>=2026-12-11T16:30:00Z" in searches, f"opened search: {searches}")
    expect("is:issue closed:>=2026-12-11T16:30:00Z" in searches, f"closed search: {searches}")
    expect("is:issue is:open no:milestone" in searches, f"unmilestoned search: {searches}")


# the monthly changes-requested rate


def month(name: str, hits: int, merged: int) -> MonthRate:
    return {
        "month": name,
        "merged": merged,
        "changes_requested": hits,
        "rate": hits / merged,
        "truncated": False,
    }


def test_the_line_reports_two_months_of_the_rate_before_the_drift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rates = [month("2026-10", 45, 752), month("2026-11", 56, 570)]
    asked: list[tuple[str, str, datetime]] = []

    def read(owner: str, repo: str, now: datetime) -> list[MonthRate]:
        asked.append((owner, repo, now))
        return rates

    monkeypatch.setattr(queue_health, "monthly_rates", read)
    queue = FakeQueue()
    queue.opened = [issue(1)]
    result = queue_health.report(queue.github(), NOW)
    expect(
        result["health_line"].endswith(
            "v0.7.0=0 changes_requested_2026-10=45/752(6.0%) "
            "changes_requested_2026-11=56/570(9.8%) DRIFT=growing_queue"
        ),
        result["health_line"],
    )
    expect_equal(result["changes_requested"], rates)
    expect_equal(asked, [("o", "r", NOW)])


@pytest.mark.parametrize("code", [3, 4])
def test_a_failed_rate_read_is_a_github_failure_not_a_missing_field(
    monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    def fail(_owner: str, _repo: str, _now: datetime) -> list[MonthRate]:
        message = "merged pull request search failed: down"
        raise GitHubError(message, exit_code=code)

    monkeypatch.setattr(queue_health, "monthly_rates", fail)
    with pytest.raises(cycle.CycleError) as caught:
        queue_health.report(FakeQueue().github(), NOW)
    expect_equal(caught.value.code, code)


# truncation


def test_a_truncated_list_prints_as_a_lower_bound() -> None:
    queue = FakeQueue()
    queue.open = [issue(n, 5) for n in range(1, 4)]
    queue.truncated = {"open"}
    result = queue_health.report(queue.github(), NOW)
    expect(result["truncated"]["open"], "the open list was not flagged truncated")
    expect(not result["truncated"]["release"], "the release list was flagged truncated")
    expect("open=>=3" in result["health_line"], result["health_line"])
    expect("median_age_days=~5.0" in result["health_line"], result["health_line"])


def test_an_untruncated_list_prints_an_exact_count() -> None:
    queue = FakeQueue()
    queue.open = [issue(1)]
    result = queue_health.report(queue.github(), NOW)
    expect(not any(result["truncated"].values()), "a list reported truncated")
    expect("open=1 " in result["health_line"], result["health_line"])
    expect(">=" not in result["health_line"], result["health_line"])


def test_each_list_reports_its_own_truncation() -> None:
    queue = FakeQueue()
    queue.truncated = {"unmilestoned", "release", "opened", "closed"}
    result = queue_health.report(queue.github(), NOW)
    expect_equal(
        result["truncated"],
        {
            "open": False,
            "unmilestoned": True,
            "release": True,
            "opened_7d": True,
            "closed_7d": True,
        },
    )


# orphan candidates


def test_an_assigned_release_issue_is_not_an_orphan_candidate() -> None:
    queue = FakeQueue()
    queue.release = [issue(1, assignees=["alice"])]
    expect_equal(queue_health.report(queue.github(), NOW)["orphan_candidates"], [])


def test_a_release_issue_with_a_linked_open_pr_is_not_an_orphan_candidate() -> None:
    queue = FakeQueue()
    queue.release = [issue(1)]
    queue.with_pr = {1}
    expect_equal(queue_health.report(queue.github(), NOW)["orphan_candidates"], [])
    [lookup] = [call for call in queue.calls if call[1].endswith(PR_CHECK)]
    expect("--include-current-branch" in lookup, "PR lookup excluded the current branch")


def test_a_release_issue_with_no_assignee_and_no_pr_is_an_orphan_candidate() -> None:
    queue = FakeQueue()
    queue.release = [issue(1, assignees=["alice"]), issue(2, assignees=["alice"]), issue(3)]
    queue.with_pr = {2}
    [orphan] = queue_health.report(queue.github(), NOW)["orphan_candidates"]
    expect_equal(orphan["number"], 3)
    expect_equal(orphan["url"], "https://example.test/3")


def test_an_assigned_issue_costs_no_pr_lookup() -> None:
    queue = FakeQueue()
    queue.release = [issue(1, assignees=["alice"])]
    queue_health.report(queue.github(), NOW)
    expect(not any(c[1].endswith(PR_CHECK) for c in queue.calls), "an assigned issue was looked up")


def test_a_failed_pr_lookup_is_a_github_failure_not_an_orphan() -> None:
    queue = FakeQueue()
    queue.release = [issue(1)]
    queue.pr_check_fails = True
    with pytest.raises(cycle.CycleError) as caught:
        queue_health.report(queue.github(), NOW)
    expect_equal(caught.value.code, 3)


def test_a_failed_list_is_a_github_failure() -> None:
    queue = FakeQueue()
    queue.list_fails = True
    with pytest.raises(cycle.CycleError) as caught:
        queue_health.report(queue.github(), NOW)
    expect_equal(caught.value.code, 3)


# the CLI


def test_the_queue_command_prints_the_report_and_exits_0(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    queue = FakeQueue()
    queue.open = [issue(1)]
    monkeypatch.setattr(cli, "GitHub", lambda _owner, _repo, **_kw: queue.github())
    expect_equal(cli.main(["queue"]), 0)
    printed = json.loads(capsys.readouterr().out)
    expect(printed["health_line"].startswith("queue "), printed["health_line"])
    expect_equal(printed["counts"]["open"], 1)


def test_the_queue_command_exits_0_when_the_queue_drifts(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    queue = FakeQueue()
    queue.unmilestoned = [issue(5)]
    monkeypatch.setattr(cli, "GitHub", lambda _owner, _repo, **_kw: queue.github())
    expect_equal(cli.main(["queue"]), 0)
    expect_equal(json.loads(capsys.readouterr().out)["drift"], ["unmilestoned"])


def test_the_queue_command_exits_3_when_github_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    queue = FakeQueue()
    queue.list_fails = True
    monkeypatch.setattr(cli, "GitHub", lambda _owner, _repo, **_kw: queue.github())
    expect_equal(cli.main(["queue"]), 3)
    expect("GitHub failed" in capsys.readouterr().err, "stderr misses the failure")


def test_the_queue_command_exits_4_when_github_rejects_the_credentials(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    queue = FakeQueue()
    queue.list_fails = True
    queue.list_exit = 4
    monkeypatch.setattr(cli, "GitHub", lambda _owner, _repo, **_kw: queue.github())
    expect_equal(cli.main(["queue"]), 4)
    expect("GitHub failed" in capsys.readouterr().err, "stderr misses the failure")


@pytest.mark.parametrize(
    ("script_exit", "detail", "expected_exit"),
    [
        (4, "Bad credentials (HTTP 401)", 4),
        (3, "Resource not accessible by personal access token (HTTP 403)", 4),
        (3, "Resource not accessible by personal access token. API rate limit exceeded", 3),
    ],
)
def test_the_queue_distinguishes_pr_lookup_auth_failures(
    script_exit: int, detail: str, expected_exit: int
) -> None:
    queue = FakeQueue()
    queue.release = [issue(1)]
    queue.pr_check_fails = True
    queue.pr_exit = script_exit
    queue.pr_error = detail
    with pytest.raises(cycle.CycleError) as caught:
        queue_health.report(queue.github(), NOW)
    expect_equal(caught.value.code, expected_exit)


def test_the_queue_command_exits_2_for_an_unreadable_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = f"{tmp_path}/none.json"
    expect_equal(cli.main(["--config", missing, "queue"]), 2)
    expect("cannot read config" in capsys.readouterr().err, "stderr misses the config error")


def _config_without(tmp_path: Path, **changes: object) -> Path:
    config = json.loads(cycle.DEFAULT_CONFIG.read_text(encoding="utf-8"))
    config.pop("milestone_default")
    config.pop("release_milestone")
    config.update(changes)
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    return path


def test_a_config_without_milestone_default_uses_future(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[str | None] = []

    def factory(owner: str, repo: str, milestone: str | None = None) -> GitHub:
        built.append(milestone)
        return GitHub(owner, repo, cast("Runner", FakeQueue()))

    monkeypatch.setattr(cli, "GitHub", factory)
    expect_equal(cli.main(["--config", str(_config_without(tmp_path)), "queue"]), 0)
    expect_equal(built, ["Future"])


@pytest.mark.parametrize("value", ["", "   ", None, 7, ["Future"]])
def test_a_blank_or_non_string_milestone_default_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], value: object
) -> None:
    path = _config_without(tmp_path, milestone_default=value)
    expect_equal(cli.main(["--config", str(path), "queue"]), 2)
    expect("milestone_default" in capsys.readouterr().err, "stderr misses the config key")


def test_the_release_milestone_is_read_from_the_report_argument() -> None:
    queue = FakeQueue()
    queue.release = [issue(1), issue(2)]
    result = queue_health.report(queue.github(), NOW, "2027")
    expect(
        any('is:issue is:open milestone:"2027"' in call for call in queue.calls),
        "missing release milestone title search",
    )
    expect("2027=2" in result["health_line"], result["health_line"])
    expect_equal(result["counts"]["release"], 2)


def test_the_cli_passes_the_configured_release_milestone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue = FakeQueue()
    monkeypatch.setattr(cli, "GitHub", lambda _owner, _repo, **_kw: queue.github())
    path = _config_without(tmp_path, milestone_default="Future", release_milestone="v0.9.0")
    expect_equal(cli.main(["--config", str(path), "queue"]), 0)
    expect(
        any('is:issue is:open milestone:"v0.9.0"' in call for call in queue.calls),
        "missing configured release milestone search",
    )


def test_a_config_without_release_milestone_uses_v070(tmp_path: Path) -> None:
    config = cycle.load_config(_config_without(tmp_path, milestone_default="Future"))
    expect_equal(config["release_milestone"], "v0.7.0")


@pytest.mark.parametrize("value", ["", "  ", None, 7])
def test_a_blank_or_non_string_release_milestone_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], value: object
) -> None:
    path = _config_without(tmp_path, milestone_default="Future", release_milestone=value)
    expect_equal(cli.main(["--config", str(path), "queue"]), 2)
    expect("release_milestone" in capsys.readouterr().err, "stderr misses the config key")
