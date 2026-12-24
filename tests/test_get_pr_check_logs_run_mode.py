"""Run mode and log scope of get_pr_check_logs.py (issue #7834).

A red push run on main has no pull request, so ``--run-id`` is the input. Each
result must say whether its text is one job's log or the log of the whole run.
"""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.lib.expectations import expect, expect_equal
from tests.skills.claude_skills_import import import_skill_script

_mod = import_skill_script(
    ".claude/skills/github/scripts/pr/get_pr_check_logs.py", "get_pr_check_logs_run_mode_copy"
)
CompletedProcess = _mod.subprocess.CompletedProcess

_ESCAPE_FLAG = "--allow-escape-sequences"
_ESCAPE_REFUSAL = f"the response contains terminal escape sequences; pass {_ESCAPE_FLAG}"


def _gh(stdout: str = "", stderr: str = "", rc: int = 0):
    return CompletedProcess([], rc, stdout, stderr)


_REFUSED = _gh(stderr="refused", rc=1)


class _FakeGh:
    """Answer each gh log command by the scope it asks for, and record its argv."""

    def __init__(self, job=_REFUSED, job_view=_REFUSED, run_failed=_REFUSED, run_full=_REFUSED):
        self.answers = {
            "job": job,
            "job_view": job_view,
            "run_failed": run_failed,
            "run_full": run_full,
        }
        self.calls: list[list[str]] = []

    def __call__(self, cmd: list[str], **_kwargs):
        self.calls.append(cmd)
        scope = "run_failed" if "--log-failed" in cmd else "run_full"
        if "--job" in cmd:
            scope = "job_view"
        if "api" in cmd:
            scope = "job"
        answer = self.answers[scope]
        if isinstance(answer, Exception):
            raise answer
        return answer(cmd) if callable(answer) else answer


def _fetch(gh: _FakeGh, job_id: str | None = "222"):
    with patch("get_pr_check_logs_run_mode_copy.subprocess.run", side_effect=gh):
        return _mod.fetch_workflow_run_logs("o", "r", "111", job_id)


def test_job_log_is_read_past_the_escape_sequence_refusal() -> None:
    def coloured_log(cmd: list[str]):
        if _ESCAPE_FLAG in cmd:
            return _gh("\x1b[31;1mERROR: boom\x1b[0m\n")
        return _gh(stderr=_ESCAPE_REFUSAL, rc=1)

    result = _fetch(_FakeGh(job=coloured_log, run_failed=_gh("whole run")))
    expect_equal(
        result,
        {"Success": True, "Content": "ERROR: boom\n", "Source": "job", "Scope": "job"},
    )


def test_older_gh_without_the_flag_is_retried_plain() -> None:
    def old_gh(cmd: list[str]):
        if _ESCAPE_FLAG in cmd:
            return _gh(stderr=f"unknown flag: {_ESCAPE_FLAG}", rc=1)
        return _gh("log")

    gh = _FakeGh(job=old_gh)
    expect_equal(_fetch(gh)["Source"], "job")
    expect_equal([_ESCAPE_FLAG in cmd for cmd in gh.calls], [True, False])


def test_other_job_log_errors_move_to_the_next_job_reader() -> None:
    gh = _FakeGh(job=_gh(stderr="HTTP 410", rc=1), job_view=_gh("log"))
    result = _fetch(gh)
    expect_equal((result["Source"], result["Scope"]), ("job-failed", "job"))
    expect_equal(len(gh.calls), 2)


@pytest.mark.parametrize(
    "sequence",
    ["\x1b[31m", "\x1b[2K", "\x1b[?25l", "\x1b]0;title\x07", "\x1b]8;;http://x\x1b\\", "\x1bM"],
)
def test_escape_sequences_are_stripped(sequence: str) -> None:
    expect_equal(_fetch(_FakeGh(job=_gh(f"a{sequence}b")))["Content"], "ab")


def test_storage_error_printed_with_exit_zero_is_not_a_log() -> None:
    blob = _gh("error connecting to example.blob.core.windows.net\ncheck status\n")
    result = _fetch(_FakeGh(job=blob, run_failed=_gh("whole run")))
    expect_equal((result["Scope"], result["Content"]), ("run", "whole run"))
    expect_equal(
        result["ScopeReason"],
        "job: error connecting to example.blob.core.windows.net; job-failed: refused; "
        "run attempt unknown, so this is the latest attempt",
    )


