"""Tests for scripts/validation/run_workflow_local_test.py.

Covers the belt-and-suspenders gate: stage ordering and short-circuit,
tool/Docker gaps -> exit 3, bypass env, --no-full, and CLI exit codes. All
external commands (actionlint, gh act, docker) are mocked; no Docker required.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import signal
import sys
from pathlib import Path
from unittest import mock

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_VALIDATION_DIR = str(REPO_ROOT / "scripts" / "validation")
if _VALIDATION_DIR not in sys.path:
    sys.path.insert(0, _VALIDATION_DIR)

import run_workflow_local_test as w

WF = ".github/workflows/x.yml"


@pytest.fixture
def all_tools(monkeypatch):
    """Pretend actionlint, gh, the gh act extension, Docker, and disk space are available."""
    monkeypatch.setattr(w, "_have", lambda tool: True)
    monkeypatch.setattr(w, "_gh_act_available", lambda: True)
    monkeypatch.setattr(w, "_docker_ready", lambda: True)
    monkeypatch.setattr(w, "_image_space_problem", lambda: None)
    monkeypatch.delenv(w._BYPASS_ENV, raising=False)


def _ok(stage):
    return w.StageResult(stage, True)


def _fail(stage):
    return w.StageResult(stage, False, "boom")


# --- bypass / empty ------------------------------------------------------


def test_bypass_env_short_circuits(monkeypatch, tmp_path):
    monkeypatch.setenv(w._BYPASS_ENV, "true")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 0
    assert r.bypassed is True


def test_bypass_env_accepts_one(monkeypatch, tmp_path):
    # Matches the repo convention: boolean env flags accept "1" and "true".
    monkeypatch.setenv(w._BYPASS_ENV, "1")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 0
    assert r.bypassed is True


def test_no_files_passes(all_tools, tmp_path):
    r = w.run_local_test([], tmp_path)
    assert r.exit_code == 0
    assert r.stages == []


# --- path containment (CWE-22) + workflow filtering ----------------------


def test_path_traversal_is_exit_2(all_tools, tmp_path):
    # A path that escapes repo_root must be rejected as a config error, not run.
    r = w.run_local_test(["../../etc/passwd"], tmp_path)
    assert r.exit_code == 2
    assert "escapes repository root" in r.note


def test_absolute_path_outside_repo_is_exit_2(all_tools, tmp_path):
    r = w.run_local_test(["/etc/passwd"], tmp_path)
    assert r.exit_code == 2
    assert "escapes repository root" in r.note


def test_missing_repo_root_is_exit_2(all_tools, tmp_path):
    # A direct caller passing a non-existent repo_root is a config error (2),
    # not a stage failure (1). Matches main()'s repo-root check.
    missing = tmp_path / "does" / "not" / "exist"
    r = w.run_local_test([WF], missing)
    assert r.exit_code == 2
    assert "repo root not found" in r.note


def test_non_workflow_paths_are_filtered_out(all_tools, monkeypatch, tmp_path):
    # Custom actions and unrelated YAML never run under gh act; they drop out
    # and, with nothing left to test, the run is a clean no-op.
    r = w.run_local_test([".github/actions/foo/action.yml", "README.md"], tmp_path)
    assert r.exit_code == 0
    assert r.note == "no workflow files to test"


def test_select_workflow_files_keeps_only_workflows(tmp_path):
    selected, err = w._select_workflow_files(
        [
            ".github/workflows/ci.yml",
            ".github/workflows/release.yaml",
            ".github/actions/build/action.yml",
            "docs/x.yml",
            "",
        ],
        tmp_path,
    )
    assert err is None
    assert selected == [
        ".github/workflows/ci.yml",
        ".github/workflows/release.yaml",
    ]


# --- container detection (Issue #5479) -----------------------------------
#
# `_is_remote_container` decides whether `git_hook_policy` clamps every child
# process to 150s. It used to answer from `CLAUDECODE`, which the Claude Code
# CLI sets on an ordinary workstation, so a branch whose semgrep scan needs more
# than 150s could not be pushed from a Claude Code session while the same push
# succeeded from a plain terminal on the same machine. These tests pin the
# predicate to observable container evidence instead.
#
# The probe reads real files under tmp_path rather than a patched `Path`, so the
# branch under test is the one production takes.


def _filesystem(monkeypatch, tmp_path, *, marker=None, cgroup=None):
    """Point the container probe at tmp_path. Absent argument means absent file."""
    marker_path = tmp_path / "container-marker"
    if marker is not None:
        marker_path.write_text(marker, encoding="utf-8")
    monkeypatch.setattr(w, "_CONTAINER_MARKER_FILES", (str(marker_path),))

    cgroup_path = tmp_path / "cgroup"
    if cgroup is not None:
        cgroup_path.write_text(cgroup, encoding="utf-8")
    monkeypatch.setattr(w, "_CONTAINER_CGROUP_FILE", str(cgroup_path))


# Measured on an Ubuntu 6.17 workstation with Docker installed, no container.
_HOST_CGROUP = "1:net_cls:/\n0::/init.scope\n"
# Shape of /proc/1/cgroup inside a cgroup v1 Docker container.
_DOCKER_CGROUP = "11:cpuset:/docker/8f2c19a4\n1:name=systemd:/docker/8f2c19a4\n"


def test_claude_code_cli_on_a_workstation_is_not_a_container(monkeypatch, tmp_path):
    """The defect. CLAUDECODE names the client, never the environment.

    This is the negative control for the whole change: revert the fix and this
    is the assertion that fails, because the old predicate answered True here
    and cut the semgrep budget from 840s to 150s on a developer workstation.
    """
    monkeypatch.setenv("CLAUDECODE", "1")
    _filesystem(monkeypatch, tmp_path, cgroup=_HOST_CGROUP)

    assert w._is_remote_container() is False


def test_nothing_set_is_not_a_container(monkeypatch, tmp_path):
    """Plain terminal on the same workstation: no env marker, no container."""
    _filesystem(monkeypatch, tmp_path, cgroup=_HOST_CGROUP)

    assert w._is_remote_container() is False


def test_a_docker_marker_file_is_a_container(monkeypatch, tmp_path):
    """Docker writes /.dockerenv inside the container and nowhere else."""
    _filesystem(monkeypatch, tmp_path, marker="", cgroup=_HOST_CGROUP)

    assert w._is_remote_container() is True


def test_a_cgroup_hint_is_a_container_without_any_marker_file(monkeypatch, tmp_path):
    """cgroup v1 containers carry the runtime in the init process's cgroups.

    Separate from the marker-file test so neither signal can regress alone: a
    predicate that only read /.dockerenv would still pass that one.
    """
    _filesystem(monkeypatch, tmp_path, cgroup=_DOCKER_CGROUP)

    assert w._is_remote_container() is True


def test_codespaces_is_still_a_container(monkeypatch, tmp_path):
    """CODESPACES names a managed remote container, so it survived the change."""
    monkeypatch.setenv("CODESPACES", "true")
    _filesystem(monkeypatch, tmp_path, cgroup=_HOST_CGROUP)

    assert w._is_remote_container() is True


def test_an_image_set_marker_is_a_container_with_no_filesystem_evidence(monkeypatch, tmp_path):
    """The escape hatch Issue #5479 asked for, for images the probe cannot see.

    The filesystem probe is evidence, not a guarantee: a runtime that writes no
    marker file and reports `0::/` under cgroup v2 leaves nothing to read, and
    the Claude web container's filesystem has not been measured here. ADR-104
    rule 8 is the reason that gap needs a way to close: without a container
    answer the semgrep budget stays at 840s and the whole-process watchdog never
    arms, so a hook that stops making progress is reclaimed with no diagnostic.
    An image that needs the bound sets this marker instead of being inferred.
    """
    monkeypatch.setenv("AI_AGENTS_REMOTE_CONTAINER", "1")
    monkeypatch.delenv("CODESPACES", raising=False)
    _filesystem(monkeypatch, tmp_path, cgroup=_HOST_CGROUP)

    assert w._is_remote_container() is True


def test_the_image_set_marker_does_not_widen_the_tool_gap_degrade(monkeypatch, tmp_path):
    """It answers the container question only, like every other container signal.

    Pairs with the marker test above so the new variable cannot quietly become
    a second `CLAUDECODE`: declaring a reclamation bound is not a claim that
    `gh act` cannot be installed, so a tool gap there still blocks at exit 3.
    """
    monkeypatch.setenv("AI_AGENTS_REMOTE_CONTAINER", "1")
    monkeypatch.delenv("CLAUDECODE", raising=False)
    monkeypatch.delenv("CODESPACES", raising=False)
    _filesystem(monkeypatch, tmp_path, cgroup=_HOST_CGROUP)

    assert w._tool_gap_is_environmental() is False


def test_ci_overrides_the_image_set_marker(monkeypatch, tmp_path):
    """CI provisions the tools and must keep failing the way CI expects.

    The CI override is checked before the env markers, so a new marker in that
    tuple cannot reach CI. Asserted rather than assumed: this is the branch that
    would turn a real CI hang into a 150s clamp and a different verdict.
    """
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv("AI_AGENTS_REMOTE_CONTAINER", "1")
    _filesystem(monkeypatch, tmp_path, cgroup=_HOST_CGROUP)

    assert w._is_remote_container() is False


def test_ci_overrides_a_real_container_signal(monkeypatch, tmp_path):
    """CI runs in containers and a hang there is a real failure, not a reclaim."""
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv("CODESPACES", "true")
    _filesystem(monkeypatch, tmp_path, marker="", cgroup=_DOCKER_CGROUP)

    assert w._is_remote_container() is False


def test_an_unreadable_cgroup_file_is_not_a_container(monkeypatch, tmp_path):
    """Edge: the probe runs on every push and must never raise.

    Points the cgroup path at a directory, which is the cheapest reproducible
    OSError. A non-Linux host takes the same branch by having no such file.
    """
    monkeypatch.setattr(w, "_CONTAINER_MARKER_FILES", (str(tmp_path / "absent"),))
    monkeypatch.setattr(w, "_CONTAINER_CGROUP_FILE", str(tmp_path))

    assert w._has_container_filesystem_signal() is False


def test_the_tool_gap_predicate_still_degrades_for_claude_code(monkeypatch, tmp_path):
    """Issue #2548 item 3 is unchanged: a tool gap there is still a warning.

    The two predicates answer different questions. Firing this one too widely
    costs a warning; firing the container one too widely costs a push that
    cannot complete, which is why CLAUDECODE stays here and left the other.
    """
    monkeypatch.setenv("CLAUDECODE", "1")
    _filesystem(monkeypatch, tmp_path, cgroup=_HOST_CGROUP)

    assert w._tool_gap_is_environmental() is True
    assert w._is_remote_container() is False


def test_the_tool_gap_predicate_ignores_container_filesystem_signals(monkeypatch, tmp_path):
    """Control for the pair above, from the other side.

    A container with neither env marker set blocks on a tool gap exactly as it
    did before this change, so the degrade path gained nothing and lost nothing.
    """
    _filesystem(monkeypatch, tmp_path, marker="", cgroup=_DOCKER_CGROUP)

    assert w._is_remote_container() is True
    assert w._tool_gap_is_environmental() is False


def test_ci_overrides_the_tool_gap_predicate(monkeypatch, tmp_path):
    """CI provisions gh act, so a gap there stays a hard failure."""
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CI", "true")
    _filesystem(monkeypatch, tmp_path, cgroup=_HOST_CGROUP)

    assert w._tool_gap_is_environmental() is False


# --- tool / docker gaps --------------------------------------------------


def test_actionlint_missing_is_exit_3(monkeypatch, tmp_path):
    # On a normal (non-container) box a missing actionlint is a real tool gap and
    # blocks at exit 3. The container-downgrade seam is pinned off so the test is
    # deterministic regardless of the host env (Issue #3064).
    monkeypatch.setattr(w, "_have", lambda tool: tool != "actionlint")
    monkeypatch.setattr(w, "_tool_gap_is_environmental", lambda: False)
    monkeypatch.delenv(w._BYPASS_ENV, raising=False)
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 3
    assert "actionlint" in r.note


def test_actionlint_missing_in_remote_container_downgrades_to_warning(monkeypatch, tmp_path):
    # actionlint unavailable inside a remote container (CLAUDECODE set, no CI)
    # must not block the push: it degrades to a logged warning (exit 0), the same
    # way the gh/gh act gap already does. Issue #3064 extends PR #2548's degrade
    # to the actionlint gap.
    monkeypatch.setattr(w, "_have", lambda tool: tool != "actionlint")
    monkeypatch.delenv(w._BYPASS_ENV, raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("CLAUDECODE", "1")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 0
    assert r.degraded is True
    assert "actionlint" in r.note


def test_actionlint_missing_in_ci_still_blocks_even_with_container_signal(monkeypatch, tmp_path):
    # CI provisions actionlint, so a missing binary is a real failure. The CI
    # marker overrides the container signal via the real _is_remote_container():
    # hard exit 3, never degraded (Issue #3064).
    monkeypatch.setattr(w, "_have", lambda tool: tool != "actionlint")
    monkeypatch.delenv(w._BYPASS_ENV, raising=False)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CI", "true")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 3
    assert r.degraded is False
    assert "actionlint" in r.note


def test_gh_missing_is_exit_3(monkeypatch, tmp_path):
    # On a normal (non-container) box, a missing gh CLI is a real tool gap and
    # blocks at exit 3. The container-downgrade seam is pinned off so the test
    # is deterministic regardless of the host env (Issue #2548, item 3).
    monkeypatch.setattr(w, "_have", lambda tool: tool == "actionlint")
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_tool_gap_is_environmental", lambda: False)
    monkeypatch.delenv(w._BYPASS_ENV, raising=False)
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 3
    assert "gh" in r.note


def test_gh_act_extension_missing_is_exit_3(monkeypatch, tmp_path):
    # gh is present but the act extension is not -> exit 3 before dry-run on a
    # normal box. The container-downgrade seam is pinned off (Issue #2548).
    monkeypatch.setattr(w, "_have", lambda tool: True)
    monkeypatch.setattr(w, "_gh_act_available", lambda: False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_tool_gap_is_environmental", lambda: False)
    monkeypatch.delenv(w._BYPASS_ENV, raising=False)
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 3
    assert "gh act extension" in r.note


def test_gh_act_missing_in_remote_container_downgrades_to_warning(monkeypatch, tmp_path):
    # gh act unavailable inside a remote container (CLAUDECODE set, no CI) must
    # not block the push: it degrades to a logged warning (exit 0). Item 3 of
    # issue #2548.
    monkeypatch.setattr(w, "_have", lambda tool: True)
    monkeypatch.setattr(w, "_gh_act_available", lambda: False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.delenv(w._BYPASS_ENV, raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("CLAUDECODE", "1")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 0
    assert r.degraded is True
    assert "gh act" in r.note


def test_gh_act_missing_in_ci_still_blocks_even_with_container_signal(monkeypatch, tmp_path):
    # In CI, gh act is provisioned, so a missing extension is a real failure.
    # The CI marker overrides the container signal: hard exit 3, never degraded.
    monkeypatch.setattr(w, "_have", lambda tool: True)
    monkeypatch.setattr(w, "_gh_act_available", lambda: False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.delenv(w._BYPASS_ENV, raising=False)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CI", "true")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 3
    assert r.degraded is False


def test_gh_missing_in_remote_container_downgrades_to_warning(monkeypatch, tmp_path):
    # The downgrade also covers a missing gh CLI: the container cannot install
    # the act extension without an authenticated gh, so a warning is correct.
    monkeypatch.setattr(w, "_have", lambda tool: tool == "actionlint")
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.delenv(w._BYPASS_ENV, raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("CLAUDECODE", "1")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 0
    assert r.degraded is True


def test_gh_act_missing_without_container_signal_still_exit_3(monkeypatch, tmp_path):
    # No container signal and no CI: a local dev box missing the extension is a
    # real tool gap and must keep blocking at exit 3.
    monkeypatch.setattr(w, "_have", lambda tool: True)
    monkeypatch.setattr(w, "_gh_act_available", lambda: False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_tool_gap_is_environmental", lambda: False)
    monkeypatch.delenv(w._BYPASS_ENV, raising=False)
    monkeypatch.delenv("CI", raising=False)
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 3
    assert r.degraded is False


def test_plain_docker_marker_does_not_downgrade(monkeypatch, tmp_path):
    """A local Docker/devcontainer environment should still report a tool gap."""
    monkeypatch.setattr(w, "_have", lambda tool: True)
    monkeypatch.setattr(w, "_gh_act_available", lambda: False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w.Path, "exists", lambda self: str(self) == "/.dockerenv")
    monkeypatch.delenv(w._BYPASS_ENV, raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("CLAUDECODE", raising=False)
    monkeypatch.delenv("CODESPACES", raising=False)

    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == 3
    assert r.degraded is False


def test_docker_down_is_exit_3_for_full(all_tools, monkeypatch, tmp_path):
    # Dry-run passes (no daemon needed); the full stage needs Docker -> exit 3.
    # docker is installed but the daemon is down -> "not running" note. The
    # container-downgrade seam is pinned off so the exit-3 assertion is
    # deterministic regardless of the host env (Issue #3064).
    monkeypatch.setattr(w, "_docker_ready", lambda: False)
    monkeypatch.setattr(w, "_tool_gap_is_environmental", lambda: False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 3
    assert "daemon is not running" in r.note


def test_docker_not_installed_is_exit_3_with_distinct_note(monkeypatch, tmp_path):
    # docker binary absent -> "not installed" note, distinct from daemon-down.
    # The container-downgrade seam is pinned off (Issue #3064).
    monkeypatch.setattr(w, "_have", lambda tool: tool != "docker")
    monkeypatch.setattr(w, "_gh_act_available", lambda: True)
    monkeypatch.setattr(w, "_docker_ready", lambda: False)
    monkeypatch.setattr(w, "_tool_gap_is_environmental", lambda: False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    monkeypatch.delenv(w._BYPASS_ENV, raising=False)
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 3
    assert "Docker is not installed" in r.note


def test_docker_missing_in_remote_container_downgrades_to_warning(all_tools, monkeypatch, tmp_path):
    # Docker unavailable inside a remote container (CLAUDECODE set, no CI) must
    # not block the push: actionlint and the dry-run pass, and the full stage's
    # Docker gap degrades to a logged warning (exit 0). Issue #3064.
    monkeypatch.setattr(w, "_docker_ready", lambda: False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("CLAUDECODE", "1")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 0
    assert r.degraded is True
    assert "Docker" in r.note


def test_docker_missing_in_ci_still_blocks_even_with_container_signal(
    all_tools, monkeypatch, tmp_path
):
    # CI provisions Docker, so a down daemon is a real failure even with a
    # container env marker present. The CI marker overrides the container signal
    # via the real _is_remote_container(): hard exit 3, never degraded (#3064).
    monkeypatch.setattr(w, "_docker_ready", lambda: False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CI", "true")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 3
    assert r.degraded is False
    assert "Docker" in r.note


def test_no_full_does_not_require_docker(all_tools, monkeypatch, tmp_path):
    monkeypatch.setattr(w, "_docker_ready", lambda: False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    r = w.run_local_test([WF], tmp_path, full=False)
    assert r.exit_code == 0


# --- stage ordering + short-circuit --------------------------------------


def test_actionlint_failure_blocks_and_skips_act(all_tools, monkeypatch, tmp_path):
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _fail("actionlint"))
    called = {"act": False}

    def _act(f, r):
        called["act"] = True
        return _ok("gh act -n")

    monkeypatch.setattr(w, "_act_dryrun_stage", _act)
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 1
    assert called["act"] is False  # short-circuit before act


def test_dryrun_failure_blocks_and_skips_full(all_tools, monkeypatch, tmp_path):
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _fail("gh act -n"))
    called = {"full": False}

    def _full(f, r):
        called["full"] = True
        return _ok("gh act (full)")

    monkeypatch.setattr(w, "_act_full_stage", _full)
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 1
    assert called["full"] is False


def test_full_failure_blocks(all_tools, monkeypatch, tmp_path):
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    monkeypatch.setattr(w, "_act_full_stage", lambda f, r: _fail("gh act (full)"))
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 1
    assert [s.stage for s in r.stages] == ["actionlint", "gh act -n", "gh act (full)"]


def test_all_stages_pass(all_tools, monkeypatch, tmp_path):
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    monkeypatch.setattr(w, "_act_full_stage", lambda f, r: _ok("gh act (full)"))
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 0
    assert len(r.stages) == 3


def test_act_true_runs_pytest_matrix_locally(all_tools, monkeypatch, tmp_path):
    workflow_name = ".github/workflows/pytest.yml"
    workflow = tmp_path / workflow_name
    workflow.parent.mkdir(parents=True)
    workflow.write_text(
        """jobs:
  test:
    strategy:
      matrix:
        include:
          - partition: split-1
          - partition: safe-push
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("ACT", "true")
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(
        w,
        "_act_dryrun_stage",
        lambda *_: pytest.fail("ACT fallback must skip gh act dry-run"),
    )
    calls = []

    def fake_run(cmd, *, timeout, cwd=None, env=None):
        assert env is not None
        assert env["COPILOT_PLUGIN_ROOT"] == str(tmp_path / ".claude")
        assert env["CLAUDE_PLUGIN_ROOT"] == str(tmp_path / ".claude")
        assert env["GITHUB_EVENT_NAME"] == "merge_group"
        assert Path(env["PYTEST_NON_TMP_ROOT"]).parent == Path(env["COVERAGE_FILE"]).parent
        normalized = [*cmd]
        for position, token in enumerate(normalized):
            if token.startswith("--junitxml="):
                relative = token.removeprefix("--junitxml=")
                normalized[position] = f"--junitxml={Path(relative).name}"
                break
        calls.append(
            (
                normalized,
                timeout,
                cwd,
                env["PYTHONDONTWRITEBYTECODE"],
                env.get("ACT"),
                Path(env["COVERAGE_FILE"]).name,
                Path(env["PYTEST_NON_TMP_ROOT"]).name,
            )
        )
        return 0, "", ""

    monkeypatch.setattr(w, "_run", fake_run)

    report = w.run_local_test([workflow_name], tmp_path)

    assert report.exit_code == 0
    assert [stage.stage for stage in report.stages] == [
        "actionlint",
        "gh act (local-fallback)",
    ]
    assert calls == [
        (
            [
                "uv",
                "run",
                "--frozen",
                "python",
                "scripts/ci/run_pytest_partition.py",
                "--partition",
                "split-1",
                "--cov",
                "--cov-report=",
                "--junitxml=pytest-0.xml",
            ],
            600,
            tmp_path,
            "1",
            None,
            ".coverage.0",
            "pytest-0",
        ),
        (
            [
                "uv",
                "run",
                "--frozen",
                "python",
                "scripts/ci/run_pytest_partition.py",
                "--partition",
                "safe-push",
                "--cov",
                "--cov-report=",
                "--junitxml=pytest-1.xml",
            ],
            600,
            tmp_path,
            "1",
            None,
            ".coverage.1",
            "pytest-1",
        ),
    ]


