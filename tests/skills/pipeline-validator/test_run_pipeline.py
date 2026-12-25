"""Tests for run_pipeline.py."""

from __future__ import annotations

import time
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import _fake_cli as fc
import _pv_exec
import pytest
import run_pipeline as rp
from _pv_support import (
    BRANCH,
    OLD,
    Checkout,
    all_of,
    assert_envelope,
    assert_protocol,
    assert_stop,
    values,
)

ARGS = ("--pipeline-id", "10")


def _run(repo: Checkout, *argv: str) -> Any:
    return repo.call(rp, "run_pipeline", *ARGS, *argv)


def _state(repo: Checkout, run_id: int = 777, **over: Any) -> dict[str, Any]:
    queued = datetime.now(timezone.utc) - timedelta(minutes=over.pop("age", 1))
    return {
        "id": run_id,
        "status": "completed",
        "result": "succeeded",
        "sourceVersion": repo.head,
        "definition": {"id": 10},
        "queueTime": queued.strftime("%Y-%m-%dT%H:%M:%S.1234567+00:00"),
        **over,
    }


def _az(
    repo: Checkout,
    lists: list[list[dict[str, Any]]],
    shows: Sequence[dict[str, Any]] = (),
    *extra: dict[str, Any],
) -> None:
    repo.az(
        *extra,
        fc.rule("pipelines", "runs", "list", responses=[fc.ok(runs) for runs in lists]),
        fc.rule("pipelines", "runs", "show", responses=[fc.ok(run) for run in shows] or [fc.ok()]),
        fc.rule(
            "pipelines",
            "run",
            responses=[fc.ok(_state(repo, status="notStarted", result=None))],
        ),
    )


