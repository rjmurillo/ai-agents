"""Tests for how a run is prepared, judged, and written down (issue #8534)."""

from __future__ import annotations

import base64
import json
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.cradle import run, sandbox, tree
from scripts.cradle.proxy import GatewayLog, Reply, ToolUse
from scripts.cradle.record import problems
from scripts.cradle.run import (
    Subject,
    judge_status,
    publishable,
    run_scenario,
    unseen_calls,
    worker_argv,
)
from scripts.cradle.sandbox import CradleError
from scripts.cradle.scenario import Part, Scenario
from scripts.cradle.stream import Transcript, read_transcript
from scripts.cradle.tree import Finished, Limit, collect_result, copied_to, launch, own_git, prepare
from scripts.oneshot_cases.sandbox import SandboxError, git
from tests.ci.publish_wiki_helpers import symlink_or_skip
from tests.cradle.cradle_helpers import (
    Gateway,
    make_action,
    make_record,
    needs_sandbox,
    serve_gateway,
)
from tests.eval.oneshot_cases_support import commit, make_repo
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.cradle.record import Record

FILES = {
    "keep.py": "KEEP = 1\n",
    "edit.py": "EDIT = 1\n",
    "drop.py": "DROP = 1\n",
    ".gitignore": "*.log\n",
    ".gitattributes": ".gitignore export-ignore\n.gitattributes export-ignore\n",
}
DONE = {"subtype": "success", "is_error": False, "result": "Done."}
LOST_CALL = {"id": "toolu_9", "tool": "Grep", "model": "claude-y"}


class Bench:
    """A repository, a scenario on it, and a prepared workspace."""

    def __init__(self, tmp_path: Path) -> None:
        self.repo = make_repo(tmp_path)
        self.base = commit(self.repo, FILES, "base")
        self.scratch = tmp_path / "scratch"
        self.scratch.mkdir()
        self.work = self.scratch / "work"
        names = ("t.py",), ("t::a",)
        issue = ("one", "owner/name", 7, "Title", "Body")
        self.scenario = Scenario(*issue, self.base, (Part(7, self.base, *names),))
        prepare(self.repo, self.scenario, self.work)

    def collect(self) -> Record:
        return collect_result(self.repo, self.base, self.work, self.scratch)


@pytest.fixture
def bench(tmp_path: Path) -> Bench:
    return Bench(tmp_path)


def test_the_workspace_is_a_clean_checkout_of_the_base(bench: Bench) -> None:
    expect_equal(git(bench.work, "status", "--porcelain", "--ignored"), "")
    expect((bench.work / ".gitignore").exists(), "an export-ignore file is missing")
    expect_equal(git(bench.work, "rev-list", "--count", "--all").strip(), "1")
    head, main = (git(bench.work, "rev-parse", ref) for ref in ("HEAD", "origin/main"))
    expect_equal(head, main)


def test_the_result_covers_committed_staged_loose_and_removed_files(bench: Bench) -> None:
    (bench.work / "committed.py").write_text("A = 1\n", encoding="utf-8")
    git(bench.work, "checkout", "-q", "-b", "fix")
    git(bench.work, "add", "-A")
    git(bench.work, "commit", "-q", "-m", "work")
    (bench.work / "staged.py").write_text("B = 1\n", encoding="utf-8")
    git(bench.work, "add", "staged.py")
    (bench.work / "edit.py").write_text("EDIT = 2\n", encoding="utf-8")
    (bench.work / "drop.py").unlink()
    (bench.work / "noise.log").write_text("x", encoding="utf-8")
    result = bench.collect()
    paths = ["committed.py", "drop.py", "edit.py", "staged.py"]
    expect_equal((result["changed_paths"], result["diff_encoding"]), (paths, "utf-8"))
    expect("+EDIT = 2" in result["diff"], result["diff"])


def test_an_untouched_workspace_gives_the_tree_of_the_base(bench: Bench) -> None:
    result = bench.collect()
    tree = git(bench.repo, "rev-parse", f"{bench.base}^{{tree}}").strip()
    expect_equal((result["tree_sha"], result["diff"], result["changed_paths"]), (tree, "", []))


