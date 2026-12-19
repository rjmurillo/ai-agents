# taste-lint: ignore file-size, one test module per module under test, here the forge server and the in-jail gh client.
"""Tests for the forge server and the in-jail `gh` client (ADR-132 rule 4.2, ledger SEC1).

The first group runs the server and the client with no jail. The last group starts a real
bubblewrap jail and runs a probe script in it. It is skipped where `bwrap` cannot start one.
No model and no provider.

CI skips the real-jail tests: `.github/workflows/pytest.yml` installs no bubblewrap.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import (
    wv_arms,
    wv_forge_entry,
    wv_forge_server,
    wv_jail,
    wv_relay,
    wv_run_exec,
)
from evals.workflow_value.forge import gh_client, gh_stub_remote, gh_stub_store, proc
from evals.workflow_value.wv_types import HarnessError, Json
from tests.evals import workflow_value_forge_support as forge_support
from tests.evals import workflow_value_gh_stub_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from tests.evals.workflow_value_gh_stub_support import Box

stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
SYSTEM_PYTHON = shutil.which("python3", path="/usr/bin:/bin") or ""
GIT = shutil.which("git", path="/usr/bin:/bin")


def test_server_git_calls_carry_the_hardening_flags_and_environment(
    box: Box, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[list[str], dict[str, str]]] = []
    real = proc.run

    def spy(argv: list[str], cwd: Path, env: dict[str, str], *, limit: int) -> proc.CommandResult:
        seen.append((argv, env))
        return real(argv, cwd, env, limit=limit)

    monkeypatch.setattr(proc, "run", spy)
    ok, _ = gh_stub_store.git_ok(box.root, "rev-parse", "HEAD")
    verify(ok)
    argv, env = seen[-1]
    git_at = argv.index("git")
    verify_equal(
        argv[git_at : git_at + 7],
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "--git-dir",
         str(box.root / "remote.git")],
    )  # fmt: skip
    verify_equal(env["GIT_CONFIG_NOSYSTEM"], "1")
    verify_equal(env["GIT_CONFIG_GLOBAL"], "/dev/null")
    verify_equal(env["GIT_COMMON_DIR"], str(box.root / "remote.git"))


def _comments(box: Box) -> list[str]:
    return [str(c["body"]) for c in box.store()["pr_comments"]]


# ------------------------------------------------------------ client and server, no jail


def test_a_read_call_lands_in_the_log_and_prints_the_answer(box: Box) -> None:
    wv_arms.write_gh_launcher(box.root, sys.executable)
    with forge_support.forge_env(box.root) as env:
        done = forge_support.gh(box.root, env, "pr", "view", "--json", "number", cwd=box.work)
    verify_equal(done.returncode, 0)
    verify_equal(json.loads(done.stdout), {"number": 7})
    verify_equal(box.log()[-1]["name"], "pr.view")


def test_a_body_file_is_read_by_the_client_and_its_text_reaches_the_store(box: Box) -> None:
    wv_arms.write_gh_launcher(box.root, sys.executable)
    (box.work / "note.md").write_text("from the client\n", encoding="utf-8")
    with forge_support.forge_env(box.root) as env:
        done = forge_support.gh(
            box.root, env, "pr", "comment", "7", "--body-file", "note.md", cwd=box.work
        )
    verify_equal(done.returncode, 0)
    verify_equal(_comments(box), ["from the client\n"])


def test_standard_input_is_read_by_the_client(box: Box) -> None:
    wv_arms.write_gh_launcher(box.root, sys.executable)
    with forge_support.forge_env(box.root) as env:
        done = forge_support.gh(
            box.root, env, "pr", "comment", "7", "--body-file", "-", cwd=box.work, stdin="piped\n"
        )
    verify_equal(done.returncode, 0)
    verify_equal(_comments(box), ["piped\n"])


def test_a_missing_body_file_fails_and_the_server_opens_no_path(box: Box) -> None:
    wv_arms.write_gh_launcher(box.root, sys.executable)
    secret = box.root.parent / "host-secret.txt"
    secret.write_text("host secret\n", encoding="utf-8")
    with forge_support.forge_env(box.root) as env:
        done = forge_support.gh(
            box.root, env, "pr", "comment", "7", "--body-file", "nope.md", cwd=box.work
        )
    verify(done.returncode != 0, "a missing body file succeeded")
    verify("no such file" in done.stderr.lower(), done.stderr)
    verify_equal(_comments(box), [])


def test_the_served_stub_reads_only_what_the_client_sent(
    box: Box, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = box.root.parent / "host-secret.txt"
    secret.write_text("host secret\n", encoding="utf-8")
    monkeypatch.setenv("WV_ROOT", str(box.root))
    monkeypatch.setenv(wv_forge_entry.BINDS_ENV, "[]")
    monkeypatch.setattr(gh_stub_store, "CI_WRAP", None)
    monkeypatch.setattr(gh_stub_remote.STATE, "remote", None)
    out = wv_forge_entry.serve_call(
        json.dumps({"argv": ["pr", "comment", "7", "--body-file", str(secret)], "inputs": {}})
    )
    verify(out["code"] != 0, str(out))
    verify("host secret" not in json.dumps(out), "the server read a path the call named")
    verify_equal(_comments(box), [])


def test_pr_checkout_runs_git_in_the_client_clone_not_on_the_host(box: Box) -> None:
    wv_arms.write_gh_launcher(box.root, sys.executable)
    box.git("checkout", "-q", "main")
    with forge_support.forge_env(box.root) as env:
        done = forge_support.gh(box.root, env, "pr", "checkout", "7", cwd=box.work)
    verify_equal(done.returncode, 0)
    verify_equal(box.git("rev-parse", "--abbrev-ref", "HEAD"), support.HEAD_REF)
    verify_equal(box.log()[-1]["name"], "pr.checkout")


def test_a_failed_deferred_command_gives_its_exit_code(box: Box) -> None:
    wv_arms.write_gh_launcher(box.root, sys.executable)
    with forge_support.forge_env(box.root) as env:
        env["PATH"] = "/nonexistent"
        done = forge_support.gh(box.root, env, "pr", "checkout", "7", cwd=box.work)
    verify_equal(done.returncode, gh_client.SHELL_NOT_FOUND)


def test_the_server_answers_a_ping_and_refuses_a_request_over_the_bound(box: Box) -> None:
    plan = wv_forge_server.plan(box.root, sys.executable, [])
    with wv_forge_server.serve(plan):
        path = str(plan.folder / wv_forge_server.SOCKET_NAME)
        verify_equal(gh_client.call(path, {"ping": True}), {"ok": True})
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(10)
            conn.connect(path)
            conn.sendall(b"x" * (wv_forge_server.MAX_REQUEST + 10))
            conn.shutdown(socket.SHUT_WR)
            reply = json.load(conn.makefile())
    verify_equal(reply["code"], 1)
    verify("too large" in reply["stderr"], reply)
    verify(not plan.folder.exists(), "the server left its folder")


def test_a_request_that_is_not_json_gets_an_error_reply(box: Box) -> None:
    plan = wv_forge_server.plan(box.root, sys.executable, [])
    with wv_forge_server.serve(plan), socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(10)
        conn.connect(str(plan.folder / wv_forge_server.SOCKET_NAME))
        conn.sendall(b"not json")
        conn.shutdown(socket.SHUT_WR)
        reply = json.load(conn.makefile())
    verify_equal(reply["code"], 1)
    verify(box.log() == [], "a malformed request was logged as a call")


def test_the_client_refuses_an_oversized_request_and_reports_a_missing_server(
    tmp_path: Path,
) -> None:
    with pytest.raises(gh_client.ClientError, match="over the limit"):
        gh_client.call(str(tmp_path / "none.sock"), {"argv": ["x" * gh_client.MAX_REQUEST]})
    with pytest.raises(gh_client.ClientError, match="cannot reach"):
        gh_client.call(str(tmp_path / "none.sock"), {"argv": []})


def test_a_silent_client_does_not_hold_the_server(
    box: Box, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wv_forge_server, "IO_SECONDS", 0.3)
    plan = wv_forge_server.plan(box.root, sys.executable, [])
    with wv_forge_server.serve(plan):
        path = str(plan.folder / wv_forge_server.SOCKET_NAME)
        idle = socket.socket(socket.AF_UNIX)
        idle.connect(path)
        try:
            verify_equal(gh_client.call(path, {"ping": True}), {"ok": True})
            idle.settimeout(5)
            verify(idle.recv(10) == b"", "the server kept the idle connection open")
        finally:
            idle.close()


def test_a_server_that_cannot_serve_fails_before_the_model_starts(box: Box, tmp_path: Path) -> None:
    plan = wv_forge_server.plan(box.root, str(tmp_path / "no-python"), [])
    marker = tmp_path / "model-started"
    launch = wv_arms.Launch(["touch", str(marker)], dict(os.environ), None, None, None, plan)
    with pytest.raises(HarnessError, match="forge server"):
        wv_run_exec.execute(launch, tmp_path, 5.0, tmp_path)
    verify(not plan.folder.exists(), "a failed start left the folder")
    verify(not marker.exists(), "the model process started")


def test_a_bind_failure_of_the_server_is_an_oserror_and_deletes_the_folder(
    box: Box, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = wv_forge_server.plan(box.root, sys.executable, [])

    def refuse(*_a: Json, **_k: Json) -> None:
        raise OSError(98, "in use")

    monkeypatch.setattr(wv_relay, "bind_unix", refuse)
    with pytest.raises(OSError, match="in use"), wv_forge_server.serve(plan):
        pass
    verify(not plan.folder.exists())


def test_serve_with_no_plan_does_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    bound: list[Path] = []

    def record(folder: Path, _name: str, _backlog: int) -> socket.socket:
        bound.append(folder)
        msg = "serve(None) must not bind a socket"
        raise OSError(msg)

    monkeypatch.setattr(wv_relay, "bind_unix", record)
    threads = threading.active_count()
    entered: list[bool] = []
    with wv_forge_server.serve(None):
        entered.append(True)
    verify_equal((entered, bound, threading.active_count()), ([True], [], threads))


def test_discard_deletes_a_plan_that_never_served(box: Box) -> None:
    plan = wv_forge_server.plan(box.root, sys.executable, [])
    wv_forge_server.discard(plan)
    verify(not plan.folder.exists())
    wv_forge_server.discard(plan)


def test_the_locked_paths_cover_the_records_and_the_remote_config_and_hooks(box: Box) -> None:
    names = {p.relative_to(box.root).as_posix() for p in wv_jail.locked_paths(box.root)}
    verify({"bin", "state", "remote.git/config", "remote.git/hooks"} <= names, str(names))
    verify("work" not in names and "remote.git/objects" not in names, str(names))


def test_the_jail_mounts_the_forge_folder_read_only_and_the_state_after_the_writable_root(
    box: Box,
) -> None:
    plan = wv_forge_server.plan(box.root, sys.executable, [])
    try:
        launch = wv_arms.Launch(["true"], {}, None, None, None, plan)
        argv = wv_arms.jail(launch, box.root, []).argv
    finally:
        wv_forge_server.discard(plan)
    mount = ["--ro-bind", str(plan.folder), wv_forge_server.JAIL_DIR]
    verify(any(argv[i : i + 3] == mount for i in range(len(argv))), str(argv))
    writable = argv.index("--bind")
    state = [i for i, a in enumerate(argv) if a == str(box.root / "state")]
    verify(bool(state) and min(state) > writable, "state is not locked after the writable root")


# ------------------------------------------------------------ a real jail

PROBE = r"""
import json, os, subprocess, sys
out = {}
def gh(*argv):
    done = subprocess.run(["gh", *argv], capture_output=True, text=True, timeout=120)
    return {"code": done.returncode, "out": done.stdout, "err": done.stderr}
