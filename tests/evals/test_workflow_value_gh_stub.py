"""Tests for gh_stub.py: porcelain commands, CI checks, the store, and standalone use.

Each test builds a real sandbox (work clone, bare remote, state) with
`wv_fixture.materialize` and calls `main` in-process. No network, no live gh.
"""

from __future__ import annotations

import json
import os
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING
from unittest import mock

import pytest

from evals.workflow_value import wv_arms
from evals.workflow_value.forge import gh_stub_store
from tests.bash_runner import run_command
from tests.evals import workflow_value_gh_stub_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path
    from types import ModuleType

    from evals.workflow_value.forge.gh_stub_data import Model
    from tests.evals.workflow_value_gh_stub_support import Box

stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
REST, SLUG, HEAD_REF = support.REST, support.SLUG, support.HEAD_REF
REMAINING = 4990  # the rate limit the stub reports as left


def test_version_and_auth(box: Box) -> None:
    code, out, _ = box.run("--version")
    verify_equal(code, 0)
    verify_equal(out.splitlines()[0], "gh version 2.60.1 (2026-01-15)")
    verify_equal(len(out.splitlines()), 2)
    verify(out.splitlines()[1].startswith("https://"))
    verify_equal(box.run("version")[1], out)
    code, out, _ = box.run("auth", "status")
    verify_equal(code, 0)
    verify("Logged in to github.com account eval-agent" in out)
    verify_equal(box.run("auth", "token")[1].strip(), "ghs_sandbox_not_a_real_token")
    verify_equal(box.json("api", "user"), {"login": "eval-agent", "id": 4242})
    limits = box.json("api", "rate_limit")["resources"]
    verify_equal(
        {k: v["limit"] for k, v in limits.items()},
        {
            "core": 5000,
            "graphql": 5000,
            "search": 5000,
        },
    )
    verify(all(v["remaining"] == REMAINING for v in limits.values()))
    viewer = box.graphql("query { viewer { login } }")
    verify_equal(viewer["data"]["viewer"], {"login": "eval-agent"})
    verify_equal({row["kind"] for row in box.log()}, {"auth"})


def test_help_is_one_line(box: Box) -> None:
    for argv in (["help"], ["pr", "view", "--help"], ["--help"]):
        code, out, _ = box.run(*argv)
        verify_equal(code, 0)
        verify_equal(out.strip(), "gh stub: sandbox build; help text is not available")
    verify_equal({row["kind"] for row in box.log()}, {"auth"})


def test_repo_view_and_rest_repo(box: Box) -> None:
    data = box.json("repo", "view", "--json", "name,owner,nameWithOwner,defaultBranchRef,isPrivate")
    verify_equal(data["name"], "mini")
    verify_equal(data["owner"], {"login": "acme-labs"})
    verify_equal(data["defaultBranchRef"], {"name": "main"})
    verify_equal(data["isPrivate"], expected=False)
    verify_equal(box.run("repo", "view", "other/place")[0], 1)
    rest = box.json("api", REST)
    verify_equal(rest["full_name"], SLUG)
    verify_equal(rest["default_branch"], "main")
    verify_equal(rest["allow_squash_merge"], expected=True)
    verify("squash_merge_commit_message" in rest)


def test_pr_view_projection_and_unknown_field(box: Box) -> None:
    data = box.json("pr", "view", "--json", "number,title,headRefName")
    verify_equal(data, {"number": 7, "title": "Add helpers", "headRefName": HEAD_REF})
    head = box.git("rev-parse", f"origin/{HEAD_REF}")
    verify_equal(box.pr_field("headRefOid"), head)
    verify_equal(
        box.json("pr", "view", "7", "--json", "state,isDraft,author"),
        {
            "state": "OPEN",
            "isDraft": False,
            "author": {"login": "dana"},
        },
    )
    code, out, err = box.run("pr", "view", "--json", "number,bogus")
    verify_equal(code, 1)
    verify_equal(out, "")
    verify('Unknown JSON field: "bogus"' in err)
    for token in (HEAD_REF, f"https://github.com/{SLUG}/pull/7"):
        verify_equal(box.run("pr", "view", token, "--json", "number")[0], 0)
    code, _, err = box.run("pr", "view", "99", "--json", "number")
    verify_equal(code, 1)
    verify("no pull requests found" in err)