def test_act_true_rejects_non_pytest_workflow(all_tools, monkeypatch, tmp_path):
    monkeypatch.setenv("ACT", "true")
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(
        w,
        "_local_pytest_stage",
        lambda *_: pytest.fail("non-pytest workflow must not use pytest fallback"),
    )
    _write_wf_secrets(tmp_path, WF)

    report = w.run_local_test([WF], tmp_path)

    assert report.exit_code == 3
    assert "nested act execution supports only the pytest workflow" in report.note


def test_act_true_rejects_mixed_workflow_batch(all_tools, monkeypatch, tmp_path):
    pytest_workflow = ".github/workflows/pytest.yml"
    monkeypatch.setenv("ACT", "true")
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(
        w,
        "_local_pytest_stage",
        lambda *_: pytest.fail("mixed workflow batch must not use pytest fallback"),
    )
    _write_wf_secrets(tmp_path, pytest_workflow)
    _write_wf_secrets(tmp_path, WF)

    report = w.run_local_test([pytest_workflow, WF], tmp_path)

    assert report.exit_code == 3
    assert "nested act execution supports only the pytest workflow" in report.note


def test_pytest_workflow_uses_local_fallback_without_act(all_tools, monkeypatch, tmp_path):
    workflow_name = ".github/workflows/pytest.yml"
    workflow = tmp_path / workflow_name
    workflow.parent.mkdir(parents=True)
    workflow.write_text("jobs: {}\n", encoding="utf-8")
    monkeypatch.delenv("ACT", raising=False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(
        w,
        "_act_dryrun_stage",
        lambda *_: pytest.fail("pytest workflow must skip gh act dry-run"),
    )
    monkeypatch.setattr(
        w,
        "_local_pytest_stage",
        lambda f, r: _ok("gh act (local-fallback)"),
    )

    report = w.run_local_test([workflow_name], tmp_path)

    assert report.exit_code == 0
    assert [stage.stage for stage in report.stages] == [
        "actionlint",
        "gh act (local-fallback)",
    ]


def test_no_full_skips_execution_stage(all_tools, monkeypatch, tmp_path):
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    called = {"full": False}

    def _full(f, r):
        called["full"] = True
        return _ok("gh act (full)")

    monkeypatch.setattr(w, "_act_full_stage", _full)
    r = w.run_local_test([WF], tmp_path, full=False)
    assert r.exit_code == 0
    assert called["full"] is False
    assert [s.stage for s in r.stages] == ["actionlint", "gh act -n"]


# --- secret-gap detection (#2841) ----------------------------------------


def _write_wf_secrets(tmp_path, rel, *secret_names):
    """Create a workflow file under tmp_path referencing the given secrets."""
    path = tmp_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["name: x", "on: push", "jobs:", "  j:", "    runs-on: ubuntu-latest", "    steps:"]
    for name in secret_names:
        lines.append(f"      - run: echo ${{{{ secrets.{name} }}}}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_referenced_secrets_finds_names(tmp_path):
    path = _write_wf_secrets(tmp_path, WF, "BOT_PAT", "COPILOT_TOKEN")
    assert w._referenced_secrets(path) == {"BOT_PAT", "COPILOT_TOKEN"}


def test_referenced_secrets_normalizes_names(tmp_path):
    path = _write_wf_secrets(tmp_path, WF, "bot_pat", "Copilot_Token")
    assert w._referenced_secrets(path) == {"BOT_PAT", "COPILOT_TOKEN"}


def test_referenced_secrets_unreadable_file_is_empty(tmp_path):
    assert w._referenced_secrets(tmp_path / "does-not-exist.yml") == set()


def test_act_secret_file_keys_parses_dotenv(tmp_path):
    (tmp_path / ".secrets").write_text(
        "# comment\n\nBOT_PAT=abc\nOTHER = def\nBAD_LINE\n", encoding="utf-8"
    )
    assert w._act_secret_file_keys(tmp_path) == {"BOT_PAT", "OTHER"}


def test_act_secret_file_keys_ignores_empty_values(tmp_path):
    (tmp_path / ".secrets").write_text(
        "BOT_PAT=\nOTHER =   \nQUOTED=\"\"\nSINGLE=''\nPRESENT = token\n",
        encoding="utf-8",
    )
    assert w._act_secret_file_keys(tmp_path) == {"PRESENT"}


def test_act_secret_file_keys_missing_file_is_empty(tmp_path):
    assert w._act_secret_file_keys(tmp_path) == set()


def test_missing_secrets_respects_available(tmp_path):
    path = _write_wf_secrets(tmp_path, WF, "PRESENT", "ABSENT")
    assert w._missing_secrets(path, {"PRESENT"}) == ["ABSENT"]
    assert w._missing_secrets(path, {"PRESENT", "ABSENT"}) == []


def test_empty_env_secret_is_absent(monkeypatch, tmp_path):
    monkeypatch.setattr(w, "_have", lambda tool: True)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setenv("BOT_PAT_2841", "   ")
    _write_wf_secrets(tmp_path, WF, "BOT_PAT_2841")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 4
    assert r.secret_skipped is True
    assert "reference secrets absent" in r.note


def test_quoted_empty_env_secret_is_absent(monkeypatch, tmp_path):
    monkeypatch.setattr(w, "_have", lambda tool: True)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setenv("BOT_PAT_2841", '""')
    _write_wf_secrets(tmp_path, WF, "BOT_PAT_2841")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 4
    assert r.secret_skipped is True


def test_all_workflows_secret_blocked_is_exit_4(monkeypatch, tmp_path):
    monkeypatch.setattr(w, "_have", lambda tool: True)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.delenv("BOT_PAT_2841", raising=False)
    _write_wf_secrets(tmp_path, WF, "BOT_PAT_2841")

    report = w.run_local_test([WF], tmp_path)

    assert report.exit_code == 4
    assert report.secret_skipped is True
    assert "BOT_PAT_2841" not in report.note
    assert WF not in report.note
    assert "reference secrets absent" in report.note
    assert [stage.stage for stage in report.stages] == ["actionlint"]


def test_all_secret_blocked_lints_before_skipping(monkeypatch, tmp_path):
    # actionlint must lint the secret-blocked file, so a syntax error in a
    # workflow that cannot run under act is still caught (exit 1), not skipped.
    monkeypatch.setattr(w, "_have", lambda tool: True)
    seen = {}

    def _capture(f, r):
        seen["f"] = list(f)
        return w.StageResult("actionlint", False, "syntax error")

    monkeypatch.setattr(w, "_actionlint_stage", _capture)
    monkeypatch.delenv("BOT_PAT_2841", raising=False)
    _write_wf_secrets(tmp_path, WF, "BOT_PAT_2841")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 1
    assert seen["f"] == [WF]


def test_all_secret_blocked_actionlint_missing_is_exit_3(monkeypatch, tmp_path):
    # actionlint is required for every changed workflow; its absence blocks
    # (exit 3) even when every workflow is secret-blocked. Pin the
    # container-downgrade seam off so the exit-3 assertion holds regardless of
    # the host env (Issue #3064).
    monkeypatch.setattr(w, "_have", lambda tool: tool != "actionlint")
    monkeypatch.setattr(w, "_tool_gap_is_environmental", lambda: False)
    monkeypatch.delenv("BOT_PAT_2841", raising=False)
    _write_wf_secrets(tmp_path, WF, "BOT_PAT_2841")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 3
    assert "actionlint" in r.note


def test_secret_present_in_env_is_runnable(all_tools, monkeypatch, tmp_path):
    monkeypatch.setenv("BOT_PAT_2841", "token-value")
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    monkeypatch.setattr(w, "_act_full_stage", lambda f, r: _ok("gh act (full)"))
    _write_wf_secrets(tmp_path, WF, "BOT_PAT_2841")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 0
    assert len(r.stages) == 3


def test_secret_present_in_dotsecrets_is_runnable(all_tools, monkeypatch, tmp_path):
    monkeypatch.delenv("BOT_PAT_2841", raising=False)
    (tmp_path / ".secrets").write_text("BOT_PAT_2841=token\n", encoding="utf-8")
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    monkeypatch.setattr(w, "_act_full_stage", lambda f, r: _ok("gh act (full)"))
    _write_wf_secrets(tmp_path, WF, "BOT_PAT_2841")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 0
    assert len(r.stages) == 3


def test_secret_present_with_different_case_is_runnable(all_tools, monkeypatch, tmp_path):
    monkeypatch.setenv("bot_pat_2841", "token-value")
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    monkeypatch.setattr(w, "_act_full_stage", lambda f, r: _ok("gh act (full)"))
    _write_wf_secrets(tmp_path, WF, "BOT_PAT_2841")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 0
    assert len(r.stages) == 3


def test_github_token_is_runnable_without_local_secret(all_tools, monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    monkeypatch.setattr(w, "_act_full_stage", lambda f, r: _ok("gh act (full)"))
    _write_wf_secrets(tmp_path, WF, "GITHUB_TOKEN")
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 0
    assert len(r.stages) == 3


def test_secret_in_comment_is_not_blocking(all_tools, monkeypatch, tmp_path):
    # secrets.FOO outside a ${{ }} expression (comment/plain string) is not a
    # real reference and must not mark the workflow secret-blocked (#2841 review).
    monkeypatch.delenv("ABSENT_SECRET", raising=False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    monkeypatch.setattr(w, "_act_full_stage", lambda f, r: _ok("gh act (full)"))
    path = tmp_path / WF
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "name: x\n# mentions secrets.ABSENT_SECRET in a comment\n"
        "on: push\njobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n"
        '      - run: echo "the literal text secrets.ABSENT_SECRET is fine"\n',
        encoding="utf-8",
    )
    assert w._referenced_secrets(path) == set()
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 0
    assert len(r.stages) == 3


def test_mixed_runs_only_runnable_and_notes_skip(all_tools, monkeypatch, tmp_path):
    monkeypatch.delenv("BOT_PAT_2841", raising=False)
    clean = ".github/workflows/clean.yml"
    blocked = ".github/workflows/blocked.yml"
    _write_wf_secrets(tmp_path, clean)
    _write_wf_secrets(tmp_path, blocked, "BOT_PAT_2841")
    seen = {}
    monkeypatch.setattr(
        w, "_actionlint_stage", lambda f, r: seen.__setitem__("lint", list(f)) or _ok("actionlint")
    )
    monkeypatch.setattr(
        w, "_act_dryrun_stage", lambda f, r: seen.__setitem__("act", list(f)) or _ok("gh act -n")
    )
    monkeypatch.setattr(w, "_act_full_stage", lambda f, r: _ok("gh act (full)"))

    report = w.run_local_test([blocked, clean], tmp_path)

    assert report.exit_code == 0
    assert report.secret_skipped is True
    assert seen["lint"] == [blocked, clean]
    assert seen["act"] == [clean]
    assert "BOT_PAT_2841" not in report.note
    assert blocked not in report.note
    assert "skipped workflows with secrets absent locally" in report.note


def test_mixed_skip_note_visible_in_text_format(all_tools, monkeypatch, tmp_path):
    monkeypatch.delenv("BOT_PAT_2841", raising=False)
    clean = ".github/workflows/clean.yml"
    blocked = ".github/workflows/blocked.yml"
    _write_wf_secrets(tmp_path, clean)
    _write_wf_secrets(tmp_path, blocked, "BOT_PAT_2841")
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    monkeypatch.setattr(w, "_act_full_stage", lambda f, r: _ok("gh act (full)"))

    text = w._format_text(w.run_local_test([blocked, clean], tmp_path))

    assert "OK" in text
    assert "skipped workflows with secrets absent locally" in text
    assert "BOT_PAT_2841" not in text
    assert blocked not in text


def test_format_json_exposes_secret_skipped(all_tools, monkeypatch, tmp_path):
    monkeypatch.delenv("BOT_PAT_2841", raising=False)
    clean = ".github/workflows/clean.yml"
    blocked = ".github/workflows/blocked.yml"
    _write_wf_secrets(tmp_path, clean)
    _write_wf_secrets(tmp_path, blocked, "BOT_PAT_2841")
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    monkeypatch.setattr(w, "_act_full_stage", lambda f, r: _ok("gh act (full)"))

    payload = json.loads(w._format_json(w.run_local_test([blocked, clean], tmp_path)))

    assert payload["secret_skipped"] is True
    assert "missing_secret_names" not in payload
    assert payload["exit_code"] == 0
    assert "BOT_PAT_2841" not in json.dumps(payload)
    assert blocked not in json.dumps(payload)


def test_format_json_omits_missing_secret_names_for_exit_4(all_tools, monkeypatch, tmp_path):
    monkeypatch.delenv("BOT_PAT_2841", raising=False)
    _write_wf_secrets(tmp_path, WF, "BOT_PAT_2841")
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))

    payload = json.loads(w._format_json(w.run_local_test([WF], tmp_path)))

    assert payload["secret_skipped"] is True
    assert "missing_secret_names" not in payload
    assert "BOT_PAT_2841" not in json.dumps(payload)
    assert WF not in json.dumps(payload)


def test_exit_4_text_format_omits_secret_name():
    report = w.Report(
        exit_code=4,
        note="unrunnable-locally: changed workflow(s) reference secrets absent.",
    )

    text = w._format_text(report)

    assert "SKIPPED" in text
    assert "reference secrets absent" in text
    assert "BOT_PAT_2841" not in text


def test_cli_returns_4_for_secret_blocked(all_tools, monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("BOT_PAT_2841", raising=False)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    _write_wf_secrets(tmp_path, WF, "BOT_PAT_2841")
    rc = w.main(["--files", WF, "--repo-root", str(tmp_path)])
    assert rc == 4
    assert "SKIPPED" in capsys.readouterr().out


# --- stage internals (subprocess mocked) ---------------------------------


def test_actionlint_stage_passes_files(monkeypatch, tmp_path):
    seen = {}

    def fake_run(cmd, *, timeout, cwd=None, env=None):
        seen["cmd"] = cmd
        seen["env"] = env
        return 0, "", ""

    monkeypatch.setattr(w, "_run", fake_run)
    res = w._actionlint_stage([WF, "y.yml"], tmp_path)
    assert res.ok is True
    assert seen["cmd"] == ["actionlint", WF, "y.yml"]


def test_actionlint_stage_applies_shellcheck_severity_floor(monkeypatch, tmp_path):
    """The actionlint stage raises the shellcheck floor to warning (#2374)."""
    seen = {}

    def fake_run(cmd, *, timeout, cwd=None, env=None):
        seen["env"] = env
        return 0, "", ""

    monkeypatch.setattr(w, "_run", fake_run)
    w._actionlint_stage([WF], tmp_path)
    assert seen["env"] is not None
    assert "--severity=warning" in seen["env"]["SHELLCHECK_OPTS"]


def test_shellcheck_env_preserves_existing_opts(monkeypatch):
    monkeypatch.setenv("SHELLCHECK_OPTS", "--exclude=SC1091")
    opts = w._shellcheck_env()["SHELLCHECK_OPTS"]
    assert "--exclude=SC1091" in opts
    assert "--severity=warning" in opts


def test_act_dryrun_stage_runs_each_file_and_stops_on_failure(monkeypatch, tmp_path):
    calls = []

    def fake_run(cmd, *, timeout, cwd=None, env=None):
        calls.append(cmd[-1])
        return (1, "", "bad") if cmd[-1] == "a.yml" else (0, "", "")

    monkeypatch.setattr(w, "_run", fake_run)
    res = w._act_dryrun_stage(["a.yml", "b.yml"], tmp_path)
    assert res.ok is False
    assert calls == ["a.yml"]  # stopped after first failure


def test_act_stage_runs_multi_job_workflow_jobs_serially(monkeypatch, tmp_path):
    wf = tmp_path / WF
    wf.parent.mkdir(parents=True)
    wf.write_text(
        "\n".join(
            [
                "name: x",
                "on: push",
                "jobs:",
                "  first:",
                "    runs-on: ubuntu-latest",
                "    steps:",
                "      - run: echo first",
                "  second:",
                "    runs-on: ubuntu-latest",
                "    steps:",
                "      - run: echo second",
            ]
        ),
        encoding="utf-8",
    )
    calls = []

    def fake_run(cmd, *, timeout, cwd=None, env=None):
        calls.append(cmd)
        return 0, "", ""

    monkeypatch.setattr(w, "_run", fake_run)
    res = w._act_full_stage([WF], tmp_path)

    assert res.ok is True
    assert calls == [
        ["gh", "act", "-j", "first", "-W", WF],
        ["gh", "act", "-j", "second", "-W", WF],
    ]


def test_act_contention_retry_is_visible(monkeypatch, tmp_path):
    calls = []

    def fake_run(cmd, *, timeout, cwd=None, env=None):
        calls.append(cmd)
        if len(calls) == 1:
            return 1, "", "failed to create container"
        return 0, "", ""

    monkeypatch.setattr(w, "_run", fake_run)
    res = w._act_full_stage([WF], tmp_path)

    assert res.ok is True
    assert len(calls) == 2
    assert "retried once after act contention" in res.detail


# --- linked-worktree GIT_DIR handling (#2344) ----------------------------


def test_read_worktree_gitdir_normal_checkout_returns_none(tmp_path):
    (tmp_path / ".git").mkdir()
    assert w._read_worktree_gitdir(tmp_path) is None


def test_read_worktree_gitdir_missing_returns_none(tmp_path):
    assert w._read_worktree_gitdir(tmp_path) is None


def test_read_worktree_gitdir_absolute_pointer(tmp_path):
    gitdir = tmp_path / "main" / ".git" / "worktrees" / "feat"
    gitdir.mkdir(parents=True)
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
    assert w._read_worktree_gitdir(worktree) == str(gitdir.resolve())


def test_read_worktree_gitdir_relative_pointer(tmp_path):
    gitdir = tmp_path / ".git" / "worktrees" / "feat"
    gitdir.mkdir(parents=True)
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / ".git").write_text("gitdir: ../.git/worktrees/feat\n", encoding="utf-8")
    assert w._read_worktree_gitdir(worktree) == str(gitdir.resolve())


def test_read_worktree_gitdir_malformed_returns_none(tmp_path):
    (tmp_path / ".git").write_text("garbage\n", encoding="utf-8")
    assert w._read_worktree_gitdir(tmp_path) is None


def test_malformed_linked_worktree_marker_is_exit_3(all_tools, monkeypatch, tmp_path):
    (tmp_path / ".git").write_text("garbage\n", encoding="utf-8")
    (tmp_path / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    called = {"act": False}

    def _act(f, r):
        called["act"] = True
        return _ok("gh act -n")

    monkeypatch.setattr(w, "_act_dryrun_stage", _act)
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 3
    assert called["act"] is False
    assert "unsupported linked git worktree marker" in r.note
    assert "SKIP_WORKFLOW_LOCAL_TEST" in r.note


def test_missing_linked_worktree_gitdir_is_exit_3(all_tools, monkeypatch, tmp_path):
    (tmp_path / ".git").write_text("gitdir: /missing/worktree/gitdir\n", encoding="utf-8")
    (tmp_path / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    r = w.run_local_test([WF], tmp_path)
    assert r.exit_code == 3
    assert "linked git worktree gitdir is missing" in r.note


def test_act_env_sets_git_dir_for_linked_worktree(tmp_path):
    gitdir = tmp_path / ".git" / "worktrees" / "feat"
    gitdir.mkdir(parents=True)
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
    env = w._act_env(worktree)
    assert env["GIT_DIR"] == str(gitdir.resolve())
    assert "GIT_WORK_TREE" not in env


def test_act_env_no_git_dir_for_normal_checkout(tmp_path):
    (tmp_path / ".git").mkdir()
    env = w._act_env(tmp_path)
    assert "GIT_DIR" not in env


def test_act_env_strips_inherited_git_hook_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("GIT_DIR", "/wrong/git")
    monkeypatch.setenv("GIT_WORK_TREE", "/wrong/worktree")
    monkeypatch.setenv("GIT_COMMON_DIR", "/wrong/common")
    monkeypatch.setenv("GIT_INDEX_FILE", "/wrong/index")
    env = w._act_env(tmp_path)
    assert "GIT_DIR" not in env
    assert "GIT_WORK_TREE" not in env
    assert "GIT_COMMON_DIR" not in env
    assert "GIT_INDEX_FILE" not in env


def test_act_dryrun_stage_passes_git_dir_env(monkeypatch, tmp_path):
    """A linked worktree's GIT_DIR reaches the gh act subprocess (#2344)."""
    gitdir = tmp_path / ".git" / "worktrees" / "feat"
    gitdir.mkdir(parents=True)
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")

    seen: dict[str, dict[str, str] | None] = {}

    def fake_run(cmd, *, timeout, cwd=None, env=None):
        seen["env"] = env
        return 0, "", ""

    monkeypatch.setattr(w, "_run", fake_run)
    res = w._act_dryrun_stage(["a.yml"], worktree)
    assert res.ok is True
    assert seen["env"] is not None
    assert seen["env"]["GIT_DIR"] == str(gitdir.resolve())


# --- CLI -----------------------------------------------------------------


def test_cli_exit_code_propagates(all_tools, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _fail("actionlint"))
    rc = w.main(["--files", WF, "--repo-root", str(tmp_path)])
    assert rc == 1
    assert "FAIL" in capsys.readouterr().out


def test_cli_json(all_tools, monkeypatch, capsys, tmp_path):
    import json

    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: _ok("actionlint"))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: _ok("gh act -n"))
    rc = w.main(["--files", WF, "--repo-root", str(tmp_path), "--no-full", "--format", "json"])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["exit_code"] == 0


def test_cli_bad_repo_root(capsys):
    rc = w.main(["--files", WF, "--repo-root", "/no/such/xyz"])
    assert rc == 2
    assert "repo root not found" in capsys.readouterr().err


# --- act event selection (Issue #2374) -----------------------------------


def _write_wf(tmp_path: Path, body: str) -> Path:
    wf = tmp_path / "wf.yml"
    wf.write_text(body, encoding="utf-8")
    return wf


def test_workflow_events_scalar_on(tmp_path):
    wf = _write_wf(tmp_path, "name: x\non: push\njobs: {}\n")
    assert w._workflow_events(wf) == ["push"]


def test_workflow_events_list_on(tmp_path):
    wf = _write_wf(tmp_path, "name: x\non: [push, pull_request]\njobs: {}\n")
    assert w._workflow_events(wf) == ["push", "pull_request"]


def test_workflow_events_map_on(tmp_path):
    wf = _write_wf(
        tmp_path,
        "name: x\non:\n  schedule:\n    - cron: '0 9 * * 1'\n  workflow_dispatch:\njobs: {}\n",
    )
    assert set(w._workflow_events(wf)) == {"schedule", "workflow_dispatch"}


def test_workflow_events_missing_file_returns_empty(tmp_path):
    assert w._workflow_events(tmp_path / "absent.yml") == []


def test_workflow_events_returns_empty_when_yaml_missing(monkeypatch, tmp_path):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "yaml":
            raise ImportError("No module named yaml")
        return real_import(name, *args, **kwargs)

    wf = _write_wf(tmp_path, "name: x\non: push\njobs: {}\n")
    monkeypatch.setattr(builtins, "__import__", fake_import)

    assert w._workflow_events(wf) == []


def test_select_event_returns_none_when_push_present(tmp_path):
    wf = _write_wf(tmp_path, "name: x\non: [push, schedule]\njobs: {}\n")
    assert w._select_act_event(wf) is None


def test_select_event_returns_none_when_unreadable(tmp_path):
    assert w._select_act_event(tmp_path / "absent.yml") is None


def test_select_event_prefers_workflow_dispatch_for_schedule_only(tmp_path):
    wf = _write_wf(
        tmp_path,
        "name: x\non:\n  schedule:\n    - cron: '0 9 * * 1'\n  workflow_dispatch:\njobs: {}\n",
    )
    assert w._select_act_event(wf) == "workflow_dispatch"


def test_select_event_falls_back_to_only_declared_event(tmp_path):
    wf = _write_wf(tmp_path, "name: x\non:\n  release:\n    types: [published]\njobs: {}\n")
    assert w._select_act_event(wf) == "release"


def test_dryrun_passes_selected_event_to_act(monkeypatch, tmp_path):
    wf = _write_wf(
        tmp_path,
        "name: x\non:\n  workflow_dispatch:\njobs: {}\n",
    )
    seen = {}

    def fake_run(cmd, *, timeout, cwd=None, env=None):
        seen["cmd"] = cmd
        return 0, "", ""

    monkeypatch.setattr(w, "_run", fake_run)
    res = w._act_dryrun_stage([wf.name], tmp_path)
    assert res.ok is True
    assert seen["cmd"] == ["gh", "act", "-n", "workflow_dispatch", "-W", wf.name]


def test_dryrun_omits_event_when_push_declared(monkeypatch, tmp_path):
    wf = _write_wf(tmp_path, "name: x\non: push\njobs: {}\n")
    seen = {}

    def fake_run(cmd, *, timeout, cwd=None, env=None):
        seen["cmd"] = cmd
        return 0, "", ""

    monkeypatch.setattr(w, "_run", fake_run)
    res = w._act_dryrun_stage([wf.name], tmp_path)
    assert res.ok is True
    assert seen["cmd"] == ["gh", "act", "-n", "-W", wf.name]


# --- issue #2719: git-missing in the act container downgrades to a warning ---


def test_act_full_downgrades_git_missing_to_warning(monkeypatch, tmp_path):
    wf = _write_wf(tmp_path, "name: x\non: push\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            1,
            "",
            "fatal: not a git repository: (null)",
        ),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is True
    assert "[WARN]" in res.detail
    assert "lacks .git" in res.detail


def test_act_full_real_failure_still_blocks(monkeypatch, tmp_path):
    wf = _write_wf(tmp_path, "name: x\non: push\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (1, "", "Error: job 'build' exited 2"),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is False
    assert "job 'build' exited 2" in res.detail


def test_act_dryrun_downgrades_git_missing_to_warning(monkeypatch, tmp_path):
    wf = _write_wf(tmp_path, "name: x\non: push\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            1,
            "fatal: not a git repository",
            "",
        ),
    )
    res = w._act_dryrun_stage([wf.name], tmp_path)
    assert res.ok is True
    assert "[WARN]" in res.detail


def test_act_full_keeps_checking_after_git_missing_warning(monkeypatch, tmp_path):
    first = tmp_path / "first.yml"
    second = tmp_path / "second.yml"
    first.write_text("name: first\non: push\njobs: {}\n", encoding="utf-8")
    second.write_text("name: second\non: push\njobs: {}\n", encoding="utf-8")
    calls: list[list[str]] = []

    def fake_run(cmd, *, timeout, cwd=None, env=None):
        calls.append(cmd)
        if cmd[-1] == first.name:
            return 1, "", "fatal: not a git repository: (null)"
        return 1, "", "Error: job 'build' exited 2"

    monkeypatch.setattr(w, "_run", fake_run)

    res = w._act_full_stage([first.name, second.name], tmp_path)

    assert res.ok is False
    assert "job 'build' exited 2" in res.detail
    assert [cmd[-1] for cmd in calls] == [first.name, second.name]


def test_act_full_reports_all_git_missing_warnings(monkeypatch, tmp_path):
    first = tmp_path / "first.yml"
    second = tmp_path / "second.yml"
    first.write_text("name: first\non: push\njobs: {}\n", encoding="utf-8")
    second.write_text("name: second\non: push\njobs: {}\n", encoding="utf-8")

    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            1,
            "",
            "fatal: not a git repository: (null)",
        ),
    )

    res = w._act_full_stage([first.name, second.name], tmp_path)

    assert res.ok is True
    assert first.name in res.detail
    assert second.name in res.detail


