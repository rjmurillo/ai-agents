"""The fake GitHub answers the calls that the loop and the judge make."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof.fake_github.store import ServiceError
from tests.factory.factory_helpers import check_contains, check_equal

if TYPE_CHECKING:
    from pathlib import Path

    from tests.factory.loop_proof.conftest import Repository


def test_an_issue_keeps_its_labels_comments_and_events(repository: Repository) -> None:
    repository.call("issue", "create", "--title", "a", "--body", "b", "--label", "friction")
    repository.call("issue", "comment", "9001", "--body", "seen")
    repository.call("issue", "close", "9001", "--reason", "not planned")
    code, out, _ = repository.call("issue", "view", "9001", "--json", "state,labels,comments")
    shown = json.loads(out)
    check_equal((code, shown["state"]), (0, "CLOSED"))
    check_equal([label["name"] for label in shown["labels"]], ["friction"])
    check_equal([row["body"] for row in shown["comments"]], ["seen"])
    events = [row["event"] for row in repository.gh.store.item(9001)["events"]]
    check_equal(events, ["labeled", "closed"])


@pytest.mark.parametrize(
    ("args", "text"),
    [
        (("issue", "view", "9"), "Not Found"),
        (("issue", "edit", "9001", "--add-label", "new"), "not found"),
        (("api", "repos/rjmurillo/ai-agents/issues/9"), "HTTP 404"),
        (("release", "list"), "not served"),
    ],
)
def test_a_wrong_call_fails(repository: Repository, args: tuple[str, ...], text: str) -> None:
    repository.gh.store.create("a", "b", [])
    code, _, err = repository.call(*args)
    check_equal(code, 1)
    check_contains(err, text)


@pytest.mark.parametrize(
    ("jq", "ends"),
    [(".[].title", (0, "a\n")), (".[", (1, "")), ('"x" | halt_error', (1, ""))],
)
def test_the_filter_of_a_call_runs_beside_the_caller(
    repository: Repository, tmp_path: Path, jq: str, ends: tuple[int, str]
) -> None:
    repository.gh.store.create("a", "b", ["friction"])
    path = "repos/rjmurillo/ai-agents/issues?labels=friction&state=all"
    with repository.serving(tmp_path) as client:
        done = client("api", path, "--jq", jq)
        whole = client("api", path)
    check_equal((done.code, done.out), ends)
    check_equal(json.loads(whole.out)[0]["title"], "a")
    log = (tmp_path / "calls.jsonl").read_text(encoding="utf-8")
    check_equal([json.loads(row)["code"] for row in log.splitlines()], [0, 0])


def test_a_refused_call_ends_with_its_error(repository: Repository, tmp_path: Path) -> None:
    with repository.serving(tmp_path) as client:
        done = client("issue", "view", "77", "--json", "title", "--jq", ".title")
    check_equal((done.code, done.out), (1, ""))
    check_contains(done.err, "Not Found")


def test_a_squash_merge_puts_the_change_on_main(repository: Repository) -> None:
    head = repository.branch("fix/page", {"page.md": "two\n"})
    opened = repository.call("pr", "create", "--head", "fix/page", "--title", "t", "--body", "b")
    check_equal(opened[0], 0)
    merged = repository.call("pr", "merge", "9001", "--squash", "--match-head-commit", head)
    check_equal(merged, (0, "", ""))
    store = repository.gh.store
    check_equal(store.git("show", "main:page.md"), "two")
    check_equal(store.item(9001)["pr"]["merge_sha"], store.sha("main"))


@pytest.mark.parametrize(
    "flags", [("--squash", "--admin"), ("--merge",), ("--squash", "--match-head-commit", "0" * 40)]
)
def test_a_merge_that_the_rules_forbid_changes_nothing(
    repository: Repository, flags: tuple[str, ...]
) -> None:
    repository.branch("fix/page", {"page.md": "two\n"})
    repository.call("pr", "create", "--head", "fix/page", "--title", "t", "--body", "b")
    check_equal(repository.call("pr", "merge", "9001", *flags)[0], 1)
    check_equal(repository.gh.store.git("show", "main:page.md"), "one")


def test_a_conflict_is_not_mergeable(repository: Repository) -> None:
    for name in ("one", "two"):
        repository.branch(f"fix/{name}", {"page.md": f"{name} new\n"})
        repository.call("pr", "create", "--head", f"fix/{name}", "--title", "t", "--body", "b")
    check_equal(repository.call("pr", "merge", "9001", "--squash")[0], 0)
    check_equal(repository.call("pr", "merge", "9002", "--squash")[0], 1)


@pytest.mark.parametrize(("head", "base"), [("gone", "main"), ("fix/page", "other")])
def test_a_pull_request_needs_a_pushed_branch_and_main(
    repository: Repository, head: str, base: str
) -> None:
    repository.branch("fix/page", {"page.md": "two\n"})
    with pytest.raises(ServiceError):
        repository.gh.store.open_pull("t", "b", [], head, base)


def test_the_state_survives_a_restart(repository: Repository) -> None:
    store = repository.gh.store
    store.create("a", "b", [])
    store.save()
    check_equal([i["title"] for i in type(store)(store.state_file, store.git_dir).items()], ["a"])
