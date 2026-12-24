"""Named run attempts and log tails of get_pr_check_logs.py (issue #8054).

A rerun gives every job a new ID and hides the attempt that failed. The fake
below serves a run whose attempt 1 failed and whose rerun passed.
"""

from __future__ import annotations

import json

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.test_get_pr_check_logs_run_mode import (
    _REFUSED,
    _FakeActions,
    _FakeGh,
    _gh,
    _human_output,
    _main,
    _names,
)

_RUN = ["--run-id", "111"]


def _job(job_id: int, name: str, conclusion: str, attempt: int):
    return {
        "id": job_id,
        "run_id": 111,
        "run_attempt": attempt,
        "name": name,
        "status": "completed",
        "conclusion": conclusion,
        "html_url": f"https://github.com/o/r/actions/runs/111/job/{job_id}",
    }


_ATTEMPTS = {
    1: [_job(1, "lint", "failure", 1), _job(2, "pytest", "failure", 1)],
    2: [_job(3, "lint", "success", 2), _job(4, "pytest", "success", 2)],
}


def _first_log(out):
    [log, *_] = out["Data"]["CheckLogs"]
    return log


# Answers as the REST API does: a run endpoint is its latest attempt, 2.
def _rerun_actions(endpoint: str):
    path = endpoint.removeprefix("repos/o/r/actions/").partition("?")[0]
    if path.startswith("jobs/"):
        job_id = int(path.removeprefix("jobs/"))
        return next(job for jobs in _ATTEMPTS.values() for job in jobs if job["id"] == job_id), ""
    run, _, rest = path.partition("/attempts/")
    attempt = int((rest or "2").partition("/")[0])
    if path.endswith("/jobs"):
        return {"jobs": _ATTEMPTS[attempt]}, ""
    expect_equal(run, "runs/111")
    conclusion = "failure" if attempt == 1 else "success"
    return {"status": "completed", "conclusion": conclusion, "run_attempt": attempt}, ""


def test_named_job_of_a_named_attempt_returns_that_job_log(capsys) -> None:
    flags = ["--attempt", "1", "--check-name", "pytest"]
    rc, out = _main(capsys, [*_RUN, *flags], _rerun_actions)
    data = out["Data"]
    expect_equal((rc, _names(out), _first_log(out)["JobId"]), (0, ["pytest"], "2"))
    expect("jobs/2/logs" in json.dumps(_first_log(out)["Snippets"]), data)
    expect_equal((data["RunAttempt"], data["RunConclusion"]), (1, "failure"))


def test_without_an_attempt_the_latest_one_is_read(capsys) -> None:
    rc, out = _main(capsys, _RUN, _rerun_actions)
    data = out["Data"]
    expect_equal((rc, data["FailingChecks"], data["RunAttempt"]), (0, 0, 2))
    expect_equal(
        data["Message"], "No failed job in attempt 2 of run 111; the run concluded success"
    )


def test_run_payload_without_an_attempt_keeps_the_named_one(capsys) -> None:
    first_read = iter([({"status": "completed", "conclusion": "failure"}, "")])
    flags = [*_RUN, "--attempt", "1"]
    _, out = _main(
        capsys, flags, lambda endpoint: next(first_read, None) or _rerun_actions(endpoint)
    )
    expect_equal((out["Data"]["RunAttempt"], _names(out)), (1, ["lint", "pytest"]))


def test_rerun_between_the_two_reads_does_not_mix_attempts(capsys) -> None:
    first_read = iter([({"status": "completed", "conclusion": "failure", "run_attempt": 1}, "")])
    _, out = _main(
        capsys, _RUN, lambda endpoint: next(first_read, None) or _rerun_actions(endpoint)
    )
    expect_equal((out["Data"]["RunAttempt"], _names(out)), (1, ["lint", "pytest"]))


def test_named_job_that_passed_says_which_attempt_was_read(capsys) -> None:
    _, out = _main(capsys, [*_RUN, "--check-name", "pytest"], _rerun_actions)
    message = "No failing checks among the named checks: pytest (attempt 2 of run 111)"
    expect_equal(out["Data"]["Message"], message)


def test_unknown_attempt_exits_3(capsys) -> None:
    missing = _FakeActions([], errors={"runs/111/attempts/9": "gh: Not Found (HTTP 404)"})
    rc, out = _main(capsys, [*_RUN, "--attempt", "9"], missing)
    expect_equal((rc, out["Error"]["Type"]), (3, "NotFound"))
    expect_equal(out["Error"]["Message"], "Attempt 9 of run 111 not found")


@pytest.mark.parametrize("attempt", [[], ["--attempt", "1"]])
def test_job_id_reports_the_attempt_it_belongs_to(capsys, attempt: list[str]) -> None:
    rc, out = _main(capsys, [*_RUN, "--job-id", "2", *attempt], _rerun_actions)
    data = out["Data"]
    expect_equal((rc, _names(out)), (0, ["pytest"]))
    expect_equal((data["RunAttempt"], data["RunConclusion"]), (1, "failure"))


def test_job_id_of_another_attempt_exits_1(capsys) -> None:
    rc, out = _main(capsys, [*_RUN, "--job-id", "2", "--attempt", "2"], _rerun_actions)
    expect_equal((rc, out["Error"]["Type"]), (1, "InvalidParams"))
    expect_equal(out["Error"]["Message"], "Job 2 belongs to attempt 1, not attempt 2")


