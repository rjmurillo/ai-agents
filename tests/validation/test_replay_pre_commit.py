"""Tests for scripts/ci/replay_pre_commit.py against a real git repository.

The fixture repository carries a stub hook runner at the path the program calls.
The stub reads its behavior from an environment variable, so each test drives the
real git steps and the real subprocess call.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from scripts.ci import replay_pre_commit
from scripts.validation import secret_scan
from tests.ci.count_ratchet_git_harness import git_stdout as _git
from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in

REPO_ROOT = Path(__file__).resolve().parents[2]
STUB = """\
import json, os, subprocess, sys
staged = subprocess.run(
    ["git", "diff", "--cached", "--name-only"], capture_output=True, encoding="utf-8", check=True
).stdout.split()
with open(os.environ["STUB_LOG"], "w", encoding="utf-8") as log:
    json.dump({"argv": sys.argv[1:], "staged": staged, "fix": os.environ["SKIP_AUTOFIX"]}, log)
exec(os.environ.get("STUB_ACTION", ""))
"""


def _commit(repo: Path, files: dict[str, str]) -> str:
    for name, text in files.items():
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "test commit")
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def change(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, str, Path]:
    """Build a repository with one commit to replay.

    Returns:
        The repository, its base commit, and the log of the stub.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "work")
    _git(repo, "config", "user.email", "ci-fixture@example.test")
    _git(repo, "config", "user.name", "CI Fixture")
    base = _commit(repo, {replay_pre_commit.RUNNER: STUB, "kept.txt": "kept\n"})
    _commit(repo, {"a.txt": "one\n", "b.txt": "two\n"})
    log = tmp_path / "stub.json"
    monkeypatch.setenv("STUB_LOG", str(log))
    monkeypatch.setenv("SKIP_AUTOFIX", "1")
    return repo, base, log


def _replay(repo: Path, base: str) -> int:
    return replay_pre_commit.main(["--base", base, "--repo-root", str(repo)])


def test_clean_change_passes_and_the_hook_sees_it_staged(change) -> None:
    repo, base, log = change
    head = _git(repo, "rev-parse", "HEAD")

    expect_equal(_replay(repo, base), 0)

    seen = json.loads(log.read_text(encoding="utf-8"))
    expect_equal(seen["staged"], ["a.txt", "b.txt"])
    expect_equal(seen["argv"], list(replay_pre_commit.HOOK_ARGUMENTS))
    expect_equal(seen["fix"], "0")
    expect_equal(_git(repo, "rev-parse", "HEAD"), head)
    expect_equal(_git(repo, "symbolic-ref", "HEAD"), "refs/heads/work")
    expect_equal(_git(repo, "status", "--porcelain"), "")


@pytest.mark.parametrize(
    ("action", "path"),
    [
        pytest.param("open('a.txt', 'a').write('fixed\\n')", "a.txt", id="tracked-file"),
        pytest.param("open('made.txt', 'w').write('x')", "made.txt", id="new-file"),
        pytest.param(
            "open('b.txt', 'w').write('x'); subprocess.run(['git', 'add', 'b.txt'], check=True)",
            "b.txt",
            id="staged-by-the-hook",
        ),
        pytest.param(
            "subprocess.run(['git', 'rm', '-q', '--cached', 'kept.txt'], check=True)",
            "kept.txt",
            id="removed-from-the-index",
        ),
    ],
)
def test_a_file_the_hook_changed_fails(change, monkeypatch, capsys, action, path) -> None:
    repo, base, _ = change
    monkeypatch.setenv("STUB_ACTION", action)

    expect_equal(_replay(repo, base), 1)

    output = capsys.readouterr().out
    expect_in(f"  {path}\n", output)
    expect_not_in("The pre-commit hook failed", output)


