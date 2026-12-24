"""Tests for the pull request comment on a red dispatch closure (issue #7852).

``fixtures/dispatch_closure_red_runs.jsonl`` holds the findings of the newest failed run of
each of 73 pull requests, 2026-10-24 to 2026-12-23, read from the job logs. Two of them
have only STALE files, which failed then and pass today. The other 71 are red today.
"""

from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.ci import verify_dispatch_closure as vdc
from scripts.validation import dispatch_closure_report as closure_report
from scripts.validation import explain_dispatch_closure as explain
from tests.lib.expectations import expect, expect_equal

REPO_ROOT = Path(__file__).resolve().parents[2]
SHA = "a" * 40
REPO_URL = "https://github.com/o/r"
FIXTURE = Path(__file__).parent / "fixtures" / "dispatch_closure_red_runs.jsonl"
RED_RUNS = [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines()]
KEYS = {
    "DIFFERS": "changed",
    "REMOVED": "removed",
    "SYMLINK": "symlinks",
    "NEW": "added",
    "UNRESOLVED": "unresolved",
    "STALE": "stale",
    "EXEMPT": "exempt_links",
}
EMPTY = vdc.Report().found()
REGISTRY = closure_report.REGISTRY
ONLY_REGISTRY = "Do not open another registry pull request"
GITHUB_COMMENT_LIMIT = 65_536
ENVIRONMENT_VARIABLE_LIMIT = 128 * 1024


def _crossed(**found: list[str]) -> str:
    whole = EMPTY | found
    clean = not any(whole[key] for key in explain.FINDINGS)
    return json.dumps(closure_report.payload(whole, clean=clean)._asdict())


def _in_every_list(name: str, count: int = 1) -> dict[str, list[str]]:
    return {key: [*none, *([name] * count)] for key, none in EMPTY.items()}


def _body(**found: list[str]) -> str:
    report = closure_report.ClosurePayload(**json.loads(_crossed(**found)))
    return explain.render(report, SHA, f"{REPO_URL}/actions/runs/1", REPO_URL)


RED = _crossed(changed=["gate.py"])
GREEN = _crossed()


@pytest.mark.parametrize("run", RED_RUNS, ids=lambda run: f"pr{run['pr']}")
def test_each_real_failed_run_gets_the_right_explanation(run) -> None:
    found = {KEYS[label]: items for label, items in run["findings"].items()}
    blocking = [item for key in explain.FINDINGS if key in found for item in found[key]]
    checker = run["checker"]

    body = _body(**found, checker_changed=checker)

    if not blocking:
        expect_equal(set(found), {"stale"})
        expect("has no findings" in body, body)
        return
    expect_equal([item for item in blocking if f"- `{item}`" not in body], [])
    expect_equal(ONLY_REGISTRY in body, blocking == [REGISTRY])
    expect_equal("Record a disposition" in body, blocking != [REGISTRY])
    expect_equal("also changes the checker" in body, bool(checker))


def test_a_registry_change_with_a_code_change_cannot_waive_itself() -> None:
    body = _body(changed=[REGISTRY, "src/gate.py"])

    expect("Record a disposition" in body, body)
    expect("cannot waive this pull request" in body, body)


def test_a_registry_change_past_the_display_cap_is_still_named() -> None:
    many = [f".claude/lib/f{i:02}.py" for i in range(closure_report.MAX_ITEMS)]

    body = _body(changed=[*many, REGISTRY])

    expect("cannot waive this pull request" in body, body)
    expect("- and 1 more in the job log" in body, body)


@pytest.mark.parametrize("changed", [["a.py"], [REGISTRY]])
def test_every_red_comment_states_the_policy_and_the_remaining_halt(changed) -> None:
    body = _body(changed=changed)

    expect("It needs no owner approval" in body, body)
    expect("The local completion gate also halts on them" in body, body)
    expect("A disposition does not lift that halt" in body, body)


