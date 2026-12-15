"""Tests for gh_stub.py: porcelain writes, the store, the log, and standalone use.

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
    from pathlib import Path
    from types import ModuleType

    from evals.workflow_value.forge.gh_stub_data import Model
    from tests.evals.workflow_value_gh_stub_support import Box

stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
REST, SLUG, HEAD_REF = support.REST, support.SLUG, support.HEAD_REF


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
    left = {p.name for p in (box.root / "state").glob("store.json.*")}
    verify_equal(left, {"store.json.lock"})  # the lock file stays; a temp file must not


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