def test_run_scope_fallback_stays_on_the_named_attempt(capsys) -> None:
    gh = _FakeGh(run_failed=_gh("##[error]boom"))
    _, out = _main(capsys, [*_RUN, "--attempt", "1", "--check-name", "lint"], _rerun_actions, gh)
    expect_equal(_first_log(out)["LogScope"], "run")
    views = [cmd for cmd in gh.calls if "view" in cmd]
    expect_equal([cmd[cmd.index("--attempt") + 1] for cmd in views], ["1", "1"])


@pytest.mark.parametrize(
    ("flags", "message"),
    [
        (["--pull-request", "1", "--attempt", "1"], "--attempt requires --run-id"),
        ([*_RUN, "--attempt", "0"], "--attempt must be positive"),
        ([*_RUN, "--attempt", "-1"], "--attempt must be positive"),
        ([*_RUN, "--tail-lines", "-1"], "--tail-lines must not be negative"),
    ],
)
def test_bad_attempt_or_tail_exits_1(capsys, flags: list[str], message: str) -> None:
    rc, out = _main(capsys, flags)
    expect_equal((rc, out["Error"]["Type"]), (1, "InvalidParams"))
    expect(message in out["Error"]["Message"], out["Error"]["Message"])


@pytest.mark.parametrize(
    ("count", "tail"),
    [("2", "##[error]b\nc"), ("99", "a\n##[error]b\nc"), ("0", None)],
)
def test_tail_returns_the_last_lines(capsys, count: str, tail: str | None) -> None:
    flags = [*_RUN, "--attempt", "1", "--check-name", "lint", "--tail-lines", count]
    _, out = _main(capsys, flags, _rerun_actions, _FakeGh(job=_gh("a\n##[error]b\nc\n")))
    log = _first_log(out)
    expect_equal((log.get("Tail"), log["TotalLogLines"]), (tail, 3))
    expect(bool(log["Snippets"]), log)


def test_unreadable_log_has_no_tail(capsys) -> None:
    flags = [*_RUN, "--attempt", "1", "--tail-lines", "5"]
    rc, out = _main(capsys, flags, _rerun_actions, _FakeGh(job=_REFUSED))
    expect_equal(rc, 3)
    expect(all("Tail" not in log for log in out["Data"]["CheckLogs"]), out)


def test_run_scope_tail_holds_only_the_named_job(capsys) -> None:
    flags = [*_RUN, "--attempt", "1", "--check-name", "lint", "--tail-lines", "5"]
    whole_run = "lint\ts\t##[error]a\nlint-extra\ts\tb\npytest\ts\tc\n"
    _, out = _main(capsys, flags, _rerun_actions, _FakeGh(run_failed=_gh(whole_run)))
    log = _first_log(out)
    expect_equal((log["LogScope"], log["Tail"]), ("run", "##[error]a"))


def test_run_scope_tail_keeps_a_line_split_by_a_carriage_return(capsys) -> None:
    flags = [*_RUN, "--attempt", "1", "--check-name", "lint", "--tail-lines", "5"]
    whole_run = "lint\ts\t10%\r100%\npytest\ts\tc\n"
    _, out = _main(capsys, flags, _rerun_actions, _FakeGh(run_failed=_gh(whole_run)))
    expect_equal(_first_log(out)["Tail"], "10%\n100%")


def test_empty_run_scope_tail_says_why(capsys) -> None:
    flags = [*_RUN, "--attempt", "1", "--check-name", "lint", "--tail-lines", "5"]
    _, out = _main(capsys, flags, _rerun_actions, _FakeGh(run_failed=_gh("pytest\ts\tc\n")))
    log = _first_log(out)
    expect_equal(log["Tail"], "")
    expect(log["LogScopeReason"].endswith("the run-failed log has no line of this job"), log)


def test_tail_works_without_a_run_id(capsys) -> None:
    check = {"Name": "lint", "IsFailing": True, "DetailsUrl": _ATTEMPTS[1][0]["html_url"]}
    checks = json.dumps({"Success": True, "Data": {"Number": 7, "Checks": [check]}})
    flags = ["--checks-input", checks, "--tail-lines", "1"]
    _, out = _main(capsys, flags, gh=_FakeGh(job=_gh("a\nb\n")))
    expect_equal(_first_log(out)["Tail"], "b")


@pytest.mark.parametrize(
    ("name", "tail"),
    [("lint", "##[error]a"), ("status context", "##[error]a\nc")],
)
def test_run_scope_tail_of_a_check_without_a_job_id(capsys, name: str, tail: str) -> None:
    url = "https://github.com/o/r/actions/runs/111"
    check = {"Name": name, "IsFailing": True, "DetailsUrl": url}
    checks = json.dumps({"Success": True, "Data": {"Number": 7, "Checks": [check]}})
    gh = _FakeGh(run_failed=_gh("lint\ts\t##[error]a\npytest\ts\tc\n"))
    _, out = _main(capsys, ["--checks-input", checks, "--tail-lines", "5"], gh=gh)
    expect_equal(_first_log(out)["Tail"], tail)


def test_human_output_prints_the_snippets_then_the_tail(capsys) -> None:
    gh = _FakeGh(job=_gh("##[error]x\ny\nz\x9b2J\n"))
    text = _human_output(capsys, "lint", gh, ["--context-lines", "0", "--tail-lines", "1"])
    expect("=== lint (job log) ===\n##[error]x\n--- tail ---\nz\\u009b2J" in text, text)