def test_run_fallback_gives_the_reason_for_each_job_reader() -> None:
    gh = _FakeGh(
        job=_gh(stderr="HTTP 410: gone", rc=1),
        job_view=_mod.subprocess.TimeoutExpired(cmd="gh", timeout=60),
        run_failed=_gh("whole run"),
    )
    result = _fetch(gh)
    expect_equal((result["Source"], result["Scope"]), ("run-failed", "run"))
    expect("HTTP 410: gone" in result["ScopeReason"], result["ScopeReason"])
    expect("timed out" in result["ScopeReason"], result["ScopeReason"])


def test_full_run_log_is_the_last_reader() -> None:
    result = _fetch(_FakeGh(run_full=_gh("everything")))
    expect_equal((result["Source"], result["Scope"]), ("run-full", "run"))


def test_run_request_without_a_job_needs_no_reason() -> None:
    expect_equal(
        _fetch(_FakeGh(run_failed=_gh("whole run")), job_id=None),
        {"Success": True, "Content": "whole run", "Source": "run-failed", "Scope": "run"},
    )


def test_total_failure_names_each_error() -> None:
    result = _fetch(_FakeGh(job=_gh(), job_view=_gh(rc=1), run_full=OSError("gh missing")))
    expect_equal(
        result["Error"],
        "Failed to fetch logs: job: gh returned an empty log; job-failed: gh exited 1; "
        "run-failed: refused; run-full: gh missing",
    )


def _job(job_id: int, name: str, conclusion: str | None, run_id: int = 111):
    return {
        "id": job_id,
        "run_id": run_id,
        "name": name,
        "status": "completed" if conclusion else "in_progress",
        "conclusion": conclusion,
        "html_url": f"https://github.com/o/r/actions/runs/{run_id}/job/{job_id}",
    }


_JOBS = [_job(1, "split-1", "success"), _job(2, "split-2", "failure"), _job(3, "seed", "timed_out")]


class _FakeActions:
    """Serve the run, job, and paged jobs endpoints; fail endpoints named in ``errors``."""

    def __init__(self, jobs, run=("completed", "failure"), errors=()):
        self.jobs = jobs
        self.run = {"status": run[0], "conclusion": run[1]}
        self.errors = {name: (None, error) for name, error in dict(errors).items()}

    def __call__(self, endpoint: str):
        path = endpoint.removeprefix("repos/o/r/actions/")
        name, _, query = path.partition("?")
        if name in self.errors:
            return self.errors[name]
        if query:
            page = int(query.rpartition("page=")[2])
            return {"jobs": self.jobs[(page - 1) * 100 : page * 100]}, ""
        jobs = {f"jobs/{job['id']}": job for job in self.jobs}
        return jobs.get(name, self.run), ""


# Runs main and returns its exit code and output envelope.
def _main(capsys, args: list[str], actions=None, gh=None):
    def job_log(cmd: list[str]):
        return _gh(f"##[error]log of {cmd[2]}")

    with (
        patch("get_pr_check_logs_run_mode_copy.assert_gh_authenticated"),
        patch(
            "get_pr_check_logs_run_mode_copy.resolve_repo_params",
            return_value=RepoInfo(owner="o", repo="r"),
        ),
        patch("get_pr_check_logs_run_mode_copy.gh_api_get", side_effect=actions),
        patch("get_pr_check_logs_run_mode_copy.get_failed_steps", return_value={"Steps": []}),
        patch(
            "get_pr_check_logs_run_mode_copy.subprocess.run", side_effect=gh or _FakeGh(job=job_log)
        ),
    ):
        rc = _mod.main([*args, "--output-format", "json"])
    return rc, json.loads(capsys.readouterr().out)


def _names(out) -> list[str]:
    return [log["Name"] for log in out["Data"]["CheckLogs"]]


def test_each_failed_job_returns_its_own_log(capsys) -> None:
    rc, out = _main(capsys, ["--run-id", "111"], _FakeActions(_JOBS))
    data = out["Data"]
    expect_equal(rc, 0)
    expect_equal(
        (data["RunId"], data["RunStatus"], data["RunConclusion"], data["PullRequest"]),
        (111, "completed", "failure", None),
    )
    expect_equal(
        [(c["Name"], c["LogScope"], c["Snippets"][0]["Context"]) for c in data["CheckLogs"]],
        [
            ("split-2", "job", "##[error]log of repos/o/r/actions/jobs/2/logs"),
            ("seed", "job", "##[error]log of repos/o/r/actions/jobs/3/logs"),
        ],
    )


