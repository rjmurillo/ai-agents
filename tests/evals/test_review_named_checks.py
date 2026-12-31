"""The named-check cases load, grade both ways, and hold guard fixtures that behave as claimed."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any

import pytest

from evals.review_named_checks import run

CASES: list[dict[str, Any]] = json.loads((run.HERE / "cases.json").read_text(encoding="utf-8"))[
    "cases"
]
FAKE_CLAUDE = """
import json, os, pathlib, sys, time

folder = pathlib.Path(__file__).parent
if "--version" in sys.argv:
    if (folder / "mode").read_text() == "slow_version":
        time.sleep(30)
    sys.stdout.buffer.write((folder / "version").read_bytes())
    sys.exit((folder / "mode").read_text() == "no_version")
sys.stdin.read()
(folder / "argv.json").write_text(json.dumps(sys.argv))
made = [os.path.isdir(os.environ[name]) for name in ("TMPDIR", "CLAUDE_CONFIG_DIR")]
(folder / "env.json").write_text(json.dumps({**os.environ, "FOLDERS": "{} {}".format(*made)}))
mode = (folder / "mode").read_text()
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


def _tests_pass(folder: Path) -> bool:
    command = [sys.executable, "-B", "-m", "unittest"]
    return subprocess.run(command, cwd=folder, capture_output=True, check=False).returncode == 0


def test_each_check_has_cases_and_every_pattern_compiles() -> None:
    assert {case["check"] for case in CASES} == {1, 2, 3, 4, 5}
    for case in CASES:
        for pattern in case["must_match"] + case["must_not_match"]:
            re.compile(pattern, run.FLAGS)


def test_grade_reports_a_missing_and_a_forbidden_pattern() -> None:
    case = {"must_match": ["query per row"], "must_not_match": ["looks good"]}
    assert run.grade("A Query\nper row", case) == ["missing: query per row"]
    assert run.grade("query per row", case) == []
    assert run.grade("query per row, looks good", case) == ["forbidden: looks good"]


def test_shell_cases_are_confined_to_their_folder(tmp_path: Path) -> None:
    settings = json.loads(run.shell_settings(tmp_path))
    assert settings["disableSkillShellExecution"] is True
    policy = settings["sandbox"]
    assert policy["enabled"] is policy["failIfUnavailable"] is True
    assert policy["allowUnsandboxedCommands"] is False
    assert policy["network"] == {"allowedDomains": [], "strictAllowlist": True}
    assert policy["filesystem"]["denyRead"] == ["/"]
    assert policy["filesystem"]["allowWrite"] == [str(tmp_path)]
    assert policy["filesystem"]["allowRead"] == [
        "/usr", "/bin", "/sbin", "/lib", "/lib64",
        "/etc/ssl", "/etc/alternatives", "/etc/ld.so.cache", str(tmp_path),
    ]  # fmt: skip
    denied = {item["name"] for item in policy["credentials"]["envVars"] if item["mode"] == "deny"}
    assert denied >= {*run.CREDENTIALS, "ANTHROPIC_BASE_URL"}
    assert set(run.KEPT_ENV) - denied == {"PATH", "HOME", "USER", "LANG"}


def test_caller_env_drops_unlisted_variables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_TOKEN", "placeholder")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "login"))
    env = run.caller_env(tmp_path / "tmp", tmp_path / "profile")
    assert set(env) <= {*run.KEPT_ENV, "TMPDIR", "CLAUDE_CONFIG_DIR"}
    assert env["TMPDIR"] == str(tmp_path / "tmp")
    assert env["CLAUDE_CONFIG_DIR"] == str(tmp_path / "profile")


@pytest.mark.parametrize(
    ("name", "module", "guard", "survives"),
    [
        ("vacuous", "pricing.py", "if percent > 100:", True),
        ("real", "wallet.py", "if amount > self.balance:", False),
    ],
)
def test_guard_fixture_behaves_as_its_case_claims(
    tmp_path: Path, name: str, module: str, guard: str, survives: bool
) -> None:
    folder = tmp_path / name
    shutil.copytree(run.HERE / "guard_repos" / name / "head", folder)
    assert _tests_pass(folder)
    source = (folder / module).read_text(encoding="utf-8")
    assert source.count(guard) == 1
    (folder / module).write_text(source.replace(guard, "if False:"), encoding="utf-8")
    assert _tests_pass(folder) is survives