# --- issue #2758: act pull_request-context-undefined downgrades to a warning ---


def test_act_full_downgrades_pr_context_missing_to_warning(monkeypatch, tmp_path):
    wf = _write_wf(tmp_path, "name: x\non: pull_request\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            1,
            "",
            "Error: Cannot read properties of undefined (reading 'number')",
        ),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is True
    assert "[WARN]" in res.detail
    assert "pull_request event context" in res.detail


def test_act_full_downgrades_other_pr_context_properties(monkeypatch, tmp_path):
    wf = _write_wf(tmp_path, "name: x\non: pull_request\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            1,
            "",
            "Error: Cannot read properties of undefined (reading 'head')",
        ),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is True
    assert "[WARN]" in res.detail


def test_act_full_workflow_dispatch_pr_context_error_still_blocks(monkeypatch, tmp_path):
    wf = _write_wf(tmp_path, "name: x\non: workflow_dispatch\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            1,
            "",
            "Error: Cannot read properties of undefined (reading 'number')",
        ),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is False
    assert "reading 'number'" in res.detail


def test_act_dryrun_downgrades_pr_context_missing_to_warning(monkeypatch, tmp_path):
    wf = _write_wf(tmp_path, "name: x\non: pull_request\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            1,
            "Cannot read properties of undefined (reading 'number')",
            "",
        ),
    )
    res = w._act_dryrun_stage([wf.name], tmp_path)
    assert res.ok is True
    assert "[WARN]" in res.detail