@pytest.mark.parametrize(
    ("flags", "names"),
    [(["--job-id", "3"], ["seed"]), (["--check-name", "SPLIT-2"], ["split-2"])],
)
def test_one_job_of_a_run_can_be_selected(capsys, flags: list[str], names: list[str]) -> None:
    rc, out = _main(capsys, ["--run-id", "111", *flags], _FakeActions(_JOBS))
    expect_equal((rc, _names(out)), (0, names))


def test_cancelled_job_with_no_log_exits_3_and_keeps_its_job_id(capsys) -> None:
    """The triage_red_check.py guidance reads JobId from this output (issue #7851)."""
    rc, out = _main(
        capsys,
        ["--run-id", "111", "--check-name", "x"],
        _FakeActions([_job(4, "x", "cancelled")]),
        _FakeGh(),
    )
    expect_equal((rc, [log["JobId"] for log in out["Data"]["CheckLogs"]]), (3, ["4"]))


def test_failed_job_on_the_second_page_is_found(capsys) -> None:
    jobs = [_job(n, f"j{n}", "success") for n in range(1, 101)] + [_job(500, "late", "failure")]
    rc, out = _main(capsys, ["--run-id", "111"], _FakeActions(jobs))
    expect_equal((rc, _names(out)), (0, ["late"]))


@pytest.mark.parametrize(
    ("args", "lookup"),
    [
        (["--run-id", "111"], {"steps": []}),
        (["--checks-input"], {"steps": []}),
        (["--checks-input"], {}),
        (["--run-id", "111"], {"message": "Server Error"}),
    ],
    ids=["run", "checks", "job-without-steps", "job-lookup-fails"],
)
def test_every_gh_view_reads_the_attempt_the_job_belongs_to(args: list[str], lookup) -> None:
    gh = _FakeGh(run_full=_gh("##[error]boom"))
    job = {**_JOBS[1], "run_attempt": 1}

    def answer(cmd: list[str], **_kwargs):
        if cmd[-1].endswith("/actions/jobs/2"):
            return _gh(json.dumps({**job, **lookup}), rc=int("message" in lookup))
        return gh(cmd)

    if "--checks-input" in args:
        check = {"Name": "j", "DetailsUrl": job["html_url"], "Conclusion": "FAILURE"}
        args = [*args, json.dumps({"Success": True, "Checks": [check]})]
    with (
        patch("get_pr_check_logs_run_mode_copy.assert_gh_authenticated"),
        patch(
            "get_pr_check_logs_run_mode_copy.resolve_repo_params",
            return_value=RepoInfo(owner="o", repo="r"),
        ),
        patch("get_pr_check_logs_run_mode_copy.gh_api_get", side_effect=_FakeActions([job])),
        patch("get_pr_check_logs_run_mode_copy.subprocess.run", side_effect=answer),
    ):
        _mod.main([*args, "--output-format", "json"])
    views = [cmd for cmd in gh.calls if "view" in cmd]
    expect_equal([cmd[cmd.index("--attempt") + 1] for cmd in views], ["1", "1", "1"])


def test_job_view_of_an_unknown_attempt_says_so() -> None:
    result = _fetch(_FakeGh(job_view=_gh("log")))
    expect_equal(result["Scope"], "job")
    expect_equal(
        result["ScopeReason"],
        "job: refused; run attempt unknown, so this is the latest attempt",
    )


def test_run_with_no_readable_log_exits_3_and_keeps_the_details(capsys) -> None:
    rc, out = _main(capsys, ["--run-id", "111"], _FakeActions(_JOBS), _FakeGh())
    expect_equal((rc, out["Success"], out["Error"]["Type"]), (3, False, "ApiError"))
    expect_equal(_names(out), ["split-2", "seed"])


def test_one_readable_log_is_enough_for_exit_0(capsys) -> None:
    def second_job_only(cmd: list[str]):
        return _gh("##[error]boom") if "jobs/3" in cmd[2] else _REFUSED

    rc, out = _main(capsys, ["--run-id", "111"], _FakeActions(_JOBS), _FakeGh(job=second_job_only))
    sources = [log["LogSource"] for log in out["Data"]["CheckLogs"]]
    expect_equal((rc, sources), (0, ["error", "job"]))