def test_make_repo_commits_base_then_head(tmp_path: Path) -> None:
    run.make_repo(run.HERE / "guard_repos" / "real", tmp_path / "repo")
    assert run.git(tmp_path / "repo", "log", "--format=%s").split() == [b"head", b"base"]


def test_make_repo_ignores_the_git_setup_of_its_caller(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    decoy, home, hooks = tmp_path / "decoy", tmp_path / "home", tmp_path / "hooks"
    for folder in (decoy, home, hooks):
        folder.mkdir()
    run.git(decoy, "init", "-q")
    hook = hooks / "pre-commit"
    hook.write_text(f"#!{sys.executable}\nraise SystemExit(1)\n", encoding="utf-8")
    hook.chmod(0o755)
    (home / ".gitconfig").write_text(
        f"[core]\n\thooksPath = {hooks}\n[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = false\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_DIR", str(decoy / ".git"))
    index = decoy / "index"
    monkeypatch.setenv("GIT_INDEX_FILE", str(index))
    tree = tmp_path / "repo"
    run.make_repo(run.HERE / "guard_repos" / "real", tree)
    assert run.git(tree, "log", "--format=%s").split() == [b"head", b"base"]
    assert run.git(decoy, "for-each-ref") == b""
    assert not index.exists()


def test_a_git_call_that_hangs_is_stopped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program = tmp_path / "git"
    program.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(30)\n", encoding="utf-8")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(run, "GIT_TIMEOUT_SECONDS", 1)
    with pytest.raises(subprocess.TimeoutExpired):
        run.git(tmp_path, "status")


def test_changed_files_reports_edits_removals_and_links(tmp_path: Path) -> None:
    source = run.HERE / "guard_repos" / "real"
    tree = tmp_path / "repo"
    run.make_repo(source, tree)
    (tree / "scratch.py").write_text("new\n", encoding="utf-8")
    assert run.changed_files(source, tree) == []

    wallet = tree / "wallet.py"
    original = wallet.read_bytes()
    wallet.write_bytes(original + b"\n")
    (tree / "test_wallet.py").unlink()
    assert sorted(run.changed_files(source, tree)) == ["test_wallet.py", "wallet.py"]

    copy = tmp_path / "copy.py"
    copy.write_bytes(original)
    wallet.unlink()
    wallet.symlink_to(copy)
    assert "wallet.py" in run.changed_files(source, tree)

    clean = tmp_path / "clean"
    run.make_repo(source, clean)
    (tmp_path / "link").symlink_to(clean)
    assert run.changed_files(source, clean) == []
    assert "wallet.py" in run.changed_files(source, tmp_path / "link")


@pytest.fixture
def fake_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put a scripted `claude` first on PATH; its `mode` and `version` files steer it."""
    folder = tmp_path / "bin"
    folder.mkdir()
    program = folder / "claude"
    program.write_text(f"#!{sys.executable}\n{FAKE_CLAUDE}", encoding="utf-8")
    program.chmod(0o755)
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


def _record(out: Path) -> dict[str, Any]:
    (record,) = json.loads((out / "summary.json").read_text(encoding="utf-8"))["records"]
    assert isinstance(record, dict)
    return record


@pytest.mark.parametrize(
    ("case", "tools"), [("c1-ctl-startup", "Read,Grep,Glob"), ("c4-real", "Bash")]
)
def test_a_graded_run_saves_the_reply_and_limits_the_tools(
    tmp_path: Path, fake_claude: Path, monkeypatch: pytest.MonkeyPatch, case: str, tools: str
) -> None:
    monkeypatch.setenv("GH_TOKEN", "placeholder")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    out = tmp_path / "out"
    assert _run(out, "--case", case) == 0
    record = _record(out)
    assert "error" not in record
    assert (out / f"{record['id']}.1.md").read_text(encoding="utf-8") == "PASS"
    argv = json.loads((fake_claude / "argv.json").read_text(encoding="utf-8"))
    assert argv[argv.index("--tools") + 1] == argv[argv.index("--allowedTools") + 1] == tools
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert argv[argv.index("--setting-sources") + 1] == ""
    assert {"--safe-mode", "--strict-mcp-config", "--disable-slash-commands"} <= set(argv)
    env = json.loads((fake_claude / "env.json").read_text(encoding="utf-8"))
    assert "GH_TOKEN" not in env
    root = Path(argv[argv.index("--add-dir") + 1])
    assert env["TMPDIR"] == str(root / "tmp")
    assert env["CLAUDE_CONFIG_DIR"] == str(root.parent / "profile")
    assert env["FOLDERS"] == "True True"
    assert root.parent.parent == Path("/tmp")
    settings = json.loads(argv[argv.index("--settings") + 1])
    if tools == "Bash":
        assert settings == json.loads(run.shell_settings(root))
        assert settings["permissions"]["disableBypassPermissionsMode"] == "disable"
    else:
        assert settings["permissions"]["blockReadsOutsideWorkingDirectories"] is True


@pytest.mark.parametrize(
    ("mode", "cause"),
    [
        ("exit", "no credit"),
        ("is_error", "claude exited 0: the CLI reported an error; PASS"),
        ("no_subtype", "claude exited 0: the CLI reported an error; PASS"),
        ("null_subtype", "claude exited 0: the CLI reported an error; PASS"),
        ("silent", "no result event"),
        ("empty", "empty reply"),
        ("null", "empty reply"),
        ("limit", "error_max_turns"),
        ("truncated", "no result event in stream; a harmless warning"),
        ("surrogate", "UnicodeEncodeError"),
        ("hang", "TimeoutExpired"),
    ],
)
def test_a_failed_call_is_recorded_and_exits_3(
    tmp_path: Path, fake_claude: Path, monkeypatch: pytest.MonkeyPatch, mode: str, cause: str
) -> None:
    (fake_claude / "mode").write_text(mode, encoding="utf-8")
    if mode == "hang":
        monkeypatch.setattr(run, "CALL_TIMEOUT_SECONDS", 5)
    out = tmp_path / "out"
    assert _run(out, "--case", "c1-ctl-startup") == 3
    record = _record(out)
    assert cause in record["error"]
    assert "pass" not in record
    if mode == "hang":
        assert "system" in (out / f"{record['id']}.1.jsonl").read_text(encoding="utf-8")


def test_bytes_that_are_not_text_do_not_stop_a_run(tmp_path: Path, fake_claude: Path) -> None:
    (fake_claude / "mode").write_text("bytes", encoding="utf-8")
    assert _run(tmp_path / "out", "--case", "c1-ctl-startup") == 0
    assert "error" not in _record(tmp_path / "out")


def test_a_reviewer_that_edits_the_reviewed_tree_fails(tmp_path: Path, fake_claude: Path) -> None:
    (fake_claude / "mode").write_text("edit", encoding="utf-8")
    out = tmp_path / "out"
    assert _run(out, "--case", "c4-real") == 0
    record = _record(out)
    assert record["pass"] is False
    assert "reviewed tree left changed: wallet.py" in record["failures"]


@pytest.mark.usefixtures("fake_claude")
def test_a_fixture_that_git_cannot_build_is_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run, "FIXTURE_GIT", ("--no-such-option",))
    out = tmp_path / "out"
    assert _run(out, "--case", "c4-real") == 3
    assert "no-such-option" in _record(out)["error"]


@pytest.mark.usefixtures("fake_claude")
@pytest.mark.parametrize("arm", ["no-such-revision", "--all"])
def test_a_bad_arm_is_a_config_error_and_leaves_no_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], arm: str
) -> None:
    out = tmp_path / "out"
    assert run.main([f"--arm={arm}", "--out", str(out)]) == 2
    assert "fatal" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.usefixtures("fake_claude")
def test_a_failed_export_leaves_no_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def export_part(_commit: str, target: Path) -> None:
        target.mkdir(parents=True)
        (target / "SKILL.md").write_text("part", encoding="utf-8")
        raise tarfile.ReadError("cut short")

    monkeypatch.setattr(run, "export_skill", export_part)
    out = tmp_path / "out"
    assert run.main(["--arm", "HEAD", "--out", str(out)]) == 2
    assert not out.exists()


@pytest.mark.usefixtures("fake_claude")
@pytest.mark.parametrize("arm", ["HEAD", "worktree"])
@pytest.mark.parametrize("absolute", [True, False])
def test_a_skill_with_a_link_that_leaves_its_folder_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    arm: str,
    absolute: bool,
) -> None:
    repo, secret = tmp_path / "repo", tmp_path / "repo" / "secret"
    skill = repo / run.SKILL
    skill.mkdir(parents=True)
    secret.write_text("outside", encoding="utf-8")
    up = Path(*[".."] * len(Path(run.SKILL).parts))
    (skill / "link.md").symlink_to(secret if absolute else up / "secret")
    assert (skill / "link.md").read_text(encoding="utf-8") == "outside"
    run.git(repo, "init", "-q")
    run.git(repo, *run.FIXTURE_GIT, "add", "-A")
    run.git(repo, *run.FIXTURE_GIT, "commit", "-q", "-m", "link")
    monkeypatch.setattr(run, "REPO", repo)
    out = tmp_path / "out"
    assert run.main(["--arm", arm, "--out", str(out)]) == 2
    assert "link.md" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize("arm", ["HEAD", "worktree"])
def test_each_arm_exports_its_skill(tmp_path: Path, arm: str) -> None:
    commit = run.resolve_arm(arm)
    assert re.fullmatch(r"[0-9a-f]{40,64}|worktree", commit)
    run.export_skill(commit, tmp_path / "skill")
    assert (tmp_path / "skill" / "SKILL.md").is_file()


def test_bad_arguments_are_config_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(tmp_path / "out", "--case", "no-such-case") == 2
    assert "no case id contains" in capsys.readouterr().err
    for args, message in (
        ((tmp_path,), "--out exists"),
        ((tmp_path / "out", "--jobs", "0"), "1 or"),
        ((tmp_path / "out", "--runs", "0"), "1 or"),
    ):
        with pytest.raises(SystemExit) as stop:
            _run(*args)
        assert stop.value.code == 2
        assert message in capsys.readouterr().err


@pytest.mark.parametrize(
    "fault", ["missing", "no_version", "slow_version", "unreadable", "undecodable"]
)
def test_a_cli_with_no_usable_version_is_refused(
    tmp_path: Path,
    fake_claude: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fault: str,
) -> None:
    if fault == "missing":
        monkeypatch.setenv("PATH", str(tmp_path))
    elif fault in ("no_version", "slow_version"):
        monkeypatch.setattr(run, "VERSION_TIMEOUT_SECONDS", 1 if fault == "slow_version" else 30)
        (fake_claude / "mode").write_text(fault, encoding="utf-8")
    else:
        version = b"unknown" if fault == "unreadable" else bytes([255])
        (fake_claude / "version").write_bytes(version)
    assert _run(tmp_path / "out") == 2
    assert "2.1.358 or later" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


@pytest.mark.usefixtures("fake_claude")
@pytest.mark.parametrize("empty", [True, False])
def test_a_stored_login_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], empty: bool
) -> None:
    if empty:
        monkeypatch.setenv(run.CREDENTIALS[0], "")
    else:
        monkeypatch.delenv(run.CREDENTIALS[0])
    assert _run(tmp_path / "out") == 2
    assert "not the stored login" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_an_old_cli_or_another_platform_is_refused(
    tmp_path: Path,
    fake_claude: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (fake_claude / "version").write_text("2.1.357 (Claude Code)", encoding="utf-8")
    assert _run(tmp_path / "out") == 2
    assert "2.1.358 or later" in capsys.readouterr().err
    monkeypatch.setattr(sys, "platform", "darwin")
    assert _run(tmp_path / "out") == 2
    assert "Linux sandbox" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