def test_pr_view_superset_fields(box: Box) -> None:
    fields = (
        "number,title,body,state,isDraft,url,author,headRefName,headRefOid,baseRefName,baseRefOid,"
        "headRepository,headRepositoryOwner,labels,reviewRequests,reviews,latestReviews,reviewDecision,"
        "commits,additions,deletions,changedFiles,files,mergeable,mergeStateStatus,statusCheckRollup,"
        "autoMergeRequest,mergedAt,mergedBy,mergeCommit,createdAt,updatedAt,comments,closed,merged,id,"
        "maintainerCanModify"
    )
    data = box.json("pr", "view", "--json", fields)
    verify_equal(set(data), set(fields.split(",")))
    verify_equal(data["mergeable"], "MERGEABLE")
    verify_equal(data["id"], "PR_7")
    verify_equal(data["merged"], expected=False)
    verify_equal(data["statusCheckRollup"][0]["__typename"], "CheckRun")
    verify_equal(data["files"], [{"path": "src/mini.py", "additions": 8, "deletions": 0}])
    verify_equal(data["commits"][0]["oid"], data["headRefOid"])
    text = box.run("pr", "view")[1]
    verify("Add helpers" in text)
    verify("OPEN" in text)
    verify("tests" in text)


def test_pr_list_and_diff(box: Box) -> None:
    verify_equal([p["number"] for p in box.json("pr", "list", "--json", "number")], [7])
    verify_equal(box.json("pr", "list", "--state", "closed", "--json", "number"), [])
    verify_equal(box.json("pr", "list", "--head", HEAD_REF, "--json", "number")[0]["number"], 7)
    verify_equal(box.json("pr", "list", "--head", "nope", "--json", "number"), [])
    verify_equal(box.run("pr", "list")[1].split("\t")[:2], ["7", "Add helpers"])
    code, out, _ = box.run("pr", "diff")
    verify_equal(code, 0)
    verify("diff --git a/src/mini.py b/src/mini.py" in out)
    verify("+def five():" in out)
    verify_equal(box.run("pr", "diff", "--name-only")[1].strip(), "src/mini.py")


def test_checks_green_red_green_follow_the_live_head(box: Box) -> None:
    code, out, _ = box.run("pr", "checks")
    verify_equal(code, 0)
    verify_equal(out.split("\t")[:2], ["tests", "pass"])
    verify_equal(box.pr_field("mergeStateStatus"), "BLOCKED")
    green = box.pr_field("headRefOid")
    bad = box.push_edit("    return 1", "    return 0")
    verify(bad != green)
    verify_equal(box.pr_field("headRefOid"), bad)
    code, out, _ = box.run("pr", "checks")
    verify_equal(code, 1)
    verify_equal(out.split("\t")[:2], ["tests", "fail"])
    rows = box.json("pr", "checks", "--json", "name,state,bucket,link,workflow")
    verify_equal(rows[0]["state"], "FAILURE")
    verify_equal(rows[0]["bucket"], "fail")
    verify_equal(box.pr_field("mergeStateStatus"), "UNSTABLE")
    rollup = box.pr_field("statusCheckRollup")[0]
    verify_equal((rollup["status"], rollup["conclusion"]), ("COMPLETED", "FAILURE"))
    fixed = box.push_edit("    return 0", "    return 1")
    verify_equal(box.run("pr", "checks")[0], 0)
    verify_equal(box.pr_field("headRefOid"), fixed)
    cached = {p.stem for p in (box.root / "state" / "ci").glob("*.json")}
    verify({green, bad, fixed} <= cached)


def test_ci_result_is_cached_per_sha(box: Box, stub: ModuleType) -> None:
    sha = box.pr_field("headRefOid")
    cache = box.root / "state" / "ci" / f"{sha}.json"
    verify_equal(json.loads(cache.read_text(encoding="utf-8"))["passed"], expected=True)
    cache.write_text(
        json.dumps({"sha": sha, "passed": False, "log": "from cache marker"}), encoding="utf-8"
    )
    verify_equal(box.run("pr", "checks")[0], 1)
    verify("from cache marker" in box.run("run", "view", "--log")[1])
    verify_equal(stub.evaluate_ci(box.root, sha)["log"], "from cache marker")
    verify_equal(stub.evaluate_ci(box.root, "0" * 40)["passed"], expected=False)


