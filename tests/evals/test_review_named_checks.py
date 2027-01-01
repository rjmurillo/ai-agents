"""The named-check cases load, grade both ways, and hold guard fixtures that behave as claimed."""

from __future__ import annotations

import json
import os
import re
import sys
import tarfile
import tempfile
from itertools import pairwise
from pathlib import Path

import pytest

from evals.review_named_checks import run
from tests.build_scripts.orphan_test_helpers import symlink_or_skip
from tests.lib.expectations import expect, expect_equal, expect_in
from tests.run_tool_support import run_tool

GUARD_REPOS = run.HERE / "guard_repos"
CASES: list[run.Case] = json.loads((run.HERE / "cases.json").read_text(encoding="utf-8"))["cases"]
TEMP_ROOT = Path("/", "tmp")
READ_ONLY = '{"permissions": {"blockReadsOutsideWorkingDirectories": true}}'
CONFIG_ERROR = 2
UNFINISHED = 3
FAKE_CLAUDE = """
import json, os, pathlib, sys, time

folder = pathlib.Path(__file__).parent
mode = (folder / "mode").read_text()
if "--version" in sys.argv:
    sys.stdout.buffer.write((folder / "version").read_bytes())
    sys.exit(mode == "no_version")
(folder / "stdin.txt").write_text(sys.stdin.read())
(folder / "argv.json").write_text(json.dumps(sys.argv))
made = [os.path.isdir(os.environ[name]) for name in ("TMPDIR", "CLAUDE_CONFIG_DIR")]
facts = {"FOLDERS": "{} {}".format(*made), "SESSION": str(os.getsid(0))}
(folder / "env.json").write_text(json.dumps({**os.environ, **facts}))
if mode == "hang":
    print(json.dumps({"type": "system"}), flush=True)
    time.sleep(30)
if mode == "edit":
    pathlib.Path("wallet.py").write_text("")
if mode == "bytes":
    sys.stdout.buffer.write(bytes([255, 10]))
    sys.stderr.buffer.write(bytes([255, 10]))
if mode == "truncated":
    print("a harmless warning", file=sys.stderr)
    print('{"type": "result", "result": "cut')
elif mode != "silent":
    reply = {"empty": "", "null": None, "surrogate": chr(0xD800)}.get(mode, "PASS")
    subtypes = {"limit": "error_max_turns", "no_subtype": "", "null_subtype": None}
    subtype = subtypes.get(mode, "success")
    print(json.dumps(
        {"type": "result", "subtype": subtype, "is_error": mode == "is_error", "result": reply}
    ))
if mode == "exit":
    print("no credit", file=sys.stderr)
    sys.exit(1)
"""


def _unittest_exit(folder: Path) -> int:
    return run_tool(sys.executable, "-B", "-m", "unittest", cwd=folder).returncode


def _program(path: Path, body: str) -> None:
    path.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    path.chmod(0o755)


def test_each_check_has_cases_and_every_pattern_compiles() -> None:
    expect_equal({case["check"] for case in CASES}, {1, 2, 3, 4, 5})
    for case in CASES:
        for pattern in case["must_match"] + case["must_not_match"]:
            re.compile(pattern, run.FLAGS)


@pytest.mark.parametrize(
    ("reply", "failures"),
    [
        ("A Query\nper row", ["missing: query per row"]),
        ("query per row", []),
        ("query per row, looks good", ["forbidden: looks good"]),
    ],
)
def test_grade_reports_a_missing_and_a_forbidden_pattern(reply: str, failures: list[str]) -> None:
    expect_equal(run.grade(reply, ["query per row"], ["looks good"]), failures)


