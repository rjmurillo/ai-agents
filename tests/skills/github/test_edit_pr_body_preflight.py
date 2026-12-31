"""Paired CLI behavior cases for the PR description edit check (#7847)."""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from operator import attrgetter
from pathlib import Path
from typing import NamedTuple

import pytest

from tests.require_support import require, require_equal
from tests.run_tool_support import Completed, run_tool
from tests.skills.claude_skills_import import PROJECT_ROOT, import_skill_script

_EDITOR = import_skill_script(".claude/skills/github/scripts/pr/edit_pr_body.py", "_edit_preflight")
# The editor's subprocess module, faked at the GitHub boundary below.
_SUBPROCESS = _EDITOR.subprocess
_PULL = ["gh", "api", "repos/testowner/testrepo/pulls/42"]
_FILES = [*_PULL[:2], f"{_PULL[2]}/files", "--paginate", "--slurp"]
# GitHub reports a rename by its new name only.
_GITHUB_FILES = [
    {"filename": "changed.py", "status": "added"},
    {"filename": "new.py", "status": "renamed", "previous_filename": "old.py"},
]
_VALID_BODY = "## Changes\n- `changed.py`\n"


class Case(NamedTuple):
    """One CLI scenario and the result the editor must give."""

    name: str
    body: str
    exit_code: int
    finding: str

    @property
    def writes(self) -> bool:
        """Whether the editor must PATCH the body."""
        return self.exit_code == 0 and self.name not in {"no-op", "dry-run"}


def _git(*args: str) -> str:
    return run_tool("git", *args, check=True).stdout.strip()


@pytest.fixture(autouse=True)
def fresh_run_budget(monkeypatch):
    """Reset the ship runner's process-wide deadline, as the ship conftest does."""
    common = sys.modules.get("_ship_common")
    if common is not None:
        monkeypatch.setattr(
            common.run_budget, "_deadline", time.monotonic() + common.RUN_BUDGET_SECONDS
        )


