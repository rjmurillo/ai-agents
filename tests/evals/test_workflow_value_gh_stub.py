"""Tests for gh_stub.py: porcelain reads, CI checks, and the plan-only sandbox.

Each test builds a real sandbox (work clone, bare remote, state) with
`wv_fixture.materialize` and calls `main` in-process. No network, no live gh.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests.evals import workflow_value_gh_stub_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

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