def test_enterprise_server_job_is_not_treated_as_external_ci(capsys, monkeypatch) -> None:
    url = "https://ghe.example.com/o/r/actions/runs/111/job/2"
    actions = _FakeActions([{**_JOBS[1], "html_url": url}])
    monkeypatch.setenv("GH_HOST", "ghe.example.com")
    _, out = _main(capsys, ["--run-id", "111"], actions)
    expect_equal([log["LogSource"] for log in out["Data"]["CheckLogs"]], ["job"])


@pytest.mark.parametrize("gh_host", ["", "ghe.example.com"])
def test_other_hosts_are_not_github_actions(monkeypatch, gh_host: str) -> None:
    monkeypatch.setenv("GH_HOST", gh_host)
    for url in ("https://ci.example.org/o/r/actions/runs/1", "/actions/runs/1", ""):
        expect(not _mod.is_github_actions_url(url), url)


@pytest.mark.parametrize(
    ("conclusion", "label"), [("startup_failure", "[WARNING]"), ("success", "[PASS]")]
)
def test_red_run_with_no_failed_job_is_not_shown_as_a_pass(capsys, conclusion, label) -> None:
    actions = _FakeActions([], ("completed", conclusion))
    with (
        patch("get_pr_check_logs_run_mode_copy.assert_gh_authenticated"),
        patch(
            "get_pr_check_logs_run_mode_copy.resolve_repo_params",
            return_value=RepoInfo(owner="o", repo="r"),
        ),
        patch("get_pr_check_logs_run_mode_copy.gh_api_get", side_effect=actions),
    ):
        _mod.main(["--run-id", "111", "--output-format", "human"])
    out = capsys.readouterr().out
    expect(label in out, out)


def test_run_scope_reaches_the_result(capsys) -> None:
    gh = _FakeGh(run_failed=_gh("##[error]boom"))
    actions = _FakeActions([{**_JOBS[1], "run_attempt": 1}])
    _, out = _main(capsys, ["--run-id", "111", "--job-id", "2"], actions, gh)
    [log] = out["Data"]["CheckLogs"]
    expect_equal(
        (log["LogScope"], log["LogScopeReason"]), ("run", "job: refused; job-failed: refused")
    )


def test_human_summary_counts_run_scope_results(capsys) -> None:
    check = {"Name": "j", "DetailsUrl": _JOBS[1]["html_url"], "Conclusion": "FAILURE"}
    with (
        patch("get_pr_check_logs_run_mode_copy.assert_gh_authenticated"),
        patch(
            "get_pr_check_logs_run_mode_copy.resolve_repo_params",
            return_value=RepoInfo(owner="o", repo="r"),
        ),
        patch(
            "get_pr_check_logs_run_mode_copy.subprocess.run",
            side_effect=_FakeGh(run_failed=_gh("boom failure")),
        ),
    ):
        payload = json.dumps({"Success": True, "Checks": [check]})
        _mod.main(["--checks-input", payload, "--output-format", "human"])
    out = capsys.readouterr().out
    expect("1 show the log of the whole run, not of the job" in out, out)
    expect("=== j (run log) ===\nboom failure" in out, out)


def _human_output(capsys, name: str, gh: _FakeGh, flags=()) -> str:
    actions = _FakeActions([{**_JOBS[1], "name": name}])
    with (
        patch("get_pr_check_logs_run_mode_copy.assert_gh_authenticated"),
        patch(
            "get_pr_check_logs_run_mode_copy.resolve_repo_params",
            return_value=RepoInfo(owner="o", repo="r"),
        ),
        patch("get_pr_check_logs_run_mode_copy.gh_api_get", side_effect=actions),
        patch("get_pr_check_logs_run_mode_copy.get_failed_steps", return_value={"Steps": []}),
        patch("get_pr_check_logs_run_mode_copy.subprocess.run", side_effect=gh),
    ):
        _mod.main(["--run-id", "111", *flags, "--output-format", "human"])
    return capsys.readouterr().out


def test_nested_escapes_in_a_log_or_name_cannot_reach_the_terminal(capsys) -> None:
    nested = "\x1b\x1b[0m]52;c;AAAA\x07"
    log = _gh(f"##[error]boom {nested}\u202e\r\x9b2J")
    out = _human_output(capsys, f"job{nested}", _FakeGh(job=log))
    _, _, body = out.partition("\x1b[0m\n")
    expect("boom" in body, out)
    expect("]52;c;AAAA" in body, out)
    expect(not set("\x1b\x07\r\x9b\u202e") & set(body), repr(body))