@pytest.fixture
def pull_request(tmp_path, monkeypatch):
    """Use a real base and head with GitHub state supplied at the API boundary.

    Returns:
        The PR payload GitHub would return for the topic branch.
    """
    monkeypatch.chdir(tmp_path)
    _git("init", "-b", "main")
    _git("config", "user.name", "Test")
    _git("config", "user.email", "test@example.com")
    _git("remote", "add", "origin", "https://github.com/testowner/testrepo.git")
    _git("commit", "--allow-empty", "-m", "Start")
    _git("update-ref", "refs/remotes/origin/main", "HEAD")

    _git("switch", "-c", "release")
    validator = Path("scripts/validation/pr_description.py")
    validator.parent.mkdir(parents=True)
    shutil.copyfile(PROJECT_ROOT / validator, validator)
    shutil.copyfile(PROJECT_ROOT / "scripts/__init__.py", "scripts/__init__.py")
    shutil.copytree(
        PROJECT_ROOT / "scripts/github_core",
        "scripts/github_core",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    Path("release-only.py").write_text("value = 1\n", encoding="utf-8")
    Path("old.py").write_text("renamed = True\n", encoding="utf-8")
    _git("add", "scripts", "release-only.py", "old.py")
    _git("commit", "-m", "Release base")
    base = _git("rev-parse", "HEAD")
    _git("update-ref", "refs/remotes/origin/release", base)

    _git("switch", "-c", "topic")
    Path("changed.py").write_text("value = 2\n", encoding="utf-8")
    _git("add", "changed.py")
    _git("mv", "old.py", "new.py")
    _git("commit", "-m", "PR head")
    return {
        "body": "Original body",
        "html_url": "https://github.com/testowner/testrepo/pull/42",
        "base": {"ref": "release", "sha": base},
        "head": {"sha": _git("rev-parse", "HEAD")},
    }


# Git commands that set up a case, run in order in the PR checkout.
_GIT_SETUP: dict[str, list[tuple[str, ...]]] = {
    # GitHub's base.sha trails the fetched base tip.
    "base-moved": [
        ("switch", "release"),
        ("commit", "--allow-empty", "-m", "Later base"),
        ("update-ref", "refs/remotes/origin/release", "HEAD"),
        ("switch", "topic"),
    ],
    "head-elsewhere": [("commit", "--allow-empty", "-m", "Local commit not yet pushed")],
    # A local diff without rename detection lists old.py; CI does not.
    "rename-old-name": [("config", "diff.renames", "false")],
    "no-remote": [("remote", "remove", "origin")],
    "other-remote": [("remote", "set-url", "origin", "https://github.com/other/repo.git")],
    # An ssh config alias for github.com still names the PR repository.
    "alias-remote": [("remote", "set-url", "origin", "git@work-gh:testowner/testrepo.git")],
}
_EXTRA_ARGS = {"stale-body": ["--expected-hash", "0" * 64], "dry-run": ["--dry-run"]}


def _arrange(case: str, pull_request: dict) -> list[str]:
    """Set up the git and GitHub state for one case.

    Returns:
        The extra CLI arguments the case needs.
    """
    for args in _GIT_SETUP.get(case, ()):
        _git(*args)
    if case == "base-not-fetched":
        pull_request["base"]["sha"] = "e" * 40
    elif case == "no-validator":
        # The PR base predates the validator; GitHub's base.sha is that commit.
        pull_request["base"]["sha"] = _git("rev-parse", "refs/remotes/origin/main")
    elif case == "truncated-missing-head":
        pull_request["changed_files"] = 3001
        pull_request["head"]["sha"] = "f" * 40
    elif case == "base-sha-on-head":
        # A PR head validator that passes everything must never be the one run.
        Path("scripts/validation/pr_description.py").write_text(
            "raise SystemExit(0)\n", encoding="utf-8"
        )
        _git("commit", "-am", "Head replaces the validator")
        pull_request["base"]["sha"] = pull_request["head"]["sha"] = _git("rev-parse", "HEAD")
    elif case == "no-checkout":
        # Run from a directory outside any checkout; the check must not skip.
        outside = Path.cwd().parent / f"{Path.cwd().name}-outside"
        outside.mkdir()
        os.chdir(outside)
    return list(_EXTRA_ARGS.get(case, ()))


def _check_outcome(scenario: Case, status: int, patched_bodies: list[str], output: dict) -> None:
    """Check the exit code, the PATCH calls, and the reported finding or warning."""
    written = [scenario.body] if scenario.writes else []
    require_equal((status, patched_bodies), (scenario.exit_code, written))
    if scenario.finding:
        require(scenario.finding.casefold() in output["Error"]["Message"].casefold(), str(output))
    if scenario.name == "no-validator":
        require(any("skipped" in warning for warning in output["Data"]["warnings"]), str(output))


@pytest.mark.parametrize(
    "scenario",
    [
        Case("valid", _VALID_BODY, 0, ""),
        Case("outside-diff", "## Changes\n- `absent.py`\n", 1, "absent.py"),
        Case("release-base", "## Changes\n- `release-only.py`\n", 1, "release-only.py"),
        Case("base-not-fetched", _VALID_BODY, 2, "fetch origin/release"),
        Case("base-moved", _VALID_BODY, 0, ""),
        Case("no-validator", "## Changes\n- `absent.py`\n", 0, ""),
        Case("head-elsewhere", _VALID_BODY, 0, ""),
        Case("truncated-missing-head", _VALID_BODY, 2, "validator"),
        Case("base-sha-on-head", "## Changes\n- `absent.py`\n", 2, "fetch origin/release"),
        Case("files-error", _VALID_BODY, 3, "502"),
        Case("files-timeout", _VALID_BODY, 3, "timed out"),
        Case("stale-body", _VALID_BODY, 1, "hash mismatch"),
        Case("no-op", "Original body", 0, ""),
        Case("dry-run", _VALID_BODY, 0, ""),
        Case("rename-old-name", "## Changes\n- `old.py`\n", 1, "old.py"),
        Case("moved-during-check", _VALID_BODY, 1, "changed during"),
        Case("no-checkout", "## Changes\n- `absent.py`\n", 2, "checkout"),
        Case("no-remote", "## Changes\n- `absent.py`\n", 2, "fetch origin/release"),
        Case("other-remote", "## Changes\n- `absent.py`\n", 2, "base remote"),
        Case("alias-remote", _VALID_BODY, 0, ""),
    ],
    ids=attrgetter("name"),
)
def test_edit_body_preflight(scenario: Case, pull_request, monkeypatch, capsys):
    case, body = scenario.name, scenario.body
    args = ["--owner", "testowner", "--repo", "testrepo", "--pull-request", "42"]
    args += _arrange(case, pull_request)

    patched_bodies = []
    reads = []
    real_run = _SUBPROCESS.run

    def run(argv, **kwargs):
        if argv == _FILES:
            if case == "files-timeout":
                raise _SUBPROCESS.TimeoutExpired(argv, 60)
            if case == "files-error":
                return Completed(argv, 1, "", "HTTP 502: Bad Gateway")
            return Completed(argv, 0, json.dumps([_GITHUB_FILES]), "")
        if argv[:3] == _PULL:
            if "PATCH" in argv:
                patched_bodies.append(json.loads(kwargs["input"])["body"])
            reads.append(argv)
            payload = dict(pull_request)
            if case == "moved-during-check" and len(reads) > 1:
                payload["head"] = {"sha": "0" * 40}
            return Completed(argv, 0, json.dumps(payload), "")
        require(argv[0] != "gh", f"Unexpected GitHub call: {argv}")
        return real_run(argv, **kwargs)

    monkeypatch.setattr(_SUBPROCESS, "run", run)
    monkeypatch.setattr(_EDITOR, "assert_gh_authenticated", lambda: None)
    status = _EDITOR.main([*args, "--body", body, "--output-format", "json"])
    output = json.loads(capsys.readouterr().out)
    _check_outcome(scenario, status, patched_bodies, output)


def test_failed_base_lookup_does_not_skip(pull_request, monkeypatch):
    """A git failure on the base lookup exits 2; it never reads as a missing validator."""
    checks = import_skill_script(
        ".claude/skills/ship/scripts/ship_pr_checks.py", "_edit_pr_body_checks"
    )
    common = checks.common
    real_git = common.git

    def git(args, *rest, **kwargs):
        if args[:1] == ["ls-tree"]:
            return common.Completed(124, "", "git: timed out after 60s")
        return real_git(args, *rest, **kwargs)

    monkeypatch.setattr(common, "git", git)
    # This base commit predates the validator, so a lookup failure read as
    # absence would skip the check.
    pull_request["base"]["sha"] = _git("rev-parse", "refs/remotes/origin/main")
    body = "## Changes\n- `absent.py`\n"
    _check_cannot_run(checks.validate_edit_paths(42, pull_request, body, _GITHUB_FILES))


def _check_cannot_run(result: tuple[int, str]) -> None:
    """Check an exit 2 result that names the failed git lookup."""
    require_equal(result[0], 2)
    require("ls-tree failed" in result[1], str(result))


def test_edit_adapter_prints_paths_outside_the_code_page():
    """A Windows code page stdout still prints a non-ASCII warning path; the check passes."""
    checks = import_skill_script(
        ".claude/skills/ship/scripts/ship_pr_checks.py", "_edit_pr_body_checks"
    )
    path = "src/\u65e5\u672c.py"
    done = checks.common.run(
        [sys.executable, "-c", checks.EDIT_VALIDATOR, "scripts/validation/pr_description.py"],
        cwd=PROJECT_ROOT,
        stdin_text=json.dumps(("Body", {}, [{"filename": path}])),
        env={"PYTHONIOENCODING": "cp1252"},
    )
    _check_printed_warning(done, path)


def _check_printed_warning(done: Completed, path: str) -> None:
    """Check a passing run whose output names ``path``."""
    require(done.returncode == 0, done.stderr)
    require(path in done.stdout, done.stdout)