def test_act_full_pr_context_real_failure_still_blocks(monkeypatch, tmp_path):
    # A nonzero exit with no known act-limitation signature still hard-FAILs:
    # the PR-context downgrade must not mask a real job failure.
    wf = _write_wf(tmp_path, "name: x\non: pull_request\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            1,
            "",
            "Cannot read properties of undefined (reading 'sha')",
        ),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is False
    assert "reading 'sha'" in res.detail


def test_act_full_downgrades_empty_pr_title_env_to_warning(monkeypatch, tmp_path):
    # PR_TITLE mapped from an empty github.event.pull_request.title under act
    # makes parse_pr_standards.py exit non-zero; downgrade for pull_request. #3265
    wf = _write_wf(tmp_path, "name: x\non: pull_request\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            2,
            "",
            "PR_TITLE environment variable is required",
        ),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is True
    assert "[WARN]" in res.detail
    assert "PR_NUMBER, PR_TITLE" in res.detail


def test_act_full_downgrades_empty_pr_number_env_to_warning(monkeypatch, tmp_path):
    # PR_NUMBER mapped from an empty github.event.pull_request.number under act
    # makes pr_description.py's int("") raise; downgrade for pull_request. #3265
    wf = _write_wf(tmp_path, "name: x\non: pull_request\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            1,
            "",
            "ValueError: invalid literal for int() with base 10: ''",
        ),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is True
    assert "[WARN]" in res.detail


def test_act_full_workflow_dispatch_empty_pr_env_still_blocks(monkeypatch, tmp_path):
    # The empty PR-context env signatures downgrade only for pull_request runs.
    # Under workflow_dispatch the same failure can be a real defect and blocks.
    wf = _write_wf(tmp_path, "name: x\non: workflow_dispatch\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            2,
            "",
            "PR_TITLE environment variable is required",
        ),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is False
    assert "PR_TITLE environment variable is required" in res.detail


def test_act_limitation_hint_matches_known_patterns() -> None:
    assert w._act_limitation_hint("fatal: not a git repository") is not None
    assert (
        w._act_limitation_hint(
            "Cannot read properties of undefined (reading 'number')",
            "pull_request",
        )
        is not None
    )
    assert (
        w._act_limitation_hint(
            "Cannot read properties of undefined (reading 'head')",
            "pull_request",
        )
        is not None
    )
    assert (
        w._act_limitation_hint(
            "Cannot read properties of undefined (reading 'requested_reviewers')",
            "pull_request",
        )
        is not None
    )
    assert (
        w._act_limitation_hint(
            "Cannot read properties of undefined (reading 'number')",
            "workflow_dispatch",
        )
        is None
    )
    assert w._act_limitation_hint("Error: job 'build' exited 2") is None


_ACT_JOB = "[Python Tests/Check whole-tree count ratchets (blocking)]"
_ACT_GATES_JOB = "[Python Tests/Run whole-tree pre-PR gates (blocking)]"
_ACT_OTHER_JOB = "[Python Tests/Check context outputs (blocking)]"


def _act_fetch_failure(
    ref: str = "master", step: str = "Fetch the base ref", failing_job: str = _ACT_JOB
) -> str:
    return (
        f"      {_ACT_JOB}   | fatal: couldn't find remote ref {ref}\n"
        f"      {failing_job}   \u274c  Failure - Main {step} [572ms]\n"
    )


def test_act_limitation_hint_matches_the_master_base_ref_fetch_failure() -> None:
    hint = w._act_limitation_hint(_act_fetch_failure())
    assert hint is not None
    assert "master" in hint


@pytest.mark.parametrize(
    "text",
    [
        _act_fetch_failure(ref="main"),
        _act_fetch_failure(ref="mastery"),
        _act_fetch_failure(step="Run ruff count ratchet (whole tree)"),
        _act_fetch_failure(failing_job=_ACT_OTHER_JOB),
        f"{_ACT_JOB}   | fatal: couldn't find remote ref master\n",
        f"{_ACT_JOB}   \u274c  Failure - Main Fetch the base ref [5ms]\n",
        "",
    ],
)
def test_act_limitation_hint_ignores_other_fetch_failures(text: str) -> None:
    assert w._act_limitation_hint(text) is None


def test_act_limitation_hint_requires_the_two_lines_to_be_adjacent() -> None:
    first, second = _act_fetch_failure().splitlines(keepends=True)
    interleaved = f"{first}      {_ACT_OTHER_JOB}   | other output\n{second}"
    assert w._act_limitation_hint(interleaved) is None


def test_act_limitation_hint_rejects_output_a_step_echoed() -> None:
    """A step's own output carries act's `| ` prefix, so it cannot stand in for act's line."""
    forged = (
        f"      {_ACT_JOB}   | fatal: couldn't find remote ref master\n"
        f"      {_ACT_JOB}   | \u274c  Failure - Main Fetch the base ref [1ms]\n"
    )
    assert w._act_limitation_hint(forged) is None


def test_act_limitation_hint_blocks_when_another_step_also_failed() -> None:
    other = f"      {_ACT_OTHER_JOB}   \u274c  Failure - Main Check manifest [3ms]\n"
    assert w._act_limitation_hint(_act_fetch_failure() + other) is None


def test_act_limitation_hint_accepts_the_failure_that_follows_from_the_fetch() -> None:
    """`Run Python Tests` needs the ratchet job and runs on a failed dependency."""
    derived = (
        "      [Python Tests/Run Python Tests]   \u274c  Failure - Main "
        "Require test, coverage, and repository guard success [4ms]\n"
    )
    assert w._act_limitation_hint(_act_fetch_failure() + derived) is not None


def test_act_limitation_hint_blocks_a_failing_test_step_beside_the_fetch() -> None:
    failing_tests = (
        "      [Python Tests/pytest (split-1)]   \u274c  Failure - Main Run pytest [9s]\n"
    )
    assert w._act_limitation_hint(_act_fetch_failure() + failing_tests) is None


def test_act_limitation_hint_matches_the_same_failure_in_the_pre_pr_gates_job() -> None:
    both = _act_fetch_failure() + _act_fetch_failure().replace(_ACT_JOB, _ACT_GATES_JOB)
    assert w._act_limitation_hint(_act_fetch_failure().replace(_ACT_JOB, _ACT_GATES_JOB))
    assert w._act_limitation_hint(both)


def test_act_limitation_hint_rejects_a_fetch_line_from_the_other_covered_job() -> None:
    assert w._act_limitation_hint(_act_fetch_failure(failing_job=_ACT_GATES_JOB)) is None


@pytest.mark.parametrize("job_id", ["count-ratchet-guard", "pre-pr-gates"])
def test_the_act_rule_names_match_pytest_yml(job_id: str) -> None:
    """The rule quotes pytest.yml; a rename there must fail here, not pass silently."""
    workflow = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "pytest.yml").read_text(encoding="utf-8")
    )
    jobs = workflow["jobs"]
    guard = jobs[job_id]
    steps = [step.get("name") for step in guard["steps"]]
    fetch = next(step for step in guard["steps"] if step.get("name") == "Fetch the base ref")
    result = jobs["test-result"]
    label = f"[{workflow['name']}/{guard['name']}]"
    assert re.fullmatch(w._ACT_BASE_REF_JOB_LABEL, label)
    assert "Fetch the base ref" in steps
    assert fetch["run"] == 'git fetch origin "$BASE_REF"'
    assert guard["env"]["BASE_REF"] == (
        "${{ github.base_ref || github.event.repository.default_branch }}"
    )
    assert job_id in result["needs"]
    derived = [step.get("name") for step in result["steps"]]
    assert "Require test, coverage, and repository guard success" in derived
    assert result["name"] == "Run Python Tests"


def test_act_limitation_hint_matches_action_cache_copy_failure() -> None:
    """dockerd refusing act's action staging path is transport, not a defect."""
    text = (
        "[Validate Plugin Version Bump/Check Changed Paths] failed to copy content "
        "to container: Error response from daemon: statat "
        "var/run/act/actions/dorny-paths-filter@7b450fff21473bca461d4b92ce414b9d0420d706"
        ": path escapes from parent"
    )
    hint = w._act_limitation_hint(text)
    assert hint is not None
    assert "local transport" in hint


def test_act_limitation_hint_ignores_a_real_copy_failure_elsewhere() -> None:
    """Only the act staging path is excused; other copy failures still block."""
    text = (
        "failed to copy content to container: Error response from daemon: statat "
        "home/runner/work/repo/artifact.tar: path escapes from parent"
    )
    assert w._act_limitation_hint(text) is None


def test_act_limitation_hint_matches_empty_pr_env_patterns() -> None:
    # Empty PR-context env-var manifestations (#3265), event-scoped to
    # pull_request; workflow_dispatch keeps them blocking.
    assert (
        w._act_limitation_hint(
            "PR_TITLE environment variable is required",
            "pull_request",
        )
        is not None
    )
    assert (
        w._act_limitation_hint(
            "ValueError: invalid literal for int() with base 10: ''",
            "pull_request",
        )
        is not None
    )
    assert (
        w._act_limitation_hint(
            "PR_TITLE environment variable is required",
            "workflow_dispatch",
        )
        is None
    )
    # A non-empty int parse error is a real defect, not the empty-env signature.
    assert (
        w._act_limitation_hint(
            "ValueError: invalid literal for int() with base 10: 'abc'",
            "pull_request",
        )
        is None
    )


def test_act_limitation_hint_matches_argparse_empty_pr_number() -> None:
    """argparse's ``type=int`` prints a different message than a bare int().

    post_issue_comment.py takes --issue as an argparse int, so an empty
    PR_NUMBER under act surfaces as "argument --issue: invalid int value: ''"
    rather than the "invalid literal for int()" form. Same act-only cause,
    different surface text.
    """
    assert (
        w._act_limitation_hint(
            "post_issue_comment.py: error: argument --issue: invalid int value: ''",
            "pull_request",
        )
        is not None
    )
    # Event-scoped: workflow_dispatch keeps it blocking.
    assert (
        w._act_limitation_hint(
            "post_issue_comment.py: error: argument --issue: invalid int value: ''",
            "workflow_dispatch",
        )
        is None
    )
    # A non-empty value is a real defect, not the empty-env signature.
    assert (
        w._act_limitation_hint(
            "error: argument --issue: invalid int value: 'abc'",
            "pull_request",
        )
        is None
    )


def test_act_limitation_hint_matches_empty_issue_number_on_issues_event() -> None:
    """The issues event has no issue object under act, so ISSUE_NUMBER is empty.

    label_issue_source.py takes --issue as an argparse int. The signature is
    event-scoped to issues, and a non-empty bad value stays a real defect.
    """
    empty = "label_issue_source.py: error: argument --issue: invalid int value: ''"
    assert w._act_limitation_hint(empty, "issues") is not None
    assert w._act_limitation_hint(empty, "workflow_dispatch") is None
    assert w._act_limitation_hint(empty, "push") is None
    assert (
        w._act_limitation_hint("error: argument --issue: invalid int value: 'abc'", "issues")
        is None
    )
    genuine = f"{empty}\n::error::Genuine action bug\n"
    assert w._act_limitation_hint(genuine, "issues") is None


def test_adr035_wrapper_annotation_is_explained_only_alongside_a_limitation() -> None:
    """run_with_retry.py's ADR-035 annotation is derived, not a cause.

    When the wrapped script failed for an attributed act limitation, the
    wrapper annotation restates that limitation one layer up and must not veto
    the downgrade. On its own it stays unexplained, so a genuine configuration
    error still blocks.
    """
    wrapper = "::error::Configuration error (ADR-035 exit 2). Check command output."
    limitation = "error: argument --issue: invalid int value: ''"

    combined = f"{limitation}\n{wrapper}\n"
    assert w._unexplained_error_annotations(combined, "pull_request") == []
    assert w._act_limitation_hint(combined, "pull_request") is not None

    # Negative: the wrapper alone is a real configuration error.
    assert len(w._unexplained_error_annotations(wrapper, "pull_request")) == 1

    # Negative: event-scoped, so workflow_dispatch keeps both blocking.
    assert len(w._unexplained_error_annotations(combined, "workflow_dispatch")) == 1

    # Negative: a genuine annotation riding along still blocks.
    with_genuine = f"{combined}::error::Genuine action bug\n"
    assert w._act_limitation_hint(with_genuine, "pull_request") is None


def test_format_text_surfaces_warning_detail_on_ok() -> None:
    report = w.Report(
        exit_code=0,
        stages=[
            w.StageResult("actionlint", True),
            w.StageResult("gh act (full)", True, "[WARN] x.yml: act container lacks .git"),
        ],
    )
    out = w._format_text(report)
    assert out.startswith("workflow-local-test: OK")
    assert "[WARN]" in out


def test_act_limitation_hint_matches_paths_filter_missing_base() -> None:
    # act's synthetic event payload omits repository.default_branch, so
    # dorny/paths-filter aborts (#3331). GitHub always populates it, so this
    # signature cannot arise in CI and is safe to downgrade for every event.
    verbatim = (
        "[Python Tests/Check Changed Paths]   ::error::This action requires "
        "'base' input to be configured or 'repository.default_branch' to be "
        "set in the event payload"
    )
    hint = w._act_limitation_hint(verbatim)
    assert hint is not None
    assert "repository.default_branch" in hint
    # Not event-scoped: the payload gap is identical on every act event.
    assert w._act_limitation_hint(verbatim, "pull_request") is not None
    assert w._act_limitation_hint(verbatim, "workflow_dispatch") is not None


def test_act_limitation_hint_matches_local_server_port_collision() -> None:
    text = (
        'time="2026-07-28T02:03:00-07:00" level=fatal '
        'msg="listen tcp 192.168.1.179:34567: bind: address already in use"'
    )
    hint = w._act_limitation_hint(text)
    assert hint is not None
    assert "local reusable-workflow server port" in hint


def test_act_limitation_hint_does_not_match_unrelated_base_error() -> None:
    # A genuine workflow defect that merely mentions 'base' must keep blocking.
    assert w._act_limitation_hint("Error: base branch not found") is None
    assert w._act_limitation_hint("::error::invalid 'base' input value 'xyz'") is None


def test_act_limitation_hint_blocks_when_a_genuine_error_rides_along() -> None:
    # The downgrade used to match anywhere in the combined output, so one act
    # limitation excused every other failure in the same workflow run. An
    # ::error:: annotation no limitation explains must keep the stage blocking.
    combined = (
        "[Python Tests/Check Changed Paths]   ::error::This action requires "
        "'base' input to be configured or 'repository.default_branch' to be "
        "set in the event payload\n"
        "[Python Tests/Run tests]   ::error::pytest exited with 1"
    )
    assert w._act_limitation_hint(combined) is None


def test_act_limitation_hint_downgrades_when_every_annotation_is_explained() -> None:
    # Two limitations in one run is still a limitation, not a defect.
    combined = (
        "[A/Filter]   ::error::This action requires 'base' input to be "
        "configured or 'repository.default_branch' to be set in the event "
        "payload\n"
        "[A/Checkout]   fatal: not a git repository"
    )
    assert w._act_limitation_hint(combined) is not None


def test_act_limitation_hint_explains_paths_filter_git_rev_parse_annotation() -> None:
    combined = (
        "fatal: not a git repository: (null)\n"
        "::error::The process 'git rev-parse --abbrev-ref HEAD' failed with exit code 128"
    )
    assert w._act_limitation_hint(combined, "push") is not None


