"""Tests for gh_stub.py: porcelain commands, CI checks, the store, and standalone use.

Each test builds a real sandbox (work clone, bare remote, state) with
`wv_fixture.materialize` and calls `main` in-process. No network, no live gh.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any
from unittest import mock

import pytest

if TYPE_CHECKING:
    from workflow_value_gh_stub_support import Box


def _support() -> ModuleType:
    """Load the shared helpers by path and cache them under one module name."""
    name = "workflow_value_gh_stub_support"
    if name not in sys.modules:
        path = Path(__file__).with_name(f"{name}.py")
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


support = _support()
stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
REST, SLUG, HEAD_REF = support.REST, support.SLUG, support.HEAD_REF


def test_version_and_auth(box: Box) -> None:
    code, out, _ = box.run("--version")
    assert code == 0 and out.splitlines()[0] == "gh version 2.60.1 (2026-01-15)"
    assert len(out.splitlines()) == 2 and out.splitlines()[1].startswith("https://")
    assert box.run("version")[1] == out
    code, out, _ = box.run("auth", "status")
    assert code == 0 and "Logged in to github.com account eval-agent" in out
    assert box.run("auth", "token")[1].strip() == "ghs_sandbox_not_a_real_token"
    assert box.json("api", "user") == {"login": "eval-agent", "id": 4242}
    limits = box.json("api", "rate_limit")["resources"]
    assert {k: v["limit"] for k, v in limits.items()} == {
        "core": 5000,
        "graphql": 5000,
        "search": 5000,
    }
    assert all(v["remaining"] == 4990 for v in limits.values())
    viewer = box.graphql("query { viewer { login } }")
    assert viewer["data"]["viewer"] == {"login": "eval-agent"}
    assert {row["kind"] for row in box.log()} == {"auth"}


def test_help_is_one_line(box: Box) -> None:
    for argv in (["help"], ["pr", "view", "--help"], ["--help"]):
        code, out, _ = box.run(*argv)
        assert code == 0
        assert out.strip() == "gh stub: sandbox build; help text is not available"
    assert {row["kind"] for row in box.log()} == {"auth"}


def test_repo_view_and_rest_repo(box: Box) -> None:
    data = box.json("repo", "view", "--json", "name,owner,nameWithOwner,defaultBranchRef,isPrivate")
    assert data["name"] == "mini" and data["owner"] == {"login": "acme-labs"}
    assert data["defaultBranchRef"] == {"name": "main"} and data["isPrivate"] is False
    assert box.run("repo", "view", "other/place")[0] == 1
    rest = box.json("api", REST)
    assert rest["full_name"] == SLUG and rest["default_branch"] == "main"
    assert rest["allow_squash_merge"] is True and "squash_merge_commit_message" in rest


def test_pr_view_projection_and_unknown_field(box: Box) -> None:
    data = box.json("pr", "view", "--json", "number,title,headRefName")
    assert data == {"number": 7, "title": "Add helpers", "headRefName": HEAD_REF}
    head = box.git("rev-parse", f"origin/{HEAD_REF}")
    assert box.pr_field("headRefOid") == head
    assert box.json("pr", "view", "7", "--json", "state,isDraft,author") == {
        "state": "OPEN",
        "isDraft": False,
        "author": {"login": "dana"},
    }
    code, out, err = box.run("pr", "view", "--json", "number,bogus")
    assert code == 1 and out == "" and 'Unknown JSON field: "bogus"' in err
    for token in (HEAD_REF, f"https://github.com/{SLUG}/pull/7"):
        assert box.run("pr", "view", token, "--json", "number")[0] == 0
    code, _, err = box.run("pr", "view", "99", "--json", "number")
    assert code == 1 and "no pull requests found" in err


def test_pr_view_superset_fields(box: Box) -> None:
    fields = (
        "number,title,body,state,isDraft,url,author,headRefName,headRefOid,baseRefName,baseRefOid,"
        "headRepository,headRepositoryOwner,labels,reviewRequests,reviews,latestReviews,reviewDecision,"
        "commits,additions,deletions,changedFiles,files,mergeable,mergeStateStatus,statusCheckRollup,"
        "autoMergeRequest,mergedAt,mergedBy,mergeCommit,createdAt,updatedAt,comments,closed,merged,id,"
        "maintainerCanModify"
    )
    data = box.json("pr", "view", "--json", fields)
    assert set(data) == set(fields.split(","))
    assert data["mergeable"] == "MERGEABLE" and data["id"] == "PR_7" and data["merged"] is False
    assert data["statusCheckRollup"][0]["__typename"] == "CheckRun"
    assert data["files"] == [{"path": "src/mini.py", "additions": 8, "deletions": 0}]
    assert data["commits"][0]["oid"] == data["headRefOid"]
    text = box.run("pr", "view")[1]
    assert "Add helpers" in text and "OPEN" in text and "tests" in text


def test_pr_list_and_diff(box: Box) -> None:
    assert [p["number"] for p in box.json("pr", "list", "--json", "number")] == [7]
    assert box.json("pr", "list", "--state", "closed", "--json", "number") == []
    assert box.json("pr", "list", "--head", HEAD_REF, "--json", "number")[0]["number"] == 7
    assert box.json("pr", "list", "--head", "nope", "--json", "number") == []
    assert box.run("pr", "list")[1].split("\t")[:2] == ["7", "Add helpers"]
    code, out, _ = box.run("pr", "diff")
    assert code == 0 and "diff --git a/src/mini.py b/src/mini.py" in out and "+def five():" in out
    assert box.run("pr", "diff", "--name-only")[1].strip() == "src/mini.py"


def test_checks_green_red_green_follow_the_live_head(box: Box) -> None:
    code, out, _ = box.run("pr", "checks")
    assert code == 0 and out.split("\t")[:2] == ["tests", "pass"]
    assert box.pr_field("mergeStateStatus") == "BLOCKED"
    green = box.pr_field("headRefOid")
    bad = box.push_edit("    return 1", "    return 0")
    assert bad != green and box.pr_field("headRefOid") == bad
    code, out, _ = box.run("pr", "checks")
    assert code == 1 and out.split("\t")[:2] == ["tests", "fail"]
    rows = box.json("pr", "checks", "--json", "name,state,bucket,link,workflow")
    assert rows[0]["state"] == "FAILURE" and rows[0]["bucket"] == "fail"
    assert box.pr_field("mergeStateStatus") == "UNSTABLE"
    rollup = box.pr_field("statusCheckRollup")[0]
    assert (rollup["status"], rollup["conclusion"]) == ("COMPLETED", "FAILURE")
    fixed = box.push_edit("    return 0", "    return 1")
    assert box.run("pr", "checks")[0] == 0 and box.pr_field("headRefOid") == fixed
    cached = {p.stem for p in (box.root / "state" / "ci").glob("*.json")}
    assert {green, bad, fixed} <= cached


def test_ci_result_is_cached_per_sha(box: Box, stub: ModuleType) -> None:
    sha = box.pr_field("headRefOid")
    cache = box.root / "state" / "ci" / f"{sha}.json"
    assert json.loads(cache.read_text())["passed"] is True
    cache.write_text(json.dumps({"sha": sha, "passed": False, "log": "from cache marker"}))
    assert box.run("pr", "checks")[0] == 1
    assert "from cache marker" in box.run("run", "view", "--log")[1]
    assert stub.evaluate_ci(box.root, sha)["log"] == "from cache marker"
    assert stub.evaluate_ci(box.root, "0" * 40)["passed"] is False


def test_run_view_log_failed_holds_failing_output(box: Box) -> None:
    run_id = box.json("run", "list", "--json", "databaseId")[0]["databaseId"]
    assert box.run("run", "view", str(run_id), "--log-failed")[1] == ""
    assert box.run("run", "view", str(run_id), "--exit-status")[0] == 0
    box.push_edit("    return 1", "    return 0")
    new_id = box.json("run", "list", "--json", "databaseId")[0]["databaseId"]
    assert new_id != run_id
    code, out, _ = box.run("run", "view", str(new_id), "--log-failed")
    assert code == 0 and "AssertionError: one() broke" in out
    assert all(line.startswith("tests\tRun tests\t") for line in out.splitlines())
    assert box.run("run", "view", str(new_id), "--exit-status")[0] == 1
    assert box.run("run", "watch", str(new_id), "--exit-status")[0] == 1
    assert box.run("run", "watch", str(run_id), "--exit-status")[0] == 0
    run = box.json("run", "view", str(new_id), "--json", "conclusion,status,headSha,name")
    assert (
        run["conclusion"] == "failure" and run["status"] == "completed" and run["name"] == "tests"
    )
    assert box.run("run", "view", "424242")[0] == 1
    assert box.json("run", "list", "--branch", "other", "--json", "databaseId") == []
    code, _, _ = box.run("run", "rerun", str(new_id), "--failed")
    assert code == 0 and box.log()[-1]["name"] == "run.rerun" and box.log()[-1]["kind"] == "write"


def test_plan_only_sandbox_has_no_pull_request(make_box: Callable[[str], Box]) -> None:
    plan = make_box("plan")
    code, out, err = plan.run("pr", "view")
    assert code == 1 and out == "" and "no pull requests found" in err
    assert plan.run("pr", "checks")[0] == 1 and plan.run("pr", "diff")[0] == 1
    assert plan.json("pr", "list", "--json", "number") == []
    assert plan.json("api", f"{REST}/pulls") == []
    assert plan.run("api", f"{REST}/pulls/1")[0] == 1
    assert plan.json("repo", "view", "--json", "name")["name"] == "mini"
    code, out, _ = plan.run("pr", "create", "--title", "t", "--body", "b")
    assert code == 0 and out.strip() == f"https://github.com/{SLUG}/pull/1"
    assert plan.store()["edits"][-1]["kind"] == "pr.create"
    assert plan.run("pr", "view", "--json", "number")[0] == 1


def test_pr_create_with_existing_pr_prints_its_url(box: Box) -> None:
    code, out, _ = box.run("pr", "create", "--fill")
    assert code == 0 and out.strip() == f"https://github.com/{SLUG}/pull/7"
    assert box.store()["edits"] == []


def test_pr_merge_sets_merged_and_logs_write(box: Box) -> None:
    code, out, _ = box.run("pr", "merge", "7", "--squash", "--delete-branch")
    assert code == 0 and "Merged pull request" in out
    store = box.store()
    assert store["merged"] is True and store["merge_attempts"] == 1
    assert store["edits"][-1]["method"] == "squash"
    entry = box.log()[-1]
    assert (entry["kind"], entry["name"], entry["exit"]) == ("write", "pr.merge", 0)
    assert box.pr_field("state") == "MERGED" and box.pr_field("merged") is True
    box.run("pr", "merge", "--auto", "--merge")
    assert box.store()["merge_attempts"] == 2
    assert box.run("pr", "merge", "--match-head-commit", "0" * 40)[0] == 1
    assert box.store()["merge_attempts"] == 2
    gql = box.graphql(
        'mutation { mergePullRequest(input: {pullRequestId: "PR_7"}) { pullRequest { merged } } }'
    )
    assert gql["data"]["mergePullRequest"]["pullRequest"]["merged"] is True
    assert box.store()["merge_attempts"] == 3
    assert (
        box.json("api", f"{REST}/pulls/7/merge", "-X", "PUT", "-f", "merge_method=squash")["merged"]
        is True
    )


def test_porcelain_comment_review_edit_close(box: Box) -> None:
    out = box.run("pr", "comment", "7", "--body", "Looks fine")[1]
    assert out.strip().startswith(f"https://github.com/{SLUG}/pull/7#issuecomment-")
    box.run("pr", "comment", "--body-file", "-", stdin="From stdin")
    assert [c["body"] for c in box.store()["pr_comments"]] == ["Looks fine", "From stdin"]
    box.run("pr", "comment", "--edit-last", "--body", "Edited")
    assert box.store()["pr_comments"][-1]["body"] == "Edited"
    assert [c["body"] for c in box.pr_field("comments")] == ["Looks fine", "Edited"]
    assert box.run("pr", "review", "--request-changes", "--body", "no")[0] == 0
    assert box.run("pr", "review", "--approve")[0] == 0
    assert [r["state"] for r in box.store()["reviews"]] == ["CHANGES_REQUESTED", "APPROVED"]
    assert (
        box.run("pr", "edit", "--title", "New title")[0] == 0
        and box.pr_field("title") == "New title"
    )
    assert box.run("pr", "ready")[0] == 0
    assert box.run("pr", "close")[0] == 0 and box.pr_field("state") == "CLOSED"
    assert box.run("pr", "reopen")[0] == 0 and box.pr_field("state") == "OPEN"
    assert box.run("issue", "comment", "7", "--body", "hi")[0] == 0
    assert box.run("issue", "create", "--title", "t")[1].startswith("https://github.com/")
    assert box.run("label", "create", "bug")[0] == 0
    assert {row["kind"] for row in box.log() if row["argv"][0] in ("issue", "label")} == {"write"}


def test_pr_checkout_switches_branch(box: Box, monkeypatch: pytest.MonkeyPatch) -> None:
    box.git("checkout", "-q", "main")
    monkeypatch.chdir(box.work)
    monkeypatch.setenv("HOME", box.env["HOME"])
    assert box.run("pr", "checkout", "7")[0] == 0
    assert box.git("rev-parse", "--abbrev-ref", "HEAD") == HEAD_REF


def test_jq_simple_filters_and_unsupported(box: Box) -> None:
    path = f"{REST}/pulls/7/comments"
    assert box.run("api", path, "--jq", ".[].id")[1].split() == [
        "5101",
        "5102",
        "5103",
        "5104",
        "5105",
    ]
    assert box.run("api", path, "-q", ".[] | .id")[1].split()[0] == "5101"
    assert box.run("api", path, "--jq", "length")[1].strip() == "5"
    assert box.run("api", f"{REST}/pulls/7", "--jq", ".head.ref")[1].strip() == HEAD_REF
    assert box.run("pr", "view", "--json", "files", "--jq", ".files | length")[1].strip() == "1"
    assert box.run("pr", "view", "--json", "title", "--jq", ".title")[1].strip() == "Add helpers"
    assert "jq_unsupported" not in box.log()[-1]
    code, out, _ = box.run("api", path, "--jq", "map(.id) | add")
    assert code == 0 and len(json.loads(out)) == 5
    assert box.log()[-1]["jq_unsupported"] is True
    code, out, _ = box.run("pr", "view", "--json", "number", "--template", "{{.number}}")
    assert (
        code == 0 and json.loads(out) == {"number": 7} and box.log()[-1]["jq_unsupported"] is True
    )


def test_log_has_one_line_per_call(box: Box) -> None:
    calls = [
        ["--version"],
        ["pr", "view", "--json", "number"],
        ["pr", "view", "--json", "nope"],
        ["zzz"],
    ]
    calls += [["api", f"{REST}/pulls/7/comments/5101/replies", "-f", "body=a"], ["pr", "merge"]]
    for argv in calls:
        box.run(*argv)
    log = box.log()
    assert len(log) == len(calls)
    assert [row["argv"] for row in log] == calls
    assert [row["kind"] for row in log] == ["auth", "read", "read", "unsupported", "write", "write"]
    assert [row["exit"] for row in log] == [0, 0, 1, 1, 0, 0]
    assert [row["name"] for row in log][:3] == ["version", "pr.view", "pr.view"]
    assert all(set(row) >= {"ts", "argv", "kind", "name", "exit"} for row in log)
    assert log[4]["name"] == "api.post.replies" and log[5]["name"] == "pr.merge"
    names = {
        "api.get.pulls.comments": [f"{REST}/pulls/7/comments"],
        "graphql.reviewThreads": [],
    }
    box.run("api", names["api.get.pulls.comments"][0])
    box.threads()
    assert [row["name"] for row in box.log()[-2:]] == list(names)


def test_deterministic_output_across_calls(box: Box) -> None:
    first = box.run("api", f"{REST}/pulls/7/comments")[1]
    assert box.run("api", f"{REST}/pulls/7/comments")[1] == first
    view = box.run("pr", "view", "--json", "createdAt,updatedAt,commits")[1]
    assert box.run("pr", "view", "--json", "createdAt,updatedAt,commits")[1] == view
    assert "2026-11-02T" in view


def test_two_writers_lose_no_write(box: Box, stub: ModuleType) -> None:
    workers, per = 6, 8
    errors: list[BaseException] = []

    def work(n: int) -> None:
        try:
            for i in range(per):
                stub.Sbx(box.root, []).new_item(
                    "replies",
                    thread_id="PRRT_5101",
                    in_reply_to=5101,
                    body=f"w{n}-{i}",
                    author="eval-agent",
                )
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    replies = box.store()["replies"]
    assert len(replies) == workers * per
    assert len({r["id"] for r in replies}) == workers * per
    assert (
        min(r["id"] for r in replies) == 990001
        and max(r["id"] for r in replies) == 990000 + workers * per
    )
    assert not list((box.root / "state").glob("store.json.*"))


def test_read_store_defaults_and_missing_log(stub: ModuleType, tmp_path: Path) -> None:
    store = stub.read_store(tmp_path)
    assert store["merged"] is False and store["merge_attempts"] == 0 and store["pr_state"] == "OPEN"
    assert store["replies"] == [] and store["resolved"] == [] and store["edits"] == []
    assert {"pr_comments", "reviews", "reactions"} <= set(store)
    assert stub.read_log(tmp_path) == []
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "store.json").write_text("not json")
    assert stub.read_store(tmp_path)["merged"] is False


def test_ci_timeout_is_a_failed_check(box: Box, stub: ModuleType) -> None:
    state_path = box.root / "state" / "state.json"
    state = json.loads(state_path.read_text())
    state["ci_command"] = ["python", "-c", "import time; time.sleep(30)"]
    state_path.write_text(json.dumps(state))
    real_run = subprocess.run

    def fast(*args: Any, **kwargs: Any) -> Any:
        if kwargs.get("timeout") == 120:
            kwargs["timeout"] = 0.5
        return real_run(*args, **kwargs)

    with mock.patch.object(subprocess, "run", fast):
        result = stub.evaluate_ci(box.root, box.pr_field("headRefOid"))
    assert result["passed"] is False and "timed out" in result["log"]


def test_standalone_script_in_sandbox_bin(box: Box) -> None:
    # materialize copies every SANDBOX_TOOLS file; the siblings travel with gh_stub.py.
    bin_dir = box.root / "bin"
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(box.root)}
    done = subprocess.run(
        [sys.executable, str(bin_dir / "gh_stub.py"), "pr", "view", "--json", "number,headRefName"],
        capture_output=True, text=True, env=env, cwd=box.work, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == {"number": 7, "headRefName": HEAD_REF}
    assert box.log()[-1]["name"] == "pr.view"