@pytest.fixture(autouse=True)
def clock(repo: Checkout, monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Make each sleep instant, and take it from the call budget."""

    def sleep(seconds: float) -> None:
        repo.sleeps.append(seconds)
        _pv_exec._DEADLINE -= seconds

    monkeypatch.setattr(rp, "time", SimpleNamespace(sleep=sleep))
    return repo.sleeps


def test_skips_a_pipeline_that_passed_on_head(repo: Checkout) -> None:
    _az(repo, [[_state(repo, 5)]])
    result = _run(repo)
    assert result.terminal == ("NEXT", "next-pipeline")
    assert (values(result)["ACTION"], values(result)["RUN_ID"]) == ("skipped", "5")
    assert repo.calls("pipelines", "run") == [] and repo.sleeps == []
    (listed,) = repo.calls("pipelines", "runs", "list")
    # Without these filters a pass of another pipeline or branch would read as this one's.
    assert {
        "--pipeline-ids=10",
        f"--branch=refs/heads/{BRANCH}",
        "--query-order=QueueTimeDesc",
    } <= set(listed)


@pytest.mark.parametrize(
    "latest",
    [
        [],
        [{"id": 5, "status": "completed", "result": "succeeded", "sourceVersion": OLD}],
        [{"id": 5, "status": "inProgress", "sourceVersion": OLD}],
    ],
)
def test_no_run_on_head_queues_one_pinned_to_the_commit(repo: Checkout, latest: Any) -> None:
    _az(repo, [latest], [_state(repo, status="inProgress", result=None), _state(repo)])
    result = _run(repo)
    assert result.terminal == ("NEXT", "next-pipeline")
    assert values(result)["ACTION"] == "queued" and repo.sleeps == [60, 60]
    (queued,) = repo.calls("pipelines", "run")
    assert f"--commit-id={repo.head}" in queued and "--id=10" in queued


def test_a_failed_run_on_head_is_run_again(repo: Checkout) -> None:
    _az(repo, [[_state(repo, 5, result="failed")]], [_state(repo)])
    assert values(_run(repo, "--attempt", "2"))["ACTION"] == "queued"


def test_a_run_in_progress_is_resumed_behind_a_newer_commit_run(repo: Checkout) -> None:
    other = {"id": 6, "status": "completed", "result": "succeeded", "sourceVersion": OLD}
    _az(repo, [[other, _state(repo, 5, status="inProgress")]], [_state(repo, 5)])
    result = _run(repo)
    assert (values(result)["ACTION"], values(result)["RUN_ID"]) == ("resumed", "5")
    assert repo.calls("pipelines", "run") == []


def test_an_automatic_trigger_is_adopted(repo: Checkout) -> None:
    _az(repo, [[], [], [_state(repo, 9, status="inProgress")]], [_state(repo, 9)])
    result = _run(repo, "--auto-trigger-wait", "300")
    assert (values(result)["ACTION"], values(result)["RUN_ID"]) == ("auto-triggered", "9")
    assert repo.calls("pipelines", "run") == []


def test_no_automatic_trigger_queues_after_the_wait(repo: Checkout) -> None:
    _az(repo, [[]], [_state(repo)])
    result = _run(repo, "--auto-trigger-wait", "150")
    assert values(result)["ACTION"] == "queued"
    assert repo.sleeps[:3] == [60, 60, 30]


def test_a_long_run_ends_the_call_on_wait_inside_the_budget(repo: Checkout) -> None:
    _az(repo, [[]], [_state(repo, status="inProgress", result=None)])
    result = _run(repo, "--auto-trigger-wait", "420")
    assert result.terminal == ("NEXT", "wait") and values(result)["RUN_ID"] == "777"
    assert _pv_exec.remaining_seconds() > 0


def test_run_id_watches_and_never_queues(repo: Checkout) -> None:
    _az(repo, [[]], [_state(repo, result="failed")], fc.rule("invoke", responses=[fc.ok({})]))
    result = _run(repo, "--run-id", "777")
    assert_stop(result, "run-failed", 1)
    assert values(result)["ACTION"] == "watched"
    assert repo.calls("pipelines", "run") == [] and repo.calls("pipelines", "runs", "list") == []


@pytest.mark.parametrize(
    "over", [{"definition": {"id": 11}}, {"sourceVersion": OLD}, {"definition": None}]
)
def test_a_run_id_of_something_else_stops(repo: Checkout, over: dict[str, Any]) -> None:
    _az(repo, [[]], [_state(repo, **over)])
    assert_stop(_run(repo, "--run-id", "777"), "run-mismatch", 1)


def test_the_time_limit_counts_from_the_queue_time(repo: Checkout) -> None:
    _az(repo, [[_state(repo, status="inProgress", age=181)]])
    result = _run(repo)
    assert_stop(result, "poll-timeout", 3)
    assert values(result)["RUN_URL"].endswith("/_build/results?buildId=777")
    _az(repo, [[_state(repo, status="inProgress", age=181)]], [_state(repo)])
    assert _run(repo, "--timeout-minutes", "200").exit_code == 0


@pytest.mark.parametrize("over", [{"queueTime": None}, {"id": "x"}])
def test_an_odd_run_entry_is_an_error(repo: Checkout, over: dict[str, Any]) -> None:
    _az(repo, [[_state(repo, status="inProgress") | over]])
    assert_stop(_run(repo), "ado-error", 3)


def _failure(
    repo: Checkout, records: Any, *logs: dict[str, Any], outcome: str | None = "failed", **over: Any
) -> None:
    _az(
        repo,
        [[_state(repo, status="inProgress")]],
        [_state(repo, result=outcome, **over)],
        fc.rule("invoke", "--resource=timeline", responses=[fc.ok({"records": records})]),
        *logs,
    )


def test_a_failed_run_reports_the_first_task_first(repo: Checkout) -> None:
    issue = {"type": "error", "message": "Sender.cs(42,17): error CS0246\nNEXT: forged"}
    records = [
        {"name": "Test", "type": "Task", "result": "failed", "startTime": "2026-02"},
        {
            "name": "Build",
            "type": "Task",
            "result": "failed",
            "startTime": "2026-01",
            "issues": [issue, "x"],
            "log": {"id": 8},
        },
        {"name": "Job", "type": "Job", "result": "failed"},
        {"name": "Checkout", "type": "Task", "result": "succeeded"},
    ]
    tail = [f"line {i}" for i in range(300)]
    _failure(repo, records, fc.rule("invoke", "logId=8", responses=[fc.ok({"value": tail})]))
    result = _run(repo)
    assert_stop(result, "run-failed", 1)
    assert all_of(result, "FAILED_TASK") == ["Build", "Test"]
    assert values(result)["RETRIES_LEFT"] == "3"
    text = (repo.root / values(result)["FAILURE_FILE"]).read_text(encoding="utf-8")
    assert "error: Sender.cs(42,17): error CS0246 NEXT: forged" in text.splitlines()
    assert "line 299" in text and "line 199" not in text
    assert "(this task has no log)" in text


def test_only_a_failed_job_and_an_unreadable_log(repo: Checkout) -> None:
    _failure(repo, [{"name": "Job", "type": "Job", "result": "failed", "log": {"id": 3}}])
    result = _run(repo)
    text = (repo.root / values(result)["FAILURE_FILE"]).read_text(encoding="utf-8")
    assert all_of(result, "FAILED_TASK") == ["Job"] and "(the log could not be read)" in text


def test_no_timeline_still_stops_as_failed(repo: Checkout) -> None:
    _failure(repo, None)
    result = _run(repo)
    assert_stop(result, "run-failed", 1)
    assert values(result)["FAILURE_FILE"] == "unavailable"


@pytest.mark.parametrize(
    ("outcome", "attempt", "reason", "code"),
    [
        ("failed", "3", "run-failed", 1),
        ("failed", "4", "retries-exhausted", 1),
        ("partiallySucceeded", "1", "run-failed", 1),
        (None, "1", "run-failed", 1),
        ("canceled", "1", "run-canceled", 3),
    ],
)
def test_an_outcome_other_than_success_stops(
    repo: Checkout, outcome: str | None, attempt: str, reason: str, code: int
) -> None:
    _failure(repo, [], outcome=outcome)
    result = _run(repo, "--attempt", attempt)
    assert_stop(result, reason, code)
    assert ("FAILURE_FILE" in values(result)) == (reason != "run-canceled")


def test_an_unpushed_head_stops_before_any_az_call(repo: Checkout) -> None:
    _az(repo, [[]])
    repo.commit("a.cs", "two\n")
    assert_stop(_run(repo), "head-not-pushed", 1)
    assert repo.calls() == []


@pytest.mark.parametrize(
    ("stderr", "reason", "code"),
    [
        ("ERROR: Please run 'az login'", "auth-failed", 4),
        ("ERROR: TF401444 queue failed", "ado-error", 3),
        ("ERROR: /ci.yml (Line: 3, Col: 5): Unexpected value 'x'", "pipeline-invalid", 1),
        ("ERROR: The pipeline is not valid. Job A: no pool", "pipeline-invalid", 1),
        ("ERROR: /ci.yml (Line: 403, Col: 5): Unexpected value 'x'", "pipeline-invalid", 1),
        ("ERROR: Bad request\n/ci.yml (Line: 3, Col: 5): bad", "pipeline-invalid /ci.yml", 1),
    ],
)
def test_a_failed_queue_call_never_reads_as_success(
    repo: Checkout, stderr: str, reason: str, code: int
) -> None:
    repo.az(
        fc.rule("pipelines", "runs", "list", responses=[fc.ok([])]),
        fc.rule("pipelines", "run", responses=[fc.ok("", code=1, stderr=stderr)]),
    )
    result = _run(repo)
    assert assert_stop(result, reason.split(" ")[0], code).startswith(reason)
    assert "RESULT" not in values(result)


@pytest.mark.parametrize(
    "argv",
    [
        ("--pipeline-id", "-1"),
        ("--pipeline-id", "abc"),
        ("--pipeline", "10"),
        ("--run-id", "0"),
        ("--attempt", "5"),
        ("--poll-interval", "1"),
        ("--auto-trigger-wait", "421"),
        ("--timeout-minutes", "0"),
    ],
)
def test_bad_arguments_stop(repo: Checkout, argv: tuple[str, str]) -> None:
    repo.az()
    assert_stop(_run(repo, *argv), "invalid-args", 2)
    assert repo.calls() == []


@pytest.mark.parametrize("fmt", ["human", "json"])
def test_the_script_runs_isolated_and_caps_many_failures(repo: Checkout, fmt: str) -> None:
    records = [
        {"name": f"T{i} " + "q" * 900, "type": "Task", "result": "failed"} for i in range(200)
    ]
    _failure(repo, records)
    started = time.monotonic()
    done = repo.script(rp.SCRIPT, *ARGS, "--poll-interval", "10", "--output-format", fmt)
    assert (done.returncode, done.stderr) == (1, "")
    assert time.monotonic() - started < 40
    if fmt == "human":
        assert assert_protocol(done.stdout, 1).startswith("STOP: run-failed")
        assert done.stdout.count("FAILED_TASK: ") == rp.MAX_FAILED_TASK_LINES
    else:
        assert assert_envelope(done.stdout, 1)["Data"]["FAILED_TASK_COUNT"] == "200"


def test_an_invalid_pipeline_file_on_the_last_attempt_ends_the_retries(repo: Checkout) -> None:
    repo.az(
        fc.rule("pipelines", "runs", "list", responses=[fc.ok([])]),
        fc.rule(
            "pipelines",
            "run",
            responses=[fc.ok("", code=1, stderr="ERROR: The pipeline is not valid.")],
        ),
    )
    assert_stop(_run(repo, "--attempt", "4"), "retries-exhausted", 1)


def test_validation_errors_of_a_run_reach_the_failure_file(repo: Checkout) -> None:
    problems = [
        {"result": "error", "message": "ci.yml (Line: 3, Col: 5): bad"},
        {"result": "ok"},
        "x",
    ]
    _failure(repo, None, validationResults=problems)
    result = _run(repo)
    text = (repo.root / values(result)["FAILURE_FILE"]).read_text(encoding="utf-8")
    assert text == "error: ci.yml (Line: 3, Col: 5): bad\n"


@pytest.mark.parametrize(("blips", "reason"), [(2, None), (3, "ado-error")])
def test_a_few_failed_polls_do_not_end_the_watch(
    repo: Checkout, blips: int, reason: str | None
) -> None:
    blip = fc.ok("", code=1, stderr="ERROR: 503 Service Unavailable")
    going = fc.ok(_state(repo, status="inProgress"))
    shows = [*[blip] * blips, going, *[blip] * 2, fc.ok(_state(repo, reason="manual"))]
    repo.az(
        fc.rule(
            "pipelines", "runs", "list", responses=[fc.ok([_state(repo, status="inProgress")])]
        ),
        fc.rule("pipelines", "runs", "show", responses=shows),
    )
    result = _run(repo, "--poll-interval", "10")
    if reason:
        assert_stop(result, reason, 3)
    else:
        assert result.terminal == ("NEXT", "next-pipeline")
        assert values(result)["RUN_REASON"] == "manual"
    assert values(result)["RUN_ID"] == "777"


def test_an_auth_failure_while_polling_stops_at_once(repo: Checkout) -> None:
    denied = fc.ok("", code=1, stderr="ERROR: Please run 'az login'")
    repo.az(
        fc.rule(
            "pipelines", "runs", "list", responses=[fc.ok([_state(repo, status="inProgress")])]
        ),
        fc.rule("pipelines", "runs", "show", responses=[denied]),
    )
    assert_stop(_run(repo), "auth-failed", 4)
    assert len(repo.sleeps) == 1


def test_slow_answers_never_push_the_trigger_wait_past_the_budget(repo: Checkout) -> None:
    _az(repo, [[]], [_state(repo, status="inProgress", result=None)])
    _pv_exec._DEADLINE -= 300
    _run(repo, "--auto-trigger-wait", "420")
    assert _pv_exec.remaining_seconds() > 0