def test_act_limitation_hint_explains_paths_filter_resolved_git_path_annotation() -> None:
    # dorny/paths-filter at digest 61f87a10 annotates the resolved executable
    # instead of the argv it ran. The stale literal made this read as an
    # unexplained annotation and blocked every push touching a workflow that
    # uses the action, on an unmodified main.
    combined = (
        "[Validate Path Normalization/Check Changed Paths]   | "
        "fatal: not a git repository: (null)\n"
        "[Validate Path Normalization/Check Changed Paths]   "
        "::error::The process '/usr/bin/git' failed with exit code 128"
    )
    assert w._act_limitation_hint(combined, "push") is not None


def test_act_limitation_hint_blocks_non_git_process_annotation() -> None:
    # Same annotation shape, different executable. Nothing about a failing
    # linter is an act limitation, so the run must keep blocking.
    combined = (
        "[A/Lint]   fatal: not a git repository\n"
        "[A/Lint]   ::error::The process '/usr/bin/eslint' failed with exit code 128"
    )
    assert w._act_limitation_hint(combined, "push") is None


def test_act_limitation_hint_blocks_git_process_annotation_with_other_exit_code() -> None:
    # 128 is the no-repository exit. A different code is the action reporting a
    # real git failure, which CI would reproduce.
    combined = (
        "[A/Filter]   fatal: not a git repository\n"
        "[A/Filter]   ::error::The process '/usr/bin/git' failed with exit code 1"
    )
    assert w._act_limitation_hint(combined, "push") is None


def test_act_limitation_hint_blocks_git_exit_128_without_missing_repository() -> None:
    text = "::error::The process '/usr/bin/git' failed with exit code 128"

    assert w._act_limitation_hint(text, "push") is None


def test_act_limitation_hint_attributes_aggregator_cascade_to_limitation() -> None:
    combined = (
        "[CLI Smoke/Check Changed Paths]   fatal: not a git repository: (null)\n"
        "[CLI Smoke/Check Changed Paths]   ::error::The process "
        "'git rev-parse --abbrev-ref HEAD' failed with exit code 128\n"
        "[CLI Smoke/Smoke Result]   ::error::Check changed paths result: failure"
    )
    assert w._act_limitation_hint(combined, "push") is not None


def test_act_limitation_hint_blocks_aggregator_cascade_without_limitation() -> None:
    combined = "[CLI Smoke/Smoke Result]   ::error::Check changed paths result: failure"
    assert w._act_limitation_hint(combined, "push") is None


def test_act_limitation_hint_ignores_non_annotation_noise() -> None:
    # act prints job-level failure lines that carry no attribution. Treating
    # those as unexplained would make every downgrade unreachable.
    combined = (
        "[A/Filter]   ::error::This action requires 'base' input to be "
        "configured or 'repository.default_branch' to be set in the event "
        "payload\n"
        "[A/Filter]   \u274c  Failure - Main dorny/paths-filter@v3\n"
        "Job 'filter' failed"
    )
    assert w._act_limitation_hint(combined) is not None


def test_pr_context_annotation_is_unexplained_outside_pull_request() -> None:
    # The pull_request rules are event-scoped, so under workflow_dispatch their
    # annotation is unexplained and must veto an otherwise-downgradable run.
    combined = (
        "[A/Filter]   ::error::This action requires 'base' input to be "
        "configured or 'repository.default_branch' to be set in the event "
        "payload\n"
        "[A/Validate]   ::error::PR_TITLE environment variable is required"
    )
    assert w._act_limitation_hint(combined, "pull_request") is not None
    assert w._act_limitation_hint(combined, "workflow_dispatch") is None


# --- act artifact-service limitation (#3690) -----------------------------

# The verbatim tail of a real local act run against agent-metrics.yml. act's
# embedded artifact server rejects the protobuf field the current
# actions/upload-artifact client sends, the client reads the rejection as
# malformed JSON, retries five times, then aborts.
_ARTIFACT_TRANSPORT_FAILURE = (
    "[Agent Metrics/Collect]   | Root directory input is valid!\n"
    'level=error msg="Error decode request body: proto: (line 1:143): '
    'unknown field \\"mime_type\\""\n'
    "[Agent Metrics/Collect]   | Attempt 1 of 5 failed with error: "
    "Unexpected end of JSON input. Retrying request in 3000 ms...\n"
    "[Agent Metrics/Collect]   \u2757  ::error::Failed to CreateArtifact: "
    "Failed to make request after 5 attempts: Unexpected end of JSON input\n"
    "[Agent Metrics/Collect]   \u274c  Failure - Main Upload metrics artifact\n"
    "Error: Job 'Collect Agent Metrics' failed"
)


def test_artifact_transport_failure_is_act_limitation() -> None:
    # Positive: the observed CreateArtifact transport failure downgrades.
    assert w._act_limitation_hint(_ARTIFACT_TRANSPORT_FAILURE) is not None


def test_artifact_transport_failure_downgrades_regardless_of_event() -> None:
    # The artifact server gap is not event-scoped: act lacks the service under
    # every event, so the rule must hold for each one the gate can select.
    for event in (None, "push", "workflow_dispatch", "pull_request", "schedule"):
        assert w._act_limitation_hint(_ARTIFACT_TRANSPORT_FAILURE, event) is not None


def test_artifact_transport_failure_matches_any_artifact_verb() -> None:
    # Anchored on the retry-exhaustion suffix, so download- and finalize-side
    # transport failures downgrade too without enumerating every verb.
    for verb in (
        "CreateArtifact",
        "FinalizeArtifact",
        "ListArtifacts",
        "GetSignedArtifactURL",
        "DeleteArtifact",
    ):
        text = (
            f"::error::Failed to {verb}: Failed to make request after "
            "5 attempts: Unexpected end of JSON input"
        )
        assert w._act_limitation_hint(text) is not None, verb


def test_artifact_no_files_found_still_blocks() -> None:
    # Negative control. A real artifact defect carries no retry-exhaustion
    # suffix, so the rule must not swallow it.
    text = (
        "::error::No files were found with the provided path: dist/. No artifacts will be uploaded."
    )
    assert w._act_limitation_hint(text) is None


def test_artifact_invalid_name_still_blocks() -> None:
    # Negative control. An invalid artifact name is a workflow defect.
    text = (
        "::error::The artifact name is not valid: bad/name. "
        "Contains the following character: Forward slash /"
    )
    assert w._act_limitation_hint(text) is None


def test_artifact_limitation_does_not_excuse_a_real_failure() -> None:
    # Edge: a genuine action failure alongside the artifact limitation keeps
    # blocking, because the unexplained annotation vetoes the downgrade.
    combined = (
        _ARTIFACT_TRANSPORT_FAILURE
        + "\n[Agent Metrics/Collect]   ::error::collect_metrics.py exited 2"
    )
    assert w._act_limitation_hint(combined) is None


def test_retry_suffix_without_artifact_verb_does_not_match() -> None:
    # Edge: the rule requires the "Failed to <verb>:" prefix, so an unrelated
    # retry-exhaustion message is not silently downgraded.
    text = "::error::Failed after 5 attempts: Unexpected end of JSON input"
    assert w._act_limitation_hint(text) is None


def test_act_full_artifact_transport_failure_warns(monkeypatch, tmp_path):
    # Integration: the full act stage downgrades to a passing WARN instead of
    # blocking the push. This is the #3690 symptom.
    wf = _write_wf(tmp_path, "name: x\non: workflow_dispatch\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            1,
            _ARTIFACT_TRANSPORT_FAILURE,
            "",
        ),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is True
    assert "[WARN]" in res.detail
    assert "artifact" in res.detail


def test_act_full_artifact_defect_still_fails(monkeypatch, tmp_path):
    # Integration negative control: a real artifact defect keeps the stage red.
    wf = _write_wf(tmp_path, "name: x\non: workflow_dispatch\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            1,
            "::error::No files were found with the provided path: dist/.",
            "",
        ),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is False


# --- act workflow-run lookup 404 (#6803) --------------------------------

# The verbatim tail of a real local act run of the pytest.yml security job
# (2026-10-20). upload-sarif fails first with a 404 on the run lookup, then
# upload-artifact fails on the artifact server limitation explained above.
_RUN_LOOKUP_404 = (
    "[Python Tests/Python Security Checks]   \u2757  ::error::Not Found - "
    "https://docs.github.com/rest/actions/workflow-runs#get-a-workflow-run"
)
_SARIF_THEN_ARTIFACT_FAILURE = (
    "[Python Tests/Python Security Checks]   \U0001f6a7  ::warning::Failed to gather "
    "information for telemetry: Not Found - "
    "https://docs.github.com/rest/actions/workflow-runs#get-a-workflow-run. "
    "Will skip sending status report.\n"
    f"{_RUN_LOOKUP_404}\n"
    "[Python Tests/Python Security Checks]   \u274c  Failure - Main Upload Bandit SARIF\n"
    "[Python Tests/Python Security Checks]   \u2757  ::error::Failed to CreateArtifact: "
    "Failed to make request after 5 attempts: Unexpected end of JSON input\n"
    "[Python Tests/Python Security Checks]   \u274c  Failure - Main Upload Bandit results\n"
    "Error: Job 'Python Security Checks' failed"
)


def test_run_lookup_404_alone_is_an_act_limitation() -> None:
    assert w._act_limitation_hint(_RUN_LOOKUP_404) is not None


def test_sarif_404_followed_by_artifact_failure_downgrades() -> None:
    # The real run: before #6803 the 404 line was an unexplained annotation and
    # vetoed the downgrade, so the stage was a hard FAIL.
    assert w._act_limitation_hint(_SARIF_THEN_ARTIFACT_FAILURE) is not None


def test_run_lookup_404_downgrades_regardless_of_event() -> None:
    for event in (None, "push", "workflow_dispatch", "pull_request", "schedule"):
        assert w._act_limitation_hint(_SARIF_THEN_ARTIFACT_FAILURE, event) is not None


def test_run_lookup_404_warning_alone_does_not_match() -> None:
    # Negative: the telemetry ``::warning::`` carries the same text and is not
    # evidence that the run failed for this reason.
    text = (
        "[x]   ::warning::Failed to gather information for telemetry: Not Found - "
        "https://docs.github.com/rest/actions/workflow-runs#get-a-workflow-run. "
        "Will skip sending status report.\n::error::boom"
    )
    assert w._act_limitation_hint(text) is None


def test_404_from_another_endpoint_still_blocks() -> None:
    # Negative control: a 404 on any other REST endpoint is a real defect.
    text = "::error::Not Found - https://docs.github.com/rest/repos/repos#get-a-repository"
    assert w._act_limitation_hint(text) is None


def test_run_lookup_404_does_not_excuse_a_real_failure() -> None:
    # Edge: an unrelated annotation next to the 404 keeps blocking.
    combined = _SARIF_THEN_ARTIFACT_FAILURE + "\n[x]   ::error::bandit exited 1"
    assert w._act_limitation_hint(combined) is None


def test_act_full_sarif_run_lookup_404_warns(monkeypatch, tmp_path):
    # Integration: the full act stage downgrades to a passing WARN. This is the
    # #6803 symptom that blocked PR #6479.
    wf = _write_wf(tmp_path, "name: x\non: workflow_dispatch\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (1, _SARIF_THEN_ARTIFACT_FAILURE, ""),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is True
    assert "[WARN]" in res.detail


def test_act_full_other_404_still_fails(monkeypatch, tmp_path):
    wf = _write_wf(tmp_path, "name: x\non: workflow_dispatch\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            1,
            "::error::Not Found - https://docs.github.com/rest/repos/repos#get-a-repository",
            "",
        ),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is False


# ---------------------------------------------------------------------------
# No-repo-context limitation (gh API calls in act containers - issue #3981)
# ---------------------------------------------------------------------------

_NO_REPO_CONTEXT_LOG = (
    "[Workflow Coalescing Metrics/Collect Coalescing Metrics]   "
    "| Could not infer repository info. "
    "Please provide -Owner and -Repo parameters."
)


def test_no_repo_context_is_act_limitation() -> None:
    # Positive: the "could not infer" message downgrades the failure.
    hint = w._act_limitation_hint(_NO_REPO_CONTEXT_LOG)
    assert hint is not None
    assert "repository context" in hint


def test_no_repo_context_limitation_applies_across_events() -> None:
    # The repo-context gap is not event-scoped: act lacks it under every event.
    for event in (None, "push", "workflow_dispatch", "pull_request", "schedule"):
        hint = w._act_limitation_hint(_NO_REPO_CONTEXT_LOG, event)
        assert hint is not None, f"expected hint for event={event!r}"


def test_no_repo_context_limitation_does_not_excuse_genuine_error() -> None:
    # A genuine workflow error alongside the limitation keeps the stage red.
    combined = _NO_REPO_CONTEXT_LOG + "\n[Coalescing/Commit]   ::error::collect_metrics.py exited 2"
    assert w._act_limitation_hint(combined) is None


def test_act_full_no_repo_context_warns(monkeypatch, tmp_path) -> None:
    # Integration: the full act stage downgrades to a passing WARN instead of
    # blocking the push when the act container lacks repo context.
    wf = _write_wf(tmp_path, "name: x\non: workflow_dispatch\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            1,
            _NO_REPO_CONTEXT_LOG,
            "",
        ),
    )
    res = w._act_full_stage([wf.name], tmp_path)
    assert res.ok is True
    assert "[WARN]" in res.detail
    assert "repository context" in res.detail


# ---------------------------------------------------------------------------
# Cold action cache and the stage timeout (issue #3949)
# ---------------------------------------------------------------------------

_CLONE_LINE = (
    "*DRYRUN* [CodeQL Analysis/Analyze (actions)-1]   git clone "
    "'https://github.com/github/codeql-action' # ref=f205ea1c3313d32999d8d6a48b4f6530d4437b38"
)


def _hang_after(text: str) -> list[str]:
    """Command that writes ``text`` to stdout, flushes, then sleeps 30 seconds.

    The sleep only has to outlive the budget its caller passes to ``_run`` (2
    seconds today), so the child is still running when the kill lands.
    """
    script = f"import sys, time; sys.stdout.write({text!r}); sys.stdout.flush(); time.sleep(30)"
    return [sys.executable, "-c", script]


def test_dryrun_budget_covers_a_cold_action_cache() -> None:
    # act clones every referenced action before it can plan, so the dry run needs
    # the same budget as the full run. Measured on codeql-analysis.yml: 17s warm,
    # still cloning at 130s with 787M pulled on an empty --action-cache-path.
    # Equality, not >=: the module derives one constant from the other, and a
    # future edit that re-splits them into independent literals fails here in
    # both directions instead of only when the dry run is made smaller.
    assert w._ACT_DRYRUN_TIMEOUT == w._ACT_FULL_TIMEOUT


def test_run_keeps_partial_stdout_on_timeout() -> None:
    # Positive: the child's pre-kill output is the only evidence of what the run
    # was doing. Before the fix _run returned "" here and the cause was lost.
    rc, out, err = w._run(_hang_after(_CLONE_LINE + "\n"), timeout=2)

    assert rc == -1
    assert _CLONE_LINE in out
    assert "TimeoutExpired" in err


def test_run_returns_empty_output_when_timeout_child_wrote_nothing() -> None:
    # Edge: TimeoutExpired carries None for a stream the child never wrote to.
    # Decoding must yield "" rather than raising or leaking "None".
    rc, out, err = w._run([sys.executable, "-c", "import time; time.sleep(30)"], timeout=2)

    assert rc == -1
    assert out == ""
    assert err.startswith("TimeoutExpired: ")


def test_decode_partial_handles_bytes_str_and_none() -> None:
    # subprocess builds TimeoutExpired from the raw pipe buffers, so the partial
    # output arrives as bytes even though _run passes text=True.
    assert w._decode_partial(b"clone\n") == "clone\n"
    assert w._decode_partial("clone\n") == "clone\n"
    assert w._decode_partial(None) == ""
    assert w._decode_partial(b"\xff") == "�"


def test_timeout_hint_names_the_cold_cache_when_clones_are_present() -> None:
    # Positive: clone lines in the partial output identify the cache, not the
    # workflow, as the cause, and name the re-run as the remedy.
    combined = f"{_CLONE_LINE}\n{_CLONE_LINE}\nTimeoutExpired: timed out after 120 seconds"

    hint = w._stage_timeout_hint(combined)

    assert hint is not None
    assert "2 'git clone' line(s)" in hint
    assert "cold gh act action cache" in hint
    assert "Re-run" in hint


def test_timeout_hint_does_not_blame_the_cache_without_clone_activity() -> None:
    # Negative: a timeout with no clone traffic is a slow run. Claiming a cold
    # cache there would point the operator at the wrong suspect.
    combined = "[Build/Compile]   running tests\nTimeoutExpired: timed out after 600 seconds"

    hint = w._stage_timeout_hint(combined)

    assert hint is not None
    assert "cold gh act action cache is not the cause" in hint
    assert "git clone" not in hint


