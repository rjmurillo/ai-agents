"""Tests for stand-in `gh` branches that no other test reaches: wrong repo, served mode, bad input.

Each test builds a real sandbox with `wv_fixture.materialize` and calls `main` in-process.
No network, no live gh.
"""

from __future__ import annotations

import json
import shutil
import tarfile
from typing import TYPE_CHECKING, cast

import pytest

from evals.workflow_value.forge import gh_stub_io, gh_stub_remote, gh_stub_store, proc
from evals.workflow_value.forge.gh_stub_args import Args
from tests.evals import workflow_value_gh_stub_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.forge.gh_stub_io import Console
    from evals.workflow_value.wv_types import Json
    from tests.evals.workflow_value_gh_stub_support import Box

stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
OTHER = ["--repo", "other-org/other"]


@pytest.mark.parametrize(
    "argv",
    [
        ["pr", "comment", "--body", "x"],
        ["pr", "review", "--comment", "--body", "x"],
        ["pr", "merge", "--squash"],
        ["pr", "edit", "--title", "new"],
    ],
    ids=["comment", "review", "merge", "edit"],
)
def test_a_write_for_another_repository_fails_and_changes_nothing(
    box: Box, argv: list[str]
) -> None:
    before = box.store()
    code, _out, err = box.run(*argv, *OTHER)
    verify_equal(code, 1)
    verify("other-org/other" in err, err)
    verify_equal(box.store(), before)


def test_pr_view_comments_prints_author_and_body_per_line(box: Box) -> None:
    verify_equal(box.run("pr", "comment", "7", "--body", "looks fine")[0], 0)
    code, out, _ = box.run("pr", "view", "7", "--comments")
    verify_equal(code, 0)
    verify("\tlooks fine" in out, out)


def test_run_list_with_json_prints_the_run_objects(box: Box) -> None:
    runs = box.json("run", "list", "--json", "status,conclusion")
    verify(isinstance(runs, list), str(runs))


MIN_TABS = 5


def test_run_list_without_json_prints_one_tab_row_per_run(box: Box) -> None:
    code, out, _ = box.run("run", "list")
    verify_equal(code, 0)
    verify(out.count("\t") >= MIN_TABS, out)


def test_an_issue_comment_for_another_number_is_logged_and_prints_its_url(box: Box) -> None:
    code, out, _ = box.run("issue", "comment", "99", "--body", "x")
    verify_equal(code, 0)
    verify("issues/99#issuecomment" in out, out)
    verify_equal(box.log()[-1]["name"], "issue.comment")


def test_pr_checkout_in_served_mode_hands_git_back_to_the_client(box: Box) -> None:
    deferred: list[list[str]] = []
    gh_stub_remote.install(gh_stub_remote.Remote({}, deferred))
    try:
        code, _out, _err = box.run("pr", "checkout", "7")
    finally:
        gh_stub_remote.install(None)
    verify_equal(code, 0)
    verify_equal(deferred[0][:2], ["git", "checkout"])


def test_a_served_call_reads_only_the_text_the_client_sent() -> None:
    remote = gh_stub_remote.Remote({"note.md": "hello"}, [])
    verify_equal(remote.read("note.md"), "hello")
    with pytest.raises(FileNotFoundError):
        remote.read("other.md")


def test_a_body_file_outside_the_sandbox_is_refused(box: Box) -> None:
    code, _out, err = box.run("pr", "comment", "--body-file", "/etc/hostname")
    verify_equal(code, 1)
    verify("outside the sandbox" in err, err)


def test_a_body_file_that_cannot_be_read_is_refused_with_its_reason(box: Box) -> None:
    code, _out, err = box.run("pr", "comment", "--body-file", str(box.root / "no-such.md"))
    verify_equal(code, 1)
    verify("no-such.md" in err and "No such file" in err, err)


def test_api_input_that_is_not_json_is_refused(box: Box) -> None:
    code, _out, err = box.run("api", "graphql", "--input", "-", stdin="{not json")
    verify_equal(code, 1)
    verify("invalid JSON in --input" in err, err)


def test_api_input_that_is_a_list_gives_no_fields(box: Box) -> None:
    code, _out, _err = box.run("api", "graphql", "--input", "-", stdin="[1]")
    verify_equal(code, 1)


def test_an_array_field_collects_each_value() -> None:
    class _Console:
        facts = type("F", (), {"a": None})()

    args = Args(["api", "x", "-f", "ids[]=1", "-f", "ids[]=2", "-F", "n=5", "-f", "k=v"])
    console = _Console()
    console.facts.a = args
    fields = gh_stub_io.request_fields(cast("Console", console))
    verify_equal(fields, {"ids": ["1", "2"], "n": 5, "k": "v"})


def test_a_graphql_ref_query_gives_the_branch_head(box: Box) -> None:
    query = (
        'query { repository(owner: "acme-labs", name: "mini") '
        '{ ref(qualifiedName: "main") { name } } }'
    )
    data = box.graphql(query)["data"]["repository"]
    verify_equal(data["ref"]["prefix"], "refs/heads/")


def test_a_graphql_pull_request_with_another_number_is_not_found(box: Box) -> None:
    query = (
        'query { repository(owner: "acme-labs", name: "mini") { pullRequest(number: 99) { id } } }'
    )
    code, out, err = box.run("api", "graphql", "-f", f"query={query}")
    verify(code != 0 or "Could not resolve to a PullRequest" in out + err, out + err)


def test_an_unknown_graphql_query_is_reported_as_unsupported(box: Box) -> None:
    code, out, err = box.run("api", "graphql", "-f", "query=query { nosuchfield }")
    verify(code != 0 or "unsupported" in out + err, out + err)
    verify_equal(box.log()[-1]["kind"], "unsupported")


def test_a_bad_archive_is_refused_by_the_extract_check(tmp_path: Path) -> None:
    broken = tmp_path / "x.tar"
    broken.write_bytes(b"not a tar")
    verify(not gh_stub_store.extract_archive(broken, tmp_path / "out"))
    good = tmp_path / "ok.tar"
    with tarfile.open(good, "w") as tar:
        tar.add(__file__, arcname="a.py")
    verify(gh_stub_store.extract_archive(good, tmp_path / "out2"))
    verify_equal(json.dumps(sorted(p.name for p in (tmp_path / "out2").iterdir())), '["a.py"]')


def test_host_jq_returns_none_when_jq_is_missing_or_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _n: None)
    verify_equal(gh_stub_io.host_jq(".", {}), None)
    monkeypatch.setattr(shutil, "which", lambda _n: "/usr/bin/jq")

    def refuse(*_a: Json, **_k: Json) -> None:
        raise OSError

    monkeypatch.setattr(proc, "run", refuse)
    verify_equal(gh_stub_io.host_jq(".", {}), None)