def test_escapes_in_a_read_error_cannot_reach_the_terminal(capsys) -> None:
    refused = _gh(stderr="bad \x1b]52;c;AAAA\x07", rc=1)
    out = _human_output(capsys, "job", _FakeGh(refused, refused, refused, refused))
    expect("\\u001b]52;c;AAAA\\u0007" in out, repr(out))
    expect("\x07" not in out, repr(out))


def test_job_of_another_run_exits_1(capsys) -> None:
    actions = _FakeActions([_job(9, "x", "failure", run_id=8)])
    rc, out = _main(capsys, ["--run-id", "111", "--job-id", "9"], actions)
    expect_equal((rc, out["Error"]["Message"]), (1, "Job 9 belongs to run 8, not run 111"))


@pytest.mark.parametrize(
    ("flags", "endpoint", "error", "kind"),
    [
        ([], "runs/111", "gh: Not Found (HTTP 404)", "NotFound"),
        ([], "runs/111", "HTTP 502", "ApiError"),
        ([], "runs/111/jobs", "HTTP 502", "ApiError"),
        (["--job-id", "9"], "jobs/9", "HTTP 404", "NotFound"),
    ],
)
def test_read_failure_exits_3(capsys, flags, endpoint: str, error: str, kind: str) -> None:
    actions = _FakeActions(_JOBS, errors={endpoint: error})
    rc, out = _main(capsys, ["--run-id", "111", *flags], actions)
    expect_equal((rc, out["Error"]["Type"]), (3, kind))


@pytest.mark.parametrize("page", [{}, []])
def test_malformed_jobs_page_exits_3(capsys, page) -> None:
    answers = iter([({"status": "completed"}, ""), (page, "")])
    rc, out = _main(capsys, ["--run-id", "111"], lambda _endpoint: next(answers))
    expect_equal((rc, out["Error"]["Type"]), (3, "ApiError"))


@pytest.mark.parametrize(
    ("run", "jobs", "flags", "message"),
    [
        (
            ("completed", "success"),
            _JOBS[:1],
            [],
            "No failed job in run 111; the run concluded success",
        ),
        (
            ("completed", "startup_failure"),
            [],
            [],
            "No failed job in run 111; the run concluded startup_failure",
        ),
        (
            ("in_progress", None),
            [_job(1, "a", None)],
            [],
            "No failed job yet; run 111 is in_progress",
        ),
        (("completed", "failure"), _JOBS, ["--job-id", "1"], "Job 1 of run 111 has not failed"),
    ],
)
def test_no_failed_job_message_states_the_run_result(capsys, run, jobs, flags, message) -> None:
    rc, out = _main(capsys, ["--run-id", "111", *flags], _FakeActions(jobs, run))
    data = out["Data"]
    expect_equal((rc, data["FailingChecks"], data["Message"]), (0, 0, message))


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--job-id", "2"], "--job-id requires --run-id"),
        (["--run-id", "1", "--pull-request", "2"], "cannot be combined"),
        (["--run-id", "1", "--checks-input", "-"], "cannot be combined"),
        (["--run-id", "-1"], "must be positive"),
        (["--run-id", "1", "--job-id", "-1"], "must be positive"),
    ],
)
def test_conflicting_inputs_exit_1(capsys, args: list[str], message: str) -> None:
    rc, out = _main(capsys, args)
    expect_equal((rc, out["Error"]["Type"]), (1, "InvalidParams"))
    expect(message in out["Error"]["Message"], out["Error"]["Message"])


def test_empty_stdin_without_a_pull_request_exits_1(capsys) -> None:
    with patch("get_pr_check_logs_run_mode_copy.sys.stdin.read", return_value=""):
        rc, out = _main(capsys, ["--checks-input", "-"])
    expect_equal(rc, 1)
    expect("is required" in out["Error"]["Message"], out["Error"]["Message"])


@pytest.mark.parametrize(("args", "rest_only"), [(["--run-id", "1"], True), ([], False)])
def test_only_run_mode_accepts_a_rest_only_session(args: list[str], rest_only) -> None:
    refusal = patch(
        "get_pr_check_logs_run_mode_copy.assert_gh_authenticated", side_effect=SystemExit(4)
    )
    with refusal as auth_mock, pytest.raises(SystemExit):
        _mod.main(args)
    auth_mock.assert_called_once_with(rest_only=rest_only)