_SCOPE = "[Python Tests/pytest (split-2)]"
_CLONE_BURST = "\n".join(f"{_CLONE_LINE} # ref=v{n}" for n in range(30))


def _step_log(*lines: str) -> str:
    return "\n".join(lines)


def test_timeout_hint_names_the_running_step_not_the_cache() -> None:
    # Issue #6793: 30 clone lines from the first minute, then pytest running.
    # The old hint counted the clones and blamed a cold cache.
    combined = _step_log(
        _CLONE_BURST,
        f"{_SCOPE} \u2b50 Run Set up job",
        f"{_SCOPE}   \u2705  Success - Set up job",
        f"{_SCOPE} \u2b50 Run Main Run pytest",
        "TimeoutExpired: Command '['gh', 'act']' timed out after 600 seconds",
    )

    hint = w._stage_timeout_hint(combined)

    assert hint is not None
    assert "step 'Run pytest'" in hint
    assert _SCOPE in hint
    assert "still running when the 600s stage timeout fired" in hint
    assert "cold gh act action cache is not the cause" in hint
    assert "'git clone'" not in hint
    assert "Re-run" not in hint


def test_timeout_hint_names_the_step_and_elapsed_time_of_a_failed_step() -> None:
    # Issue #6793 evidence: ``Failure - Main Run pytest [9m30s]`` before the kill.
    combined = _step_log(
        _CLONE_BURST,
        f"{_SCOPE} \u2b50 Run Main Run pytest",
        f"{_SCOPE}   \u274c  Failure - Main Run pytest [9m30s]",
        "TimeoutExpired: Command '['gh', 'act']' timed out after 600 seconds",
    )

    hint = w._stage_timeout_hint(combined)

    assert hint is not None
    assert "step 'Run pytest'" in hint
    assert "failed after 9m30s" in hint
    assert "cold gh act action cache is not the cause" in hint


def test_timeout_hint_picks_the_last_unfinished_step() -> None:
    # Edge: finished steps are skipped; the step with no end line is the one cut.
    combined = _step_log(
        f"{_SCOPE} \u2b50 Run Main actions/checkout@abc",
        f"{_SCOPE}   \u2705  Success - Main actions/checkout@abc [5s]",
        f"{_SCOPE} \u2b50 Run Main Install dependencies",
        f"{_SCOPE}   \u2705  Success - Main Install dependencies [40s]",
        f"{_SCOPE} \u2b50 Run Main Run pytest",
        "TimeoutExpired: timed out after 600 seconds",
    )

    hint = w._stage_timeout_hint(combined)

    assert hint is not None
    assert "step 'Run pytest'" in hint
    assert "Install dependencies" not in hint


def test_timeout_hint_after_a_finished_step_says_so() -> None:
    # Edge: the kill landed between steps, so no step was cut mid-run.
    combined = _step_log(
        f"{_SCOPE} \u2b50 Run Main Install dependencies",
        f"{_SCOPE}   \u2705  Success - Main Install dependencies [40s]",
        "TimeoutExpired: timed out after 600 seconds",
    )

    hint = w._stage_timeout_hint(combined)

    assert hint is not None
    assert "step 'Install dependencies'" in hint
    assert "had finished in 40s" in hint
    assert "still running" not in hint


def test_timeout_hint_keeps_the_cold_cache_text_when_no_step_started() -> None:
    # Positive: clones plus setup-only lines (``Set up job``, ``Run Pre``) are
    # the real cold-cache shape. No ``Run Main`` line means setup was not over.
    combined = _step_log(
        _CLONE_BURST,
        f"{_SCOPE} \u2b50 Run Set up job",
        f"{_SCOPE} \u2b50 Run Pre Harden Runner",
        "TimeoutExpired: timed out after 600 seconds",
    )

    hint = w._stage_timeout_hint(combined)

    assert hint is not None
    assert "30 'git clone' line(s)" in hint
    assert "no job step had started" in hint
    assert "Re-run" in hint


def test_timeout_hint_ignores_run_main_text_that_is_not_an_act_step_line() -> None:
    # Negative: a test log that mentions the phrase must not count as a step.
    combined = _step_log(
        f"{_CLONE_LINE}",
        "some output: Run Main thing",
        "TimeoutExpired: timed out after 600 seconds",
    )

    hint = w._stage_timeout_hint(combined)

    assert hint is not None
    assert "1 'git clone' line(s)" in hint


def test_timeout_step_hint_is_none_before_any_step() -> None:
    assert w._timeout_step_hint("[x] \u2b50 Run Set up job\nTimeoutExpired") is None


def test_timeout_step_hint_omits_the_limit_when_the_marker_has_no_seconds() -> None:
    hint = w._timeout_step_hint(f"{_SCOPE} \u2b50 Run Main Run pytest\nTimeoutExpired")

    assert hint is not None
    assert "which was still running. " in hint
    assert " when the " not in hint


def test_timeout_step_hint_restarted_step_is_unfinished() -> None:
    # Edge: a step that failed, then ran again, is judged by its latest run.
    combined = _step_log(
        f"{_SCOPE} \u2b50 Run Main Run pytest",
        f"{_SCOPE}   \u274c  Failure - Main Run pytest [1s]",
        f"{_SCOPE} \u2b50 Run Main Run pytest",
    )

    hint = w._timeout_step_hint(combined)

    assert hint is not None
    assert "still running" in hint


def test_timeout_step_hint_skips_a_failed_step_the_job_moved_past() -> None:
    # Devin review on #6806: a job that continues after a failed step (always(),
    # continue-on-error) finished that step. The kill cut a later one.
    combined = _step_log(
        f"{_SCOPE} \u2b50 Run Main Lint",
        f"{_SCOPE}   \u274c  Failure - Main Lint [1s]",
        f"{_SCOPE} \u2b50 Run Main Cleanup",
        f"{_SCOPE}   \u2705  Success - Main Cleanup [2s]",
        "TimeoutExpired: timed out after 600 seconds",
    )

    hint = w._timeout_step_hint(combined)

    assert hint is not None
    assert "step 'Cleanup'" in hint
    assert "Lint" not in hint


def test_timeout_step_hint_names_a_later_running_step_over_an_earlier_failure() -> None:
    combined = _step_log(
        f"{_SCOPE} \u2b50 Run Main Lint",
        f"{_SCOPE}   \u274c  Failure - Main Lint [1s]",
        f"{_SCOPE} \u2b50 Run Main Run pytest",
    )

    hint = w._timeout_step_hint(combined)

    assert hint is not None
    assert "step 'Run pytest'" in hint
    assert "still running" in hint


def test_timeout_step_hint_judges_each_job_by_its_own_last_step() -> None:
    # Edge: parallel jobs interleave. A step that is last in its own job counts
    # even when another job started a step after it.
    other = "[Python Tests/pytest (split-4)]"
    combined = _step_log(
        f"{_SCOPE} \u2b50 Run Main Run pytest",
        f"{_SCOPE}   \u274c  Failure - Main Run pytest [9m30s]",
        f"{other} \u2b50 Run Main Install dependencies",
        f"{other}   \u2705  Success - Main Install dependencies [3s]",
    )

    hint = w._timeout_step_hint(combined)

    assert hint is not None
    assert "step 'Run pytest'" in hint
    assert "9m30s" in hint


def test_default_text_report_shows_the_timeout_step_after_a_chatty_step() -> None:
    # Devin review on #6806: the text report prints the first 40 detail lines.
    # 80 short lines from the step must not push the timeout cause out of view.
    combined = _step_log(
        f"{_SCOPE} \u2b50 Run Main Run tests",
        *("testing" for _ in range(80)),
        "TimeoutExpired: timed out after 600 seconds",
    )
    report = w.Report(1, [w.StageResult("gh act (full)", False, w._with_cause_hints(combined))])

    text = w._format_text(report)

    assert "step 'Run tests'" in text
    assert "stage timeout fired" in text


def test_timeout_step_hint_survives_the_detail_truncation() -> None:
    # The cap keeps the tail; the step lines sit in the dropped head.
    combined = (
        f"{_SCOPE} \u2b50 Run Main Run pytest\n"
        + ("noise\n" * 2000)
        + "TimeoutExpired: timed out after 600 seconds"
    )

    detail = w._with_cause_hints(combined)

    assert "step 'Run pytest'" in detail


def test_act_full_timeout_during_a_test_step_names_the_step(monkeypatch, tmp_path):
    # Integration: the #6793 symptom. The stage still blocks, and the operator
    # reads the step, not a cold-cache remedy.
    wf = _write_wf(tmp_path, "name: x\non: workflow_dispatch\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            -1,
            _step_log(_CLONE_BURST, f"{_SCOPE} \u2b50 Run Main Run pytest") + "\n",
            "TimeoutExpired: Command '['gh', 'act']' timed out after 600 seconds",
        ),
    )

    res = w._act_full_stage([wf.name], tmp_path)

    assert res.ok is False
    assert "step 'Run pytest'" in res.detail
    assert "Re-run" not in res.detail


def test_timeout_hint_is_absent_without_a_timeout() -> None:
    # Negative: an ordinary nonzero exit gets no timeout cause line, even when
    # the output happens to carry clone activity.
    assert w._stage_timeout_hint(f"{_CLONE_LINE}\n::error::step failed") is None


def test_timeout_hint_survives_the_detail_truncation() -> None:
    # Edge: the cap keeps the tail, so the clone lines at the head are cut.
    # Deriving the hint from the full text keeps the cold-cache cause visible.
    combined = _CLONE_LINE + ("\nnoise" * 2000) + "\nTimeoutExpired: timed out after 120 seconds"

    detail = w._with_cause_hints(combined)

    assert len(combined) > 4000
    assert _CLONE_LINE not in detail
    assert "cold gh act action cache" in detail


def test_failure_detail_keeps_the_failing_step_at_the_tail() -> None:
    # Issue #5886: act prints clone chatter first and the failing step last.
    # The detail must keep the failing step and name the omitted prefix.
    failing_step = "Failure - Main Install Python dependencies"
    combined = "git clone warning\n" + ("noise\n" * 2000) + failing_step

    detail = w._with_cause_hints(combined)

    assert detail.endswith(failing_step)
    assert "git clone warning" not in detail
    assert detail.startswith(f"[... {len(combined) - 4000} earlier chars omitted]")


_DUBIOUS_OWNERSHIP_LINE = (
    "[Pytest/Run mutation harnesses]   | scripts.testing.mutation_workspace_git."
    "MutationWorkspaceError: cannot find git worktree root from /w: fatal: detected "
    "dubious ownership in repository at '/w'"
)


def test_failure_detail_surfaces_the_first_exception_from_the_omitted_head() -> None:
    # Issue #6758: the harness runner's `0/9 passed` summary sat in the tail
    # and the exception that caused it sat in the dropped head.
    combined = (
        _DUBIOUS_OWNERSHIP_LINE
        + ("\nERROR mutation_harness_x.py" * 400)
        + "\n0/9 mutation harnesses passed"
    )

    detail = w._with_cause_hints(combined)

    assert len(combined) > 4000
    assert "0/9 mutation harnesses passed" in detail
    assert detail.count("dubious ownership") == 1
    assert "[first exception in the omitted output]" in detail
    assert "MutationWorkspaceError: cannot find git worktree root" in detail


def test_default_text_report_shows_the_omitted_exception() -> None:
    # The text report prints only the first 40 detail lines. A 4000-char tail of
    # short lines fills them, so the hint must sit near the top of the detail.
    combined = "ValueError: hidden root cause\n" + ("noise\n" * 2000) + "0/9 harnesses passed"
    report = w.Report(1, [w.StageResult("gh act (full)", False, w._with_cause_hints(combined))])

    text = w._format_text(report)

    assert "[first exception in the omitted output] ValueError: hidden root cause" in text


def test_failure_detail_reports_only_the_first_omitted_exception() -> None:
    # Edge: a second exception later in the dropped head is not repeated.
    combined = "ValueError: first\nTypeError: second\n" + ("noise\n" * 2000) + "0/9 passed"

    detail = w._with_cause_hints(combined)

    assert "ValueError: first" in detail
    assert "TypeError: second" not in detail


def test_failure_detail_ignores_an_exception_already_in_the_tail() -> None:
    # Negative: the tail is shown whole, so repeating it adds only noise.
    combined = ("noise\n" * 2000) + "ValueError: in the tail"

    detail = w._with_cause_hints(combined)

    assert "[first exception in the omitted output]" not in detail
    assert detail.endswith("ValueError: in the tail")


def test_failure_detail_ignores_a_bare_error_label_in_the_omitted_head() -> None:
    # Negative: act's own `Error: Job ... failed` label is not an exception name.
    combined = "Error: Job 'x' failed\n" + ("noise\n" * 2000) + "tail"

    assert "[first exception" not in w._with_cause_hints(combined)


_PARAMETRIZE_NODE_ID = (
    "tests/skills/skillforge/test_triage_skill_request_followup_6676.py::"
    "test_split_error_class_names[TypeError: Cannot read property-Type Error: Cannot read property]"
)


def test_failure_detail_ignores_a_pytest_node_id_whose_params_spell_an_exception() -> None:
    # Issue #6795: a passing test's parametrize id named TypeError and was shown
    # as the first exception, while the real cause was a stage timeout.
    combined = f"{_PARAMETRIZE_NODE_ID} PASSED\n" + ("noise\n" * 2000) + "TimeoutExpired"

    assert "[first exception" not in w._with_cause_hints(combined)


def test_failure_detail_skips_the_node_id_and_reports_the_real_traceback_line() -> None:
    combined = (
        f"[gw3] [ 42%] PASSED {_PARAMETRIZE_NODE_ID}\n"
        f"[Pytest/pytest (split-2)]   | {_PARAMETRIZE_NODE_ID} PASSED\n"
        "E   RuntimeError: the real failure\n" + ("noise\n" * 2000) + "0/9 passed"
    )

    detail = w._with_cause_hints(combined)

    assert "[first exception in the omitted output] E   RuntimeError: the real failure" in detail
    assert "Cannot read property" not in detail.split("\n")[1]


def test_failure_detail_reports_the_exception_of_a_pytest_short_summary_line() -> None:
    # Edge: a short-summary line pairs a node id with the real exception.
    combined = "FAILED tests/test_a.py::test_x[a b] - ValueError: boom\n" + ("noise\n" * 2000)

    detail = w._with_cause_hints(combined)

    assert "[first exception in the omitted output] ValueError: boom" in detail


def test_failure_detail_reports_a_short_summary_exception_behind_a_long_node_id() -> None:
    # Edge: a long id must not push the exception out of the capped excerpt.
    node_id = "tests/test_a.py::test_x[" + ("p" * 600) + "]"
    combined = f"[Pytest/x]   | ERROR {node_id} - OSError: disk full\n" + ("noise\n" * 2000)

    detail = w._with_cause_hints(combined)

    assert "[first exception in the omitted output] OSError: disk full" in detail


@pytest.mark.parametrize(
    "line",
    [
        "tests/test_a.py::test_x[TypeError: boom]",
        "tests/test_a.py::TestK::test_x[ValueError: a-b: c]",
        "tests/test_a.py::test_x[a] b TypeError: boom] PASSED",
        "PASSED tests/test_a.py::test_x[x] y: TypeError: z] ",
        "scripts/y.py::test_z[Exception: x] PASSED",
        "FAILED tests/test_a.py::test_x[TypeError: boom]",
        "FAILED tests/test_a.py::test_x[a - b]-TypeError: boom",
    ],
)
def test_omitted_exception_hint_ignores_a_node_id_line_without_a_summary_exception(line) -> None:
    assert w._omitted_exception_hint(f"{line}\nnoise") is None


def test_failure_detail_caps_a_long_omitted_exception_line() -> None:
    # Edge: a very long line must not push the real tail out of view.
    combined = "ValueError: " + ("x" * 5000) + "\n" + ("noise\n" * 2000) + "tail"

    hint_line = next(
        line
        for line in w._with_cause_hints(combined).splitlines()
        if line.startswith("[first exception")
    )

    assert len(hint_line) <= len("[first exception in the omitted output] ") + 400


def test_failure_detail_under_the_cap_is_unchanged() -> None:
    # Negative: short output passes through with no omission marker.
    assert w._with_cause_hints("::error::step failed") == "::error::step failed"


# Issue #5886, captured from `gh act pull_request -W
# .github/workflows/investigation-claim-backstop.yml` on an unmodified main.
_TOOLCACHE_PERMISSION_FAILURE = (
    "[Investigation Claim Backstop/Validate Investigation Claims]   | error: failed to "
    "remove file `/opt/hostedtoolcache/Python/3.14.5/x64/lib/python3.14/site-packages/"
    "packaging-26.2.dist-info/INSTALLER`: Permission denied (os error 13)\n"
    "[Investigation Claim Backstop/Validate Investigation Claims]   ❌  Failure - Main "
    "Install Python dependencies [3.587012548s]\n"
    "Error: Job 'Validate Investigation Claims' failed"
)