def test_a_failed_hook_fails_and_head_is_restored(change, monkeypatch, capsys) -> None:
    repo, base, _ = change
    head = _git(repo, "rev-parse", "HEAD")
    monkeypatch.setenv("STUB_ACTION", "sys.exit(7)")

    expect_equal(_replay(repo, base), 1)

    output = capsys.readouterr().out
    expect_in("failed with exit 7", output)
    expect_equal(output.splitlines()[-1], replay_pre_commit.REPRODUCE)
    expect_equal(_git(repo, "rev-parse", "HEAD"), head)
    expect_equal(_git(repo, "symbolic-ref", "HEAD"), "refs/heads/work")


def test_a_detached_checkout_stays_detached(change) -> None:
    repo, base, _ = change
    head = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "--detach")

    expect_equal(_replay(repo, base), 0)

    expect_equal(_git(repo, "rev-parse", "--symbolic-full-name", "HEAD"), "HEAD")
    expect_equal(_git(repo, "rev-parse", "HEAD"), head)


def test_work_that_landed_on_the_base_later_is_not_replayed(change) -> None:
    repo, base, log = change
    _git(repo, "checkout", "-q", "-b", "trunk", base)
    trunk = _commit(repo, {"trunk.txt": "later\n"})
    _git(repo, "checkout", "-q", "work")

    expect_equal(_replay(repo, trunk), 0)

    expect_equal(json.loads(log.read_text(encoding="utf-8"))["staged"], ["a.txt", "b.txt"])


def test_an_empty_change_passes_without_the_hook(change, capsys) -> None:
    repo, _, log = change

    expect_equal(_replay(repo, "HEAD"), 0)

    expect_in("Nothing to replay", capsys.readouterr().out)
    expect(not log.exists(), "the hook ran")


@pytest.mark.parametrize("name", ["a.txt", "stray.txt"])
def test_uncommitted_work_is_refused_and_kept(change, capsys, name) -> None:
    repo, base, log = change
    (repo / name).write_text("mine\n", encoding="utf-8")

    expect_equal(_replay(repo, base), 2)

    expect_in(name, capsys.readouterr().err)
    expect_equal((repo / name).read_text(encoding="utf-8"), "mine\n")
    expect(not log.exists(), "the hook ran")


def test_an_unknown_base_is_a_usage_error(change, capsys) -> None:
    repo, _, _ = change

    expect_equal(_replay(repo, "no-such-revision"), 2)

    expect_in("no-such-revision", capsys.readouterr().err)


def test_a_hook_past_its_deadline_is_external_and_head_is_restored(change, monkeypatch) -> None:
    repo, base, _ = change
    head = _git(repo, "rev-parse", "HEAD")
    monkeypatch.setattr(replay_pre_commit, "HOOK_TIMEOUT_SECONDS", 0.5)
    monkeypatch.setenv("STUB_ACTION", "import time; time.sleep(30)")

    expect_equal(_replay(repo, base), 3)

    expect_equal(_git(repo, "rev-parse", "HEAD"), head)


def test_an_absent_required_tool_fails_before_the_hook(change, capsys) -> None:
    repo, base, log = change
    arguments = ["--base", base, "--repo-root", str(repo)]

    status = replay_pre_commit.main(
        [*arguments, "--require-tool", "git", "--require-tool", "no-such-tool"]
    )

    expect(status == 3, f"exit {status}")
    expect_in("not on PATH: no-such-tool", capsys.readouterr().err)
    expect(not log.exists(), "the hook ran")


def test_the_job_outlasts_the_time_limits_of_its_steps() -> None:
    """A job limit below the step limits would cancel the job with no exit code or message."""
    workflow = REPO_ROOT / ".github" / "workflows" / "pytest.yml"
    job = yaml.safe_load(workflow.read_text(encoding="utf-8"))["jobs"]["hook-replay"]
    setup_seconds = 120
    limits = replay_pre_commit.HOOK_TIMEOUT_SECONDS + secret_scan.SCAN_TIMEOUT_SECONDS

    expect(
        setup_seconds + limits <= job["timeout-minutes"] * 60,
        f"{limits} s of step limits do not fit in {job['timeout-minutes']} minutes",
    )