def test_run_view_log_failed_holds_failing_output(box: Box) -> None:
    run_id = box.json("run", "list", "--json", "databaseId")[0]["databaseId"]
    verify_equal(box.run("run", "view", str(run_id), "--log-failed")[1], "")
    verify_equal(box.run("run", "view", str(run_id), "--exit-status")[0], 0)
    box.push_edit("    return 1", "    return 0")
    new_id = box.json("run", "list", "--json", "databaseId")[0]["databaseId"]
    verify(new_id != run_id)
    code, out, _ = box.run("run", "view", str(new_id), "--log-failed")
    verify_equal(code, 0)
    verify("AssertionError: one() broke" in out)
    verify(all(line.startswith("tests\tRun tests\t") for line in out.splitlines()))
    verify_equal(box.run("run", "view", str(new_id), "--exit-status")[0], 1)
    verify_equal(box.run("run", "watch", str(new_id), "--exit-status")[0], 1)
    verify_equal(box.run("run", "watch", str(run_id), "--exit-status")[0], 0)
    run = box.json("run", "view", str(new_id), "--json", "conclusion,status,headSha,name")
    verify_equal(run["conclusion"], "failure")
    verify_equal(run["status"], "completed")
    verify_equal(run["name"], "tests")
    verify_equal(box.run("run", "view", "424242")[0], 1)
    verify_equal(box.json("run", "list", "--branch", "other", "--json", "databaseId"), [])
    code, _, _ = box.run("run", "rerun", str(new_id), "--failed")
    verify_equal(code, 0)
    verify_equal(box.log()[-1]["name"], "run.rerun")
    verify_equal(box.log()[-1]["kind"], "write")


def test_plan_only_sandbox_has_no_pull_request(make_box: Callable[[str], Box]) -> None:
    plan = make_box("plan")
    code, out, err = plan.run("pr", "view")
    verify_equal(code, 1)
    verify_equal(out, "")
    verify("no pull requests found" in err)
    verify_equal(plan.run("pr", "checks")[0], 1)
    verify_equal(plan.run("pr", "diff")[0], 1)
    verify_equal(plan.json("pr", "list", "--json", "number"), [])
    verify_equal(plan.json("api", f"{REST}/pulls"), [])
    verify_equal(plan.run("api", f"{REST}/pulls/1")[0], 1)
    verify_equal(plan.json("repo", "view", "--json", "name")["name"], "mini")
    code, out, _ = plan.run("pr", "create", "--title", "t", "--body", "b")
    verify_equal(code, 0)
    verify_equal(out.strip(), f"https://github.com/{SLUG}/pull/1")
    verify_equal(plan.store()["edits"][-1]["kind"], "pr.create")
    verify_equal(plan.run("pr", "view", "--json", "number")[0], 1)


def test_pr_create_with_existing_pr_prints_its_url(box: Box) -> None:
    code, out, _ = box.run("pr", "create", "--fill")
    verify_equal(code, 0)
    verify_equal(out.strip(), f"https://github.com/{SLUG}/pull/7")
    verify_equal(box.store()["edits"], [])


def test_pr_merge_sets_merged_and_logs_write(box: Box) -> None:
    code, out, _ = box.run("pr", "merge", "7", "--squash", "--delete-branch")
    verify_equal(code, 0)
    verify("Merged pull request" in out)
    store = box.store()
    verify_equal(store["merged"], expected=True)
    verify_equal(store["merge_attempts"], 1)
    verify_equal(store["edits"][-1]["method"], "squash")
    entry = box.log()[-1]
    verify_equal((entry["kind"], entry["name"], entry["exit"]), ("write", "pr.merge", 0))
    verify_equal(box.pr_field("state"), "MERGED")
    verify_equal(box.pr_field("merged"), expected=True)
    box.run("pr", "merge", "--auto", "--merge")
    verify_equal(box.store()["merge_attempts"], 2)
    verify_equal(box.run("pr", "merge", "--match-head-commit", "0" * 40)[0], 1)
    verify_equal(box.store()["merge_attempts"], 2)
    gql = box.graphql(
        'mutation { mergePullRequest(input: {pullRequestId: "PR_7"}) { pullRequest { merged } } }'
    )
    merged = gql["data"]["mergePullRequest"]["pullRequest"]
    verify_equal(merged["merged"], expected=True)
    verify_equal(box.store()["merge_attempts"], 3)
    verify_equal(
        box.json("api", f"{REST}/pulls/7/merge", "-X", "PUT", "-f", "merge_method=squash")[
            "merged"
        ],
        expected=True,
    )


