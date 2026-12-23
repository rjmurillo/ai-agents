"""Paired CLI behavior cases for the PR description edit check (#7847)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.skills.claude_skills_import import PROJECT_ROOT, import_skill_script

_EDITOR = import_skill_script(".claude/skills/github/scripts/pr/edit_pr_body.py", "_edit_preflight")
_PULL = ["gh", "api", "repos/testowner/testrepo/pulls/42"]
_FILES = [*_PULL[:2], f"{_PULL[2]}/files", "--paginate", "--slurp"]
_PROBE = "repos/testowner/testrepo/contents/scripts/validation/pr_description.py?ref="
# GitHub reports a rename by its new name only.
_GITHUB_FILES = [
    {"filename": "changed.py", "status": "added"},
    {"filename": "new.py", "status": "renamed", "previous_filename": "old.py"},
]
_VALID_BODY = "## Changes\n- `changed.py`\n"


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True, timeout=10).strip()


@pytest.fixture(autouse=True)
def fresh_run_budget(monkeypatch):
    """Reset the ship runner's process-wide deadline, as the ship conftest does."""
    common = sys.modules.get("_ship_common")
    if common is not None:
        monkeypatch.setattr(common, "_RUN_DEADLINE", time.monotonic() + common.RUN_BUDGET_SECONDS)


@pytest.fixture
def pull_request(tmp_path, monkeypatch):
    """Use a real base and head with GitHub state supplied at the API boundary."""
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


def _arrange(case: str, pull_request: dict) -> list[str]:
    """Set up the git and GitHub state for one case; the extra CLI arguments."""
    if case == "base-not-fetched":
        pull_request["base"]["sha"] = "e" * 40
    elif case == "base-moved":
        # GitHub's base.sha trails the fetched base tip.
        _git("switch", "release")
        _git("commit", "--allow-empty", "-m", "Later base")
        _git("update-ref", "refs/remotes/origin/release", "HEAD")
        _git("switch", "topic")
    elif case == "head-elsewhere":
        _git("commit", "--allow-empty", "-m", "Local commit not yet pushed")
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
    elif case == "stale-body":
        return ["--expected-hash", "0" * 64]
    elif case == "dry-run":
        return ["--dry-run"]
    elif case == "rename-old-name":
        # A local diff without rename detection lists old.py; CI does not.
        _git("config", "diff.renames", "false")

    return []


@pytest.mark.parametrize(
    ("case", "body", "exit_code", "finding", "writes"),
    [
        ("valid", _VALID_BODY, 0, "", True),
        ("outside-diff", "## Changes\n- `absent.py`\n", 1, "absent.py", False),
        ("release-base", "## Changes\n- `release-only.py`\n", 1, "release-only.py", False),
        ("base-not-fetched", _VALID_BODY, 2, "fetch origin/release", False),
        ("base-moved", _VALID_BODY, 0, "", True),
        ("no-validator", "## Changes\n- `absent.py`\n", 0, "", True),
        ("head-elsewhere", _VALID_BODY, 0, "", True),
        ("truncated-missing-head", _VALID_BODY, 2, "validator", False),
        ("base-sha-on-head", "## Changes\n- `absent.py`\n", 2, "fetch origin/release", False),
        ("base-probe-error", _VALID_BODY, 3, "502", False),
        ("files-timeout", _VALID_BODY, 3, "timed out", False),
        ("stale-body", _VALID_BODY, 1, "hash mismatch", False),
        ("no-op", "Original body", 0, "", False),
        ("dry-run", _VALID_BODY, 0, "", False),
        ("rename-old-name", "## Changes\n- `old.py`\n", 1, "old.py", False),
        ("moved-during-check", _VALID_BODY, 1, "changed during", False),
    ],
    ids=lambda value: str(value) if isinstance(value, str) and "\n" not in value else None,
)
def test_edit_body_preflight(
    case, body, exit_code, finding, writes, pull_request, monkeypatch, capsys
):
    args = ["--owner", "testowner", "--repo", "testrepo", "--pull-request", "42"]
    args += _arrange(case, pull_request)

    patched_bodies = []
    reads = []
    real_run = subprocess.run

    def run(argv, **kwargs):
        if argv[:3] == [*_PULL[:2], _PROBE + pull_request["base"]["sha"]]:
            if case == "no-validator":
                return subprocess.CompletedProcess(argv, 1, "", "gh: Not Found (HTTP 404)")
            if case == "base-probe-error":
                return subprocess.CompletedProcess(argv, 1, "", "HTTP 502: Bad Gateway")
            return subprocess.CompletedProcess(argv, 0, "", "")
        if argv == _FILES:
            if case == "files-timeout":
                raise subprocess.TimeoutExpired(argv, 60)
            return subprocess.CompletedProcess(argv, 0, json.dumps([_GITHUB_FILES]), "")
        if argv[:3] == _PULL:
            if "PATCH" in argv:
                patched_bodies.append(json.loads(kwargs["input"])["body"])
            reads.append(argv)
            payload = dict(pull_request)
            if case == "moved-during-check" and len(reads) > 1:
                payload["head"] = {"sha": "0" * 40}
            return subprocess.CompletedProcess(argv, 0, json.dumps(payload), "")
        assert argv[0] != "gh", f"Unexpected GitHub call: {argv}"
        return real_run(argv, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(_EDITOR, "assert_gh_authenticated", lambda: None)
    status = _EDITOR.main([*args, "--body", body, "--output-format", "json"])
    output = json.loads(capsys.readouterr().out)
    assert (status, patched_bodies) == (exit_code, [body] if writes else [])
    if finding:
        assert finding.casefold() in output["Error"]["Message"].casefold()
    if case == "no-validator":
        assert any("skipped" in warning for warning in output["Data"]["warnings"])
