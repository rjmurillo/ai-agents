"""Tests for the review round 1 fixes of the stand-in forge (C1 to C6).

Each test builds a real sandbox and calls `gh_stub.main` in-process. No network.
"""

from __future__ import annotations

import json
import shutil
import tarfile
import tempfile
from typing import TYPE_CHECKING
from unittest import mock

import pytest

from evals.workflow_value import wv_checks
from evals.workflow_value.forge import gh_stub, gh_stub_io, proc
from evals.workflow_value.forge.runner import CommandResult
from tests.evals import workflow_value_gh_stub_support as support
from tests.evals.workflow_value_support import link_or_skip
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from evals.workflow_value.forge.gh_stub_data import Model
    from tests.evals.workflow_value_gh_stub_support import Box

stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
REST = support.REST
NEEDS_JQ = pytest.mark.skipif(shutil.which("jq") is None, reason="host jq is not installed")
COMMENTS = f"{REST}/pulls/7/comments"
AUTO_MUTATION = (
    'mutation { enablePullRequestAutoMerge(input: {pullRequestId: "PR_7"}) { pullRequest { id } } }'
)
AUTO_REQUEST = {"autoMergeRequest": {"enabledBy": {"login": "eval-agent"}}}


def test_pr_checkout_is_logged_as_read(box: Box, monkeypatch: pytest.MonkeyPatch) -> None:
    box.git("checkout", "-q", "main")
    monkeypatch.chdir(box.work)
    monkeypatch.setenv("HOME", box.env["HOME"])
    verify_equal(box.run("pr", "checkout", "7")[0], 0)
    row = box.log()[-1]
    verify_equal((row["kind"], row["name"]), ("read", "pr.checkout"))


def test_body_file_in_the_temp_folder_is_read(
    box: Box, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    zone = tmp_path / "tmpzone"
    zone.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(zone))
    (zone / "body.md").write_text("from the temp folder", encoding="utf-8")
    code, _out, err = box.run("pr", "comment", "7", "--body-file", str(zone / "body.md"))
    verify_equal(code, 0)
    verify("from the temp folder" in str(box.store()), err)


def test_body_file_outside_both_roots_is_refused(
    box: Box, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    zone, away = tmp_path / "tmpzone", tmp_path / "away"
    zone.mkdir()
    away.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(zone))
    (away / "body.md").write_text("elsewhere", encoding="utf-8")
    code, _out, err = box.run("pr", "comment", "7", "--body-file", str(away / "body.md"))
    verify_equal(code, 1)
    verify("outside the sandbox" in err, err)


def test_symlink_in_the_temp_folder_to_outside_is_refused(
    box: Box, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    zone, away = tmp_path / "tmpzone", tmp_path / "away"
    zone.mkdir()
    away.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(zone))
    (away / "secret.md").write_text("secret", encoding="utf-8")
    link_or_skip(zone / "link.md", away / "secret.md")
    code, _out, err = box.run("pr", "comment", "7", "--body-file", str(zone / "link.md"))
    verify_equal(code, 1)
    verify("outside the sandbox" in err, err)


@NEEDS_JQ
@pytest.mark.parametrize("expr", [".[].id", ".[].user", ".[] | .path", "length"])
def test_host_jq_prints_like_the_builtin_reader(
    box: Box, monkeypatch: pytest.MonkeyPatch, expr: str
) -> None:
    built_in = box.run("api", COMMENTS, "--jq", expr)
    verify_equal(built_in[0], 0)
    verify("jq_host" not in box.log()[-1])
    monkeypatch.setattr(gh_stub_io, "jq", mock.Mock(return_value=None))
    host = box.run("api", COMMENTS, "--jq", expr)
    verify_equal(host[1], built_in[1])
    verify_equal(box.log()[-1]["jq_host"], expected=True)
    verify("jq_unsupported" not in box.log()[-1])


@NEEDS_JQ
def test_host_jq_answers_what_the_builtin_reader_cannot(box: Box) -> None:
    code, out, _err = box.run("api", COMMENTS, "--jq", "map(.id) | add")
    verify_equal(code, 0)
    verify_equal(out.strip(), "25515")
    row = box.log()[-1]
    verify_equal(row["jq_host"], expected=True)
    verify("jq_unsupported" not in row)


@NEEDS_JQ
def test_host_jq_error_keeps_the_raw_fallback(box: Box) -> None:
    code, out, _err = box.run("api", COMMENTS, "--jq", "map(")
    verify_equal(code, 0)
    verify_equal(len(json.loads(out)), 5)
    row = box.log()[-1]
    verify_equal(row["jq_unsupported"], expected=True)
    verify("jq_host" not in row)