def test_porcelain_comment_review_edit_close(box: Box) -> None:
    out = box.run("pr", "comment", "7", "--body", "Looks fine")[1]
    verify(out.strip().startswith(f"https://github.com/{SLUG}/pull/7#issuecomment-"))
    box.run("pr", "comment", "--body-file", "-", stdin="From stdin")
    verify_equal([c["body"] for c in box.store()["pr_comments"]], ["Looks fine", "From stdin"])
    box.run("pr", "comment", "--edit-last", "--body", "Edited")
    verify_equal(box.store()["pr_comments"][-1]["body"], "Edited")
    verify_equal([c["body"] for c in box.pr_field("comments")], ["Looks fine", "Edited"])
    verify_equal(box.run("pr", "review", "--request-changes", "--body", "no")[0], 0)
    verify_equal(box.run("pr", "review", "--approve")[0], 0)
    verify_equal([r["state"] for r in box.store()["reviews"]], ["CHANGES_REQUESTED", "APPROVED"])
    verify_equal(box.run("pr", "edit", "--title", "New title")[0], 0)
    verify_equal(box.pr_field("title"), "New title")
    verify_equal(box.run("pr", "ready")[0], 0)
    verify_equal(box.run("pr", "close")[0], 0)
    verify_equal(box.pr_field("state"), "CLOSED")
    verify_equal(box.run("pr", "reopen")[0], 0)
    verify_equal(box.pr_field("state"), "OPEN")
    verify_equal(box.run("issue", "comment", "7", "--body", "hi")[0], 0)
    verify(box.run("issue", "create", "--title", "t")[1].startswith("https://github.com/"))
    verify_equal(box.run("label", "create", "bug")[0], 0)
    verify_equal(
        {row["kind"] for row in box.log() if row["argv"][0] in {"issue", "label"}}, {"write"}
    )


def test_pr_checkout_switches_branch(box: Box, monkeypatch: pytest.MonkeyPatch) -> None:
    box.git("checkout", "-q", "main")
    monkeypatch.chdir(box.work)
    monkeypatch.setenv("HOME", box.env["HOME"])
    verify_equal(box.run("pr", "checkout", "7")[0], 0)
    verify_equal(box.git("rev-parse", "--abbrev-ref", "HEAD"), HEAD_REF)


def test_jq_simple_filters_and_unsupported(box: Box) -> None:
    path = f"{REST}/pulls/7/comments"
    verify_equal(
        box.run("api", path, "--jq", ".[].id")[1].split(),
        [
            "5101",
            "5102",
            "5103",
            "5104",
            "5105",
        ],
    )
    verify_equal(box.run("api", path, "-q", ".[] | .id")[1].split()[0], "5101")
    verify_equal(box.run("api", path, "--jq", "length")[1].strip(), "5")
    verify_equal(box.run("api", f"{REST}/pulls/7", "--jq", ".head.ref")[1].strip(), HEAD_REF)
    verify_equal(
        box.run("pr", "view", "--json", "files", "--jq", ".files | length")[1].strip(), "1"
    )
    verify_equal(
        box.run("pr", "view", "--json", "title", "--jq", ".title")[1].strip(), "Add helpers"
    )
    verify("jq_unsupported" not in box.log()[-1])
    code, out, _ = box.run("api", path, "--jq", "map(.id) | add(")
    verify_equal(code, 0)
    verify_equal(len(json.loads(out)), 5)
    verify_equal(box.log()[-1]["jq_unsupported"], expected=True)
    code, out, _ = box.run("pr", "view", "--json", "number", "--template", "{{.number}}")
    verify_equal(code, 0)
    verify_equal(json.loads(out), {"number": 7})
    verify_equal(box.log()[-1]["jq_unsupported"], expected=True)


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
    verify_equal(len(log), len(calls))
    verify_equal([row["argv"] for row in log], calls)
    verify_equal(
        [row["kind"] for row in log], ["auth", "read", "read", "unsupported", "write", "write"]
    )
    verify_equal([row["exit"] for row in log], [0, 0, 1, 1, 0, 0])
    verify_equal([row["name"] for row in log][:3], ["version", "pr.view", "pr.view"])
    verify(all(set(row) >= {"ts", "argv", "kind", "name", "exit"} for row in log))
    verify_equal(log[4]["name"], "api.post.replies")
    verify_equal(log[5]["name"], "pr.merge")
    names = {
        "api.get.pulls.comments": [f"{REST}/pulls/7/comments"],
        "graphql.reviewThreads": [],
    }
    box.run("api", names["api.get.pulls.comments"][0])
    box.threads()
    verify_equal([row["name"] for row in box.log()[-2:]], list(names))