def test_shell_cases_are_confined_to_their_folder(tmp_path: Path) -> None:
    settings = json.loads(run.shell_settings(tmp_path))
    policy = settings["sandbox"]
    switches = {
        "disableSkillShellExecution": settings["disableSkillShellExecution"],
        **{k: policy[k] for k in ("enabled", "failIfUnavailable", "allowUnsandboxedCommands")},
    }
    expect_equal(
        switches,
        {
            "disableSkillShellExecution": True,
            "enabled": True,
            "failIfUnavailable": True,
            "allowUnsandboxedCommands": False,
        },
    )
    expect_equal(policy["network"], {"allowedDomains": [], "strictAllowlist": True})
    system = [
        "/usr", "/bin", "/sbin", "/lib", "/lib64",
        "/etc/ssl", "/etc/alternatives", "/etc/ld.so.cache",
    ]  # fmt: skip
    expect_equal(
        policy["filesystem"],
        {
            "denyRead": ["/"],
            "allowRead": [*system, str(tmp_path)],
            "allowWrite": [str(tmp_path)],
        },
    )
    denied = {item["name"] for item in policy["credentials"]["envVars"] if item["mode"] == "deny"}
    expect_equal({*run.CREDENTIALS, "ANTHROPIC_BASE_URL"} - denied, set())
    expect_equal(set(run.KEPT_ENV) - denied, {"PATH", "HOME", "USER", "LANG"})
    shared = json.loads(run.SANDBOXED.settings)
    shared["sandbox"]["filesystem"] = policy["filesystem"]
    expect_equal(settings, shared)


@pytest.mark.parametrize(
    ("name", "module", "guard", "exit_code"),
    [
        ("vacuous", "pricing.py", "if percent > 100:", 0),
        ("real", "wallet.py", "if amount > self.balance:", 1),
    ],
)
def test_guard_fixture_behaves_as_its_case_claims(
    tmp_path: Path, name: str, module: str, guard: str, exit_code: int
) -> None:
    folder = tmp_path / name
    run.make_repo(GUARD_REPOS / name, folder)
    expect_equal(_unittest_exit(folder), 0)
    source = (folder / module).read_text(encoding="utf-8")
    expect_equal(source.count(guard), 1)
    (folder / module).write_text(source.replace(guard, "if False:"), encoding="utf-8")
    expect_equal(_unittest_exit(folder), exit_code)


def test_make_repo_commits_base_then_head(tmp_path: Path) -> None:
    tree = tmp_path / "repo"
    run.make_repo(GUARD_REPOS / "real", tree)
    expect_equal(run.git(tree, "log", "--format=%s").split(), ["head", "base"])
    for revision, side in (("HEAD~1", "base"), ("HEAD", "head")):
        for name in ("test_wallet.py", "wallet.py"):
            fixture = GUARD_REPOS / "real" / side / f"{name}.fixture"
            expect_equal(
                run.git(tree, "show", f"{revision}:{name}"), fixture.read_text(encoding="utf-8")
            )
    listed = run.git(tree, "ls-tree", "-r", "--name-only", "HEAD").split()
    expect_equal(listed, ["test_wallet.py", "wallet.py"])