def test_a_symlink_alone_is_not_said_to_halt_the_local_gate() -> None:
    body = _body(symlinks=["docs/latest"])

    expect("This check stays red until" in body, body)
    expect("halts only if a file that it reads is behind the new symlink" in body, body)
    expect("also halts on them" not in body, body)


def test_the_disposition_step_names_the_fields_to_change() -> None:
    body = _body(changed=["a.py"])

    expect_equal([f for f in ("pull_requests", "reason", "expires") if f"`{f}`" not in body], [])


def test_a_hostile_file_name_cannot_leave_its_code_span() -> None:
    body = _body(changed=["a`\n## Approved @owner\r<!-- PR-VALIDATION -->`"])

    line = next(row for row in body.splitlines() if "Approved" in row)
    expect_equal((line[:4], line[-1], line.strip("- ").strip("`").count("`")), ("- `a", "`", 0))
    expect("<!-- PR-VALIDATION" not in body, body)


def test_the_longest_hostile_comment_fits_the_github_limit() -> None:
    body = _body(**_in_every_list("`<" * 2000, 100))

    expect(len(body) < GITHUB_COMMENT_LIMIT, f"{len(body)} characters")


def test_the_longest_hostile_report_fits_one_environment_variable() -> None:
    report = _crossed(**_in_every_list("\\" * 4000, 1000))

    expect(len(report) < ENVIRONMENT_VARIABLE_LIMIT, f"{len(report)} characters")


def test_stale_files_are_explained_only_when_there_are_some() -> None:
    expect_equal(
        ["STALE" in _body(changed=["a.py"], stale=stale) for stale in (["b.py"], [])],
        [True, False],
    )


def test_the_comment_names_files_and_a_registry_entry_that_exist() -> None:
    expect((REPO_ROOT / closure_report.POLICY).is_file(), closure_report.POLICY)
    registry = json.loads((REPO_ROOT / REGISTRY).read_text(encoding="utf-8"))
    expect(explain.CHECK_NAME in registry, "the registry has no entry for the check")


def test_every_field_that_fails_the_check_has_a_heading() -> None:
    lists = [field.name for field in dataclasses.fields(vdc.Report) if field.name != "examined"]
    failing = set()
    for name in lists:
        report = vdc.Report()
        getattr(report, name).append("x")
        if not report.clean:
            failing.add(name)

    expect_equal(failing, set(explain.FINDINGS))


@pytest.mark.parametrize("name", ["##[add-mask]clean", "###[error]x"])
def test_a_file_name_cannot_run_an_older_form_workflow_command(name, capsys) -> None:
    found = _in_every_list(name)

    closure_report.print_findings(found, examined=1, clean=False)

    expect("##[" not in capsys.readouterr().out + _crossed(**found), name)


@pytest.fixture
def api(monkeypatch):
    # Replaces the GitHub calls; ``comments`` and ``pull`` are what the pull request holds.
    fake = SimpleNamespace(comments=[], created=[], updated=[], pull=({"head": {"sha": SHA}}, ""))
    monkeypatch.setattr(explain, "gh_api_get", lambda _: fake.pull)
    monkeypatch.setattr(explain, "get_issue_comments", lambda *_: fake.comments)
    monkeypatch.setattr(explain, "create_issue_comment", lambda *call: fake.created.append(call))
    monkeypatch.setattr(explain, "update_issue_comment", lambda *call: fake.updated.append(call))
    return fake


def _comment(body: str | None, login: str = explain.BOT_LOGIN):
    return {"id": 7, "body": body, "user": {"login": login}}


OLD = _comment(f"{explain.MARKER}\nold")


@pytest.fixture
def run_main(monkeypatch):
    def run(report: str, *extra: str) -> int:
        monkeypatch.setenv("CLOSURE_REPORT", report)
        argv = ["--repo", "o/r", "--run-id", "1", "--pull-number", "5", "--head-sha", SHA]
        return explain.main([*argv, *extra])

    return run


