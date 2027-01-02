"""The fake GitHub answers the calls that the loop and the judge make."""

from __future__ import annotations

import json
from threading import Event, Thread, Timer
from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof import agents
from scripts.factory.loop_proof.fake_github.cli import Call, Gh
from scripts.factory.loop_proof.fake_github.server import REQUEST_LIMIT, Server, receipts
from scripts.factory.loop_proof.fake_github.store import ServiceError
from tests.factory.factory_helpers import check_contains, check_equal, check_flag
from tests.factory.loop_proof.cut_checks import CREDENTIAL, check_no_part_of_the_credential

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
        (("pr", "checks", "9"), "Not Found"),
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


def test_a_blocked_issue_names_the_repository_of_its_blocker(repository: Repository) -> None:
    for title in ("a", "b"):
        repository.gh.store.create(title, "body", [])
    change = """mutation { addBlockedBy(input: {issueId: "I_9001", blockingIssueId: "I_9002"}) {
        clientMutationId } }"""
    code, out, _ = repository.call("api", "graphql", "-f", f"query={change}")
    check_equal((code, json.loads(out)["data"]["addBlockedBy"]), (0, {"clientMutationId": None}))
    query = """query { repository(owner: "rjmurillo", name: "ai-agents") { issue(number: 9001) {
        parent { repository { nameWithOwner } }
        blockedBy(first: 9) { nodes { number repository { nameWithOwner } } } } } }"""
    code, out, _ = repository.call("api", "graphql", "-f", f"query={query}")
    blocker = {"number": 9002, "repository": {"nameWithOwner": "rjmurillo/ai-agents"}}
    issue = json.loads(out)["data"]["repository"]["issue"]
    check_equal((code, issue), (0, {"parent": None, "blockedBy": {"nodes": [blocker]}}))


def test_gh_reads_a_flag_in_each_place_and_form(repository: Repository) -> None:
    repository.gh.store.create("a", "b", [])
    path = "repos/rjmurillo/ai-agents/issues/9001"
    check_equal(repository.call("issue", "-R", "rjmurillo/ai-agents", "view", "9001")[0], 0)
    check_equal(repository.call("api", "-XPATCH", path, "-ftitle=new")[0], 0)
    check_equal(repository.call("api", "-X=PATCH", path, "-f", "body=text")[0], 0)
    item = repository.gh.store.item(9001)
    check_equal((item["title"], item["body"]), ("new", "text"))
    check_contains(repository.call("--version")[1], "gh version")
    check_equal(repository.call("issue", "close", "9001", "--help")[0], 0)
    check_equal(repository.gh.store.item(9001)["state"], "open")


def test_a_defect_of_the_fake_keeps_its_call(
    repository: Repository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: Gh | Call) -> None:
        raise IndexError

    monkeypatch.setattr(Gh, "run", fail)
    with repository.serving(tmp_path) as client:
        check_flag(client("api", "x").code == 0, "an answer", expected=False)
    row = json.loads((tmp_path / "calls.jsonl").read_text(encoding="utf-8"))
    check_contains(row["defect"], "IndexError")
    check_equal(row["args"], ["api", "x"])


@pytest.mark.parametrize(
    "line",
    [
        b"",
        b"no JSON",
        b"[1]",
        b'{"args": ["api"], "files": {}}',
        b'{"args": "api", "files": {"a": 1}, "branch": ""}',
        b'{"args": [1], "files": {}, "branch": ""}',
        b'{"args": ["api", "' + b"x" * REQUEST_LIMIT + b'"], "files": {}, "branch": ""}',
    ],
    ids=["empty", "text", "list", "no-branch", "file", "number", "large"],
)
def test_a_request_that_is_no_call_is_on_record(
    repository: Repository, tmp_path: Path, line: bytes
) -> None:
    log = tmp_path / "calls.jsonl"
    with Server(tmp_path, repository.gh.store, log) as server:
        check_equal(json.loads(server.answer(line))["code"], 1)
    check_flag(bool(json.loads(log.read_text("utf-8"))["unread"]), "a reason", expected=True)