def test_toolcache_permission_failure_names_the_stale_volume() -> None:
    # Positive: the captured uv failure gets the cause and the one-line fix.
    hint = w._toolcache_permission_hint(_TOOLCACHE_PERMISSION_FAILURE)

    assert hint is not None
    assert "docker volume rm act-toolcache" in hint


def test_toolcache_hint_removes_only_exited_act_containers() -> None:
    # Edge: "volume is in use" blocks the volume rm. The hint names the
    # container cleanup, scoped to exited containers on that volume.
    hint = w._toolcache_permission_hint(_TOOLCACHE_PERMISSION_FAILURE)

    assert hint is not None
    assert "docker rm $(docker ps -aq --filter volume=act-toolcache --filter status=exited)" in hint


def test_permission_denied_outside_the_toolcache_gets_no_hint() -> None:
    # Negative: a workflow writing a path it does not own is a real defect.
    text = "error: failed to remove file `/etc/hosts`: Permission denied (os error 13)"

    assert w._toolcache_permission_hint(text) is None


def test_toolcache_permission_failure_is_not_downgraded() -> None:
    # Edge: the rest of the job never ran, so the gate must keep blocking.
    assert w._act_limitation_hint(_TOOLCACHE_PERMISSION_FAILURE, "pull_request") is None


def test_act_full_toolcache_failure_blocks_with_the_cause(monkeypatch, tmp_path) -> None:
    # Integration: chatter pushes the failing step past the cap, and the
    # detail still shows the step and the remedy.
    wf = _write_wf(tmp_path, "name: x\non: workflow_dispatch\njobs: {}\n")
    output = _CLONE_LINE + ("\n| Downloaded pkg" * 400) + "\n" + _TOOLCACHE_PERMISSION_FAILURE
    monkeypatch.setattr(w, "_run", lambda cmd, *, timeout, cwd=None, env=None: (1, output, ""))

    res = w._act_full_stage([wf.name], tmp_path)

    assert res.ok is False
    assert "Failure - Main Install Python dependencies" in res.detail
    assert "docker volume rm act-toolcache" in res.detail


def test_act_dryrun_timeout_fails_with_the_cause(monkeypatch, tmp_path) -> None:
    # Integration: the stage still blocks, but the operator now reads why.
    wf = _write_wf(tmp_path, "name: x\non: workflow_dispatch\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            -1,
            _CLONE_LINE + "\n",
            "TimeoutExpired: Command '['gh', 'act', '-n']' timed out after 120 seconds",
        ),
    )

    res = w._act_dryrun_stage([wf.name], tmp_path)

    assert res.ok is False
    assert "cold gh act action cache" in res.detail
    assert "1 'git clone' line(s)" in res.detail


def test_act_timeout_does_not_downgrade_on_a_limitation_signature(monkeypatch, tmp_path) -> None:
    # Regression guard for the partial-output change: a run killed mid-flight
    # never validated the workflow, so a limitation signature in what it managed
    # to emit must not turn the timeout into a passing WARN.
    wf = _write_wf(tmp_path, "name: x\non: workflow_dispatch\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            -1,
            "fatal: not a git repository\n" + _CLONE_LINE + "\n",
            "TimeoutExpired: Command '['gh', 'act', '-n']' timed out after 120 seconds",
        ),
    )

    res = w._act_dryrun_stage([wf.name], tmp_path)

    assert res.ok is False
    assert "[WARN]" not in res.detail


def test_actionlint_timeout_fails_with_the_cause(monkeypatch, tmp_path) -> None:
    # Sibling call site: actionlint routes through the same _run, so its timeout
    # detail gets the same cause line instead of a bare TimeoutExpired.
    wf = _write_wf(tmp_path, "name: x\non: workflow_dispatch\njobs: {}\n")
    monkeypatch.setattr(
        w,
        "_run",
        lambda cmd, *, timeout, cwd=None, env=None: (
            -1,
            "",
            "TimeoutExpired: Command '['actionlint']' timed out after 60 seconds",
        ),
    )

    res = w._actionlint_stage([wf.name], tmp_path)

    assert res.ok is False
    assert "killed by the stage timeout" in res.detail


# --- process-group teardown (#3948) --------------------------------------


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX-only")
def test_run_terminates_the_process_group_on_timeout() -> None:
    """On timeout, _run calls _terminate to kill the process group.

    Without _terminate, only the direct child is killed (proc.kill() path),
    and grandchildren such as the gh-act artifact server survive to hold ports
    (Issue #3948).  This mock-based test verifies the kill path fires.
    """
    killed_pids: list[int] = []
    original = w._terminate

    def recording(proc) -> None:
        killed_pids.append(proc.pid)
        original(proc)

    with mock.patch.object(w, "_terminate", side_effect=recording):
        rc, _out, _err = w._run([sys.executable, "-c", "import time; time.sleep(30)"], timeout=1)

    assert rc == -1  # timed out
    assert len(killed_pids) >= 1, "_terminate was never called on timeout"


def test_run_baseline_success_still_works() -> None:
    """Positive: a fast command succeeds and its output is captured."""
    rc, out, err = w._run([sys.executable, "-c", "print('ok')"], timeout=5)
    assert rc == 0
    assert "ok" in out
    assert err == ""


