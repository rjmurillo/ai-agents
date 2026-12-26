#!/usr/bin/env python3
"""Fixtures for the pipeline-validator driver-script tests."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
_SCRIPTS = _HERE.parents[2] / "src" / "claude" / "skills" / "pipeline-validator" / "scripts"
sys.path[:0] = [str(_HERE), str(_HERE.parent), str(_SCRIPTS)]

from pv_exec import CHILD_ENV_DROP, RUN_BUDGET_SECONDS, Budget
from pv_support import BRANCH, ORIGIN, REPO, Checkout, git

_SSH_STUB = """#!/bin/sh
# git calls this as: <stub> [options] <host> "<service> '<path>'"
for last; do :; done
exec "${last%% *}" "@BARE@"
"""


@pytest.fixture(autouse=True)
def fresh_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test gets a full call budget, whenever the module was imported."""
    monkeypatch.setattr(Budget, "deadline", time.monotonic() + RUN_BUDGET_SECONDS)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Checkout:
    """A pushed feature branch in a folder that is not named after the repository.

    Returns:
        The checkout.
    """
    for name in CHILD_ENV_DROP:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "worktree-7"
    bare = tmp_path / f"{REPO}.git"
    stub = tmp_path / "ssh-stub"
    stub.write_text(_SSH_STUB.replace("@BARE@", str(bare)), encoding="utf-8")
    stub.chmod(0o755)
    root.mkdir()
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    git(root, "init", "-q", "-b", BRANCH)
    for key, value in (
        ("user.email", "t@example.com"),
        ("user.name", "T"),
        ("commit.gpgsign", "false"),
        ("core.sshCommand", str(stub)),
        ("ssh.variant", "simple"),
    ):
        git(root, "config", key, value)
    git(root, "remote", "add", "origin", ORIGIN)
    (root / "a.cs").write_text("one\n", encoding="utf-8")
    git(root, "add", "a.cs")
    git(root, "commit", "-q", "-m", "init")
    git(root, "push", "-q", "origin", BRANCH, f"{BRANCH}:main")
    bin_dir = tmp_path / "bin"
    monkeypatch.setenv("PATH", str(bin_dir), prepend=os.pathsep)
    return Checkout(root, bare, bin_dir, tmp_path / "calls.jsonl", [])