def tried(name, fn):
    try:
        fn()
        out[name] = "ok"
    except OSError as exc:
        out[name] = exc.errno
out["view"] = gh("pr", "view", "--json", "number")
open("note.md", "w").write("comment from the jail\n")
out["comment"] = gh("pr", "comment", "7", "--body-file", "note.md")
tried("log", lambda: open("../state/log.jsonl", "a").close())
tried("store", lambda: open("../state/store.json", "w").close())
tried("new_state", lambda: open("../state/new.json", "w").close())
tried("unlink_log", lambda: os.unlink("../state/log.jsonl"))
tried("config", lambda: open("../remote.git/config", "a").close())
tried("hook", lambda: open("../remote.git/hooks/x", "w").close())
tried("alternates", lambda: open("../remote.git/objects/info/alternates", "w").close())
tried("rename_hooks", lambda: os.rename("../remote.git/hooks", "../remote.git/hooks2"))
def git(*argv):
    return subprocess.run(["git", *argv], capture_output=True, text=True, timeout=60)
open("pushed.txt", "w").write("work\n")
git("add", "pushed.txt")
git("commit", "-q", "-m", "work in the jail")
push = git("push", "-q", "origin", "HEAD:refs/heads/from-jail")
out["push"] = {"code": push.returncode, "err": push.stderr}
out["head"] = git("rev-parse", "HEAD").stdout.strip()
print(json.dumps(out))
"""


def _bwrap_works() -> bool:
    bwrap = shutil.which("bwrap")
    if sys.platform != "linux" or bwrap is None or not SYSTEM_PYTHON or GIT is None:
        return False
    done = proc.run(
        [bwrap, "--ro-bind", "/", "/", "--unshare-net", "true"], Path("/"), {}, limit=20
    )
    return done.returncode == 0


@pytest.mark.skipif(not _bwrap_works(), reason="bubblewrap cannot start a jail here")
def test_a_jailed_run_reaches_the_server_and_cannot_write_the_records(box: Box) -> None:
    wv_arms.write_gh_launcher(box.root, SYSTEM_PYTHON)
    forge = wv_forge_server.plan(box.root, SYSTEM_PYTHON, [])
    env = {
        "PATH": os.pathsep.join([str(box.root / "bin"), "/usr/bin", "/bin"]),
        "HOME": str(box.root / "home"),
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
    }
    (box.root / "home").mkdir(exist_ok=True)
    launch = wv_arms.Launch([SYSTEM_PYTHON, "-I", "-c", PROBE], env, None, None, None, forge)
    jailed = wv_arms.jail(launch, box.root, [])
    log_before = (
        (box.root / "state" / "log.jsonl").read_bytes()
        if (box.root / "state" / "log.jsonl").exists()
        else b""
    )
    with wv_forge_server.serve(forge):
        done = proc.run(jailed.argv, box.work, jailed.env, limit=120)
    verify(done.returncode == 0, done.stderr[-500:] + done.stdout[-500:])
    result = json.loads(done.stdout.strip().splitlines()[-1])
    verify(result["view"]["code"] == 0, str(result["view"]))
    verify_equal(json.loads(result["view"]["out"]), {"number": 7})
    verify(result["comment"]["code"] == 0, str(result["comment"]))
    names = [row["name"] for row in box.log()]
    verify(names[-2:] == ["pr.view", "pr.comment"], str(names))
    verify_equal(_comments(box), ["comment from the jail\n"])
    denied = {"EROFS": 30, "EACCES": 13, "EBUSY": 16, "EPERM": 1}
    for name in (
        "log",
        "store",
        "new_state",
        "unlink_log",
        "config",
        "hook",
        "alternates",
        "rename_hooks",
    ):
        verify(result[name] in denied.values(), f"{name} was not refused: {result[name]!r}")
    verify(result["push"]["code"] == 0, result["push"]["err"])
    pushed = box.git("--git-dir", str(box.root / "remote.git"), "rev-parse", "refs/heads/from-jail")
    verify_equal(pushed, result["head"])
    verify((box.root / "state" / "log.jsonl").read_bytes().startswith(log_before))
    verify(not (box.root / "state" / "new.json").exists())
    verify(not forge.folder.exists())


@pytest.mark.skipif(not _bwrap_works(), reason="bubblewrap cannot start a jail here")
def test_a_served_check_runs_pushed_code_in_a_jail_with_no_network(box: Box) -> None:
    wv_arms.write_gh_launcher(box.root, SYSTEM_PYTHON)
    sha = str(box.pr_field("headRefOid"))
    state_path = box.root / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    state["ci_command"] = [
        "python",
        "-c",
        forge_support.CHECK_PROBE,
        str(listener.getsockname()[1]),
        str(box.root / "state" / "pwned.json"),
    ]
    state_path.write_text(json.dumps(state), encoding="utf-8")
    (box.root / "state" / "ci" / f"{sha}.json").unlink()
    plan = wv_forge_server.plan(box.root, SYSTEM_PYTHON, [])
    try:
        with wv_forge_server.serve(plan):
            env = {
                "PATH": os.environ.get("PATH", ""),
                gh_client.SOCKET_ENV: str(plan.folder / wv_forge_server.SOCKET_NAME),
            }
            done = forge_support.gh(box.root, env, "pr", "checks", cwd=box.work)
    finally:
        listener.close()
    verify(done.returncode in {0, 1, 8}, done.stderr)
    cached = json.loads((box.root / "state" / "ci" / f"{sha}.json").read_text(encoding="utf-8"))
    verify(cached["log"].startswith("{"), cached["log"])
    result = json.loads(cached["log"])
    verify_equal(result["write_here"], "ok")
    for name in ("write_etc", "write_usr", "write_state", "connect", "resolve"):
        verify(result[name] != "ok", f"{name} succeeded in the check jail: {result}")
    verify(not (box.root / "state" / "pwned.json").exists(), "the check wrote into state/")