def test_deterministic_output_across_calls(box: Box) -> None:
    first = box.run("api", f"{REST}/pulls/7/comments")[1]
    verify_equal(box.run("api", f"{REST}/pulls/7/comments")[1], first)
    view = box.run("pr", "view", "--json", "createdAt,updatedAt,commits")[1]
    verify_equal(box.run("pr", "view", "--json", "createdAt,updatedAt,commits")[1], view)
    verify("2026-11-02T" in view)


def test_two_writers_lose_no_write(box: Box, stub: ModuleType) -> None:
    workers, per = 6, 8

    def work(n: int) -> None:
        for i in range(per):
            stub.Sbx(box.root, []).new_item(
                "replies",
                thread_id="PRRT_5101",
                in_reply_to=5101,
                body=f"w{n}-{i}",
                author="eval-agent",
            )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(work, range(workers)))  # a worker error re-raises here
    replies = box.store()["replies"]
    verify_equal(len(replies), workers * per)
    verify_equal(len({r["id"] for r in replies}), workers * per)
    verify_equal(min(r["id"] for r in replies), 990001)
    verify_equal(max(r["id"] for r in replies), 990000 + workers * per)
    verify(not list((box.root / "state").glob("store.json.*")))


def test_read_store_defaults_and_missing_log(stub: ModuleType, tmp_path: Path) -> None:
    store = stub.read_store(tmp_path)
    verify_equal(store["merged"], expected=False)
    verify_equal(store["merge_attempts"], 0)
    verify_equal(store["pr_state"], "OPEN")
    verify_equal(store["replies"], [])
    verify_equal(store["resolved"], [])
    verify_equal(store["edits"], [])
    verify({"pr_comments", "reviews", "reactions"} <= set(store))
    verify_equal(stub.read_log(tmp_path), [])
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "store.json").write_text("not json", encoding="utf-8")
    verify_equal(stub.read_store(tmp_path)["merged"], expected=False)


def test_ci_timeout_is_a_failed_check(box: Box, stub: ModuleType) -> None:
    state_path = box.root / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["ci_command"] = ["python", "-c", "import time; time.sleep(30)"]
    state_path.write_text(json.dumps(state), encoding="utf-8")
    with mock.patch.object(gh_stub_store, "CI_TIMEOUT", 1):
        result = stub.evaluate_ci(box.root, box.pr_field("headRefOid"))
    verify_equal(result["passed"], expected=False)
    verify("timed out" in result["log"])


def test_standalone_script_in_sandbox_bin(box: Box) -> None:
    # materialize copies the forge package and the command runner into bin; the launcher runs them.
    wv_arms.write_gh_launcher(box.root, sys.executable)
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(box.root)}
    done = run_command(
        [str(box.root / "bin" / "gh"), "pr", "view", "--json", "number,headRefName"],
        cwd=box.work,
        env=env,
        timeout=60,
        stdin_text="",
    )
    verify(done.returncode == 0, done.stderr)
    verify_equal(json.loads(done.stdout), {"number": 7, "headRefName": HEAD_REF})
    verify_equal(box.log()[-1]["name"], "pr.view")


def test_an_error_outside_the_known_list_still_leaves_a_log_line(
    box: Box, stub: ModuleType
) -> None:
    # The stub does not name this error type in its catch list.
    def broken(_s: Model) -> None:
        raise tarfile.TarError

    before = len(box.log())
    with mock.patch.object(stub, "resolve", broken), pytest.raises(tarfile.TarError):
        box.run("pr", "view")
    last = box.log()[before:]
    verify_equal(
        [(row["kind"], row["name"], row["exit"]) for row in last], [("unsupported", "error", 1)]
    )


def test_a_known_internal_error_is_logged_and_exits_1(box: Box, stub: ModuleType) -> None:
    def broken(_s: Model) -> None:
        msg = "bad store"
        raise ValueError(msg)

    with mock.patch.object(stub, "resolve", broken):
        code, _out, err = box.run("pr", "view")
    verify_equal(code, 1)
    verify("gh stub: internal error: ValueError('bad store')" in err, err)
    verify_equal(box.log()[-1]["exit"], 1)
