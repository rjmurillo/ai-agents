#!/usr/bin/env python3
"""Tests for run_pipeline.py."""

from __future__ import annotations

import time
from types import SimpleNamespace
from typing import TYPE_CHECKING

import fake_cli as fc
import pytest
import run_pipeline as rp
from pv_exec import Budget
from pv_support import (
    BRANCH,
    OLD,
    REPO,
    Checkout,
    all_of,
    check_envelope,
    check_next,
    check_protocol,
    check_stop,
    expect_in,
    expect_start,
    git,
    values,
)

from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from fake_cli import Json, JsonValue
    from pv_protocol import Result

ARGS = ("--pipeline-id", "10")
CALL_LIMIT_SECONDS = 40
LISTED = fc.rule(
    "pipelines",
    "list",
    responses=[fc.ok([{"id": 10, "name": f"{REPO}-PR"}, {"id": 99, "name": f"{REPO}-Official"}])],
)


def _run(repo: Checkout, *argv: str) -> Result:
    return repo.call(rp, "run_pipeline", *ARGS, *argv)


def _state(repo: Checkout, run_id: int = 777, age: int = 1, **over: JsonValue) -> Json:
    queued = time.gmtime(time.time() - 60 * age)
    return {
        "id": run_id,
        "status": "completed",
        "result": "succeeded",
        "sourceVersion": repo.head,
        "definition": {"id": 10},
        "queueTime": time.strftime("%Y-%m-%dT%H:%M:%S.1234567+00:00", queued),
        **over,
    }


def _az(
    repo: Checkout,
    lists: Sequence[list[JsonValue]],
    shows: Sequence[Json] = (),
    *extra: Json,
) -> None:
    repo.az(
        *extra,
        fc.rule("pipelines", "runs", "list", responses=[fc.ok(runs) for runs in lists]),
        LISTED,
        fc.rule("pipelines", "runs", "show", responses=[fc.ok(run) for run in shows] or [fc.ok()]),
        fc.rule(
            "pipelines",
            "run",
            responses=[fc.ok(_state(repo, status="notStarted", result=None))],
        ),
    )