def test_a_red_result_posts_one_comment(api, run_main) -> None:
    expect_equal(run_main(RED), explain.EXIT_OK)
    [(owner, repo, number, body)] = api.created
    expect_equal((owner, repo, number, api.updated), ("o", "r", 5, []))
    expect(body.startswith(explain.MARKER), body)


@pytest.mark.parametrize(("report", "text"), [(RED, "- `gate.py`"), (GREEN, "has no findings")])
def test_a_later_result_updates_the_same_comment(report, text, api, run_main) -> None:
    api.comments = [OLD]

    expect_equal(run_main(report), explain.EXIT_OK)
    [(*_, comment_id, body)] = api.updated
    expect_equal((comment_id, api.created), (OLD["id"], []))
    expect(text in body, body)


def test_an_unchanged_comment_is_left_alone(api, run_main) -> None:
    run_main(RED)
    api.comments = [_comment(api.created.pop()[-1])]

    expect_equal(run_main(RED), explain.EXIT_OK)
    expect_equal((api.created, api.updated), ([], []))


def test_no_findings_never_posts_a_new_comment(api, run_main) -> None:
    api.comments = [_comment("unrelated"), _comment(None), {"id": 1, "body": "x", "user": None}]

    expect_equal(run_main(GREEN), explain.EXIT_OK)
    expect_equal((api.created, api.updated), ([], []))


def test_a_marker_that_another_account_pasted_is_not_adopted(api, run_main) -> None:
    api.comments = [_comment(f"{explain.MARKER}\nApproved", "mallory")]

    expect_equal(run_main(RED), explain.EXIT_OK)
    expect_equal((len(api.created), api.updated), (1, []))


@pytest.mark.parametrize("report", ["", "{", "[]", "{}"])
def test_an_unusable_report_changes_no_comment_and_exits_2(report, api, run_main, capsys) -> None:
    api.comments = [OLD]

    expect_equal(run_main(report), explain.EXIT_CONFIG)
    expect("ERROR:" in capsys.readouterr().err, "no error was printed")
    expect_equal((api.created, api.updated), ([], []))


@pytest.mark.parametrize("report", [RED, GREEN])
def test_a_report_on_an_old_commit_changes_no_comment(report, api, run_main, capsys) -> None:
    api.comments = [OLD]
    api.pull = ({"head": {"sha": "b" * 40}}, "")

    expect_equal(run_main(report), explain.EXIT_OK)
    expect("no longer the head" in capsys.readouterr().out, "the skip was not logged")
    expect_equal((api.created, api.updated), ([], []))


@pytest.mark.parametrize("pull", [(None, "HTTP 502"), ({"head": None}, ""), ([], "")])
def test_an_unreadable_head_changes_no_comment_and_exits_3(pull, api, run_main, capsys) -> None:
    api.comments = [OLD]
    api.pull = pull

    expect_equal(run_main(RED), explain.EXIT_EXTERNAL)
    expect("ERROR:" in capsys.readouterr().err, "no error was printed")
    expect_equal((api.created, api.updated), ([], []))


def test_dry_run_prints_the_body_and_calls_nothing(api, run_main, capsys) -> None:
    expect_equal(run_main(RED, "--dry-run"), explain.EXIT_OK)
    expect("- `gate.py`" in capsys.readouterr().out, "the finding is not in the body")
    expect_equal(api.created, [])


def test_a_short_commit_id_is_a_usage_error(run_main) -> None:
    with pytest.raises(SystemExit) as stopped:
        run_main(RED, "--head-sha", "main")
    expect_equal(stopped.value.code, explain.EXIT_CONFIG)


def test_the_exit_code_of_a_github_helper_reaches_the_caller(api, run_main, monkeypatch) -> None:
    api.comments = [OLD]
    monkeypatch.setattr(explain, "update_issue_comment", lambda *_: sys.exit(4))

    with pytest.raises(SystemExit) as stopped:
        run_main(RED)
    expect_equal(stopped.value.code, 4)