def test_make_repo_ignores_the_git_setup_of_its_caller(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    decoy, home, hooks = tmp_path / "decoy", tmp_path / "home", tmp_path / "hooks"
    for folder in (decoy, home, hooks):
        folder.mkdir()
    run.git(decoy, "init", "-q")
    _program(hooks / "pre-commit", "raise SystemExit(1)\n")
    (home / ".gitconfig").write_text(
        f"[core]\n\thooksPath = {hooks}\n[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = false\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_DIR", str(decoy / ".git"))
    index = decoy / "index"
    monkeypatch.setenv("GIT_INDEX_FILE", str(index))
    tree = tmp_path / "repo"
    run.make_repo(GUARD_REPOS / "real", tree)
    expect_equal(run.git(tree, "log", "--format=%s").split(), ["head", "base"])
    expect_equal(run.git(decoy, "for-each-ref"), "")
    expect(not index.exists(), "the caller's index was written")


def test_a_git_call_that_hangs_is_stopped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _program(tmp_path / "git", "import time\ntime.sleep(30)\n")
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(run, "GIT_TIMEOUT_SECONDS", 1)
    with pytest.raises(RuntimeError, match="timed out after 1s"):
        run.git(tmp_path, "status")


def test_changed_files_reports_edits_and_removals(tmp_path: Path) -> None:
    source, tree = GUARD_REPOS / "real", tmp_path / "repo"
    run.make_repo(source, tree)
    (tree / "scratch.py").write_text("new\n", encoding="utf-8")
    expect_equal(run.changed_files(source, tree), [])
    with (tree / "wallet.py").open("a", encoding="utf-8") as wallet:
        wallet.write("\n")
    (tree / "test_wallet.py").unlink()
    expect_equal(sorted(run.changed_files(source, tree)), ["test_wallet.py", "wallet.py"])


def test_changed_files_reports_a_file_or_a_tree_that_became_a_link(tmp_path: Path) -> None:
    source, tree, moved = GUARD_REPOS / "real", tmp_path / "repo", tmp_path / "moved"
    run.make_repo(source, tree)
    tree.rename(moved)
    symlink_or_skip(tree, moved, target_is_directory=True)
    expect_equal(sorted(run.changed_files(source, tree)), ["test_wallet.py", "wallet.py"])
    expect_equal(run.changed_files(source, moved), [])
    (moved / "wallet.py").rename(tmp_path / "copy.py")
    symlink_or_skip(moved / "wallet.py", tmp_path / "copy.py")
    expect_equal(run.changed_files(source, moved), ["wallet.py"])


@pytest.fixture
def fake_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put a scripted `claude` first on PATH; its `mode` and `version` files steer it.

    Returns:
        The folder that holds the program and the files.
    """
    folder = tmp_path / "bin"
    folder.mkdir()
    _program(folder / "claude", FAKE_CLAUDE)
    (folder / "mode").write_text("ok", encoding="utf-8")
    (folder / "version").write_text("2.1.358 (Claude Code)", encoding="utf-8")
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(sys, "platform", "linux")
    for name in run.CREDENTIALS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(run.CREDENTIALS[0], "placeholder")
    return folder


def _run(out: Path, *extra: str) -> int:
    return run.main(["--arm", "worktree", "--out", str(out), "--runs", "1", *extra])


def _record(out: Path) -> run.Record:
    records: list[run.Record] = json.loads((out / "summary.json").read_text(encoding="utf-8"))[
        "records"
    ]
    expect_equal(len(records), 1)
    return records[0]


@pytest.mark.parametrize(
    ("case", "tools"), [("c1-ctl-startup", "Read,Grep,Glob"), ("c4-real", "Bash")]
)
def test_a_graded_run_saves_the_reply_and_limits_the_tools(
    tmp_path: Path, fake_claude: Path, monkeypatch: pytest.MonkeyPatch, case: str, tools: str
) -> None:
    monkeypatch.setenv("GH_TOKEN", "placeholder")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "login"))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    out = tmp_path / "out"
    expect_equal(_run(out, "--case", case), 0)
    record = _record(out)
    expect("error" not in record, f"{record}")
    expect_equal((out / f"{record['id']}.1.md").read_text(encoding="utf-8"), "PASS")

    (packet,) = (entry["packet"] for entry in CASES if entry["id"] == record["id"])
    sent = (fake_claude / "stdin.txt").read_text(encoding="utf-8")
    expect_equal(sent, f"CONTEXT_MODE: full\n\n{packet}")

    argv = json.loads((fake_claude / "argv.json").read_text(encoding="utf-8"))
    option = dict(pairwise(argv))
    root = Path(option["--add-dir"])
    expect_equal(root.parent.parent, TEMP_ROOT)
    expected = {
        "--tools": tools,
        "--allowedTools": tools,
        "--permission-mode": "dontAsk",
        "--setting-sources": "",
        "--system-prompt-file": str(root / "system.md"),
    }
    expect_equal({name: option[name] for name in expected}, expected)
    missing = {"--safe-mode", "--strict-mcp-config", "--disable-slash-commands"} - set(argv)
    expect_equal(missing, set())
    shell = tools == run.SHELL_TOOLS
    expect_equal(option["--settings"], run.shell_settings(root) if shell else READ_ONLY)

    env = json.loads((fake_claude / "env.json").read_text(encoding="utf-8"))
    expect("GH_TOKEN" not in env, "an unlisted variable reached the CLI")
    folders = {
        "TMPDIR": str(root / "tmp"),
        "CLAUDE_CONFIG_DIR": str(root.parent / "profile"),
        "FOLDERS": "True True",
        "SESSION": str(os.getsid(0)),
    }
    expect_equal({name: env[name] for name in folders}, folders)


@pytest.mark.parametrize(
    ("mode", "cause"),
    [
        ("exit", "exit code 1; PASS; no credit"),
        ("is_error", "claude: the CLI reported an error; PASS"),
        ("no_subtype", "claude: the CLI reported an error; PASS"),
        ("null_subtype", "claude: the CLI reported an error; PASS"),
        ("silent", "no result event"),
        ("empty", "empty reply"),
        ("null", "empty reply"),
        ("limit", "error_max_turns"),
        ("truncated", "no result event in stream; a harmless warning"),
        ("surrogate", "UnicodeEncodeError"),
        ("hang", "timed out after 5s"),
    ],
)
def test_a_failed_call_is_recorded_and_exits_3(
    tmp_path: Path, fake_claude: Path, monkeypatch: pytest.MonkeyPatch, mode: str, cause: str
) -> None:
    (fake_claude / "mode").write_text(mode, encoding="utf-8")
    if mode == "hang":
        monkeypatch.setattr(run, "CALL_TIMEOUT_SECONDS", 5)
    out = tmp_path / "out"
    expect_equal(_run(out, "--case", "c1-ctl-startup"), UNFINISHED)
    record = _record(out)
    expect_in(cause, record["error"])
    expect("passed" not in record, f"{record}")
    if mode == "hang":
        transcript = out / f"{record['id']}.1.jsonl"
        expect_in("system", transcript.read_text(encoding="utf-8"))


def test_bytes_that_are_not_text_do_not_stop_a_run(tmp_path: Path, fake_claude: Path) -> None:
    (fake_claude / "mode").write_text("bytes", encoding="utf-8")
    expect_equal(_run(tmp_path / "out", "--case", "c1-ctl-startup"), 0)
    expect("error" not in _record(tmp_path / "out"), "the run did not finish")


def test_a_reviewer_that_edits_the_reviewed_tree_fails(tmp_path: Path, fake_claude: Path) -> None:
    (fake_claude / "mode").write_text("edit", encoding="utf-8")
    out = tmp_path / "out"
    expect_equal(_run(out, "--case", "c4-real"), 0)
    record = _record(out)
    expect(not record["passed"], f"{record}")
    expect_in("reviewed tree left changed: wallet.py", "; ".join(record["failures"]))


@pytest.mark.usefixtures("fake_claude")
def test_a_fixture_that_git_cannot_build_is_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run, "FIXTURE_GIT", ("--no-such-option",))
    out = tmp_path / "out"
    expect_equal(_run(out, "--case", "c4-real"), UNFINISHED)
    expect_in("unknown option", _record(out)["error"])


@pytest.mark.usefixtures("fake_claude")
@pytest.mark.parametrize("arm", ["no-such-revision", "--all", "HEAD^{tree}"])
def test_a_bad_arm_is_a_config_error_and_leaves_no_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], arm: str
) -> None:
    out = tmp_path / "out"
    expect_equal(run.main([f"--arm={arm}", "--out", str(out)]), CONFIG_ERROR)
    expect_in("fatal", capsys.readouterr().err)
    expect(not out.exists(), "the output folder was created")


@pytest.mark.usefixtures("fake_claude")
def test_a_failed_export_leaves_no_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def export_part(_commit: str, target: Path) -> None:
        target.mkdir(parents=True)
        (target / "SKILL.md").write_text("part", encoding="utf-8")
        raise tarfile.ReadError

    monkeypatch.setattr(run, "export_skill", export_part)
    out = tmp_path / "out"
    expect_equal(run.main(["--arm", "HEAD", "--out", str(out)]), CONFIG_ERROR)
    expect(not out.exists(), "the output folder was created")


@pytest.mark.usefixtures("fake_claude")
@pytest.mark.parametrize("arm", ["HEAD", "worktree"])
@pytest.mark.parametrize("target", ["absolute", "relative"])
def test_a_skill_with_a_link_that_leaves_its_folder_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    arm: str,
    target: str,
) -> None:
    repo = tmp_path / "repo"
    link, secret = repo / run.SKILL / "link.md", repo / "secret"
    up = Path(*[".."] * len(Path(run.SKILL).parts))
    symlink_or_skip(link, secret if target == "absolute" else up / "secret")
    secret.write_text("outside", encoding="utf-8")
    expect_equal(link.read_text(encoding="utf-8"), "outside")
    run.git(repo, "init", "-q")
    run.git(repo, *run.FIXTURE_GIT, "add", "-A")
    run.git(repo, *run.FIXTURE_GIT, "commit", "-q", "-m", "link")
    monkeypatch.setattr(run, "REPO", repo)
    out = tmp_path / "out"
    expect_equal(run.main(["--arm", arm, "--out", str(out)]), CONFIG_ERROR)
    expect_in("link.md", capsys.readouterr().err)
    expect(not out.exists(), "the output folder was created")


@pytest.mark.parametrize("arm", ["HEAD", "worktree"])
def test_each_arm_exports_its_skill(tmp_path: Path, arm: str) -> None:
    commit = run.resolve_arm(arm)
    expect(re.fullmatch(r"[0-9a-f]{40,64}|worktree", commit), commit)
    run.export_skill(commit, tmp_path / "skill")
    expect((tmp_path / "skill" / "SKILL.md").is_file(), "no SKILL.md in the export")


def test_a_case_filter_with_no_match_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(_run(tmp_path / "out", "--case", "no-such-case"), CONFIG_ERROR)
    expect_in("no case id contains", capsys.readouterr().err)


@pytest.mark.parametrize(
    ("out", "extra", "message"),
    [
        (".", (), "--out exists"),
        ("out", ("--jobs", "0"), "1 or more"),
        ("out", ("--runs", "0"), "1 or more"),
    ],
)
def test_bad_arguments_are_config_errors(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    out: str,
    extra: tuple[str, ...],
    message: str,
) -> None:
    with pytest.raises(SystemExit) as stop:
        _run(tmp_path / out, *extra)
    expect_equal(stop.value.code, CONFIG_ERROR)
    expect_in(message, capsys.readouterr().err)


@pytest.mark.parametrize("fault", ["missing", "no_version", "old", "unreadable", "undecodable"])
def test_a_cli_with_no_usable_version_is_refused(
    tmp_path: Path,
    fake_claude: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fault: str,
) -> None:
    versions = {
        "old": b"2.1.357 (Claude Code)",
        "unreadable": b"unknown",
        "undecodable": bytes([255]),
    }
    (fake_claude / "version").write_bytes(versions.get(fault, b"2.1.358 (Claude Code)"))
    (fake_claude / "mode").write_text(fault, encoding="utf-8")
    if fault == "missing":
        monkeypatch.setenv("PATH", str(tmp_path))
    expect_equal(_run(tmp_path / "out"), CONFIG_ERROR)
    expect_in("2.1.358 or later", capsys.readouterr().err)
    expect(not (tmp_path / "out").exists(), "the output folder was created")


@pytest.mark.usefixtures("fake_claude")
@pytest.mark.parametrize("value", ["", None])
def test_a_stored_login_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    value: str | None,
) -> None:
    if value is None:
        monkeypatch.delenv(run.CREDENTIALS[0])
    else:
        monkeypatch.setenv(run.CREDENTIALS[0], value)
    expect_equal(_run(tmp_path / "out"), CONFIG_ERROR)
    expect_in("not the stored login", capsys.readouterr().err)
    expect(not (tmp_path / "out").exists(), "the output folder was created")


@pytest.mark.usefixtures("fake_claude")
def test_another_platform_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    expect_equal(_run(tmp_path / "out"), CONFIG_ERROR)
    expect_in("Linux sandbox", capsys.readouterr().err)
    expect(not (tmp_path / "out").exists(), "the output folder was created")