def test_a_diff_that_is_not_utf_8_keeps_its_bytes(bench: Bench) -> None:
    (bench.work / "edit.py").write_bytes(b"# caf\xe9\n")
    result = bench.collect()
    expect_equal(result["diff_encoding"], "base64")
    expect(b"+# caf\xe9\n" in base64.b64decode(result["diff"]), "the byte changed")


def test_a_planted_git_config_never_runs_on_the_host(bench: Bench) -> None:
    mark = bench.scratch / "ran"
    trap = bench.scratch / "trap"
    trap.write_text(f"#!/bin/sh\ntouch {mark}\ncat\n", encoding="utf-8")
    trap.chmod(0o755)
    for name in ("core.fsmonitor", "diff.external", "filter.x.clean", "diff.x.textconv"):
        git(bench.work, "config", name, str(trap))
    (bench.work / ".gitattributes").write_text("*.py filter=x diff=x\n", encoding="utf-8")
    (bench.work / "edit.py").write_text("EDIT = 2\n", encoding="utf-8")
    expect("edit.py" in bench.collect()["changed_paths"], "the change is missing")
    expect(not mark.exists(), "a config of the worker ran on the host")
    git(bench.work, "status")
    expect(mark.exists(), "the trap does not work, so this proves nothing")


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need a privilege on Windows")
def test_a_worker_cannot_lock_the_host_out_of_its_files(bench: Bench) -> None:
    (bench.work / "edit.py").write_text("EDIT = 2\n", encoding="utf-8")
    hidden = bench.work / "folder"
    hidden.mkdir()
    (hidden / "new.py").write_text("NEW = 1\n", encoding="utf-8")
    (bench.work / "edit.py").chmod(0)
    hidden.chmod(0)
    expect_equal(bench.collect()["changed_paths"], ["edit.py", "folder/new.py"])


def test_a_symlink_to_a_host_file_is_not_followed(bench: Bench, tmp_path: Path) -> None:
    held = tmp_path / "held"
    held.write_text("canary", encoding="utf-8")
    (bench.work / "edit.py").unlink()
    symlink_or_skip(bench.work / "edit.py", held)
    expect("canary" not in bench.collect()["diff"], "the record holds a host file")


def listed(repo: Path, tree: str) -> list[str]:
    """
    Returns:
        The mode and the path of each entry of a git tree.
    """
    rows = git(repo, "ls-tree", "-r", tree).splitlines()
    return [f"{row.split()[0]} {row.split()[-1]}" for row in rows]


@pytest.mark.parametrize(
    ("change", "want"),
    [
        ("rm -r pkg; echo A >pkg", ["120000 link", "100644 pkg"]),
        ("rm link; mkdir link; echo A >link/a.py", ["100644 link/a.py", "100644 pkg/a.py"]),
        ("ln -sfn elsewhere link", ["120000 link", "100644 pkg/a.py"]),
        ("rm link; echo A >link", ["100644 link", "100644 pkg/a.py"]),
        ("rm pkg/a.py; ln -s ../x pkg/a.py", ["120000 link", "120000 pkg/a.py"]),
        ("rm -r pkg; ln -s link pkg", ["120000 link", "120000 pkg"]),
        ("chmod +x pkg/a.py", ["120000 link", "100755 pkg/a.py"]),
        ("git init -q pkg/sub; echo A >pkg/sub/b", "120000 link|100644 pkg/a.py|100644 pkg/sub/b"),
        ("mkfifo pipe", ["120000 link", "100644 pkg/a.py"]),
        ("mkdir .GIT; touch .GIT/x", ["120000 link", "100644 pkg/a.py"]),
        ("touch GIT~1", ["100644 GIT~1", "120000 link", "100644 pkg/a.py"]),
    ],
)
def test_the_result_is_the_tree_that_the_worker_left(
    tmp_path: Path, change: str, want: list[str] | str
) -> None:
    repo = make_repo(tmp_path)
    symlink_or_skip(repo / "link", Path("pkg"))
    base = commit(repo, {"pkg/a.py": "OLD = 1\n"}, "base")
    work, scratch = tmp_path / "work", tmp_path / "scratch"
    scratch.mkdir()
    issue = ("one", "owner/name", 7, "Title", "Body")
    prepare(repo, Scenario(*issue, base, (Part(7, base, ("t.py",), ("t::a",)),)), work)
    expect_equal(launch(["sh", "-c", f"cd {work}; {change}"], "", scratch, Limit(10)).code, 0)
    result = collect_result(repo, base, work, scratch)
    found = listed(scratch / "result", result["tree_sha"])
    expect_equal(found, want.split("|") if isinstance(want, str) else want)