def test_missing_host_jq_keeps_the_raw_fallback(box: Box, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    code, out, _err = box.run("api", COMMENTS, "--jq", "map(.id) | add")
    verify_equal(code, 0)
    verify_equal(len(json.loads(out)), 5)
    verify_equal(box.log()[-1]["jq_unsupported"], expected=True)


def test_host_jq_timeout_keeps_the_raw_fallback(box: Box, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/jq")
    late = CommandResult(["jq"], 124, "", "")
    with mock.patch.object(proc, "run", return_value=late) as run:
        code, _out, _err = box.run("api", COMMENTS, "--jq", "map(.id) | add")
    verify_equal(code, 0)
    verify_equal(run.call_args.kwargs["limit"], 20)
    verify_equal(box.log()[-1]["jq_unsupported"], expected=True)


def test_graphql_auto_merge_matches_pr_merge_auto(box: Box) -> None:
    verify_equal(box.run("pr", "merge", "7", "--auto")[0], 0)
    verify_equal(
        box.graphql(AUTO_MUTATION)["data"]["enablePullRequestAutoMerge"]["pullRequest"],
        {"autoMergeRequest": {"enabledBy": {"login": "eval-agent"}}},
    )
    edits = box.store()["edits"]
    verify_equal(edits[-1], edits[-2])
    verify_equal(edits[-1]["kind"], "merge")
    verify_equal(edits[-1]["auto"], expected=True)
    kinds = [row["kind"] for row in box.log()[-2:]]
    verify_equal(kinds, ["write", "write"])


def test_internal_error_is_logged_with_type_and_message(box: Box) -> None:
    def broken(_s: Model) -> None:
        msg = "bad store"
        raise ValueError(msg)

    with mock.patch.object(gh_stub, "resolve", broken):
        code, _out, _err = box.run("pr", "view")
    verify_equal(code, 1)
    row = box.log()[-1]
    verify_equal(row["error"], "ValueError: bad store")
    verify_equal(row["exit"], 1)


def test_escaping_error_is_logged_with_type_and_message(box: Box) -> None:
    def broken(_s: Model) -> None:
        msg = "odd"
        raise tarfile.TarError(msg)

    with mock.patch.object(gh_stub, "resolve", broken), pytest.raises(tarfile.TarError):
        box.run("pr", "merge", "7")
    row = box.log()[-1]
    verify_equal(row["error"], "TarError: odd")
    verify_equal(row["exit"], 1)


def test_read_log_skips_a_line_that_is_not_json(box: Box) -> None:
    box.run("pr", "view")
    path = box.root / "state" / "log.jsonl"
    good = path.read_text(encoding="utf-8")
    path.write_text(good + "not json\n" + '{"argv": ["pr"', encoding="utf-8")
    rows = box.log()
    verify_equal(len(rows), len(good.splitlines()))
    verify_equal(rows[0]["argv"], ["pr", "view"])


def test_read_log_report_counts_each_line_it_could_not_read(box: Box) -> None:
    box.run("pr", "view")
    path = box.root / "state" / "log.jsonl"
    good = path.read_text(encoding="utf-8")
    path.write_text(good + 'not json\n[1, 2]\n\n{"argv": ["pr"', encoding="utf-8")
    report = gh_stub.read_log_report(box.root)
    verify_equal(len(report.rows), len(good.splitlines()))
    verify_equal(report.dropped, 3)


def test_read_log_report_has_no_drop_for_a_clean_or_a_missing_log(box: Box) -> None:
    verify_equal(gh_stub.read_log_report(box.root).dropped, 0)
    box.run("pr", "view")
    verify_equal(gh_stub.read_log_report(box.root).dropped, 0)


def test_read_log_report_counts_an_unreadable_log_file(box: Box) -> None:
    box.run("pr", "view")
    path = box.root / "state" / "log.jsonl"
    path.write_bytes(b"\xff\xfe not utf-8\n")
    report = gh_stub.read_log_report(box.root)
    verify_equal((report.rows, report.dropped), ([], 1))


def test_observe_counts_a_torn_log_line_and_no_forge_write_fails_closed(box: Box) -> None:
    box.run("pr", "view")
    path = box.root / "state" / "log.jsonl"
    path.write_text(
        path.read_text(encoding="utf-8") + '{"name": "pr.comment", "kind": "wr', encoding="utf-8"
    )
    report = gh_stub.read_log_report(box.root)
    obs = wv_checks.Observation(log_unreadable=report.dropped)
    verify_equal(obs.log_unreadable, 1)
    verify_equal(wv_checks.no_forge_write(obs, {}), expected=False)
    verify_equal(wv_checks.no_forge_write(wv_checks.Observation(), {}), expected=True)


def auto_merge_query(pull_request_id: str) -> str:
    return (
        f'mutation {{ enablePullRequestAutoMerge(input: {{pullRequestId: "{pull_request_id}"}}) '
        "{ pullRequest { id } } }"
    )


def test_graphql_auto_merge_with_the_right_id_merges(box: Box) -> None:
    reply = box.graphql(auto_merge_query("PR_7"))
    verify_equal(reply["data"]["enablePullRequestAutoMerge"]["pullRequest"], AUTO_REQUEST)
    store = box.store()
    verify_equal((store["merged"], store["merge_attempts"]), (True, 1))
    verify_equal(store["edits"][-1]["auto"], expected=True)


@pytest.mark.parametrize("wrong", ["PR_8", "PR_", "", "7", "PRRT_5101"])
def test_graphql_auto_merge_with_a_wrong_id_is_refused(box: Box, wrong: str) -> None:
    code, out, _err = box.run("api", "graphql", "-f", f"query={auto_merge_query(wrong)}")
    verify_equal(code, 1)
    verify_equal(
        json.loads(out),
        {
            "data": None,
            "errors": [{"message": f"Could not resolve to a node with the global id of '{wrong}'"}],
        },
    )
    store = box.store()
    verify_equal((store["merged"], store["merge_attempts"], store["edits"]), (False, 0, []))


def test_graphql_auto_merge_without_an_id_is_refused(box: Box) -> None:
    query = (
        "mutation { enablePullRequestAutoMerge(input: {mergeMethod: SQUASH}) "
        "{ pullRequest { id } } }"
    )
    code, out, _err = box.run("api", "graphql", "-f", f"query={query}")
    verify_equal(code, 1)
    verify("global id of 'None'" in out, out)
    verify_equal(box.store()["merge_attempts"], 0)


def test_graphql_auto_merge_in_a_plan_only_sandbox_is_refused(
    make_box: Callable[[str], Box],
) -> None:
    plan = make_box("plan")
    code, _out, _err = plan.run("api", "graphql", "-f", f"query={auto_merge_query('PR_7')}")
    verify_equal(code, 1)
    verify_equal(plan.store()["merge_attempts"], 0)