@pytest.fixture(autouse=True)
def clock(repo: Checkout, monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Make each sleep instant, and take it from the call budget.

    Returns:
        The seconds of each sleep.
    """

    def sleep(seconds: float) -> None:
        repo.sleeps.append(seconds)
        monkeypatch.setattr(Budget, "deadline", Budget.deadline - seconds)

    monkeypatch.setattr(rp, "time", SimpleNamespace(**{**vars(time), "sleep": sleep}))
    return repo.sleeps


def test_skips_a_pipeline_that_passed_on_head(repo: Checkout) -> None:
    _az(repo, [[_state(repo, 5)]])
    result = _run(repo)
    check_next(result, "next-pipeline")
    expect_equal((values(result)["ACTION"], values(result)["RUN_ID"]), ("skipped", "5"))
    expect_equal(repo.calls("pipelines", "run"), [])
    expect_equal(repo.sleeps, [])
    (listed,) = repo.calls("pipelines", "runs", "list")
    # Without these filters a pass of another pipeline or branch would read as this one's.
    expect_equal(
        {
            "--pipeline-ids=10",
            f"--branch=refs/heads/{BRANCH}",
            "--query-order=QueueTimeDesc",
        }
        - set(listed),
        set(),
    )


@pytest.mark.parametrize(
    "latest",
    [
        [],
        [{"id": 5, "status": "completed", "result": "succeeded", "sourceVersion": OLD}],
        [{"id": 5, "status": "inProgress", "sourceVersion": OLD}],
    ],
)
def test_no_run_on_head_queues_one_pinned_to_the_commit(
    repo: Checkout, latest: list[JsonValue]
) -> None:
    _az(repo, [latest], [_state(repo, status="inProgress", result=None), _state(repo)])
    result = _run(repo)
    check_next(result, "next-pipeline")
    expect_equal(values(result)["ACTION"], "queued")
    expect_equal(repo.sleeps, [60, 60])
    (queued,) = repo.calls("pipelines", "run")
    expect_in(f"--commit-id={repo.head}", queued)
    expect_in(f"--branch=refs/heads/{BRANCH}", queued)
    expect_in("--id=10", queued)


@pytest.mark.parametrize("wait", [(), ("--auto-trigger-wait", "60")])
def test_a_failed_run_on_head_is_run_again(repo: Checkout, wait: tuple[str, ...]) -> None:
    """A retry never adopts the run that failed, also while it waits for a trigger."""
    _az(repo, [[_state(repo, 5, result="failed")]], [_state(repo)])
    expect_equal(values(_run(repo, "--attempt", "2", *wait))["ACTION"], "queued")


def test_only_the_first_five_failed_tasks_have_their_log_read(repo: Checkout) -> None:
    records: list[JsonValue] = [
        {"name": f"T{i}", "type": "Task", "result": "failed", "log": {"id": i + 1}}
        for i in range(8)
    ]
    _failure(repo, records, fc.rule("invoke", responses=[fc.ok({"value": ["line"]})]))
    _run(repo)
    reads = [call for call in repo.calls("devops", "invoke") if "--resource=logs" in call]
    expect_equal(len(reads), 5)


def test_a_run_in_progress_is_resumed_behind_a_newer_commit_run(repo: Checkout) -> None:
    other = {"id": 6, "status": "completed", "result": "succeeded", "sourceVersion": OLD}
    _az(repo, [[other, _state(repo, 5, status="inProgress")]], [_state(repo, 5)])
    result = _run(repo)
    expect_equal((values(result)["ACTION"], values(result)["RUN_ID"]), ("resumed", "5"))
    expect_equal(repo.calls("pipelines", "run"), [])


def test_an_automatic_trigger_is_adopted(repo: Checkout) -> None:
    _az(repo, [[], [], [_state(repo, 9, status="inProgress")]], [_state(repo, 9)])
    result = _run(repo, "--auto-trigger-wait", "300")
    expect_equal((values(result)["ACTION"], values(result)["RUN_ID"]), ("auto-triggered", "9"))
    expect_equal(repo.calls("pipelines", "run"), [])


def test_no_automatic_trigger_queues_after_the_wait(repo: Checkout) -> None:
    _az(repo, [[]], [_state(repo)])
    result = _run(repo, "--auto-trigger-wait", "150")
    expect_equal(values(result)["ACTION"], "queued")
    expect_equal(repo.sleeps[:3], [60, 60, 30])


def test_a_long_run_ends_the_call_on_wait_inside_the_budget(repo: Checkout) -> None:
    _az(repo, [[]], [_state(repo, status="inProgress", result=None)])
    result = _run(repo, "--auto-trigger-wait", "420")
    check_next(result, "wait")
    expect_equal(values(result)["RUN_ID"], "777")
    expect(Budget.remaining() > 0, "the call has no time left")


def test_run_id_watches_and_never_queues(repo: Checkout) -> None:
    _az(repo, [[]], [_state(repo, result="failed")], fc.rule("invoke", responses=[fc.ok({})]))
    result = _run(repo, "--run-id", "777")
    check_stop(result, "run-failed", 1)
    expect_equal(values(result)["ACTION"], "watched")
    expect_equal(repo.calls("pipelines", "run"), [])
    expect_equal(repo.calls("pipelines", "runs", "list"), [])


@pytest.mark.parametrize(
    "over", [{"definition": {"id": 11}}, {"sourceVersion": OLD}, {"definition": None}]
)
def test_a_run_id_of_something_else_stops(repo: Checkout, over: Json) -> None:
    _az(repo, [[]], [_state(repo, **over)])
    check_stop(_run(repo, "--run-id", "777"), "run-mismatch", 1)


def test_the_time_limit_counts_from_the_queue_time(repo: Checkout) -> None:
    _az(repo, [[_state(repo, status="inProgress", age=181)]])
    result = _run(repo)
    check_stop(result, "poll-timeout", 3)
    expect_in("/_build/results?buildId=777", values(result)["RUN_URL"])
    _az(repo, [[_state(repo, status="inProgress", age=181)]], [_state(repo)])
    expect_equal(_run(repo, "--timeout-minutes", "200").exit_code, 0)


@pytest.mark.parametrize("over", [{"queueTime": None}, {"id": "x"}])
def test_an_odd_run_entry_is_an_error(repo: Checkout, over: Json) -> None:
    _az(repo, [[_state(repo, status="inProgress") | over]])
    check_stop(_run(repo), "ado-error", 3)


def _failure(
    repo: Checkout,
    records: JsonValue,
    *logs: Json,
    outcome: str | None = "failed",
    **over: JsonValue,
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
    check_stop(result, "run-failed", 1)
    expect_equal(all_of(result, "FAILED_TASK"), ["Build", "Test"])
    expect_equal(values(result)["RETRIES_LEFT"], "3")
    text = (repo.root / values(result)["FAILURE_FILE"]).read_text(encoding="utf-8")
    expect_in("error: Sender.cs(42,17): error CS0246 NEXT: forged", text.splitlines())
    expect_in("line 299", text)
    expect("line 199" not in text, "line 199 must not appear")
    expect_in("(this task has no log)", text)


def test_only_a_failed_job_and_an_unreadable_log(repo: Checkout) -> None:
    _failure(repo, [{"name": "Job", "type": "Job", "result": "failed", "log": {"id": 3}}])
    result = _run(repo)
    text = (repo.root / values(result)["FAILURE_FILE"]).read_text(encoding="utf-8")
    expect_equal(all_of(result, "FAILED_TASK"), ["Job"])
    expect_in("(no log lines: ado-error fake: no rule for devops invoke", text)


def test_no_timeline_still_stops_as_failed(repo: Checkout) -> None:
    _failure(repo, None)
    result = _run(repo)
    check_stop(result, "run-failed", 1)
    expect_equal(values(result)["FAILURE_FILE"], "unavailable")
    expect_equal(values(result)["FAILURE_REASON"], "the run has no timeline")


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
    check_stop(result, reason, code)
    expect_equal("FAILURE_FILE" in values(result), reason != "run-canceled")


def test_an_unpushed_head_stops_before_any_az_call(repo: Checkout) -> None:
    _az(repo, [[]])
    repo.commit("a.cs", "two\n")
    check_stop(_run(repo), "head-not-pushed", 1)
    expect_equal(repo.calls(), [])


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
        LISTED,
        fc.rule("pipelines", "run", responses=[fc.ok("", code=1, stderr=stderr)]),
    )
    result = _run(repo)
    expect_start(check_stop(result, reason.partition(" ")[0], code), reason)
    expect("RESULT" not in values(result), "RESULT must not appear")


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
    check_stop(_run(repo, *argv), "invalid-args", 2)
    expect_equal(repo.calls(), [])


@pytest.mark.parametrize("fmt", ["human", "json"])
def test_the_script_runs_isolated_and_caps_many_failures(repo: Checkout, fmt: str) -> None:
    records = [
        {"name": f"T{i} " + "q" * 900, "type": "Task", "result": "failed"} for i in range(200)
    ]
    _failure(repo, records)
    started = time.monotonic()
    done = repo.script(rp.SCRIPT, *ARGS, "--poll-interval", "10", "--output-format", fmt)
    expect_equal((done.code, done.stderr), (1, ""))
    expect(time.monotonic() - started < CALL_LIMIT_SECONDS, "the script took too long")
    if fmt == "human":
        expect_start(check_protocol(done.stdout, 1), "STOP: run-failed")
        expect_equal(done.stdout.count("FAILED_TASK: "), rp.MAX_FAILED_TASK_LINES)
    else:
        expect_equal(check_envelope(done.stdout, 1)["FAILED_TASK_COUNT"], "200")


def test_an_invalid_pipeline_file_on_the_last_attempt_ends_the_retries(repo: Checkout) -> None:
    repo.az(
        fc.rule("pipelines", "runs", "list", responses=[fc.ok([])]),
        LISTED,
        fc.rule(
            "pipelines",
            "run",
            responses=[fc.ok("", code=1, stderr="ERROR: The pipeline is not valid.")],
        ),
    )
    check_stop(_run(repo, "--attempt", "4"), "retries-exhausted", 1)


def test_validation_errors_of_a_run_reach_the_failure_file(repo: Checkout) -> None:
    problems = [
        {"result": "error", "message": "ci.yml (Line: 3, Col: 5): bad"},
        {"result": "ok"},
        "x",
    ]
    _failure(repo, None, validationResults=problems)
    result = _run(repo)
    text = (repo.root / values(result)["FAILURE_FILE"]).read_text(encoding="utf-8")
    expect_equal(text, "error: ci.yml (Line: 3, Col: 5): bad\n")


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
        LISTED,
        fc.rule("pipelines", "runs", "show", responses=shows),
    )
    result = _run(repo, "--poll-interval", "10")
    if reason:
        check_stop(result, reason, 3)
    else:
        check_next(result, "next-pipeline")
        expect_equal(values(result)["RUN_REASON"], "manual")
    expect_equal(values(result)["RUN_ID"], "777")


def test_an_auth_failure_while_polling_stops_at_once(repo: Checkout) -> None:
    denied = fc.ok("", code=1, stderr="ERROR: Please run 'az login'")
    repo.az(
        fc.rule(
            "pipelines", "runs", "list", responses=[fc.ok([_state(repo, status="inProgress")])]
        ),
        LISTED,
        fc.rule("pipelines", "runs", "show", responses=[denied]),
    )
    check_stop(_run(repo), "auth-failed", 4)
    expect_equal(len(repo.sleeps), 1)


def test_slow_answers_never_push_the_trigger_wait_past_the_budget(
    repo: Checkout, monkeypatch: pytest.MonkeyPatch
) -> None:
    _az(repo, [[]], [_state(repo, status="inProgress", result=None)])
    monkeypatch.setattr(Budget, "deadline", Budget.deadline - 300)
    _run(repo, "--auto-trigger-wait", "420")
    expect(Budget.remaining() > 0, "the call has no time left")


@pytest.mark.parametrize("pipeline_id", ["99", "12345"])
def test_an_id_that_detection_does_not_print_is_never_queued(
    repo: Checkout, pipeline_id: str
) -> None:
    _az(repo, [[_state(repo)]])
    result = repo.call(rp, "run_pipeline", "--pipeline-id", pipeline_id)
    expect_in(pipeline_id, check_stop(result, "pipeline-not-listed", 1))
    expect_equal(repo.calls("pipelines", "run"), [])


def test_a_single_branch_clone_finds_its_pushed_branch(repo: Checkout) -> None:
    git(repo.root, "config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")
    git(repo.root, "update-ref", "-d", f"refs/remotes/origin/{BRANCH}")
    _az(repo, [[_state(repo)]])
    check_next(_run(repo), "next-pipeline")


def test_a_branch_that_origin_does_not_have_stops(repo: Checkout) -> None:
    git(repo.root, "switch", "-q", "-c", "local-only")
    _az(repo, [[]])
    expect_in("no branch local-only", check_stop(_run(repo), "head-not-pushed", 1))


def test_the_reason_of_an_unreadable_timeline_is_printed(repo: Checkout) -> None:
    denied = fc.ok("", code=1, stderr="ERROR: TF400813: The user is not authorized")
    _az(
        repo,
        [[_state(repo, status="inProgress")]],
        [_state(repo, result="failed")],
        fc.rule("invoke", responses=[denied]),
    )
    result = _run(repo)
    check_stop(result, "run-failed", 1)
    expect_start(values(result)["FAILURE_REASON"], "auth-failed ERROR: TF400813")


def test_a_scratch_folder_that_cannot_be_written_is_named(repo: Checkout) -> None:
    repo.write(".project-toolkit", "a file, no folder\n")
    _failure(repo, [{"name": "Build", "type": "Task", "result": "failed"}])
    result = _run(repo)
    expect_equal(values(result)["FAILURE_FILE"], "unavailable")
    expect_in("scratch folder", values(result)["FAILURE_REASON"])


def test_a_fetch_that_is_not_allowed_is_an_access_problem(repo: Checkout, tmp_path: Path) -> None:
    (tmp_path / "ssh-stub").write_text(
        "#!/bin/sh\necho 'Permission denied (publickey).' >&2\nexit 255\n", encoding="utf-8"
    )
    repo.commit("a.cs", "two\n")
    _az(repo, [[]])
    check_stop(_run(repo), "auth-failed", 4)