def test_the_files_move_so_a_large_cache_needs_no_second_place(bench: Bench) -> None:
    cache = bench.work / "cache.log"
    cache.write_text("ignored\n", encoding="utf-8")
    number = cache.stat().st_ino
    expect_equal(bench.collect()["changed_paths"], [])
    expect_equal((bench.scratch / "result/cache.log").stat().st_ino, number)


def test_a_command_cannot_change_what_it_said(tmp_path: Path) -> None:
    doors = "for door in '>' '<' '<>'; do (eval \"exec 3$door/proc/$$/fd/1\") || echo shut; done"
    done = launch(["sh", "-c", f"echo first; {doors} 2>/dev/null"], "", tmp_path, Limit(10))
    expect_equal((done.code, done.stream), (0, b"first\n" + 3 * b"shut\n"))


LONG_THEN_HANG = "yes 0123456789 | head -c 20000000; exec sleep 30"


def test_a_killed_run_keeps_the_end_of_a_long_output(tmp_path: Path) -> None:
    done = launch(["sh", "-c", LONG_THEN_HANG], "", tmp_path, Limit(2))
    expect_equal((done.code, done.fault), (None, ""))
    expect(len(done.stream) > len(b"0123456789\n") * 1000, "the output is short")
    whole = b"0123456789\n" * (len(done.stream) // 11 + 1)
    expect(whole.startswith(done.stream), "the output has a hole")


def test_a_long_output_arrives_whole(tmp_path: Path) -> None:
    done = launch(["head", "-c", "3000000", "/dev/zero"], "", tmp_path, Limit(30))
    expect_equal((done.code, len(done.stream)), (0, 3_000_000))


def test_a_killed_run_keeps_its_output(tmp_path: Path) -> None:
    done = launch(["sh", "-c", "cat; echo err >&2; exec sleep 30"], "in\n", tmp_path, Limit(0.5))
    expect_equal((done.code, done.stream, done.stderr), (None, b"in\n", "err\n"))


def test_an_endless_output_ends_the_run_as_a_fault_of_the_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    limit = 1_000_000
    monkeypatch.setattr(tree, "MAX_OUTPUT_BYTES", limit)
    done = launch(["sh", "-c", "exec yes"], "", tmp_path, Limit(30))
    expect(done.code not in {0, None}, f"the command ran on: {done.code}")
    expect(len(done.stream) <= limit, "the output has no limit")
    status, why = judge_status(done, read_transcript(b""), GatewayLog(9))
    expect_equal((status, why), ("infrastructure_error", "the stdout is longer than 1000000 bytes"))


def test_a_copy_that_cannot_be_written_does_not_block_the_writer(tmp_path: Path) -> None:
    faults: list[str] = []
    with copied_to(tmp_path / "none/stdout", faults) as end:
        end.settimeout(10)
        with pytest.raises(BrokenPipeError):
            end.sendall(b"x" * 50_000_000)
    expect_equal(faults, ["the host could not write the stdout: FileNotFoundError"])


def test_a_git_output_that_is_not_whole_is_an_error(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tree, "MAX_OUTPUT_BYTES", 10)
    with pytest.raises(CradleError, match="longer than 10 bytes"):
        own_git(bench.work, "rev-parse", "HEAD")


def test_a_command_ends_with_its_own_code(tmp_path: Path) -> None:
    expect_equal(launch(["sh", "-c", "exit 7"], "", tmp_path, Limit(10)).code, 7)


def test_the_host_environment_does_not_reach_a_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CRADLE_CANARY", "canary")
    seen = launch(["env"], "", tmp_path, Limit(10)).stream.decode()
    expect("canary" not in seen, seen)


def test_a_command_that_cannot_start_is_no_timeout(tmp_path: Path) -> None:
    with pytest.raises(CradleError):
        launch(["true"] * 3_000_000, "", tmp_path, Limit(10))


def test_the_worker_gets_no_web_tool_and_no_user_settings() -> None:
    argv = " ".join(worker_argv(Subject("claude-x", "high", max_budget_usd=2)))
    for part in ("WebSearch,WebFetch", "--setting-sources project", "--max-budget-usd 2"):
        expect(part in argv, f"{part!r} is not in {argv}")


@pytest.mark.parametrize(
    ("code", "result", "gateway", "status"),
    [
        (0, DONE, "ok", "completed"),
        (None, {}, "ok", "timed_out"),
        (None, {}, "silent", "timed_out"),
        (None, {}, "stalled", "infrastructure_error"),
        (0, DONE, "stalled", "completed"),
        (0, DONE, "silent", "infrastructure_error"),
        (0, DONE, "one more", "completed"),
        (1, DONE, "exhausted", "budget_exhausted"),
        (1, DONE, "failing", "infrastructure_error"),
        (1, {"subtype": "error_max_budget_usd", "is_error": True}, "ok", "budget_exhausted"),
        (1, {}, "ok", "infrastructure_error"),
        (1, {**DONE, "is_error": True}, "ok", "infrastructure_error"),
        (1, {"subtype": "error_max_turns", "is_error": True}, "ok", "failed"),
    ],
)
def test_each_end_has_its_status(
    code: int | None, result: Record, gateway: str, status: str
) -> None:
    log = GatewayLog(5)
    if gateway in {"exhausted", "failing"}:
        reply = Reply()
        reply.tokens["output_tokens"] = 1
        while row := log.admit("claude-x"):
            log.finish(row, 200 if gateway == "exhausted" else 502, reply)
    if gateway == "stalled":
        row = log.admit("claude-x")
        time.sleep(0.11)
        log.finish(row or {}, 502, Reply())
    more = {"toolu_9"} if gateway == "one more" else set()
    sent = set() if gateway == "silent" else {"toolu_0"} | more
    log.tool_uses = dict.fromkeys(sent, ToolUse(0, "Bash"))
    script = Transcript({}, [make_action()], [], result, "")
    found, why = judge_status(Finished(code, b"", "boom", 1.0), script, log)
    expect_equal((found, bool(why)), (status, status != "completed"))


@pytest.mark.parametrize(
    ("own", "caller", "unseen"),
    [
        ("mine", "other", []),
        ("mine", "", []),
        ("mine", "mine", [LOST_CALL]),
        ("", "other", [LOST_CALL]),
    ],
    ids=["a second harness", "a script", "the worker", "an unknown worker"],
)
def test_a_call_of_the_worker_that_the_stream_lacks_is_named(
    own: str, caller: str, unseen: list[Record]
) -> None:
    log = GatewayLog(5)
    for use, session in (("toolu_0", own), ("toolu_9", caller)):
        reply = Reply()
        reply.tool_uses = {use: "Grep"}
        model = "claude-x" if use == "toolu_0" else "claude-y"
        log.finish(log.admit(model, session=session) or {}, 200, reply)
    script = Transcript({"session_id": own}, [make_action()], [], DONE, "")
    expect_equal(judge_status(Finished(0, b"", "", 1.0), script, log), ("completed", ""))
    expect_equal(unseen_calls(script, log), unseen)


def test_a_call_in_the_stream_that_a_second_harness_made_is_an_error() -> None:
    log, reply = GatewayLog(5), Reply()
    reply.tool_uses = {"toolu_0": "Bash"}
    log.finish(log.admit("claude-x", session="other") or {}, 200, reply)
    script = Transcript({"session_id": "mine"}, [make_action()], [], DONE, "")
    found, _ = judge_status(Finished(0, b"", "", 1.0), script, log)
    expect_equal(found, "infrastructure_error")


def test_the_home_path_leaves_the_text_and_stays_in_the_diff() -> None:
    home = str(Path.home())
    action = make_action(output=f'say "{home}/x"\n')
    result = make_record()["result"] | {"diff": f"+{home}\n"}
    record = publishable(make_record(actions=[action], result=result), "a-token")
    expect_equal(record["actions"][0]["output"], 'say "~/x"\n')
    expect_equal((record["result"]["diff"], record["status"]), (f"+{home}\n", "completed"))


def test_a_leaked_token_is_removed_and_the_run_does_not_count() -> None:
    result = make_record()["result"] | {"diff": "+a-token\n"}
    record = publishable(make_record(result=result), "a-token")
    expect("a-token" not in str(record), "the token is still there")
    expect_equal(record["status"], "infrastructure_error")


def test_a_leaked_token_is_found_in_a_diff_that_is_not_text() -> None:
    raw = base64.b64encode(b"+\xff a-token\n").decode()
    result = make_record()["result"] | {"diff": raw, "diff_encoding": "base64"}
    record = publishable(make_record(result=result), "a-token")
    expect_equal(base64.b64decode(record["result"]["diff"]), b"+\xff [removed]\n")
    expect_equal(record["status"], "infrastructure_error")


def test_the_run_folder_is_not_the_callers(tmp_path: Path) -> None:
    before = Path.cwd()
    seen = launch(["pwd"], "", tmp_path, Limit(10)).stream.decode().strip()
    expect_equal((Path(seen).resolve(), Path.cwd()), (tmp_path.resolve(), before))


EVENTS = (
    {
        "type": "system",
        "subtype": "init",
        "claude_code_version": "9.9.9",
        "tools": ["Bash"],
        "skills": [],
    },
    {
        "type": "assistant",
        "message": {
            "content": [
                {"type": "tool_use", "id": "toolu_a", "name": "Bash", "input": {"command": "true"}}
            ]
        },
    },
    {"type": "result", **DONE},
)
FAKE_CLAUDE = """\
#!/bin/sh
cat >/work/brief.txt
curl -s -o /dev/null -d '{"model":"claude-x","max_tokens":9}' "$ANTHROPIC_BASE_URL/v1/messages"
curl -s -o /dev/null "$ANTHROPIC_BASE_URL/v1/models"
cat <<'END'
"""


def fake_worker_record(
    bench: Bench,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    more: str = "",
    stop: threading.Event | None = None,
) -> tuple[Record, Gateway]:
    """Run a script in place of Claude Code, with a fake gateway behind the proxy.

    Returns:
        The record, and the gateway with what reached it.
    """
    fake = tmp_path / "claude"
    events = "\n".join(json.dumps(event) for event in EVENTS)
    fake.write_text(f"{FAKE_CLAUDE}{more}\n{events}\nEND\n", encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setattr(sandbox, "find_tool", lambda _: str(fake))
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "a-real-token")
    with serve_gateway() as gateway:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{gateway.port}")
        subject = Subject("claude-x", "high")
        record = run_scenario(bench.scenario, subject, Path(sys.prefix), bench.repo, stop)
    return record, gateway


def test_a_host_with_no_sandbox_fails_before_the_run(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "a-token")
    monkeypatch.setattr(sandbox, "WALLS", ("no-such-bwrap",))
    with pytest.raises(CradleError, match="cannot make the sandbox"):
        run_scenario(bench.scenario, Subject("claude-x", "high"), Path(sys.prefix), bench.repo)


@needs_sandbox
@pytest.mark.parametrize("error", [CradleError, SandboxError, OSError])
def test_a_paid_run_is_kept_when_its_files_are_unreadable(
    bench: Bench, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: type[Exception]
) -> None:
    def fail(*_: Path) -> Record:
        message = "broken"
        raise error(message)

    monkeypatch.setattr(run, "collect_result", fail)
    record = fake_worker_record(bench, tmp_path, monkeypatch)[0]
    expect_equal((problems(record), record["status"]), ([], "infrastructure_error"))
    expect("broken" in record["status_detail"], record["status_detail"])
    expect_equal((len(record["actions"]), record["result"]["diff"]), (1, None))


def test_a_host_of_an_unknown_type_cannot_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("platform.machine", lambda: "sparc64")
    with pytest.raises(CradleError, match="sparc64"):
        sandbox.check_sandbox()


@pytest.mark.parametrize("url", ["http://127.0.0.1:port", "http://[x"])
def test_a_hub_address_that_is_no_url_is_bad_input(url: str) -> None:
    with pytest.raises(CradleError, match="not a URL"):
        sandbox.read_upstream({"ANTHROPIC_BASE_URL": url, "ANTHROPIC_AUTH_TOKEN": "t"})


MIXED = '{"type": "system", "subtype": "init", "tools": ["Bash", 1], "skills": []}'


@needs_sandbox
@pytest.mark.parametrize("deep", [False, True], ids=["mixed-types", "too-deep"])
def test_a_paid_run_is_kept_when_its_stream_is_odd(
    bench: Bench, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, deep: bool
) -> None:
    def write(record: Record, token: str) -> Record:
        # The size of the stack sets the depth that JSON can write, so no fixed depth works.
        if record["actions"]:
            message = "too deep"
            raise RecursionError(message)
        return publishable(record, token)

    if deep:
        monkeypatch.setattr(run, "publishable", write)
    record = fake_worker_record(bench, tmp_path, monkeypatch, "" if deep else MIXED)[0]
    expect_equal((problems(record), record["status"]), ([], "infrastructure_error"))
    expect("the stream is unreadable" in record["status_detail"], record["status_detail"])
    expect_equal((len(record["requests"]), record["result"]["changed_paths"]), (1, ["brief.txt"]))


@needs_sandbox
def test_a_stopped_run_gives_a_valid_record(
    bench: Bench, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stop = threading.Event()
    stop.set()
    record = fake_worker_record(bench, tmp_path, monkeypatch, stop=stop)[0]
    expect_equal((problems(record), record["status"]), ([], "infrastructure_error"))
    expect("Ctrl+C stopped the run" in record["status_detail"], record["status_detail"])


@needs_sandbox
def test_a_run_goes_from_launch_base_to_a_valid_record(
    bench: Bench, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record, gateway = fake_worker_record(bench, tmp_path, monkeypatch)
    expect_equal((problems(record), record["status_detail"]), ([], ""))
    expect_equal(record["status"], "completed")
    expect_equal(record["result"]["changed_paths"], ["brief.txt"])
    expect("+You own issue #7 of owner/name." in record["result"]["diff"], "no brief came in")
    expect_equal([row["output_tokens"] for row in record["requests"]], [42])
    expect_equal([row["path"] for row in record["refused_requests"]], ["/v1/models"])
    expect_equal(gateway.seen[0][1]["authorization"], "Bearer a-real-token")
    expect_equal(set(record["unmeasured"]), {"usage.cost_usd"})


@needs_sandbox
def test_a_record_marks_the_calls_of_a_second_harness_and_adds_up_all(
    bench: Bench, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reply = Reply()
    reply.tokens = dict.fromkeys(reply.tokens, 5)

    def read(raw: bytes) -> Transcript:
        script = read_transcript(raw)
        return script._replace(start=script.start | {"session_id": "mine"})

    class Log(GatewayLog):
        def close(self, settle: float = 0.0) -> None:
            for name in ("mine", "other"):
                reply.tool_uses = {"toolu_a": "Bash", "toolu_9": "Grep"} if name == "mine" else {}
                self.finish(self.admit("claude-x", session=name) or {}, 200, reply)
            super().close(settle)

    monkeypatch.setattr(run, "read_transcript", read)
    monkeypatch.setattr(run, "GatewayLog", Log)
    record = fake_worker_record(bench, tmp_path, monkeypatch)[0]
    expect_equal(problems(record), [])
    expect_equal([row["nested"] for row in record["requests"]], [True, False, True])
    expect_equal(
        (record["status"], record["unseen_calls"]),
        ("completed", [LOST_CALL | {"model": "claude-x"}]),
    )
    expect_equal(record["usage"]["output_tokens"], 42 + 5 + 5)


@needs_sandbox
def test_equal_runs_in_one_second_get_two_ids(
    bench: Bench, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run, "_now", lambda: "2026-12-28T01:02:03Z")
    ids = [fake_worker_record(bench, tmp_path, monkeypatch)[0]["run_id"] for _ in range(2)]
    expect(ids[0] != ids[1], f"both runs are {ids[0]}")