class _FakeChild:
    """Stand-in for a ``Popen`` whose pid and ``wait`` the test picks."""

    def __init__(self, pid: int, wait_raises: type[BaseException] | None = None) -> None:
        self.pid = pid
        self.killed = False
        self._wait_raises = wait_raises

    def wait(self, timeout: float | None = None) -> int:
        if self._wait_raises is not None:
            raise self._wait_raises
        return 0

    def kill(self) -> None:
        self.killed = True


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX-only")
def test_run_process_group_guard_does_not_signal_own_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_terminate must not signal the caller's own process group.

    start_new_session=True creates a new session so the child's PGID differs
    from ours. A child that still shares our group has no group of its own to
    signal, so it is killed alone; returning without a kill left the untimed
    ``communicate`` in ``_run`` waiting on a live child.
    """
    signals: list[int] = []
    monkeypatch.setattr(w.os, "killpg", lambda _pgid, sig: signals.append(sig))
    child = _FakeChild(pid=os.getpid())
    w._terminate(child)
    assert signals == []
    assert child.killed is True


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX-only")
@pytest.mark.parametrize("interrupt", [KeyboardInterrupt, SystemExit])
def test_terminate_sends_sigkill_when_the_grace_wait_is_interrupted(
    monkeypatch: pytest.MonkeyPatch, interrupt: type[BaseException]
) -> None:
    """The SIGTERM handler raises SystemExit mid-wait; SIGKILL must still follow."""
    signals: list[int] = []
    monkeypatch.setattr(w.os, "getpgid", lambda pid: 0 if pid == 0 else 4242)
    monkeypatch.setattr(w.os, "killpg", lambda _pgid, sig: signals.append(sig))
    with pytest.raises(interrupt):
        w._terminate(_FakeChild(pid=4242, wait_raises=interrupt))
    assert signals == [signal.SIGTERM, signal.SIGKILL]


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX-only")
def test_run_passes_start_new_session_to_popen() -> None:
    """Popen is called with start_new_session=True on POSIX (#3948 guard).

    If start_new_session=False, the child's PGID matches ours. _terminate
    then short-circuits (same group = us), and no group kill fires.
    """
    import subprocess as _subprocess

    popen_calls: list[dict] = []
    real_popen = _subprocess.Popen

    def recording_popen(*args, **kwargs):
        popen_calls.append({"start_new_session": kwargs.get("start_new_session")})
        return real_popen(*args, **kwargs)  # subprocess-encoding: strict-ok

    with mock.patch("run_workflow_local_test.subprocess.Popen", side_effect=recording_popen):
        w._run([sys.executable, "-c", "print('hi')"], timeout=5)

    assert popen_calls, "Popen was never called"
    assert popen_calls[0]["start_new_session"] is True, (
        f"start_new_session={popen_calls[0]['start_new_session']!r}; expected True"
    )


# --- Windows jobs are skipped under act (#6412) ---------------------------


def _write_runner_wf(tmp_path: Path, jobs: dict[str, object]) -> None:
    """Write ``WF`` under ``tmp_path`` with one job per ``jobs`` entry.

    The value is the job's ``runs-on``; a ``dict`` value is written as a
    mapping so group/labels forms can be exercised.
    """
    doc = {
        "name": "x",
        "on": "push",
        "jobs": {
            name: {"runs-on": runner, "steps": [{"run": f"echo {name}"}]}
            for name, runner in jobs.items()
        },
    }
    wf = tmp_path / WF
    wf.parent.mkdir(parents=True, exist_ok=True)
    wf.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")


def _record_calls(monkeypatch) -> list[list[str]]:
    calls: list[list[str]] = []

    def fake_run(cmd, *, timeout, cwd=None, env=None):
        calls.append(list(cmd))
        return 0, "", ""

    monkeypatch.setattr(w, "_run", fake_run)
    return calls


@pytest.mark.parametrize(
    ("runner", "expected"),
    [
        ("windows-latest", True),
        ("windows-2022", True),
        ("Windows-Latest", True),
        (["self-hosted", "windows"], True),
        ({"group": "g", "labels": "windows-latest"}, True),
        ({"group": "g", "labels": ["x64", "windows-2025"]}, True),
        ("ubuntu-latest", False),
        ("macos-14", False),
        (["self-hosted", "linux"], False),
        ({"group": "linux-pool"}, False),
        ("${{ matrix.os }}", False),
        (None, False),
        (42, False),
    ],
)
def test_windows_label_classifies_runner_forms(runner, expected):
    assert (w._windows_label(runner) is not None) is expected


def test_windows_label_returns_the_matching_label_lowercased():
    assert w._windows_label(["self-hosted", "Windows-2022"]) == "windows-2022"


def test_windows_jobs_returns_only_windows_jobs(tmp_path):
    _write_runner_wf(
        tmp_path, {"lint": "ubuntu-latest", "win": "windows-latest", "mac": "macos-14"}
    )
    assert w._windows_jobs(tmp_path / WF) == {"win": "windows-latest"}


@pytest.mark.parametrize("content", ["", "- a\n- b\n", "jobs: nope\n", "jobs: [a]\n", ": : :\n"])
def test_windows_jobs_tolerates_malformed_workflows(tmp_path, content):
    wf = tmp_path / WF
    wf.parent.mkdir(parents=True)
    wf.write_text(content, encoding="utf-8")
    assert w._windows_jobs(wf) == {}


def test_windows_jobs_missing_file_is_empty(tmp_path):
    assert w._windows_jobs(tmp_path / "absent.yml") == {}


def test_windows_jobs_ignores_non_mapping_job_bodies(tmp_path):
    wf = tmp_path / WF
    wf.parent.mkdir(parents=True)
    wf.write_text("jobs:\n  a: nope\n  b:\n    runs-on: windows-latest\n", encoding="utf-8")
    assert w._windows_jobs(wf) == {"b": "windows-latest"}


def test_act_full_stage_skips_windows_job_and_warns(monkeypatch, tmp_path):
    _write_runner_wf(
        tmp_path, {"lint": "ubuntu-latest", "win": "windows-latest", "docs": "ubuntu-22.04"}
    )
    calls = _record_calls(monkeypatch)

    res = w._act_full_stage([WF], tmp_path)

    assert res.ok is True
    assert calls == [
        ["gh", "act", "-j", "lint", "-W", WF],
        ["gh", "act", "-j", "docs", "-W", WF],
    ]
    assert res.detail == (
        f"[WARN] {WF} job win: skipped, runs-on windows-latest. act maps Windows "
        "runners to a Linux container, so the job cannot run locally. CI runs it."
    )


def test_act_dryrun_stage_skips_windows_job(monkeypatch, tmp_path):
    _write_runner_wf(tmp_path, {"lint": "ubuntu-latest", "win": "windows-latest"})
    calls = _record_calls(monkeypatch)

    res = w._act_dryrun_stage([WF], tmp_path)

    assert res.ok is True
    assert calls == [["gh", "act", "-n", "-j", "lint", "-W", WF]]
    assert "job win: skipped" in res.detail


def test_single_remaining_job_still_gets_a_job_filter(monkeypatch, tmp_path):
    """Dropping the windows job must not let act run the whole workflow again."""
    _write_runner_wf(tmp_path, {"lint": "ubuntu-latest", "win": "windows-latest"})
    calls = _record_calls(monkeypatch)

    w._act_full_stage([WF], tmp_path)

    assert len(calls) == 1
    assert calls[0][calls[0].index("-j") + 1] == "lint"


def test_windows_only_workflow_runs_no_act_and_passes(monkeypatch, tmp_path):
    _write_runner_wf(tmp_path, {"win": "windows-latest"})
    calls = _record_calls(monkeypatch)

    res = w._act_dryrun_stage([WF], tmp_path)

    assert calls == []
    assert res.ok is True
    assert "job win: skipped" in res.detail


def test_every_windows_job_gets_its_own_warning(monkeypatch, tmp_path):
    _write_runner_wf(tmp_path, {"a": "windows-latest", "b": "windows-2022", "c": "ubuntu-latest"})
    _record_calls(monkeypatch)

    res = w._act_full_stage([WF], tmp_path)

    warns = [line for line in res.detail.splitlines() if line.startswith("[WARN]")]
    assert len(warns) == 2
    assert "job a:" in warns[0]
    assert "job b:" in warns[1]


def test_workflow_without_windows_jobs_is_unchanged(monkeypatch, tmp_path):
    _write_runner_wf(tmp_path, {"only": "ubuntu-latest"})
    calls = _record_calls(monkeypatch)

    res = w._act_full_stage([WF], tmp_path)

    assert calls == [["gh", "act", "-W", WF]]
    assert res.ok is True
    assert res.detail == ""


def test_matrix_runner_expression_is_not_skipped(monkeypatch, tmp_path):
    _write_runner_wf(tmp_path, {"a": "${{ matrix.os }}", "b": "ubuntu-latest"})
    calls = _record_calls(monkeypatch)

    res = w._act_full_stage([WF], tmp_path)

    assert len(calls) == 2
    assert res.detail == ""


def test_windows_skip_does_not_hide_a_failing_linux_job(monkeypatch, tmp_path):
    _write_runner_wf(tmp_path, {"lint": "ubuntu-latest", "win": "windows-latest"})

    def fake_run(cmd, *, timeout, cwd=None, env=None):
        return 1, "", "lint exploded"

    monkeypatch.setattr(w, "_run", fake_run)
    res = w._act_full_stage([WF], tmp_path)

    assert res.ok is False
    assert "lint exploded" in res.detail


def _write_needs_wf(tmp_path: Path, jobs: dict[str, tuple[str, object]]) -> None:
    """Write ``WF`` where each job is ``(runs-on, needs)``; ``None`` omits ``needs``."""
    body: dict[str, object] = {}
    for name, (runner, needs) in jobs.items():
        job: dict[str, object] = {"runs-on": runner, "steps": [{"run": f"echo {name}"}]}
        if needs is not None:
            job["needs"] = needs
        body[name] = job
    wf = tmp_path / WF
    wf.parent.mkdir(parents=True, exist_ok=True)
    wf.write_text(
        yaml.safe_dump({"name": "x", "on": "push", "jobs": body}, sort_keys=False),
        encoding="utf-8",
    )


def _planned_targets(calls: list[list[str]]) -> list[str]:
    return [cmd[cmd.index("-j") + 1] for cmd in calls if "-j" in cmd]


def test_job_that_needs_a_windows_job_is_skipped_with_warning(monkeypatch, tmp_path):
    """act plans a job's ``needs`` transitively, so ``-j alert`` would rerun ``win``."""
    _write_needs_wf(
        tmp_path,
        {
            "lint": ("ubuntu-latest", None),
            "win": ("windows-latest", None),
            "alert": ("ubuntu-latest", ["lint", "win"]),
        },
    )
    calls = _record_calls(monkeypatch)

    res = w._act_dryrun_stage([WF], tmp_path)

    assert _planned_targets(calls) == ["lint"]
    assert f"[WARN] {WF} job alert: skipped, needs win" in res.detail
    assert res.ok is True


def test_string_needs_is_followed(monkeypatch, tmp_path):
    _write_needs_wf(
        tmp_path,
        {"win": ("windows-latest", None), "after": ("ubuntu-latest", "win")},
    )
    calls = _record_calls(monkeypatch)

    res = w._act_full_stage([WF], tmp_path)

    assert calls == []
    assert f"[WARN] {WF} job after: skipped, needs win" in res.detail


def test_dependents_are_skipped_transitively(monkeypatch, tmp_path):
    _write_needs_wf(
        tmp_path,
        {
            "lint": ("ubuntu-latest", None),
            "win": ("windows-latest", None),
            "mid": ("ubuntu-latest", ["win"]),
            "tail": ("ubuntu-latest", ["lint", "mid"]),
            "other": ("ubuntu-latest", ["lint"]),
        },
    )
    calls = _record_calls(monkeypatch)

    res = w._act_full_stage([WF], tmp_path)

    assert _planned_targets(calls) == ["lint", "other"]
    warns = [line for line in res.detail.splitlines() if line.startswith("[WARN]")]
    assert len(warns) == 3
    assert "job mid: skipped, needs win" in warns[1]
    assert "job tail: skipped, needs mid" in warns[2]


def test_job_needing_only_kept_jobs_still_runs(monkeypatch, tmp_path):
    _write_needs_wf(
        tmp_path,
        {
            "lint": ("ubuntu-latest", None),
            "win": ("windows-latest", None),
            "after": ("ubuntu-latest", ["lint"]),
        },
    )
    calls = _record_calls(monkeypatch)

    w._act_full_stage([WF], tmp_path)

    assert _planned_targets(calls) == ["lint", "after"]


def test_needs_of_unknown_or_malformed_shape_is_ignored(monkeypatch, tmp_path):
    _write_needs_wf(
        tmp_path,
        {
            "win": ("windows-latest", None),
            "a": ("ubuntu-latest", 5),
            "b": ("ubuntu-latest", ["ghost", 7]),
        },
    )
    calls = _record_calls(monkeypatch)

    w._act_full_stage([WF], tmp_path)

    assert _planned_targets(calls) == ["a", "b"]


def test_job_needs_normalizes_shapes():
    assert w._job_needs({"needs": "a"}) == ["a"]
    assert w._job_needs({"needs": ["a", 3, "b"]}) == ["a", "b"]
    assert w._job_needs({"needs": 3}) == []
    assert w._job_needs({}) == []
    assert w._job_needs("not a mapping") == []


def _transitive_needs(bodies: dict[str, object], job: str) -> set[str]:
    seen: set[str] = set()
    stack = list(w._job_needs(bodies.get(job)))
    while stack:
        dep = stack.pop()
        if dep not in seen:
            seen.add(dep)
            stack.extend(w._job_needs(bodies.get(dep)))
    return seen


def test_pytest_workflow_never_dry_runs_the_windows_pwsh_job(monkeypatch):
    """Regression for #6412: pytest.yml test-windows-pwsh ran tests past every timeout."""
    rel = ".github/workflows/pytest.yml"
    calls = _record_calls(monkeypatch)

    res = w._act_dryrun_stage([rel], REPO_ROOT)

    assert res.ok is True
    assert calls, "pytest.yml still has Linux jobs to dry-run"
    assert all("test-windows-pwsh" not in cmd for cmd in calls)
    assert "job test-windows-pwsh: skipped" in res.detail
    # act plans ``needs`` transitively, so no planned target may reach a Windows job.
    bodies = w._workflow_job_bodies(REPO_ROOT / rel)
    windows = set(w._windows_jobs(REPO_ROOT / rel))
    assert windows
    for target in _planned_targets(calls):
        assert not (_transitive_needs(bodies, target) & windows), target
    assert "job main-failure-alert: skipped, needs test-windows-pwsh" in res.detail


# --- Full-suite jobs are skipped in the full act stage (#6794) -------------

_SUITE_RUN = "uv run --frozen python scripts/ci/run_pytest_partition.py --partition split-1"


def _write_step_wf(tmp_path: Path, jobs: dict[str, dict[str, object]]) -> None:
    """Write ``WF`` with each job body as given; ``runs-on`` defaults to Linux."""
    doc = {
        "name": "x",
        "on": "push",
        "jobs": {
            name: {
                "runs-on": "ubuntu-latest",
                **body,
                "steps": body.get("steps", [{"run": "echo"}]),
            }
            for name, body in jobs.items()
        },
    }
    wf = tmp_path / WF
    wf.parent.mkdir(parents=True, exist_ok=True)
    wf.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")


def _suite_job() -> dict[str, object]:
    return {"steps": [{"uses": "actions/checkout"}, {"name": "Run pytest", "run": _SUITE_RUN}]}


def test_full_suite_jobs_finds_only_jobs_that_run_the_partition_runner(tmp_path):
    _write_step_wf(
        tmp_path,
        {
            "lint": {"steps": [{"run": "ruff check ."}]},
            "test": _suite_job(),
            "named": {"steps": [{"name": "run_pytest_partition.py is mentioned", "run": "echo"}]},
        },
    )
    assert w._full_suite_jobs(tmp_path / WF) == ["test"]


@pytest.mark.parametrize(
    ("run", "expected"),
    [
        (_SUITE_RUN, True),
        ("python scripts/ci/run_pytest_partition.py --partition x", True),
        ("python3.14 -u scripts/ci/run_pytest_partition.py", True),
        ("cd . && uv run python scripts/ci/run_pytest_partition.py\n", True),
        ("uv run --frozen --extra dev python scripts/ci/run_pytest_partition.py", True),
        ("FOO=1 python scripts/ci/run_pytest_partition.py", True),
        ("ruff check .\npython scripts/ci/run_pytest_partition.py", True),
        ("if true; then python scripts/ci/run_pytest_partition.py; fi", True),
        ("test -f scripts/ci/run_pytest_partition.py && ruff check .", False),
        ("uv run -q --frozen python scripts/ci/run_pytest_partition.py", True),
        ("uv run --python=3.14 python scripts/ci/run_pytest_partition.py", True),
        ("python \\\n  scripts/ci/run_pytest_partition.py --partition x", True),
        ("cat <<EOF > a.txt\npython scripts/ci/run_pytest_partition.py\nEOF\nruff check .", False),
        (
            "cat <<'EOF'\nx\nEOF\npython scripts/ci/run_pytest_partition.py",
            True,
        ),
        ("uv run echo python scripts/ci/run_pytest_partition.py", False),
        ("echo python scripts/ci/run_pytest_partition.py", False),
        ("printf python scripts/ci/run_pytest_partition.py", False),
        ("# python scripts/ci/run_pytest_partition.py\nruff check .", False),
        ("cat scripts/ci/run_pytest_partition.py", False),
        ("python scripts/ci/run_pytest_partition.py.bak", False),
        ("python scripts/ci/other.py", False),
    ],
)
def test_full_suite_detection_needs_an_interpreter_invocation(tmp_path, run, expected):
    _write_step_wf(tmp_path, {"a": {"steps": [{"run": run}]}})
    assert (w._full_suite_jobs(tmp_path / WF) == ["a"]) is expected


@pytest.mark.parametrize("content", ["", "jobs: [", "jobs: nope\n", "jobs:\n  a: nope\n"])
def test_full_suite_jobs_tolerates_malformed_workflows(tmp_path, content):
    wf = tmp_path / WF
    wf.parent.mkdir(parents=True, exist_ok=True)
    wf.write_text(content, encoding="utf-8")
    assert w._full_suite_jobs(wf) == []


def test_full_suite_jobs_ignores_steps_without_a_run_string(tmp_path):
    _write_step_wf(tmp_path, {"a": {"steps": [{"uses": "x"}, "text", {"run": 3}]}})
    assert w._full_suite_jobs(tmp_path / WF) == []


def test_full_suite_jobs_missing_file_is_empty(tmp_path):
    assert w._full_suite_jobs(tmp_path / "absent.yml") == []


def test_act_full_stage_skips_full_suite_job_and_warns(monkeypatch, tmp_path):
    _write_step_wf(tmp_path, {"lint": {}, "test": _suite_job(), "docs": {}})
    calls = _record_calls(monkeypatch)

    res = w._act_full_stage([WF], tmp_path)

    assert res.ok is True
    assert calls == [
        ["gh", "act", "-j", "lint", "-W", WF],
        ["gh", "act", "-j", "docs", "-W", WF],
    ]
    assert res.detail == (
        f"[WARN] {WF} job test: skipped, it runs the whole test suite "
        f"({w._FULL_SUITE_RUNNER}), which cannot finish inside the "
        f"{w._ACT_FULL_TIMEOUT}s act stage budget. CI runs it."
    )


def test_act_dryrun_stage_still_plans_the_full_suite_job(monkeypatch, tmp_path):
    _write_step_wf(tmp_path, {"lint": {}, "test": _suite_job()})
    calls = _record_calls(monkeypatch)

    res = w._act_dryrun_stage([WF], tmp_path)

    assert res.ok is True
    assert calls == [
        ["gh", "act", "-n", "-j", "lint", "-W", WF],
        ["gh", "act", "-n", "-j", "test", "-W", WF],
    ]
    assert res.detail == ""


def test_full_suite_skip_also_skips_jobs_that_need_it(monkeypatch, tmp_path):
    _write_step_wf(
        tmp_path,
        {"lint": {}, "test": _suite_job(), "coverage": {"needs": "test"}},
    )
    calls = _record_calls(monkeypatch)

    res = w._act_full_stage([WF], tmp_path)

    assert calls == [["gh", "act", "-j", "lint", "-W", WF]]
    assert "job test: skipped, it runs the whole test suite" in res.detail
    assert f"{WF} job coverage: skipped, needs test, which is skipped." in res.detail


def test_workflow_with_only_the_full_suite_job_runs_no_act_and_passes(monkeypatch, tmp_path):
    """A push that edits only the suite workflow must not hang on act (#6794)."""
    _write_step_wf(tmp_path, {"test": _suite_job()})
    calls = _record_calls(monkeypatch)

    res = w._act_full_stage([WF], tmp_path)

    assert res.ok is True
    assert calls == []
    assert "job test: skipped" in res.detail


def test_full_suite_skip_does_not_hide_a_failing_sibling_job(monkeypatch, tmp_path):
    _write_step_wf(tmp_path, {"lint": {}, "test": _suite_job()})
    monkeypatch.setattr(w, "_run", lambda cmd, *, timeout, cwd=None, env=None: (1, "", "boom"))

    res = w._act_full_stage([WF], tmp_path)

    assert res.ok is False
    assert "boom" in res.detail


def test_full_suite_and_windows_skips_both_warn(monkeypatch, tmp_path):
    _write_step_wf(
        tmp_path,
        {"lint": {}, "test": _suite_job(), "win": {"runs-on": "windows-latest"}},
    )
    calls = _record_calls(monkeypatch)

    res = w._act_full_stage([WF], tmp_path)

    assert calls == [["gh", "act", "-j", "lint", "-W", WF]]
    assert "job win: skipped, runs-on windows-latest" in res.detail
    assert "job test: skipped, it runs the whole test suite" in res.detail


def test_pytest_workflow_full_stage_never_runs_the_test_job(monkeypatch):
    """Regression for #6794: the full test job cannot finish in the stage budget."""
    rel = ".github/workflows/pytest.yml"
    calls = _record_calls(monkeypatch)
    # The checkout under test may be a linked worktree; the git mount is not under test.
    monkeypatch.setattr(w, "_worktree_git_mount", lambda repo_root: contextlib.nullcontext([]))

    res = w._act_full_stage([rel], REPO_ROOT)

    assert res.ok is True
    assert calls, "pytest.yml still has fast Linux jobs to run"
    assert ["-j", "test"] not in [cmd[2:4] for cmd in calls]
    assert "job test: skipped, it runs the whole test suite" in res.detail
    bodies = w._workflow_job_bodies(REPO_ROOT / rel)
    suite = set(w._full_suite_jobs(REPO_ROOT / rel))
    assert suite == {"test"}
    for target in _planned_targets(calls):
        assert not (_transitive_needs(bodies, target) & suite), target


def test_windows_jobs_is_empty_without_pyyaml(monkeypatch, tmp_path):
    """No YAML parser means no skip decision, so act sees every job."""
    _write_runner_wf(tmp_path, {"win": "windows-latest"})
    monkeypatch.setitem(sys.modules, "yaml", None)
    assert w._windows_jobs(tmp_path / WF) == {}


# ---------------------------------------------------------------------------
# SIGTERM forwarding and kill grace (issue #6412)
# ---------------------------------------------------------------------------

_POSIX_ONLY = pytest.mark.skipif(not hasattr(os, "killpg"), reason="process groups are POSIX-only")

_SIGTERM_CLEANUP_CHILD = """
import signal, sys, time
marker, ready = sys.argv[1], sys.argv[2]
def bye(*_):
    open(marker, "w").write("cleaned")
    sys.exit(0)
signal.signal(signal.SIGTERM, bye)
open(ready, "w").write("1")
time.sleep(60)
"""


@_POSIX_ONLY
def test_run_timeout_gives_the_child_time_to_clean_up_on_sigterm(tmp_path):
    # LOW-001: SIGKILL used to follow SIGTERM with no wait, so a cleanup handler
    # (the gh-act artifact server releasing its port) never ran.
    marker, ready = tmp_path / "marker", tmp_path / "ready"
    script = tmp_path / "child.py"
    script.write_text(_SIGTERM_CLEANUP_CHILD, encoding="utf-8")
    rc, _out, err = w._run([sys.executable, str(script), str(marker), str(ready)], timeout=4)
    assert ready.exists(), "child never installed its handler; raise the timeout"
    assert rc == -1
    assert "TimeoutExpired" in err
    assert marker.read_text(encoding="utf-8") == "cleaned"


@_POSIX_ONLY
def test_install_sigterm_handler_turns_sigterm_into_system_exit():
    # HIGH-001: the pre-PR gate stops this script with SIGTERM. The default
    # action ends it without running _run's cleanup, which orphans gh act.
    previous = signal.getsignal(signal.SIGTERM)
    try:
        restore = w._install_sigterm_handler()
        handler = signal.getsignal(signal.SIGTERM)
        assert callable(handler)
        with pytest.raises(SystemExit) as stopped:
            handler(signal.SIGTERM, None)
        assert stopped.value.code == 128 + signal.SIGTERM
        restore()
        assert signal.getsignal(signal.SIGTERM) == previous
    finally:
        signal.signal(signal.SIGTERM, previous)


def test_main_installs_the_sigterm_handler(monkeypatch, tmp_path):
    events: list[str] = []

    def install():
        events.append("install")
        return lambda: events.append("restore")

    monkeypatch.setattr(w, "_install_sigterm_handler", install)
    monkeypatch.setattr(
        w,
        "run_local_test",
        lambda files, repo_root, full: mock.Mock(exit_code=0, results=[]),
    )
    monkeypatch.setattr(w, "_format_text", lambda report: "")
    assert w.main(["--repo-root", str(tmp_path), "--no-full"]) == 0
    assert events == ["install", "restore"]


def test_main_restores_the_sigterm_handler_when_the_run_raises(monkeypatch, tmp_path):
    events: list[str] = []

    def install():
        events.append("install")
        return lambda: events.append("restore")

    monkeypatch.setattr(w, "_install_sigterm_handler", install)

    def boom(files, repo_root, full):
        raise SystemExit(143)

    monkeypatch.setattr(w, "run_local_test", boom)
    with pytest.raises(SystemExit):
        w.main(["--repo-root", str(tmp_path), "--no-full"])
    assert events == ["install", "restore"]


_SIGTERM_TAIL_CHILD = """
import signal, sys, time
ready = sys.argv[1]
def bye(*_):
    sys.stdout.write("tail-out\\n"); sys.stdout.flush()
    sys.stderr.write("tail-err\\n"); sys.stderr.flush()
    sys.exit(0)
signal.signal(signal.SIGTERM, bye)
sys.stdout.write("head-out\\n"); sys.stdout.flush()
sys.stderr.write("head-err\\n"); sys.stderr.flush()
open(ready, "w").write("1")
time.sleep(60)
"""


@_POSIX_ONLY
def test_run_timeout_keeps_output_written_during_the_grace_window(tmp_path):
    # The child writes during the SIGTERM grace window. The post-kill read holds
    # that tail plus the pre-timeout head. Preferring the TimeoutExpired snapshot
    # dropped the tail, and with it any git clone lines the cold-cache hint counts.
    ready = tmp_path / "ready"
    script = tmp_path / "child.py"
    script.write_text(_SIGTERM_TAIL_CHILD, encoding="utf-8")
    rc, out, err = w._run([sys.executable, str(script), str(ready)], timeout=4)
    assert ready.exists(), "child never installed its handler; raise the timeout"
    assert rc == -1
    assert "head-out" in out
    assert "tail-out" in out
    assert "head-err" in err
    assert "tail-err" in err
    assert err.startswith("TimeoutExpired: ")


@_POSIX_ONLY
def test_terminate_kills_the_child_when_the_group_lookup_fails(monkeypatch):
    # A failed os.getpgid used to return without any kill. _run then waited on
    # the live child with an untimed communicate, past the stage deadline.
    signals: list[int] = []

    def no_group(pid: int) -> int:
        if pid == 0:
            return os.getpgrp()
        raise ProcessLookupError(pid)

    monkeypatch.setattr(w.os, "getpgid", no_group)
    monkeypatch.setattr(w.os, "killpg", lambda _pgid, sig: signals.append(sig))
    child = _FakeChild(pid=4242)
    w._terminate(child)
    assert signals == []
    assert child.killed is True