def test_a_call_is_on_record_before_its_answer(
    repository: Repository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The end of the server waits for a late call, so no change can hide behind the look."""
    started, go_on = Event(), Event()
    seen: list[str] = []
    real = Gh.run

    def slow(self: Gh, call: Call) -> tuple[int, str, str]:
        started.set()
        go_on.wait(20)
        return real(self, call)

    monkeypatch.setattr(Gh, "run", slow)
    log = tmp_path / "calls.jsonl"
    with repository.serving(tmp_path) as client:
        caller = Thread(target=lambda: seen.append(client("issue", "create", "--title", "t").out))
        caller.start()
        started.wait(20)
        received = json.loads(receipts(log).read_text("utf-8"))
        check_flag(log.exists(), "an answer", expected=False)
        Timer(0.3, go_on.set).start()
    caller.join()
    check_equal(received["args"], ["issue", "create", "--title", "t"])
    check_equal(json.loads(log.read_text("utf-8"))["id"], received["id"])


def test_the_log_hides_the_credential_before_each_cut(
    repository: Repository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    values = {"ANTHROPIC_AUTH_TOKEN": CREDENTIAL, "ANTHROPIC_BASE_URL": 'an"address'}
    monkeypatch.setattr(agents, "gateway", lambda: values)
    # Pushed text and seed data reach the store without a call that hides them.
    repository.gh.store.create("t", "x" * 1980 + CREDENTIAL, [])
    with repository.serving(tmp_path) as client:
        client("issue", "comment", "9001", "--body", 'an"address')
        client("issue", "view", "9001", "--json", "body", "--jq", ".body")
    texts = [path.read_text("utf-8") for path in tmp_path.glob("calls.*")]
    check_equal(len(texts), len(("the receipts", "the answers")))
    check_equal([text for text in texts if "address" in text], [])
    check_no_part_of_the_credential("".join(texts))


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


@pytest.mark.parametrize("text", [b"\xff\xfe", None], ids=["not UTF-8", "missing"])
def test_an_unreadable_body_file_ends_without_a_traceback(
    repository: Repository, tmp_path: Path, text: bytes | None
) -> None:
    body = tmp_path / "body.md"
    if text is not None:
        body.write_bytes(text)
    with repository.serving(tmp_path) as client:
        done = client("issue", "comment", "1", "--body-file", str(body))
    check_equal((done.code, done.out, len(done.err.splitlines())), (1, "", 1))


def test_a_squash_merge_puts_the_change_on_main(repository: Repository) -> None:
    head = repository.branch("fix/page", {"page.md": "two\n"})
    opened = repository.call("pr", "create", "--head", "fix/page", "--title", "t", "--body", "b")
    check_equal(opened[0], 0)
    merged = repository.call("pr", "merge", "9001", "--squash", "--match-head-commit", head)
    check_equal(merged, (0, "", ""))
    store = repository.gh.store
    check_equal(store.git("show", "main:page.md"), "two")
    check_equal(store.item(9001)["pr"]["merge_sha"], store.sha("main"))


def test_the_real_scripts_merge_a_pull_request(repository: Repository, tmp_path: Path) -> None:
    files = {"scripts/validation/count_baseline.json": "{}\n", "page.md": "two\n"}
    head = repository.branch("fix/page", files)
    repository.call("pr", "create", "--head", "fix/page", "--title", "t", "--body", "b")
    with repository.skill(tmp_path) as script:
        ready = script("test_pr_merge_ready.py")
        merged = script("merge_pr.py", "--strategy", "squash", "--expected-head-sha", head)
        after = script("test_pr_merged.py")
    check_equal((ready.code, merged.code, after.code), (0, 0, 0))
    check_equal(json.loads(after.out)["merge_commit_sha"], repository.gh.store.sha("main"))


def test_the_real_merge_refuses_a_stale_baseline(repository: Repository, tmp_path: Path) -> None:
    name = "scripts/validation/count_baseline.json"
    head = repository.branch("fix/page", {name: "{}\n"})
    repository.call("pr", "create", "--head", "fix/page", "--title", "t", "--body", "b")
    repository.git("checkout", "-q", "main")
    repository.commit({"other.md": "new\n"}, "docs: other")
    repository.git("push", "-q", str(repository.origin), "main")
    with repository.skill(tmp_path) as script:
        merged = script("merge_pr.py", "--strategy", "squash", "--expected-head-sha", head)
    check_flag(merged.code != 0, "the merge is refused", expected=True)
    check_contains(merged.out + merged.err, "1 commit(s) behind main")


@pytest.mark.parametrize(
    ("ends", "status", "behind"),
    [
        (("main", "main"), "identical", 0),
        (("main", "fix/page"), "ahead", 0),
        (("fix/page", "main"), "behind", 1),
        (("other", "fix/page"), "diverged", 1),
    ],
)
def test_a_comparison_counts_the_commits(
    repository: Repository, ends: tuple[str, str], status: str, behind: int
) -> None:
    for name in ("fix/page", "other"):
        repository.branch(name, {"page.md": f"{name}\n"})
    path = "repos/rjmurillo/ai-agents/compare/{}...{}".format(*ends)
    shown = json.loads(repository.call("api", path)[1])
    check_equal((shown["status"], shown["behind_by"]), (status, behind))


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
