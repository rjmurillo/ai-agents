#!/usr/bin/env python3
"""Local-run gate for changed GitHub Actions workflows (ADR-006 module).

Policy (Issue tracked in PR): a changed file under ``.github/workflows/`` MUST
be exercised locally and pass before the push is allowed. The pre-push hook and
the pre-PR runner delegate here so the YAML stays out of shell logic and the
behavior is unit-tested.

Belt-and-suspenders, three ordered stages per the repository owner's decision.
Stages run in order and short-circuit on the first failure:

    1. actionlint            static analysis (syntax, action refs, exprs)
    2. gh act -n             dry-run: job graph, step wiring, resolvable uses
    3. gh act (full)         real execution in Docker

Why all three: actionlint catches what never reaches a runner; the dry-run
catches graph/wiring errors without spending minutes; the full run catches
logic that only fails at execution time (the class of defect that slipped
through static checks in PR #2120's CI runner).

Both act stages skip jobs whose ``runs-on`` is a ``windows-*`` runner, with a
``[WARN]`` per skipped job. act maps those labels to a Linux container, so the
job cannot be validated there, and ``pytest.yml``'s ``test-windows-pwsh`` ran
tests past every timeout in the chain (Issue #6412). CI runs those jobs.

The full act stage also skips a job that runs a partition of the whole test
suite (a step that runs ``scripts/ci/run_pytest_partition.py``), with a
``[WARN]``. ``pytest.yml``'s ``test`` job starts all of its legs at once and
measured 9m30s per leg on an idle machine, past ``_ACT_FULL_TIMEOUT`` (Issue
#6794). CI runs it. The dry run keeps checking that job's wiring.

Tool / environment gaps are reported, not silently skipped: a missing
actionlint, gh, gh act, or Docker daemon yields exit 3 (external) so the caller
can block with an actionable message. A documented bypass exists for workflows that
genuinely cannot run under act (secrets, ARM-only runners): set
``SKIP_WORKFLOW_LOCAL_TEST=true``; the bypass is logged, not hidden.

Tool gaps degrade instead of blocking where the developer may not be able to
provision the tool: when actionlint, ``gh``, the ``gh act`` extension, or the
Docker daemon is unavailable and ``CLAUDECODE`` or ``CODESPACES`` is set, the
gate returns exit 0 with ``degraded=True`` and a logged warning. Such a session
may not be able to install those tools, so blocking every workflow-touching push
there is friction, not safety. A truthy ``CI`` marker overrides both env
markers, so CI, where the tools are provisioned, keeps the hard exit 3. With
neither marker set the gap also stays exit 3, so the local-run requirement is
unchanged on a dev laptop. Issue #2548 item 3 introduced this degrade for the
``gh``/``gh act`` gap; Issue #3064 extended it to the actionlint and Docker gaps
so a session without those tools can still push a workflow edit.

That degrade reads env markers only, in :func:`_tool_gap_is_environmental`. It
is a different question from "am I inside a container", which
:func:`_is_remote_container` answers from ``CODESPACES``, an image-set marker,
and the filesystem. A container that sets neither env marker keeps the hard exit
3 like any other host, because a tool it can install is not an environment gap.
Issue #5479 has why the two questions stopped sharing one answer.

The full act stage pulls the runner image only when the container storage has
room for it. On 2026-12-29 a pull without this check took the free space of a
host from 50 GB to 16 GB. When the free space is short or unknown, a missing
image is exit 3 in every environment, and a present image runs without a new
pull.

CLI
---

::

    python3 scripts/validation/run_workflow_local_test.py --files .github/workflows/x.yml
    python3 scripts/validation/run_workflow_local_test.py --files x.yml --no-full
    python3 scripts/validation/run_workflow_local_test.py --files x.yml --format json

EXIT CODES (per ADR-035, exit-code contract in AGENTS.md)
---------------------------------------------------------

0 - all stages passed (or no workflow files, or bypassed)
1 - a stage ran and failed (block the push)
2 - configuration error (bad args, repo root absent)
3 - a required tool is unavailable (actionlint, gh, gh act, or Docker). Under
    ``CLAUDECODE`` or ``CODESPACES`` this gap degrades to exit 0
    (degraded=True) instead, because the tool may not be provisionable there;
    CI and a plain dev laptop keep the hard exit 3 (Issue #3064, #5479).
    Also 3, with no degrade: the runner image is missing and the container
    storage has too little free space for it, or its free space is unknown
4 - unrunnable locally: actionlint passed but every changed workflow
    references a secret absent from this environment, so act has nothing to
    supply (auth per ADR-035). Skipped the act run audibly; CI runs it with the
    real secrets (Issue #2841).
"""

from __future__ import annotations

import argparse
import contextlib
import importlib
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

_BYPASS_ENV = "SKIP_WORKFLOW_LOCAL_TEST"

# Truthy values for the bypass env. Matches the repo convention for boolean
# env flags (see REVIEW_MARKER_ENFORCED in scripts/validation/checks_coverage.py,
# which accepts "1" and "true").
_TRUTHY = {"1", "true"}

# Env markers that say the developer may not be able to provision ``gh act``.
# Observed on Claude web containers and the Claude Code CLI, which both set
# ``CLAUDECODE``, and on GitHub Codespaces. Where one is set a missing ``gh
# act`` is an environment gap, not a code defect, so the gate degrades to a
# logged warning instead of blocking the push (Issue #2548, item 3). The same
# gate keeps its hard failure in CI, where ``gh act`` is provisioned: the ``CI``
# marker (set to a truthy value by GitHub Actions) overrides these in
# :func:`_tool_gap_is_environmental`.
#
# This tuple is about tool provisioning only. It is NOT evidence of a container,
# and until Issue #5479 it was read as both: ``CLAUDECODE`` names the client,
# not the execution environment, and the Claude Code CLI sets it on a laptop, a
# workstation and a VM. Reading it as a container took the semgrep budget in
# ``git_hook_policy`` from 840s to 150s on a workstation, so a branch whose scan
# needs more than 150s could not be pushed from a Claude Code session while the
# same push succeeded from a plain terminal on the same machine. The container
# question now has its own answer in :func:`_is_remote_container`.
_TOOL_GAP_ENV_MARKERS = ("CLAUDECODE", "CODESPACES")
_CI_ENV = "CI"

# ``CODESPACES`` names a managed remote container, so it is a container signal
# as well as a tool-provisioning one. ``CLAUDECODE`` is not, which is the whole
# of Issue #5479.
#
# ``AI_AGENTS_REMOTE_CONTAINER`` is the marker an image sets for itself, which
# is what Issue #5479 asked for in place of borrowing the client's variable. It
# exists because the filesystem probe below is evidence, not a guarantee: a
# runtime that writes no marker file and runs under cgroup v2 (where
# ``/proc/1/cgroup`` is ``0::/`` and names nothing) leaves nothing to read. The
# Claude web container is the class ADR-104 rule 8 was measured against (679s
# push, reclaimed mid-hook) and its filesystem has not been measured here, so an
# image that needs the clamp declares itself instead of being inferred. Setting
# it is the whole install: `ENV AI_AGENTS_REMOTE_CONTAINER=1` in the image, or
# export it in the session's shell profile.
_REMOTE_CONTAINER_ENV_MARKERS = ("CODESPACES", "AI_AGENTS_REMOTE_CONTAINER")

# Files that exist only inside a container: Docker writes ``/.dockerenv`` and
# Podman writes ``/run/.containerenv``.
_CONTAINER_MARKER_FILES = ("/.dockerenv", "/run/.containerenv")
# Under cgroup v1 the init process's cgroup paths name the container runtime.
# cgroup v2 collapses them to ``0::/``, which is why the marker files above
# carry the common cases and this is a supplement rather than the primary test.
#
# ``/proc/self/mountinfo`` is deliberately not consulted, though it carries the
# same hints. On an Ubuntu 6.17 workstation with Docker installed and no
# container running it holds two matching lines, ``/run/docker/netns/default``
# and ``/var/lib/lxcfs``, so it reports a container on a machine that is not
# one. That is the same false positive this function exists to remove.
_CONTAINER_CGROUP_HINTS = ("docker", "containerd", "kubepods", "lxc", "podman")
_CONTAINER_CGROUP_FILE = "/proc/1/cgroup"

# Only GitHub Actions workflow files can run under ``gh act``. Custom actions
# under ``.github/actions/`` and any other path are filtered out before the act
# stages so a caller that over-collects (the pre-push hook globs changed files)
# does not hand a non-runnable path to ``gh act``.
_WORKFLOW_PREFIX = ".github/workflows/"
_WORKFLOW_SUFFIXES = (".yml", ".yaml")

# Per-stage timeouts (seconds). The full act run pulls images and executes
# composite actions, so it gets the largest budget.
#
# The dry run gets the same budget as the full run because ``act`` clones every
# referenced action into ``~/.cache/act`` before it can plan the graph, and that
# cache is keyed by action ref, not by workflow. Planning itself is cheap: on a
# warm cache ``gh act -n -W .github/workflows/codeql-analysis.yml`` returns rc=0
# in 17s. On an empty cache the same command was still cloning at 130s with 787M
# pulled and 8 ``git clone`` lines emitted, so the old 120s budget killed a
# correct workflow and reported a bare ``TimeoutExpired`` (Issue #3949). A
# Renovate digest bump re-cold-starts one action at a time, so this is not a
# once-per-machine cost.
_ACTIONLINT_TIMEOUT = 60
_ACT_FULL_TIMEOUT = 600
_ACT_DRYRUN_TIMEOUT = _ACT_FULL_TIMEOUT
_PYTEST_WORKFLOW = ".github/workflows/pytest.yml"

# actionlint shells out to shellcheck for ``run:`` scripts. The info and style
# tiers are advisory (SC2086 quoting advice, SC2129 grouped redirects) and are
# not defects in a given change; on a clean checkout they produced 100+ findings
# across untouched workflows and turned this gate red on baseline (Issue #2374).
# Raise the shellcheck severity floor to ``warning`` so only ``warning`` and
# ``error`` findings block. This keeps the gate consistent with
# ``scripts/validation/pre_pr.py:validate_workflow_yaml``, which applies the same
# floor; real bugs (SC2034 unused variable, SC2068 unquoted array) still fail.
_SHELLCHECK_SEVERITY = "--severity=warning"


def _shellcheck_env() -> dict[str, str]:
    """Child env that raises the shellcheck severity floor to ``warning``.

    Merges with the current ``SHELLCHECK_OPTS`` so an operator-set option (for
    example ``--exclude=SC1091``) is preserved alongside the severity floor.
    """
    env = dict(os.environ)
    existing = env.get("SHELLCHECK_OPTS", "").strip()
    env["SHELLCHECK_OPTS"] = (
        f"{existing} {_SHELLCHECK_SEVERITY}".strip() if existing else _SHELLCHECK_SEVERITY
    )
    return env


@dataclass
class StageResult:
    """Outcome of one stage for one (or all) workflow file(s)."""

    stage: str
    ok: bool
    detail: str = ""


@dataclass
class Report:
    """Aggregate result. ``exit_code`` follows the module contract."""

    exit_code: int
    stages: list[StageResult] = field(default_factory=list)
    bypassed: bool = False
    degraded: bool = False
    secret_skipped: bool = False
    note: str = ""


# --- Tool detection (mockable seams) -------------------------------------


def _have(tool: str) -> bool:
    return shutil.which(tool) is not None


def _docker_ready() -> bool:
    """True when a Docker daemon answers. ``gh act`` cannot run without it."""
    rc, _, _ = _run(["docker", "info"], timeout=20)
    return rc == 0


def _gh_act_available() -> bool:
    """True when the ``gh act`` extension is installed."""
    rc, _, _ = _run(["gh", "act", "--help"], timeout=20)
    return rc == 0


def _env_truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in _TRUTHY


def _has_container_filesystem_signal() -> bool:
    """True when the filesystem says this process is inside a container.

    Total and cheap: two ``stat`` calls and one small read, no subprocess, and
    no error escapes (``Path.exists`` already answers False rather than raising
    on an unreadable path). It runs once per clamped subprocess in
    ``git_hook_policy``, which is orders of magnitude cheaper than the spawn it
    bounds, so nothing here is cached and no invalidation problem exists. On a
    host without these paths (Windows, macOS) it returns False without raising.
    """
    if any(Path(marker).exists() for marker in _CONTAINER_MARKER_FILES):
        return True
    try:
        cgroups = Path(_CONTAINER_CGROUP_FILE).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    lowered = cgroups.lower()
    return any(hint in lowered for hint in _CONTAINER_CGROUP_HINTS)


def _is_remote_container() -> bool:
    """True when this process really is running inside a container.

    A truthy ``CI`` marker overrides every container signal: CI provisions the
    tools and a real hang there is a real failure, so it must keep failing the
    way CI expects. Outside CI the answer comes from ``CODESPACES``, from an
    image that declares itself with ``AI_AGENTS_REMOTE_CONTAINER``, or from the
    filesystem, never from a variable that names the client rather than the
    environment (Issue #5479).

    The filesystem probe is the fallback and not the guarantee: it reads real
    evidence, so it answers False on a runtime that writes no marker file and
    reports ``0::/`` under cgroup v2. An image whose reclamation bound must hold
    sets ``AI_AGENTS_REMOTE_CONTAINER`` rather than relying on being inferred.
    ``templates/hooks/session-start.sh`` is the setter for the Claude Code web
    container (Issue #5541). A new managed image adds its own setter.

    Callers use this to decide whether the environment can end the process out
    from under them: ``git_hook_policy._container_clamped`` and
    ``_arm_container_watchdog`` both bound work against container reclamation.
    A false positive there is a hard stop, not a warning, which is why this is
    the strict predicate and :func:`_tool_gap_is_environmental` is the loose one.
    """
    if _env_truthy(_CI_ENV):
        return False
    if any(_env_truthy(marker) for marker in _REMOTE_CONTAINER_ENV_MARKERS):
        return True
    return _has_container_filesystem_signal()


def _tool_gap_is_environmental() -> bool:
    """True where a missing local tool is the environment, not a code defect.

    Deliberately wider than :func:`_is_remote_container`. This one only decides
    whether a missing ``gh``, ``gh act``, ``actionlint`` or Docker daemon
    degrades to a warning instead of blocking the push (Issue #2548, item 3),
    and firing too widely costs a warning. The container predicate cuts
    subprocess budgets, and firing too widely there costs a push that cannot
    complete at all, so the two questions get two answers.
    """
    if _env_truthy(_CI_ENV):
        return False
    return any(_env_truthy(marker) for marker in _TOOL_GAP_ENV_MARKERS)


def _decode_partial(raw: bytes | str | None) -> str:
    """Decode the partial output carried on a ``TimeoutExpired``.

    ``subprocess`` builds the exception from the raw pipe buffers before the
    text-mode decoder runs, so the attributes arrive as ``bytes`` even when the
    call passed ``text=True``, and they are ``None`` when the child wrote
    nothing. Match the decoding ``_run`` asks ``subprocess.run`` for
    (``encoding="utf-8"``, ``errors="replace"``) so a timed-out run and a
    completed one read the same.
    """
    if raw is None:
        return ""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    return raw


# Seconds the process group gets between SIGTERM and SIGKILL, so gh act and the
# gh-act artifact server can release their ports (issue #6412).
_TERM_GRACE = 3.0


def _terminate(proc: subprocess.Popen[str]) -> None:
    """Stop ``proc`` and its process group: SIGTERM, a grace window, then SIGKILL.

    ``gh act`` runs in a session of its own, so this group holds gh and the
    gh-act artifact server. Where ``setsid`` did not fire (Windows, or a failed
    exec where the child reuses our PGID) there is no group to signal, so the
    direct child dies alone. SIGKILL still follows the window when the leader
    exits on SIGTERM, because the artifact server can outlive it.

    ``subprocess_runner._terminate`` holds the same sequence. This script runs
    standalone with only ``scripts/validation`` on ``sys.path``, so it cannot
    import the ``scripts`` package.
    """
    # mypy reads the sys.platform check, not the hasattr guard. Windows has no
    # os.getpgid, os.killpg or signal.SIGKILL.
    if sys.platform == "win32" or not hasattr(os, "killpg"):
        proc.kill()
        return
    try:
        pgid = os.getpgid(proc.pid)
    except OSError:
        # No group to look up. Kill the direct child, or the untimed communicate
        # in _run waits on it past the stage deadline. Popen.kill skips a
        # reaped child.
        proc.kill()
        return
    if pgid == os.getpgid(0):
        # No group of its own to signal. Kill the direct child, or the untimed
        # communicate in _run never returns. Popen.kill skips a reaped child.
        proc.kill()
        return
    _signal_group(pgid, signal.SIGTERM)
    try:
        proc.wait(timeout=_TERM_GRACE)
    except subprocess.TimeoutExpired:
        pass
    finally:
        # The SIGTERM handler raises SystemExit, which can end the wait early.
        # SIGKILL still goes out, or a gh act that ignores SIGTERM survives.
        _signal_group(pgid, signal.SIGKILL)


def _signal_group(pgid: int, sig: int) -> None:
    """Send ``sig`` to ``pgid``. A group that is already gone is ignored."""
    if sys.platform == "win32":
        return
    if type(pgid) is not int or pgid <= 1:
        return  # kill(-1, ...) ends every process the user owns (issue #7907)
    try:
        os.killpg(pgid, sig)
    except OSError:
        pass


def _install_sigterm_handler() -> Callable[[], None]:
    """Turn SIGTERM into ``SystemExit`` so :func:`_run` stops its own children.

    Returns a callable that puts the previous handler back, so a caller that
    embeds :func:`main` (the tests) does not keep the handler.

    The pre-PR gate stops this script with SIGTERM when its timeout fires. The
    default action ends the process at once, before :func:`_run` reaches its
    ``BaseException`` cleanup, so the ``gh act`` it started in a session of its
    own kept ports 34567 and 42427 bound (issue #6412). ``SystemExit`` unwinds
    through that cleanup instead.
    """

    def _stop(_signum: int, _frame: object) -> None:
        raise SystemExit(128 + signal.SIGTERM)

    previous = signal.signal(signal.SIGTERM, _stop)

    def restore() -> None:
        signal.signal(signal.SIGTERM, previous)

    return restore


def _run(
    cmd: list[str],
    *,
    timeout: int,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    """Run a command. Returns (exit_code, stdout, stderr); -1 on spawn error.

    When ``env`` is provided it replaces the child environment entirely, so a
    caller that only wants to add a variable should merge it with
    ``os.environ`` first.

    On timeout the whole process group is killed, not just the direct child.
    This matters for ``gh act``: the gh-act artifact server is a grandchild of
    gh, so a ``proc.kill()`` leaves it holding port 34567 and every later
    invocation fails with "address already in use" (Issue #3948).
    """
    _supports_pgroup = hasattr(os, "killpg")
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd) if cwd else None,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            errors="replace",
            start_new_session=_supports_pgroup,
        )
    except FileNotFoundError:
        return -1, "", f"command not found: {cmd[0]}"
    except OSError as exc:
        return -1, "", f"{type(exc).__name__}: {exc}"
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        # Kill the full process group so grandchildren (gh-act artifact server)
        # do not survive to hold ports open (Issue #3948).
        _terminate(proc)
        # Collect whatever the child had written before we killed it. The act
        # stage reads this to distinguish a cold-cache run from a slow one
        # (Issue #3949). The post-kill read holds the pre-timeout output plus
        # what the child wrote during the grace window, so it wins. The
        # TimeoutExpired snapshot is the fallback when that read is empty.
        stdout_raw, stderr_raw = proc.communicate()
        out = stdout_raw or _decode_partial(exc.stdout)
        err_head = f"{type(exc).__name__}: {exc}\n{stderr_raw or _decode_partial(exc.stderr)}"
        return -1, out, err_head.rstrip()
    except BaseException:
        _terminate(proc)
        proc.communicate()
        raise
    return proc.returncode, stdout, stderr


def _read_worktree_gitdir(repo_root: Path) -> str | None:
    """Return the absolute GIT_DIR for a LINKED worktree, else None.

    In a linked worktree ``<repo_root>/.git`` is a FILE containing
    ``gitdir: <path>`` that points at the per-worktree admin directory under
    the main checkout's ``.git/worktrees/<name>``. ``gh act`` runs with
    ``cwd=repo_root`` and cannot follow that pointer itself, so it fails to
    find the git metadata (#2344). Returns the resolved absolute gitdir, or
    None when ``.git`` is a normal directory or the pointer is unreadable.
    """
    git_path = repo_root / ".git"
    if not git_path.is_file():
        return None
    try:
        content = git_path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not content.startswith("gitdir:"):
        return None
    pointer = content.split(":", 1)[1].strip()
    if not pointer:
        return None
    gitdir = Path(pointer)
    if not gitdir.is_absolute():
        gitdir = (repo_root / gitdir).resolve()
    else:
        gitdir = gitdir.resolve()
    return str(gitdir)


def _unsupported_worktree_gitdir_error(repo_root: Path) -> str | None:
    git_path = repo_root / ".git"
    if not git_path.is_file():
        return None
    try:
        content = git_path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        return (
            f"linked git worktree marker is unreadable: {git_path} ({exc}). "
            f"Re-run from the main worktree or set {_BYPASS_ENV}=true to bypass (logged)."
        )
    if not content.startswith("gitdir:") or not content.split(":", 1)[1].strip():
        return (
            f"unsupported linked git worktree marker at {git_path}; expected "
            f"'gitdir: <path>'. Re-run from the main worktree or set {_BYPASS_ENV}=true "
            "to bypass (logged)."
        )
    gitdir = _read_worktree_gitdir(repo_root)
    if gitdir is None or not Path(gitdir).is_dir():
        return (
            f"linked git worktree gitdir is missing: {gitdir or '<unresolved>'}. "
            f"Re-run from the main worktree or set {_BYPASS_ENV}=true to bypass (logged)."
        )
    return None


def _worktree_common_dir(gitdir: Path) -> Path:
    """Return the common git dir a linked worktree's admin dir points at.

    ``<gitdir>/commondir`` holds a path, relative to ``gitdir``, to the main
    clone's ``.git``. Without that file the admin dir is its own common dir.
    """
    marker = gitdir / "commondir"
    try:
        pointer = marker.read_text(encoding="utf-8").strip()
    except OSError:
        return gitdir
    if not pointer:
        return gitdir
    return (gitdir / pointer).resolve()


_HOST_OBJECTS_MOUNT = "/host-git-objects"


def _is_special_file(path: Path) -> bool:
    """Return True for a socket or FIFO, which copytree cannot copy (for example fsmonitor)."""
    try:
        mode = path.lstat().st_mode
    except OSError:
        return False
    return stat.S_ISSOCK(mode) or stat.S_ISFIFO(mode)


def _copy_git_metadata(common: Path, gitdir: Path, dest: Path) -> None:
    """Copy the git metadata a linked worktree needs into ``dest``.

    Objects are not copied or linked: ``dest/objects`` starts empty and names
    the host object store, mounted read-only at ``_HOST_OBJECTS_MOUNT``, in
    ``objects/info/alternates``. A job reads history through the alternate and
    writes new objects only into the copy, so it cannot alter a host object
    (a hard link would share the inode, and its permissions, with the host).
    Hooks are left out. Everything else is copied, and only this worktree's
    admin dir is copied from ``worktrees/``. The copy is made world-writable
    because the act job user differs from the host user.
    """
    skip = {"objects", "worktrees", "hooks"}

    def ignore(directory: str, names: list[str]) -> list[str]:
        top = directory == str(common)
        return [n for n in names if (top and n in skip) or _is_special_file(Path(directory) / n)]

    shutil.copytree(common, dest, symlinks=True, ignore=ignore)
    (dest / "objects" / "info").mkdir(parents=True)
    (dest / "objects" / "info" / "alternates").write_text(
        f"{_HOST_OBJECTS_MOUNT}\n", encoding="utf-8"
    )
    shutil.copytree(gitdir, dest / "worktrees" / gitdir.name, symlinks=True)
    for root, dirs, files in os.walk(dest):
        for name in [*dirs, *files]:
            entry = Path(root) / name
            if not entry.is_symlink():
                entry.chmod(entry.stat().st_mode | 0o666 | (0o111 if entry.is_dir() else 0))
    dest.chmod(0o777)


def _is_windows() -> bool:
    return os.name == "nt"


class GitMountError(RuntimeError):
    """The linked worktree's git metadata cannot be mounted into the act container."""


class UntrustedGitDirError(GitMountError):
    """A linked worktree's git pointers lead outside the common git dir git reports."""


class GitCopyCleanupError(GitMountError):
    """The throwaway git dir copy could not be removed and is still on disk."""


def _make_tree_writable(root: Path) -> None:
    """Best-effort chmod so the host user can delete a tree git wrote into."""
    for current, dirs, files in os.walk(root):
        for name in [*dirs, *files]:
            entry = Path(current) / name
            if not entry.is_symlink():
                with contextlib.suppress(OSError):
                    entry.chmod(entry.stat().st_mode | 0o700)
    with contextlib.suppress(OSError):
        root.chmod(0o700)


_GITDIR_COPY_PREFIX = "act-gitdir-"
# The runner image act uses for the ubuntu labels in the repository ``.actrc``,
# conformance-tested in test_runner_image_is_the_only_act_ubuntu_image. The job runs
# as uid 1001 in that image, so the files it creates in the mounted copy belong
# to a user the host cannot delete (#6792). Root in the same image can.
ACT_RUNNER_IMAGE = "catthehacker/ubuntu:full-latest"
_CLEANUP_TIMEOUT = 120


_GB = 10**9
# The space one pull of ``ACT_RUNNER_IMAGE`` needs, in decimal GB. The amd64
# manifest listed 19.9 GB of compressed layers on 2026-12-30, and ``docker
# images`` showed 54.8 GB unpacked on 2026-12-29. The two add up: podman keeps
# the compressed layers until it commits the image. The headroom is a choice. It
# leaves room for the files that the jobs write.
_IMAGE_DOWNLOAD_BYTES = 20 * _GB
_IMAGE_UNPACKED_BYTES = 55 * _GB
_IMAGE_HEADROOM_BYTES = 5 * _GB
_IMAGE_SPACE_NEEDED = _IMAGE_DOWNLOAD_BYTES + _IMAGE_UNPACKED_BYTES + _IMAGE_HEADROOM_BYTES
# Podman stages the compressed layers here before it unpacks them.
_IMAGE_STAGING_NEEDED = _IMAGE_DOWNLOAD_BYTES + _IMAGE_HEADROOM_BYTES
# The ``--container-architecture`` in the repository ``.actrc``, conformance-tested
# in test_act_platform_is_the_actrc_architecture.
ACT_PLATFORM = "linux/amd64"


# Docker's containerd image store keeps image data here, and ``data-root`` does
# not move it: https://docs.docker.com/engine/daemon/#daemon-data-directory
CONTAINERD_ROOT = Path("/var/lib/containerd")
_CONTAINERD_STORE = ["driver-type", "io.containerd.snapshotter.v1"]


class _SpaceProblem(NamedTuple):
    """Why a pull of the runner image is unsafe, and what the developer can do."""

    cause: str
    remedy: str


class ImageSpaceError(RuntimeError):
    """The runner image is missing and there is no proven room to pull it."""

    def __init__(self, problem: _SpaceProblem) -> None:
        super().__init__(
            f"{problem.cause} No {ACT_PLATFORM} copy of the image was found, and the pull "
            f"was not started. {problem.remedy}, or set {_BYPASS_ENV}=true to skip the "
            "local run."
        )


def _image_storage_needs() -> dict[Path, int]:
    """Find the free bytes that one pull needs in each directory it fills.

    Each need stands alone, so two directories on one filesystem are not added
    up. The storage root always carries the whole need, also when podman stages
    the download, or containerd keeps the images, on another filesystem. That is
    stricter than the pull. A false stop has a bypass, and a full disk does not.

    Returns:
        The needed bytes for each directory.

    Raises:
        ValueError: the storage directory is unknown. A path that does not exist
            here belongs to a daemon in a VM or on another host. Its parent is on
            a different filesystem, so it is unknown, not approximated.
    """
    rc, out, _ = _run(["docker", "info", "--format", "{{json .}}"], timeout=20)
    if rc != 0:
        reason = f"'docker info' failed with exit code {rc}"
        raise ValueError(reason)
    try:
        info = json.loads(out)
    except ValueError as exc:
        reason = "'docker info' did not return JSON"
        raise ValueError(reason) from exc
    info = info if isinstance(info, dict) else {}
    # Podman's docker shim has ``store`` in place of ``DockerRootDir``.
    store = info.get("store")
    store = store if isinstance(store, dict) else {}
    root = info.get("DockerRootDir") or store.get("graphRoot")
    if not isinstance(root, str) or not root:
        reason = "'docker info' names no storage directory"
        raise ValueError(reason)
    if not Path(root).is_dir():
        reason = f"{root} is not a directory on this host"
        raise ValueError(reason)
    needs = {Path(root): _IMAGE_SPACE_NEEDED}
    status = info.get("DriverStatus")
    if isinstance(status, list) and _CONTAINERD_STORE in status and CONTAINERD_ROOT.is_dir():
        needs[CONTAINERD_ROOT] = _IMAGE_SPACE_NEEDED
    staging = store.get("imageCopyTmpDir")
    if isinstance(staging, str) and staging and Path(staging).is_dir():
        needs.setdefault(Path(staging), _IMAGE_STAGING_NEEDED)
    return needs


def _image_space_problem() -> _SpaceProblem | None:
    """Check whether each directory that a pull fills has room for it.

    Returns:
        Why a pull of the runner image is unsafe, or None when it has room.
    """
    problem = None
    try:
        for path, needed in _image_storage_needs().items():
            free = shutil.disk_usage(path).free
            if free < needed:
                problem = _SpaceProblem(
                    f"{path} has {free / _GB:.1f} GB free, and a pull of "
                    f"{ACT_RUNNER_IMAGE} needs {needed / _GB:.1f} GB there.",
                    "Free up space there",
                )
                break
    except (OSError, ValueError) as exc:
        problem = _SpaceProblem(
            f"cannot measure the free space of the container storage ({exc}), and a pull "
            f"of {ACT_RUNNER_IMAGE} needs {_IMAGE_SPACE_NEEDED / _GB:.1f} GB.",
            f"Run 'docker pull --platform {ACT_PLATFORM} {ACT_RUNNER_IMAGE}' yourself if "
            "you know that it fits",
        )
    return problem


def _runner_image_present() -> bool:
    """Look for a local image that act can use without a pull.

    act pulls again when the local image is for another platform.

    Returns:
        True when the image is here for the platform that act runs.
    """
    rc, out, _ = _run(
        ["docker", "image", "inspect", ACT_RUNNER_IMAGE, "--format", "{{.Os}}/{{.Architecture}}"],
        timeout=20,
    )
    return rc == 0 and out.strip() == ACT_PLATFORM


def _container_cleanup_command(root: Path) -> list[str]:
    """Return the docker command that empties ``root`` as root.

    ``--pull=never`` keeps a missing image from starting a pull in a
    cleanup path. ``find -delete`` removes the contents; the host user owns
    ``root`` itself and removes that last.
    """
    return [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--network",
        "none",
        "--user",
        "0",
        "-v",
        f"{root}:/cleanup",
        ACT_RUNNER_IMAGE,
        "find",
        "/cleanup",
        "-mindepth",
        "1",
        "-delete",
    ]


def _remove_copy_as_container_root(root: Path) -> bool:
    """Empty and remove ``root`` through a throwaway root container. True on success.

    Only a directory this module created is handed to a root process: the name
    must carry the copy prefix and ``root`` must not be a symlink.
    """
    if not root.name.startswith(_GITDIR_COPY_PREFIX) or root.is_symlink() or not root.is_dir():
        return False
    returncode, _, _ = _run(_container_cleanup_command(root), timeout=_CLEANUP_TIMEOUT)
    if returncode != 0:
        return False
    with contextlib.suppress(OSError):
        root.rmdir()
    return not root.exists()


def _remove_copy(root: Path) -> str | None:
    """Remove the temp copy, retrying once after making it writable.

    Files the act container user created in the copy resist the host user:
    chmod needs ownership, and deleting needs write access to a directory that
    user owns (#6792). After the retry fails with a permission error, a root
    container in the act runner image removes the copy. If that fails too, the
    message names the exact commands that do.

    Returns None on success, else a message naming the leftover path. Never
    raises: a traceback would hide the stage result.
    """
    for attempt in range(2):
        try:
            shutil.rmtree(root)
        except OSError as exc:
            if attempt == 0:
                _make_tree_writable(root)
                continue
            if isinstance(exc, PermissionError) and _remove_copy_as_container_root(root):
                return None
            command = shlex.join(_container_cleanup_command(root))
            return (
                f"could not remove the temporary git dir copy {root} ({exc}); it holds "
                "the repository config and stays on disk until you remove it. Files made "
                "by the act container user block the host user. Remove it with: "
                f"{command} && rmdir {shlex.quote(str(root))}"
            )
        return None
    return None  # pragma: no cover - the loop always returns


def _host_common_dir(repo_root: Path) -> Path | None:
    """Return the common git dir ``git rev-parse --git-common-dir`` reports, or None."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    rc, out, _err = _run(
        ["git", "rev-parse", "--git-common-dir"],
        timeout=30,
        cwd=repo_root,
        env=env,
    )
    line = out.strip()
    if rc != 0 or not line:
        return None
    # Older git prints a path relative to the working directory, and
    # --path-format=absolute needs git 2.31, so resolve against repo_root here.
    return (repo_root / line).resolve()


def _require_backlink(repo_root: Path, gitdir: Path) -> None:
    """Refuse a gitdir whose ``gitdir`` file does not point back at this worktree.

    git writes ``<gitdir>/gitdir`` when it creates the worktree. A pointer
    forged in the checkout's own ``.git`` file cannot also forge this file
    inside the main clone, so it catches a misdirected pointer. It does not
    stop someone who can write to both the checkout and the main clone.
    """
    try:
        back = (gitdir / "gitdir").read_text(encoding="utf-8").strip()
    except OSError:
        back = ""
    if not back or (gitdir / back).resolve() != (repo_root / ".git").resolve():
        raise UntrustedGitDirError(
            f"linked worktree admin dir {gitdir} does not point back at {repo_root / '.git'}; "
            "refusing to mount it into the act container."
        )


def _require_trusted_common_dir(repo_root: Path, common: Path) -> None:
    """Refuse to mount ``common`` unless it is the common git dir git reports for the host.

    git follows the same ``.git`` file and ``commondir`` pointer the checkout
    controls, so this catches a misdirected pointer (a ``.git`` file copied
    from another worktree), not a forged pair of files.
    """
    expected = _host_common_dir(repo_root)
    if expected is None or common.resolve() != expected:
        raise UntrustedGitDirError(
            f"linked worktree common git dir {common} does not match the one git "
            f"reports ({expected or 'unresolved'}); refusing to mount it into the act "
            f"container. Check the commondir file under {repo_root / '.git'}."
        )


def _require_mountable(path: Path, remedy: str) -> None:
    """Refuse a path that docker's ``-v src:dst`` syntax cannot carry."""
    if ":" in str(path):
        raise GitMountError(
            f"{path} contains ':' and cannot be bind-mounted into the act container; {remedy}."
        )


@contextlib.contextmanager
def _worktree_git_mount(repo_root: Path) -> Iterator[list[str]]:
    """Yield act args that give the job container a writable copy of a linked worktree's git dir.

    act copies the worktree into the job container, but the ``.git`` file
    there still names a gitdir under the main clone that does not exist in the
    container. ``git rev-parse`` then fails and steps such as the context
    output guard raise "Unable to determine repository root" (#6070). A normal
    checkout works because act copies its ``.git`` directory into the
    container, where a job may write freely. This mounts a throwaway copy of
    the common git dir at the same absolute path, so a linked worktree behaves
    the same and a job that runs ``git fetch`` never touches the host
    repository. The copy keeps the repo config, so remote URLs and credential
    helper settings are visible to the job; this is a local-only tool. Yields no
    args for a normal checkout, an unrecognised layout, or Windows, where the
    worktree's ``.git`` file names a drive path a Linux job container cannot
    resolve and the mount cannot change that.
    """
    gitdir_text = _read_worktree_gitdir(repo_root)
    if gitdir_text is None or _is_windows():
        yield []
        return
    gitdir = Path(gitdir_text)
    common = _worktree_common_dir(gitdir)
    if gitdir.parent != common / "worktrees":
        yield []
        return
    _require_backlink(repo_root, gitdir)
    _require_trusted_common_dir(repo_root, common)
    _require_mountable(common, "move the repository to a path without ':'")
    # mkdtemp creates the parent 0700; that, not the open modes on the copy,
    # keeps other host users out. Do not swap in a shared temp root.
    tmp = Path(tempfile.mkdtemp(prefix=_GITDIR_COPY_PREFIX))
    try:
        dest = tmp / "git"
        _require_mountable(dest, "set TMPDIR to a path without ':'")
        try:
            _copy_git_metadata(common, gitdir, dest)
        except (OSError, shutil.Error) as exc:
            raise GitMountError(f"could not copy the git metadata from {common}: {exc}") from exc
        mounts = [f"{dest}:{common}", f"{common / 'objects'}:{_HOST_OBJECTS_MOUNT}:ro"]
        yield ["--container-options", " ".join(f"-v {shlex.quote(m)}" for m in mounts)]
    finally:
        leftover = _remove_copy(tmp)
        if leftover is not None:
            print(f"WARNING: {leftover}", file=sys.stderr)
    # Reached only when the body did not raise, so a stage result is never masked.
    if leftover is not None:
        raise GitCopyCleanupError(leftover)


def _act_env(repo_root: Path) -> dict[str, str]:
    """Build the subprocess env for gh act, GIT_DIR-aware for linked worktrees."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"}
    }
    gitdir = _read_worktree_gitdir(repo_root)
    if gitdir is not None:
        env["GIT_DIR"] = gitdir
    return env


def _select_workflow_files(
    workflow_files: Sequence[str], repo_root: Path
) -> tuple[list[str], str | None]:
    """Resolve, contain, and filter the candidate files.

    Returns ``(files, error)``. ``files`` are repo-relative workflow paths safe
    to hand to ``actionlint`` and ``gh act``. ``error`` is non-None when a path
    escapes ``repo_root`` (CWE-22 path traversal); the caller maps that to a
    configuration error (exit 2).

    Containment uses ``Path.resolve()`` + ``is_relative_to`` rather than a
    string prefix check, so symlinks and ``..`` segments cannot smuggle a path
    outside the repository. Non-workflow paths (custom actions, unrelated YAML)
    are dropped silently because only ``.github/workflows`` files run under act.
    """
    root = repo_root.resolve()
    selected: list[str] = []
    for candidate in workflow_files:
        if not candidate:
            continue
        resolved = (root / candidate).resolve()
        if not resolved.is_relative_to(root):
            return [], f"path escapes repository root: {candidate}"
        rel = resolved.relative_to(root).as_posix()
        if rel.startswith(_WORKFLOW_PREFIX) and rel.endswith(_WORKFLOW_SUFFIXES):
            selected.append(rel)
    return selected, None


# --- Secret availability -------------------------------------------------

# GitHub secret references appear as ``${{ secrets.NAME }}`` in workflow YAML.
# act cannot supply a secret the developer does not have locally, so a changed
# workflow that references an absent secret cannot run under act. Forcing a
# manual bypass for that case is the friction this gate removes (Issue #2841).
# Names follow GitHub's rule: a letter or ``_`` followed by word characters.
# Match only inside ``${{ ... }}`` expressions: ``secrets.FOO`` in a comment or
# a plain string is not a real secret reference and must not block the run.
_EXPR_RE = re.compile(r"\$\{\{(.*?)\}\}", re.DOTALL)
_SECRET_REF_RE = re.compile(r"\bsecrets\.([A-Za-z_][A-Za-z0-9_]*)")

# act reads secrets from a repo-root ``.secrets`` file (dotenv ``KEY=VALUE``) by
# default, in addition to the process environment. A secret defined there is
# runnable locally, so it does not count as "missing".
_ACT_SECRET_FILE = ".secrets"
_ACT_BUILTIN_SECRETS = {"GITHUB_TOKEN"}
_SECRET_ENV_NAME = re.compile(
    r"(?:^|_)(?:TOKEN|SECRET|PASSWORD|PASSWD|PASSPHRASE|API_KEY|ACCESS_KEY|PRIVATE_KEY|"
    r"CREDENTIALS?|PAT|COOKIE|CONNECTION_STRING|DSN)(?:_|$)"
)


def _has_secret_value(value: str) -> bool:
    """Return true when a local secret value can supply act."""
    stripped = value.strip()
    if not stripped:
        return False
    if len(stripped) >= 2 and stripped[0] == stripped[-1] and stripped[0] in {"'", '"'}:
        return bool(stripped[1:-1].strip())
    return True


def _act_secret_file_entries(repo_root: Path) -> Iterator[tuple[str, str]]:
    """Read populated entries in the act default secret file.

    Parsed as dotenv: ``KEY=VALUE`` per line; ``#`` comments and blank lines are
    ignored. A missing or unreadable file yields an empty set (no secrets
    supplied from disk).
    """
    try:
        text = (repo_root / _ACT_SECRET_FILE).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        if key and _has_secret_value(value):
            yield key.upper(), value.strip()


def _act_secret_file_keys(repo_root: Path) -> set[str]:
    return {key for key, _ in _act_secret_file_entries(repo_root)}


def _referenced_secrets(path: Path) -> set[str]:
    """Secret names a workflow file references via ``${{ secrets.NAME }}``.

    An unreadable file yields an empty set. Fail-open here is safe: the act
    stages still run and fail closed, so a file we cannot read is treated as
    runnable rather than skipped.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return set()
    refs: set[str] = set()
    for expr in _EXPR_RE.findall(text):
        refs.update(name.upper() for name in _SECRET_REF_RE.findall(expr))
    return refs


def _missing_secrets(path: Path, available: set[str]) -> list[str]:
    """Secrets ``path`` references that are absent from ``available`` (sorted)."""
    return sorted(name for name in _referenced_secrets(path) if name not in available)


def _redact_capture(capture: tuple[str, str], repo_root: Path, files: Sequence[str]) -> str:
    """Mask local secret names and values alongside known credential shapes."""
    names = set(_ACT_BUILTIN_SECRETS)
    for file in files:
        names.update(_referenced_secrets(repo_root / file))

    values: set[str] = set()
    for name, value in os.environ.items():
        upper_name = name.upper()
        if upper_name in names or _SECRET_ENV_NAME.search(upper_name):
            names.add(upper_name)
            if value:
                values.add(value)
    for name, value in _act_secret_file_entries(repo_root):
        names.add(name)
        quoted = len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'"
        values.add(value[1:-1] if quoted else value)

    # A multiline mask in one stream must leave the other stream intact.
    stdout, stderr = (_redact_diagnostic(text, names, values) for text in capture)
    return "\n".join(stream.strip("\r\n") for stream in (stdout, stderr) if stream).strip()


def _redact_diagnostic(text: str, names: set[str], values: set[str]) -> str:
    # Imported here because every hook job imports this module to ask whether it runs
    # in a container, and the patterns of the redactor take 40 ms to compile.
    redactor = importlib.import_module("scripts.redact_secrets")
    redacted: str = redactor.redact_ci_sink(text, secret_values=values).text
    # The shared sink ignores short literals. Match these as tokens so a short
    # fixture or credential does not destroy unrelated words in the diagnostic.
    for value in sorted(values, key=len, reverse=True):
        if len(value) < 8:
            redacted = re.sub(rf"(?<!\w){re.escape(value)}(?!\w)", "***", redacted)
    return re.sub(
        r"\b[A-Za-z_][A-Za-z0-9_]*\b",
        lambda match: "***" if match[0].upper() in names else match[0],
        redacted,
    )


# --- Stages --------------------------------------------------------------


def _actionlint_stage(files: Sequence[str], repo_root: Path) -> StageResult:
    rc, out, err = _run(
        ["actionlint", *files],
        timeout=_ACTIONLINT_TIMEOUT,
        cwd=repo_root,
        env=_shellcheck_env(),
    )
    if rc == 0:
        return StageResult("actionlint", True)
    detail = _redact_capture((out, err), repo_root, files)
    return StageResult("actionlint", False, _with_cause_hints(detail))


# gh act defaults to the ``push`` event. A workflow with no ``push`` trigger
# (for example schedule-only or workflow_dispatch-only) then makes act error
# with "Could not find any stages to run", which used to fail this gate for a
# changed schedule-only workflow even though the workflow is valid
# (Issue #2374). Pick an event the workflow actually declares so act has
# a job graph to walk. Preference order keeps the common PR-style events first.
_ACT_EVENT_PREFERENCE = (
    "push",
    "pull_request",
    "workflow_dispatch",
    "schedule",
    "workflow_call",
)


def _workflow_events(wf_path: Path) -> list[str]:
    """Return the trigger event names declared in a workflow's ``on:`` block.

    Handles the three YAML shapes for ``on``: a scalar (``on: push``), a list
    (``on: [push, pull_request]``), and a map (``on:\\n  push:`` ...). The YAML
    1.1 boolean coercion of the bare key ``on`` to ``True`` is handled by
    checking both ``"on"`` and ``True`` keys. Returns an empty list when the
    file cannot be read or parsed, so the caller falls back to act's default.
    """
    try:
        import yaml
    except ImportError:
        return []
    try:
        data = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return []
    if not isinstance(data, dict):
        return []
    on = data.get("on", data.get(True))
    if isinstance(on, str):
        return [on]
    if isinstance(on, list):
        return [str(e) for e in on]
    if isinstance(on, dict):
        return [str(k) for k in on]
    return []


def _load_workflow(wf_path: Path) -> object:
    """Return a workflow's parsed YAML, or ``None`` when it cannot be loaded."""
    try:
        import yaml
    except ImportError:
        return None
    try:
        return yaml.safe_load(wf_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return None


def _workflow_job_bodies(wf_path: Path) -> dict[str, object]:
    """Return ``{job id: job body}`` in file order, or empty when unavailable."""
    data = _load_workflow(wf_path)
    jobs = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(jobs, dict):
        return {}
    return {name: body for name, body in jobs.items() if isinstance(name, str)}


def _windows_label(runs_on: object) -> str | None:
    """Return the first Windows runner label in a job's ``runs-on``, else None.

    ``runs-on`` is a string, a list of labels, or a mapping with ``group`` and
    ``labels``. A label counts when it starts with ``windows``, compared
    case-insensitively. An expression such as ``${{ matrix.os }}`` does not
    count: it cannot be resolved without evaluating the matrix, so that job
    keeps running instead of being skipped on a guess.
    """
    if isinstance(runs_on, dict):
        runs_on = runs_on.get("labels")
    if isinstance(runs_on, str):
        runs_on = [runs_on]
    if not isinstance(runs_on, list):
        return None
    for label in runs_on:
        if isinstance(label, str) and label.lower().startswith("windows"):
            return label.lower()
    return None


def _windows_jobs(wf_path: Path) -> dict[str, str]:
    """Return ``{job id: Windows runner label}`` for jobs that run on Windows.

    Empty when the file cannot be read or parsed, so a broken workflow falls
    through to act's own error instead of being silently skipped.
    """
    found: dict[str, str] = {}
    for name, body in _workflow_job_bodies(wf_path).items():
        label = _windows_label(body.get("runs-on")) if isinstance(body, dict) else None
        if label is not None:
            found[name] = label
    return found


# A job that runs this script runs one partition of the whole test suite.
_FULL_SUITE_RUNNER = "scripts/ci/run_pytest_partition.py"
# Matches an interpreter invoking the runner at a shell command position, not a
# command that only names its path (``test -f scripts/ci/run_pytest_partition.py``)
# or prints it (``echo python scripts/ci/run_pytest_partition.py``, a comment).
# ``uv run`` may carry options, each with at most one value, but never a command
# word such as ``echo`` between ``run`` and the interpreter.
_FULL_SUITE_INVOCATION = re.compile(
    r"(?:^|[;&|(])\s*(?:(?:then|do|else)\s+)?"
    r"(?:\w+=\S+\s+)*"
    r"(?:uv\s+run(?:\s+--?[\w-]+(?:=\S+|\s+[^\s-]\S*)?)*\s+)?"
    r"python3?(?:\.\d+)?\s+(?:-\S+\s+)*" + re.escape(_FULL_SUITE_RUNNER) + r"(?![^\s;&|)])",
    re.MULTILINE,
)
# A heredoc body is data for the command that reads it, not a command of its own.
_HEREDOC = re.compile(
    r"(<<-?[ \t]*(['\"]?)(\w+)\2[^\n]*)\n.*?^[ \t]*\3[ \t]*$", re.MULTILINE | re.DOTALL
)


def _invokes_full_suite_runner(script: str) -> bool:
    """Return True when a ``run:`` script runs the suite runner as a command."""
    commands = _HEREDOC.sub(r"\1", script).replace("\\\n", " ")
    return _FULL_SUITE_INVOCATION.search(commands) is not None


def _runs_full_suite(body: object) -> bool:
    """Return True when a job has a step that runs a whole-suite pytest partition."""
    steps = body.get("steps") if isinstance(body, dict) else None
    if not isinstance(steps, list):
        return False
    return any(
        isinstance(step, dict)
        and isinstance(step.get("run"), str)
        and _invokes_full_suite_runner(step["run"])
        for step in steps
    )


def _full_suite_jobs(wf_path: Path) -> list[str]:
    """Return the job ids that run a partition of the whole test suite.

    Empty when the file cannot be read or parsed, so a broken workflow falls
    through to act's own error instead of being silently skipped.
    """
    return [name for name, body in _workflow_job_bodies(wf_path).items() if _runs_full_suite(body)]


def _job_needs(body: object) -> list[str]:
    """Return the job ids in a job's ``needs``, accepting a string or a list."""
    needs = body.get("needs") if isinstance(body, dict) else None
    if isinstance(needs, str):
        return [needs]
    if isinstance(needs, list):
        return [need for need in needs if isinstance(need, str)]
    return []


def _skipped_dependents(bodies: dict[str, object], skipped: Iterable[str]) -> dict[str, str]:
    """Return ``{job id: skipped job it needs}`` for jobs that depend on a skipped job.

    act plans a selected job's ``needs`` transitively, so ``-j alert`` reruns a
    Windows job that ``alert`` needs. A dependent is therefore skipped too, and
    so is anything that needs a dependent. File order is kept.
    """
    blocked = set(skipped)
    found: dict[str, str] = {}
    grew = True
    while grew:
        grew = False
        for name, body in bodies.items():
            if name in blocked:
                continue
            hit = next((need for need in _job_needs(body) if need in blocked), None)
            if hit is not None:
                blocked.add(name)
                found[name] = hit
                grew = True
    return {name: found[name] for name in bodies if name in found}


# Jobs the full act stage skips, with the reason. plugin-cli-smoke.yml's smoke-result
# runs unless the run is cancelled, so under act it reports the path filter's missing-SHA
# failure as its own; its script is unit tested. A local pre-pr-gates run would pay again
# for the gates that ADR-135 moved out of the push. The dry run still checks the wiring.
_ACT_REPORTER_JOBS: dict[str, dict[str, str]] = {
    ".github/workflows/pytest.yml": {"pre-pr-gates": "ADR-135 moved its gates from push to CI."},
    ".github/workflows/plugin-cli-smoke.yml": {
        "smoke-result": (
            "it reports the results of jobs that act's synthetic pull_request "
            "payload fails (no base or head SHA), so it can only fail locally."
        ),
    },
}


def _act_job_filters(
    repo_root: Path, wf: str, warnings: list[str], *, full_stage: bool = False
) -> list[list[str]]:
    """Plan the ``-j`` filters for one workflow, skipping Windows jobs.

    act maps ``windows-*`` runners to a Linux container (see the "Vanilla
    Windows" limitation hint), so a Windows job cannot be validated locally and
    its steps outlast every timeout (#6412). A job that needs a skipped job is
    skipped too, because act would plan the skipped job again through ``needs``.
    Each skipped job adds a ``[WARN]``. A single-job workflow runs unfiltered,
    but once any job is skipped the rest must carry ``-j`` or act would run the
    skipped job again.

    ``full_stage`` also skips a job that runs a partition of the whole test
    suite (#6794). The full ``pytest.yml`` ``test`` job runs every partition at
    once and measured 9m30s per leg on an idle machine, past the stage budget.
    It also skips each job in ``_ACT_REPORTER_JOBS``. Only the full act stage sets it: the dry
    run starts no container, so it still checks the job's wiring. When
    ``full_stage`` is false the function also drops any job that a kept job
    needs, because act plans the needs of a selected job. It keeps every job when that leaves none.
    """
    wf_path = repo_root / wf
    bodies = _workflow_job_bodies(wf_path)
    skipped = _windows_jobs(wf_path)
    for job, label in skipped.items():
        warnings.append(
            f"[WARN] {wf} job {job}: skipped, runs-on {label}. act maps Windows "
            "runners to a Linux container, so the job cannot run locally. CI runs it."
        )
    if full_stage:
        for job, reason in _ACT_REPORTER_JOBS.get(wf, {}).items():
            if job in bodies and job not in skipped:
                skipped[job] = "reporter"
                warnings.append(f"[WARN] {wf} job {job}: skipped, {reason} CI runs it.")
        for job in _full_suite_jobs(wf_path):
            if job in skipped:
                continue
            skipped[job] = "full-suite"
            warnings.append(
                f"[WARN] {wf} job {job}: skipped, it runs the whole test suite "
                f"({_FULL_SUITE_RUNNER}), which cannot finish inside the "
                f"{_ACT_FULL_TIMEOUT}s act stage budget. CI runs it."
            )
    dependents = _skipped_dependents(bodies, skipped)
    for job, need in dependents.items():
        warnings.append(
            f"[WARN] {wf} job {job}: skipped, needs {need}, which is skipped. "
            "act would plan that job again through needs. CI runs it."
        )
    dropped = {*skipped, *dependents}
    if len(bodies) > 1 or dropped:
        kept = [job for job in bodies if job not in dropped]
        if not full_stage:
            # act plans the needs of a selected job, so a dry run of a job that
            # a kept job needs only repeats that plan. plugin-cli-smoke.yml
            # measured 567s for ten filters, past the 300s pre-PR budget: each
            # filter planned the two shared jobs again and no leg body, because
            # a leg is gated on outputs the dry run does not produce. The full
            # stage keeps every filter: its limitation checks read per-job output.
            needed = {need for job in kept for need in _job_needs(bodies[job])}
            kept = [job for job in kept if job not in needed] or kept
        return [["-j", job] for job in kept]
    return [[]]


def _pytest_matrix_entries(data: object) -> list[object]:
    """Return the test job's explicit matrix entries."""
    if not isinstance(data, dict):
        return []
    jobs = data.get("jobs")
    if not isinstance(jobs, dict):
        return []
    test_job = jobs.get("test")
    if not isinstance(test_job, dict):
        return []
    strategy = test_job.get("strategy")
    if not isinstance(strategy, dict):
        return []
    matrix = strategy.get("matrix")
    if not isinstance(matrix, dict):
        return []
    includes = matrix.get("include")
    return includes if isinstance(includes, list) else []


def _local_pytest_commands(
    files: Sequence[str], repo_root: Path
) -> tuple[list[tuple[list[str], dict[str, str]]], str]:
    try:
        import yaml
    except ImportError:
        return [], "PyYAML is required for the local fallback"

    commands: list[tuple[list[str], dict[str, str]]] = []
    for rel in files:
        try:
            data = yaml.safe_load((repo_root / rel).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            return [], f"{rel}: {type(exc).__name__}: {exc}"
        for index, entry in enumerate(_pytest_matrix_entries(data)):
            partition = entry.get("partition") if isinstance(entry, dict) else None
            if not isinstance(partition, str) or not partition.strip():
                continue
            command = [
                "uv",
                "run",
                "--frozen",
                "python",
                "scripts/ci/run_pytest_partition.py",
                "--partition",
                partition,
                "--cov",
                "--cov-report=",
                f"--junitxml=pytest-{index}.xml",
            ]
            commands.append(
                (
                    command,
                    {
                        "COVERAGE_FILE": f".coverage.{index}",
                        "PYTEST_NON_TMP_ROOT": f"pytest-{index}",
                    },
                )
            )
    return commands, ""


def _local_pytest_stage(files: Sequence[str], repo_root: Path) -> StageResult:
    """Run pytest matrix entries directly when already inside act."""
    stage = "gh act (local-fallback)"
    commands, error = _local_pytest_commands(files, repo_root)
    if error:
        return StageResult(stage, False, error)

    if not commands:
        return StageResult(stage, False, "no test matrix partitions found")

    env = dict(os.environ)
    env.pop("ACT", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    plugin_root = str(repo_root / ".claude")
    env["COPILOT_PLUGIN_ROOT"] = plugin_root
    env["CLAUDE_PLUGIN_ROOT"] = plugin_root
    with tempfile.TemporaryDirectory(prefix="ai-agents-pytest-") as temp_root:
        output_root = Path(temp_root)
        for command, partition_env in commands:
            # merge_group forces the selection runner to run the whole partition,
            # so local workflow validation exercises the full matrix rather than
            # an import-graph subset of it.
            command_env = env | {
                "COVERAGE_FILE": str(output_root / partition_env["COVERAGE_FILE"]),
                "PYTEST_NON_TMP_ROOT": str(output_root / partition_env["PYTEST_NON_TMP_ROOT"]),
                "GITHUB_EVENT_NAME": "merge_group",
            }
            for position, token in enumerate(command):
                if token.startswith("--junitxml="):
                    relative = token.removeprefix("--junitxml=")
                    command[position] = f"--junitxml={output_root / relative}"
                    break
            returncode, stdout, stderr = _run(
                command,
                timeout=_ACT_FULL_TIMEOUT,
                cwd=repo_root,
                env=command_env,
            )
            if returncode != 0:
                detail = _redact_capture((stdout, stderr), repo_root, files)
                return StageResult(stage, False, _with_cause_hints(detail))
    return StageResult(stage, True)


def _select_act_event(wf_path: Path) -> str | None:
    """Choose an event for ``gh act -n`` based on the workflow's triggers.

    Returns None when ``push`` is declared (act's default needs no override) or
    when no events can be read (let act use its default and report its own
    error). Otherwise returns the highest-preference declared event so act has
    a runnable job graph.
    """
    events = _workflow_events(wf_path)
    if not events or "push" in events:
        return None
    for candidate in _ACT_EVENT_PREFERENCE:
        if candidate in events:
            return candidate
    return events[0]


# Emitted by git (and surfaced through act) when a command runs in a tree with
# no reachable .git. The act container mounts the workflow file but not the host
# .git directory, so git-calling actions such as dorny/paths-filter abort with
# this exact prefix. See issue #2719.
_GIT_REPO_MISSING_PATTERN = "fatal: not a git repository"
# dorny/paths-filter shells out to git through @actions/exec, which annotates a
# nonzero exit as ``::error::The process '<argv0>' failed with exit code N``.
# In the act container the repository arrives through ``docker cp`` without a
# usable .git, so that git call exits 128 and the annotation is the act-only
# limitation one layer up from _GIT_REPO_MISSING_PATTERN.
#
# ``<argv0>`` is not stable across releases of the action. It emitted
# ``git rev-parse --abbrev-ref HEAD`` when this rule was written and emits the
# resolved executable path ``/usr/bin/git`` at digest 61f87a10 (measured
# 2026-08-10 against an unmodified main, so the stale literal blocked every push
# that touched a workflow using the action). Match either shape, still pinned to
# a git executable and to exit code 128, so a genuine action failure with a
# different exit code keeps blocking.
_ACT_GIT_PROCESS_ANNOTATION = re.compile(
    r"::error::The process '(?:[^']*/)?git(?: [^']*)?' failed with exit code 128"
)

# dorny/paths-filter resolves its comparison base from the event payload. On a
# real push or pull_request run GitHub always populates
# ``repository.default_branch``, so this branch is unreachable in CI. act builds
# a synthetic payload that omits it, and the action aborts with this exact text.
# Seen only when the act container CAN reach a .git (otherwise the action fails
# earlier with _GIT_REPO_MISSING_PATTERN instead), which is why a linked
# worktree hits the other pattern and a normal checkout hits this one. See
# issue #3331.
_ACT_PATHS_FILTER_BASE_PATTERN = re.compile(
    r"requires 'base' input to be configured or 'repository\.default_branch' "
    r"to be set in the event payload"
)

# Canonical source, ``.github/workflows/pytest.yml``, quoted verbatim:
#
#   line 23:  name: Python Tests
#   line 200: name: Check whole-tree count ratchets (blocking)
#   line 223: BASE_REF: ${{ github.base_ref || github.event.repository.default_branch }}
#   line 243: - name: Fetch the base ref
#   line 244: run: git fetch origin "$BASE_REF"
#   job test-result: name: Run Python Tests
#   job test-result: - name: Require test, coverage, and repository guard success
#
# act's synthetic push payload resolves ``BASE_REF`` to ``master``, which this
# repository's remote does not have, so ``Fetch the base ref`` fails before any
# ratchet runs. GitHub populates the real default branch, so CI never fetches
# ``master``. ``Run Python Tests`` lists the count-ratchet job in ``needs`` and
# runs on a failed dependency, so its ``Require ...`` step fails as a
# consequence. A drift test, ``test_the_act_rule_names_match_pytest_yml``, reads
# the workflow and fails when any quoted name changes.
#
# Pinned three ways so a real defect still blocks. The two act lines must carry
# this job's label, the same label on both, and be adjacent: act prefixes a
# step's own output with ``| `` after the label, so output a step echoes cannot
# take the place of the ``Failure`` line act writes itself. And every
# ``Failure - Main`` line in the log must name one of the two steps above, so
# another failing step or job keeps blocking. A contributor who edits this job
# can still print the first line and fail the step; the unexplained ``::error::``
# check and CI remain the backstop for that, as for every rule here.
_ACT_BASE_REF_JOB_LABEL = r"\[Python Tests/Check whole-tree count ratchets \(blocking\)\]"
_ACT_BASE_REF_FETCH_PATTERN = re.compile(
    rf"^[ \t]*(?P<job>{_ACT_BASE_REF_JOB_LABEL})[ \t]+\| "
    r"fatal: couldn't find remote ref master[ \t]*\n"
    r"[ \t]*(?P=job)[ \t]+\S+[ \t]+Failure - Main Fetch the base ref\b",
    re.MULTILINE,
)
_ACT_MAIN_FAILURE_MARKER = "Failure - Main "
_ACT_BASE_REF_FAILURE_LINES = (
    "Failure - Main Fetch the base ref",
    "Failure - Main Require test, coverage, and repository guard success",
)


def _is_act_base_ref_fetch_limitation(text: str) -> bool:
    """True when the master base-ref fetch, and what follows from it, are the only failures."""
    if not _ACT_BASE_REF_FETCH_PATTERN.search(text):
        return False
    failures = [line for line in text.splitlines() if _ACT_MAIN_FAILURE_MARKER in line]
    return all(any(name in line for name in _ACT_BASE_REF_FAILURE_LINES) for line in failures)


# duplicate-code.yml hits the same synthetic ``master`` default branch: its
# BASE_REF falls back to github.event.repository.default_branch, and
# check_duplicate_code.py exits 3 when git cannot name a fork point with
# origin/master. Pinned the same three ways as the rule above: this job's
# label, adjacency of the step's own ``| ERROR`` line and act's ``Failure``
# line, and no other ``Failure - Main`` line anywhere in the log.
_ACT_DUPLICATE_BASE_JOB_LABEL = r"\[Duplicate Code Detection/Python duplication ratchet\]"
_ACT_DUPLICATE_BASE_STEP = "Check Python duplication against the baseline"
_ACT_DUPLICATE_BASE_PATTERN = re.compile(
    rf"^[ \t]*(?P<job>{_ACT_DUPLICATE_BASE_JOB_LABEL})[ \t]+\| "
    r"ERROR: git cannot name a fork point with 'origin/master'[ \t]*\n"
    rf"[ \t]*(?P=job)[ \t]+\S+[ \t]+Failure - Main {_ACT_DUPLICATE_BASE_STEP}\b",
    re.MULTILINE,
)


def _is_act_duplicate_base_limitation(text: str) -> bool:
    """True when the duplicate gate's master fork-point failure is the only failure."""
    if not _ACT_DUPLICATE_BASE_PATTERN.search(text):
        return False
    failures = [line for line in text.splitlines() if _ACT_MAIN_FAILURE_MARKER in line]
    expected = f"{_ACT_MAIN_FAILURE_MARKER}{_ACT_DUPLICATE_BASE_STEP}"
    return all(expected in line for line in failures)


# plugin-cli-smoke.yml checks its gate scripts out of
# github.event.pull_request.base.sha, falling back to github.sha, in every job,
# and its "Smoke path filter" job passes the payload's base and head SHAs to
# cli_smoke_paths.py. act's synthetic pull_request payload carries neither SHA.
# Two failures follow, and only one shows per job:
#   1. The checkout falls back to github.sha. A commit that is not on the
#      remote yet (every pre-push run) cannot be fetched, and git exits 128
#      after ``fatal: remote error: upload-pack: not our ref <40 hex>``. That
#      fatal line is the evidence: a nonexistent explicit ref fails with
#      ``couldn't find remote ref`` instead, and keeps blocking. git prints the
#      same line for any unknown 40-hex SHA, so a test pins what the workflow
#      can feed it: every trusted checkout takes the base.sha expression with a
#      github.sha fallback and sets no ``repository:``. The one checkout that
#      names another repository (hermes-agent, a literal 40-hex ref) is not in
#      _ACT_SMOKE_CHECKOUT_STEPS, so its failure always blocks.
#   2. With a pushed commit the checkout works, and cli_smoke_paths.py exits 2
#      with "--base and --head are required for pull_request".
# GitHub populates both SHAs, so CI never hits either. The hook skipped this
# workflow while it referenced provider secrets; it runs under act since the
# Claude and Copilot smoke legs that read them were deleted (2026-11-25).
#
# Pinned like the rules above: a job of this workflow, the two act lines
# adjacent and carrying the same label, and every ``Failure - Main`` line in the
# log naming one of the four steps, so another failing step or job keeps
# blocking. A checkout failure also needs its own job's ``not our ref`` fatal
# line, and any other ``fatal:`` line from this workflow blocks. The matrix legs
# put the OS in the job label, and act pads every label to the widest job in the
# run, hence the bracket class and the optional padding before ``]``.
# Residual gap, as for every rule here: a step that exits nonzero without a
# ``Failure - Main`` line or an ``::error::`` annotation is invisible to the check.
_ACT_SMOKE_WORKFLOW_LABEL = r"\[Plugin CLI Smoke/[^\]]+\]"
_ACT_SMOKE_CHECKOUT_STEPS = (
    "Checkout the path filter from the base commit",
    "Checkout trusted scripts from the base commit",
    "Checkout reporter script from the base commit",
)
_ACT_SMOKE_DECIDE_STEP = "Decide whether the smoke must run"
_ACT_SMOKE_GIT_ANNOTATION = r"::error::The process '(?:[^']*/)?git' failed with exit code 128[ \t]*"
_ACT_SMOKE_CHECKOUT_ALTERNATION = "|".join(re.escape(step) for step in _ACT_SMOKE_CHECKOUT_STEPS)
_ACT_SMOKE_GIT_ANNOTATION_LINE = re.compile(
    rf"^[ \t]*(?P<label>{_ACT_SMOKE_WORKFLOW_LABEL})[ \t]+\S+[ \t]+{_ACT_SMOKE_GIT_ANNOTATION}$"
)
_ACT_SMOKE_DECIDE_ERROR_LINE = re.compile(
    rf"^[ \t]*(?P<label>{_ACT_SMOKE_WORKFLOW_LABEL})[ \t]+\| "
    r"cli_smoke_paths\.py: error: --base and --head are required for pull_request[ \t]*$"
)
_ACT_SMOKE_FATAL_LINE = re.compile(
    rf"^[ \t]*(?P<label>{_ACT_SMOKE_WORKFLOW_LABEL})[ \t]+\| fatal: "
)
_ACT_SMOKE_UNKNOWN_SHA_LINE = re.compile(
    rf"^[ \t]*(?P<label>{_ACT_SMOKE_WORKFLOW_LABEL})[ \t]+\| fatal: remote error: "
    r"upload-pack: not our ref [0-9a-f]{40}[ \t]*$"
)
_ACT_SMOKE_PAYLOAD_PATTERN = re.compile(
    rf"^[ \t]*(?P<job>{_ACT_SMOKE_WORKFLOW_LABEL})[ \t]+\S+[ \t]+{_ACT_SMOKE_GIT_ANNOTATION}\n"
    rf"[ \t]*(?P=job)[ \t]+\S+[ \t]+Failure - Main (?:{_ACT_SMOKE_CHECKOUT_ALTERNATION})\b"
    r"|"
    r"^[ \t]*(?P<filter>\[Plugin CLI Smoke/Smoke path filter[ \t]*\])[ \t]+\| "
    r"cli_smoke_paths\.py: error: --base and --head are required for pull_request[ \t]*\n"
    rf"[ \t]*(?P=filter)[ \t]+\S+[ \t]+Failure - Main {_ACT_SMOKE_DECIDE_STEP}\b",
    re.MULTILINE,
)


_ACT_SMOKE_FAILURE_LINE = re.compile(
    rf"^[ \t]*(?P<label>{_ACT_SMOKE_WORKFLOW_LABEL})[ \t]+\S+[ \t]+"
    r"Failure - Main (?P<step>.+?) \[(?:[0-9.]+(?:ns|us|\u00b5s|ms|s|m|h))+\][ \t]*$"
)


def _smoke_job_name(label: str) -> str:
    """Job name inside ``[Plugin CLI Smoke/<job>]``, without act's width padding.

    ``label`` may carry leading whitespace from the log line it was cut from.
    """
    return label.strip().strip("[]").split("/", 1)[1].strip()


def _act_smoke_payload_jobs(text: str) -> dict[str, set[str]] | None:
    """Failing step names per smoke job when the payload gap explains every failure.

    None when the gap does not explain the log. A checkout failure needs the
    unknown-SHA fatal line of its own job, so a checkout that failed for another
    reason (a nonexistent explicit ref, an auth error) keeps blocking. The path
    filter failure needs its own job's ``--base and --head are required`` error.
    """
    if not _ACT_SMOKE_PAYLOAD_PATTERN.search(text):
        return None
    allowed_steps = {*_ACT_SMOKE_CHECKOUT_STEPS, _ACT_SMOKE_DECIDE_STEP}
    # Split on \n only, as the line regexes do: str.splitlines() also breaks on
    # U+2028 and U+0085, which a step could print to forge a labelled line.
    lines = re.split(r"\r?\n", text)
    unknown_sha_jobs: set[str] = set()
    decide_error_jobs: set[str] = set()
    for line in lines:
        if _ACT_SMOKE_FATAL_LINE.match(line) is not None:
            unknown_sha = _ACT_SMOKE_UNKNOWN_SHA_LINE.match(line)
            if unknown_sha is None:
                return None
            unknown_sha_jobs.add(_smoke_job_name(unknown_sha.group("label")))
        decide_error = _ACT_SMOKE_DECIDE_ERROR_LINE.match(line)
        if decide_error is not None:
            decide_error_jobs.add(_smoke_job_name(decide_error.group("label")))
    explained: dict[str, set[str]] = {}
    for line in lines:
        if _ACT_MAIN_FAILURE_MARKER not in line:
            continue
        failure = _ACT_SMOKE_FAILURE_LINE.match(line)
        if failure is None or failure.group("step") not in allowed_steps:
            return None
        job = _smoke_job_name(failure.group("label"))
        step = failure.group("step")
        evidence = decide_error_jobs if step == _ACT_SMOKE_DECIDE_STEP else unknown_sha_jobs
        if job not in evidence:
            return None
        explained.setdefault(job, set()).add(step)
    return explained


def _is_act_smoke_payload_limitation(text: str) -> bool:
    """True when the smoke workflow's act-payload failures are the only failures."""
    return _act_smoke_payload_jobs(text) is not None


def _act_smoke_checkout_failures(text: str) -> set[str]:
    """Smoke jobs whose base-commit checkout the payload gap explains."""
    jobs = _act_smoke_payload_jobs(text) or {}
    return {job for job, steps in jobs.items() if steps & set(_ACT_SMOKE_CHECKOUT_STEPS)}


def _is_act_smoke_checkout_annotation(line: str, jobs: set[str]) -> bool:
    """True for a git 128 annotation of a job whose checkout failure is explained."""
    match = _ACT_SMOKE_GIT_ANNOTATION_LINE.match(line.rstrip())
    return match is not None and _smoke_job_name(match.group("label")) in jobs


# act stages a cached action into the container at /var/run/act/actions/<ref>/
# and copies it with `docker cp`. Recent dockerd rejects that destination with
# "path escapes from parent" before the action's own code runs, so the step
# fails on transport, not on anything the workflow does. Reproduced on an
# unmodified main against .github/workflows/validate-plugin-version-bump.yml,
# so it is independent of any branch. GitHub does not stage actions this way.
_ACT_ACTION_CACHE_COPY_PATTERN = re.compile(
    r"failed to copy content to container: Error response from daemon: "
    r"statat .*?/?var/run/act/actions/.*?: path escapes from parent"
)

_ACT_PR_CONTEXT_MISSING_PATTERN = re.compile(
    r"Cannot read properties of undefined \(reading "
    r"'(?:number|head|base|title|body|labels|draft|merged|user|html_url|state|id"
    r"|assignee|assignees|requested_reviewers|milestone)'\)"
)

# The pull_request context is also consumed indirectly: workflows map
# github.event.pull_request.* into step ``env:`` vars (PR_NUMBER, PR_TITLE) that
# feed validation scripts. act leaves those vars empty on a local run, so the
# scripts fail with their own signatures rather than the JS "Cannot read
# properties of undefined" form above. These are the same act-only limitation,
# event-scoped to pull_request:
#   * PR_TITLE empty  -> parse_pr_standards.py prints "PR_TITLE environment
#     variable is required".
#   * PR_NUMBER empty -> pr_description.py's int("") raises "invalid literal for
#     int() with base 10: ''".
# Under a real pull_request run both env vars are populated, so neither signature
# can arise in CI; downgrading them for pull_request events is safe. See #3265.
_ACT_PR_CONTEXT_EMPTY_ENV_PATTERN = re.compile(
    r"PR_TITLE environment variable is required"
    r"|invalid literal for int\(\) with base 10: ''"
    r"|argument --[A-Za-z0-9-]+: invalid int value: ''"
)

# The issues event has the same gap. act builds a synthetic payload with no
# issue object, so a step env var mapped from github.event.issue.number is
# empty and an argparse int flag fails with its own text. GitHub always
# populates the issue on issues.opened, so the signature cannot arise in CI.
# Event-scoped to issues; a non-empty bad value is a real defect and still blocks.
_ACT_ISSUE_CONTEXT_EMPTY_ENV_PATTERN = re.compile(r"argument --issue: invalid int value: ''")

# run_with_retry.py wraps a called script and translates its exit code into an
# ADR-035 annotation. That annotation is derived, not a cause: when the wrapped
# script failed for an attributed act limitation, the wrapper annotation
# describes the same limitation one layer up. Attributing it unconditionally
# would excuse every genuine configuration error, so it is only excused for a
# run that already carries an attributed limitation.
_ACT_WRAPPER_ANNOTATION_PATTERN = re.compile(r"::error::Configuration error \(ADR-035 exit 2\)")

_ACT_SERVER_PORT_BIND_PATTERN = re.compile(r"listen tcp [0-9.]+:\d+: bind: address already in use")

# act embeds its own artifact server, which lags the protobuf schema the current
# actions/upload-artifact client sends. act rejects the body ("unknown field
# mime_type"), the client reads the rejection as malformed JSON, retries, and
# aborts. GitHub's real artifact service accepts the field, so this is
# unreachable in CI.
#
# Anchored on the retry-exhaustion suffix, not on the artifact verb: that suffix
# comes from the @actions/artifact transport retry helper and is emitted only
# when the HTTP conversation itself fails. Artifact *defects* carry different
# text ("No files were found with the provided path", "artifact name is not
# valid") and keep blocking, which is the point of scoping it this way. See
# issue #3690.
_ACT_ARTIFACT_SERVICE_PATTERN = re.compile(
    r"Failed to \w+: Failed to make request after \d+ attempts:"
)

# github/codeql-action/upload-sarif reads its own workflow run through the REST
# API (``get-a-workflow-run``) before it uploads. act runs a synthetic run id
# that GitHub does not know, so the call returns 404 and the action aborts with
# this annotation. In CI the run exists and the step passes. Anchored on the
# ``::error::`` form and the endpoint URL: the same text as a ``::warning::``
# telemetry note does not attribute a failure, and a 404 from any other endpoint
# is a real defect that keeps blocking. See issue #6803.
_ACT_RUN_LOOKUP_404_PATTERN = re.compile(
    r"::error::Not Found - https://docs\.github\.com/rest/actions/workflow-runs#get-a-workflow-run"
)

# Workflows that call ``gh api`` or Python scripts that auto-detect the
# repository via ``gh repo view`` (e.g. scripts/github_core/api.py
# resolve_repo_params) fail in act because no GH_TOKEN with real repo context
# is available in the container. In real CI ``github.token`` is always
# populated and the repository is resolvable. The exact message comes from
# scripts/github_core/api.py:resolve_repo_params when every auto-detection
# path is exhausted. See issue #3981.
_ACT_NO_REPO_CONTEXT_PATTERN = (
    "Could not infer repository info. Please provide -Owner and -Repo parameters."
)

# Known act-only limitation signatures. A nonzero act exit whose combined output
# matches one of these rules can be a local environment gap, not a workflow
# defect. The pull_request context rules are event-scoped in _act_limitation_hint;
# every other nonzero exit still blocks.
_ACT_LIMITATION_RULES: tuple[tuple[str | None, Callable[[str], bool], str], ...] = (
    (
        None,
        lambda text: _GIT_REPO_MISSING_PATTERN in text,
        "act container lacks .git; git-calling actions (e.g. dorny/paths-filter) "
        "fail only in local act, not in CI.",
    ),
    (
        None,
        lambda text: (
            _GIT_REPO_MISSING_PATTERN in text and bool(_ACT_GIT_PROCESS_ANNOTATION.search(text))
        ),
        "act container cannot resolve the linked-worktree git metadata, so "
        "dorny/paths-filter fails only in local act, not in CI.",
    ),
    (
        None,
        lambda text: bool(_ACT_PATHS_FILTER_BASE_PATTERN.search(text)),
        "act's synthetic event payload omits repository.default_branch, so "
        "dorny/paths-filter cannot resolve a comparison base. GitHub always "
        "populates it, so this fails only in local act, not in CI.",
    ),
    (
        None,
        _is_act_base_ref_fetch_limitation,
        "act's synthetic event payload resolves the default branch to master, so "
        "the count-ratchet job cannot fetch its base ref. GitHub populates the "
        "real default branch, so this fails only in local act, not in CI.",
    ),
    (
        None,
        _is_act_duplicate_base_limitation,
        "act's synthetic event payload resolves the default branch to master, so "
        "the duplicate-code job cannot name a fork point with origin/master. "
        "GitHub populates the real default branch, so this fails only in local "
        "act, not in CI.",
    ),
    (
        "pull_request",
        _is_act_smoke_payload_limitation,
        "act's synthetic pull_request payload has no base or head SHA, so "
        "plugin-cli-smoke cannot check out its base commit (an unpushed "
        "github.sha) or run cli_smoke_paths.py. GitHub populates both, so this "
        "fails only in local act, not in CI.",
    ),
    (
        None,
        lambda text: bool(_ACT_SERVER_PORT_BIND_PATTERN.search(text)),
        "act's local reusable-workflow server port is already bound by another "
        "local act process. GitHub does not bind this local server in CI.",
    ),
    (
        None,
        lambda text: bool(_ACT_ARTIFACT_SERVICE_PATTERN.search(text)),
        "act's embedded artifact server rejects the request body the current "
        "actions/upload-artifact client sends, so artifact transport fails only "
        "in local act, not in CI. Artifact defects (no files matched, invalid "
        "name) carry different text and still block.",
    ),
    (
        None,
        lambda text: bool(_ACT_RUN_LOOKUP_404_PATTERN.search(text)),
        "act runs a synthetic workflow run that GitHub does not know, so "
        "github/codeql-action/upload-sarif gets a 404 when it reads its own run. "
        "The run exists in CI, so this fails only in local act, not in CI.",
    ),
    (
        None,
        lambda text: bool(_ACT_ACTION_CACHE_COPY_PATTERN.search(text)),
        "act could not copy its cached action into the container because dockerd "
        "rejects the /var/run/act/actions staging path, so the step fails on "
        "local transport before the action runs. CI does not stage actions this "
        "way, so this fails only in local act.",
    ),
    (
        "pull_request",
        lambda text: bool(_ACT_PR_CONTEXT_MISSING_PATTERN.search(text)),
        "act does not populate the pull_request event context on a local run, so "
        "workflows reading github.event.pull_request properties fail only in local "
        "act, not in CI.",
    ),
    (
        "pull_request",
        lambda text: bool(_ACT_PR_CONTEXT_EMPTY_ENV_PATTERN.search(text)),
        "act leaves env vars mapped from github.event.pull_request (PR_NUMBER, "
        "PR_TITLE) empty on a local run, so validation scripts fail only in local "
        "act, not in CI.",
    ),
    (
        "issues",
        lambda text: bool(_ACT_ISSUE_CONTEXT_EMPTY_ENV_PATTERN.search(text)),
        "act does not populate the issues event context on a local run, so an "
        "env var mapped from github.event.issue.number is empty and the script "
        "fails only in local act, not in CI.",
    ),
    (
        None,
        lambda text: _ACT_NO_REPO_CONTEXT_PATTERN in text,
        "act container cannot authenticate or resolve the repository context "
        "that gh needs for API calls; workflows that call gh api or Python "
        "scripts that auto-detect the repository via gh repo view fail only "
        "in local act, not in CI where GH_TOKEN and repo info are available.",
    ),
    (
        # scope is matched against the GitHub event, not a workflow name, so it
        # must stay None. Narrowness lives in the predicate below, which requires
        # this workflow's own job and step names to appear on the failing line.
        None,
        lambda text: any(
            "Vanilla Windows" in line
            and "row is not vanilla" in line.lower()
            and "still resolve" in line.lower()
            and "vanilla-windows" in line.lower()
            for line in text.splitlines()
        ),
        "act maps windows-latest to a Linux container that ships Python, so "
        "the vanilla guard's precondition correctly reports that interpreters "
        "still resolve and refuses to run a row that is not vanilla. This "
        "fails only under local act. On a real Windows runner the harness "
        "removes every interpreter-bearing directory from the PATH the hook "
        "receives, and the precondition passes. The assertion firing here is "
        "the guard working, not a defect: a row that silently stopped being "
        "vanilla would prove nothing.",
    ),
    (
        # scope is matched against the GitHub event, not a workflow name, so it
        # must stay None. Narrowness lives in the predicate below, which requires
        # this workflow's own job and step names to appear on the failing line.
        None,
        lambda text: any(
            "VANILLA GUARD CANNOT RUN" in line
            and "docker" in line.lower()
            and (
                "permission denied" in line.lower()
                or "cannot connect to the docker daemon" in line.lower()
                or "docker is not available" in line.lower()
            )
            for line in text.splitlines()
        ),
        "the Vanilla Linux row runs the hook inside a Python-free container, "
        "which needs a Docker socket. act executes jobs inside a container "
        "that has no access to one, so the guard reports CANNOT RUN and exits "
        "3. That is the guard distinguishing an unavailable environment from a "
        "failing check, which is the behavior we want: the earlier version "
        "misread the empty output of a failed docker call as an interpreter "
        "having resolved. Real CI runners provide Docker and this row runs "
        "there.",
    ),
)

# ``_run`` stringifies a stage timeout as ``TimeoutExpired: ...`` (the exception
# class name), and ``act`` logs each action fetch as a ``git clone`` line. The
# pair tells a cold-action-cache timeout apart from a genuinely slow run.
_ACT_TIMEOUT_MARKER = "TimeoutExpired"
_ACT_CLONE_MARKER = "git clone "

# act forwards GitHub workflow commands verbatim, so an action that aborts with
# ``core.setFailed`` surfaces as a ``::error::`` line. Those lines are the only
# failure signal this module can attribute to a specific cause.
_ACT_ERROR_ANNOTATION = "::error::"

# Required-check aggregator jobs commonly echo ``::<error>::<upstream> result:
# failure`` from ``needs.<job>.result`` so branch protection sees FAILURE instead
# of SKIPPED. When that upstream job has an act-only limitation already
# explained, the aggregator annotation is a cascade symptom (#3869).
_ACT_LOG_SCOPE = re.compile(r"^\[(?P<scope>[^\]]+)\]")
_ACT_AGGREGATOR_RESULT_ANNOTATION = re.compile(
    r"::error::(?P<upstream>[^\n:]+?)\s+result: "
    r"(?:failure|cancelled|skipped|timed_out)\b",
    re.IGNORECASE,
)


def _normalized_act_label(value: str) -> str:
    """Return a case-insensitive label suitable for act job/step matching."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", value.lower()).split())


def _act_scope_label(line: str) -> str | None:
    """Return the rightmost act log scope label from ``[workflow/job]``."""
    match = _ACT_LOG_SCOPE.match(line.strip())
    if match is None:
        return None
    label = match.group("scope").rsplit("/", 1)[-1]
    normalized = _normalized_act_label(label)
    return normalized or None


def _git_annotation_has_missing_repository_signature(line: str, combined: str) -> bool:
    """Return whether a Git exit-128 annotation has its documented root cause."""
    if _ACT_GIT_PROCESS_ANNOTATION.search(line) is None:
        return False
    annotation_scope = _act_scope_label(line)
    return any(
        _GIT_REPO_MISSING_PATTERN in candidate
        and (annotation_scope is None or _act_scope_label(candidate) == annotation_scope)
        for candidate in combined.splitlines()
    )


def _explained_act_limitation_labels(combined: str, event: str | None) -> set[str]:
    """Act log scope labels whose own output matches a known limitation."""
    labels: set[str] = set()
    for line in combined.splitlines():
        if _git_annotation_has_missing_repository_signature(line, combined):
            label = _act_scope_label(line)
            if label is not None:
                labels.add(label)
            continue
        if any(
            (scope is None or scope == event) and matches(line)
            for scope, matches, _ in _ACT_LIMITATION_RULES
        ):
            label = _act_scope_label(line)
            if label is not None:
                labels.add(label)
    return labels


def _is_aggregator_cascade_annotation(
    line: str,
    explained_limitation_labels: set[str],
) -> bool:
    """True when an aggregator reports an already-explained upstream job."""
    match = _ACT_AGGREGATOR_RESULT_ANNOTATION.search(line)
    if match is None:
        return False
    upstream = _normalized_act_label(match.group("upstream"))
    return upstream in explained_limitation_labels


def _unexplained_error_annotations(
    combined: str,
    event: str | None,
    *,
    explained_limitation_labels: set[str] | None = None,
) -> list[str]:
    """``::error::`` lines that no known act limitation explains.

    Without this the downgrade is output-wide: one limitation anywhere in a
    workflow's act run would excuse every other failure in the same run. Scoping
    the match to individual annotation lines means a genuine action failure
    alongside a limitation still blocks. Aggregator ``needs.*.result``
    annotations are ignored only when their named upstream job has matched a
    known act-only limitation; otherwise, they remain unexplained.
    """
    labels = explained_limitation_labels or set()
    unexplained = []
    run_is_attributed = any(
        (scope is None or scope == event) and matches(combined)
        for scope, matches, _ in _ACT_LIMITATION_RULES
    )
    smoke_checkout_failures = (
        _act_smoke_checkout_failures(combined) if event == "pull_request" else set()
    )
    for line in combined.splitlines():
        if _ACT_ERROR_ANNOTATION not in line:
            continue
        if _git_annotation_has_missing_repository_signature(line, combined):
            continue
        if any(
            (scope is None or scope == event) and matches(line)
            for scope, matches, _ in _ACT_LIMITATION_RULES
        ):
            continue
        if _is_act_smoke_checkout_annotation(line, smoke_checkout_failures):
            continue
        if run_is_attributed and _ACT_WRAPPER_ANNOTATION_PATTERN.search(line):
            continue
        if labels and _is_aggregator_cascade_annotation(line, labels):
            continue
        unexplained.append(line.strip())
    return unexplained


def _act_limitation_hint(combined: str, event: str | None = None) -> str | None:
    """Return the WARN hint when ``combined`` matches a known act limitation.

    Returns a hint for a known act-only limitation, or None when no known
    limitation is present, or when the run also carries an ``::error::``
    annotation that no limitation explains. The pull_request context errors are
    downgraded only for pull_request runs. Under workflow_dispatch, the same
    error can be a real workflow defect and must remain blocking.

    Residual gap: a failure that exits nonzero without emitting an ``::error::``
    annotation is invisible to the attribution check, so it can still ride along
    with a limitation in the same workflow run.
    """
    hint = next(
        (
            text
            for scope, matches, text in _ACT_LIMITATION_RULES
            if (scope is None or scope == event) and matches(combined)
        ),
        None,
    )
    if hint is None:
        return None
    unexplained = _unexplained_error_annotations(
        combined,
        event,
        explained_limitation_labels=_explained_act_limitation_labels(combined, event),
    )
    if unexplained:
        return None
    return hint


# act prints ``[Workflow/Job] <glyph> Run Main <step>`` when a job step starts
# and ``[Workflow/Job]   <glyph>  Success|Failure - Main <step> [<elapsed>]``
# when it ends. ``Set up job`` and ``Run Pre`` lines come before any ``Run Main``
# line, so a ``Run Main`` line means action setup is over.
_ACT_STEP_START = re.compile(r"^(?P<scope>\[[^\]]+\])\s+\S+\s+Run Main (?P<step>.+?)\s*$")
_ACT_STEP_END = re.compile(
    r"^(?P<scope>\[[^\]]+\])\s+\S+\s+(?P<verdict>Success|Failure) - Main "
    r"(?P<step>.+?)(?: \[(?P<elapsed>[^\]]+)\])?\s*$"
)
_ACT_TIMEOUT_SECONDS = re.compile(r"timed out after (\d+) seconds")


def _timeout_step_hint(combined: str) -> str | None:
    """Name the job step a stage timeout interrupted, else None before any step ran.

    A job's last started step with no end line was running when the kill
    landed. One that ended in ``Failure`` with an elapsed time was cut by the
    job's own timeout just before it (#6793). A step followed by a later step in
    the same job is never named. Among jobs, the latest such step is the one named.
    """
    started: dict[tuple[str, str], int] = {}
    last_in_scope: dict[str, tuple[str, str]] = {}
    ended: dict[tuple[str, str], tuple[str, str | None]] = {}
    for position, line in enumerate(combined.splitlines()):
        start = _ACT_STEP_START.match(line.strip())
        if start is not None:
            key = (start["scope"], start["step"])
            started[key] = position
            last_in_scope[start["scope"]] = key
            ended.pop(key, None)
            continue
        end = _ACT_STEP_END.match(line.strip())
        if end is not None:
            ended[(end["scope"], end["step"])] = (end["verdict"], end["elapsed"])
    if not started:
        return None
    # Only the last step a job started can have been cut by the kill: a job that
    # went on to run later steps finished its earlier ones, failed or not.
    latest = list(last_in_scope.values())
    open_or_failed = [key for key in latest if key not in ended or ended[key][0] == "Failure"]
    key = max(open_or_failed or latest, key=started.__getitem__)
    scope, step = key
    verdict, elapsed = ended.get(key, ("", None))
    if verdict == "Success":
        state = f"which had finished in {elapsed or 'an unreported time'}; no later step reported"
    elif elapsed is not None:
        state = f"which act reported as failed after {elapsed}"
    else:
        limit = _ACT_TIMEOUT_SECONDS.search(combined)
        suffix = f" when the {limit.group(1)}s stage timeout fired" if limit else ""
        state = f"which was still running{suffix}"
    return (
        f"[cause] the stage timeout fired while the job ran step '{step}' {scope}, {state}. "
        "The run was past action setup, so a cold gh act action cache is not the cause: "
        "the job needs a quieter machine or a larger stage budget, not a re-run."
    )


def _stage_timeout_hint(combined: str) -> str | None:
    """Return the cause-and-remedy line when ``combined`` shows a killed run.

    ``_run`` reports a timeout as ``TimeoutExpired: ...``, which on its own names
    no cause: the operator sees a correct workflow blamed for a wall-clock
    deadline (Issue #3949). Three cases matter. Once any job step has started,
    action setup is over, so the hint names the step that was running (#6793);
    ``git clone`` lines from the first minute of such a run say nothing about
    the cause. Before any step started, clone lines mean ``act`` was still
    populating its ref-keyed ``~/.cache/act``, which a re-run turns into a
    warm-cache run of seconds. No clone lines mean the run itself was slow, and
    claiming a cold cache there would point at the wrong suspect.
    Returns None when the output carries no timeout marker.

    Every stage routes its failure detail through this, not the act stages only.
    The detail is truncated to its tail for readability, which can drop the
    clone lines this counts, so the hint reads the full text instead.
    """
    if _ACT_TIMEOUT_MARKER not in combined:
        return None
    step_hint = _timeout_step_hint(combined)
    if step_hint is not None:
        return step_hint
    clones = sum(1 for line in combined.splitlines() if _ACT_CLONE_MARKER in line)
    if clones == 0:
        return (
            "[cause] the command was killed by the stage timeout. Its output shows no "
            "action-clone activity, so a cold gh act action cache is not the cause: the run "
            "itself is slow."
        )
    return (
        f"[cause] act was still cloning actions when the stage timeout fired: {clones} "
        f"'git clone' line(s) in the partial output, and no job step had started. This is a "
        f"cold gh act action cache, not a workflow defect. act clones every referenced action "
        f"into ~/.cache/act before it can plan, and that cache is keyed by action ref, so a "
        f"bumped action digest re-pays the clone. Re-run: the second run reuses the cache and "
        f"finishes in seconds."
    )


_DETAIL_CAP = 4000

# act keeps /opt/hostedtoolcache in the persistent ``act-toolcache`` Docker
# volume. Measured for issue #5886: that volume held a Python 3.14.5 tree owned
# by root from an older image, and catthehacker/ubuntu:full-latest built
# 2026-09-16 runs steps as uid 1001, so uv could not replace a root-owned file.
# A hosted runner starts from a fresh toolcache it owns, so this is local state,
# not a workflow defect. It still blocks: the rest of the job never ran, and the
# stale volume is fixed with one command.
_ACT_TOOLCACHE_PERMISSION_PATTERN = re.compile(r"/opt/hostedtoolcache/\S*: Permission denied")


_ACT_STOPPED_CONTAINERS_RM = (
    "docker rm $(docker ps -aq --filter volume=act-toolcache --filter status=exited)"
)


def _toolcache_permission_hint(combined: str) -> str | None:
    """Return the cause-and-remedy line for a stale ``act-toolcache`` volume.

    A killed act run leaves its exited job container behind, and that container
    still references the volume, so ``docker volume rm`` refuses with "volume
    is in use". Measured for issue #5886: six exited act containers, up to five
    weeks old, held it. The filter matches exited containers only, so a running
    act job keeps its volume.
    """
    if _ACT_TOOLCACHE_PERMISSION_PATTERN.search(combined) is None:
        return None
    return (
        "[cause] the step cannot write /opt/hostedtoolcache. act keeps that path in the "
        "act-toolcache Docker volume, and files written there by an older image as root "
        "are not writable by the current image's runner user. If no step in this workflow "
        "changes permissions under that path, this is stale local state, not a workflow "
        "defect. Fix: docker volume rm act-toolcache, then push again; act recreates the "
        "volume on the next run. If docker reports the volume is in use, act containers "
        f"left by killed runs still hold it; remove them first: {_ACT_STOPPED_CONTAINERS_RM}"
    )


_EXCEPTION_LINE_PATTERN = re.compile(r"\b[A-Za-z_][\w.]*(?:Error|Exception): \S")
# A pytest node id, ``path.py::name[params]``. Its params can hold spaces,
# brackets, and text such as ``TypeError: x`` (#6795), so no pattern can find
# where the id ends. A line holding one counts only in the short-summary form
# ``FAILED path.py::name - TypeError: x``, where pytest puts the exception after
# a `` - `` separator. A passing test's id never has that form.
_PYTEST_NODE_ID_MARKER = ".py::"
_PYTEST_SUMMARY_EXCEPTION_PATTERN = re.compile(
    r"\b(?:FAILED|ERROR)\s+\S+\.py::.*? - (?P<exception>"
    + _EXCEPTION_LINE_PATTERN.pattern
    + r".*)$"
)
_OMITTED_EXCEPTION_CAP = 400


def _exception_text(line: str) -> str | None:
    """Return the exception text on one output line, else None.

    A line with a pytest node id yields only the exception after the short
    summary separator, never the id's own parametrize text (#6795).
    """
    if _PYTEST_NODE_ID_MARKER in line:
        match = _PYTEST_SUMMARY_EXCEPTION_PATTERN.search(line)
        return match.group("exception") if match else None
    return line if _EXCEPTION_LINE_PATTERN.search(line) else None


def _omitted_exception_hint(omitted: str) -> str | None:
    """Return the first exception line found in the part of the output the cap dropped.

    The cap keeps the tail, where act prints the job verdict. A harness runner
    prints its own summary there (``0/9 mutation harnesses passed``) and the
    exception that explains it sits in the dropped head (#6758: a git "dubious
    ownership" error behind 449631 omitted chars). A pytest node id does not
    count: its parametrize id can spell ``TypeError: x`` for a test that passed
    (#6795). Returns None when the dropped text holds no exception line.
    """
    for line in omitted.splitlines():
        text = _exception_text(line)
        if text is not None:
            return (
                f"[first exception in the omitted output] {text.strip()[:_OMITTED_EXCEPTION_CAP]}"
            )
    return None


def _with_cause_hints(combined: str) -> str:
    """Truncate a failure detail, then add any cause lines.

    The tail is kept, not the head. act prints the failing step and the job
    verdict last, while its first kilobytes are action clones and image pulls.
    Keeping the head hid the failing step of issue #5886 behind a ``git clone``
    warning.

    Order matters: the hints are derived from the full text after the
    truncation, because reading them out of the truncated copy would lose the
    clone lines a timeout hint counts. The toolcache hint is appended. The
    omitted-exception line goes right after the omission marker and the timeout
    cause goes first, so the text report's 40-line cap cannot cut either.
    """
    detail = combined[-_DETAIL_CAP:]
    if len(combined) > _DETAIL_CAP:
        marker = f"[... {len(combined) - _DETAIL_CAP} earlier chars omitted]"
        # Right after the marker, not appended: the text report prints only
        # the first 40 detail lines, and the tail alone can fill them.
        omitted_hint = _omitted_exception_hint(combined[:-_DETAIL_CAP])
        head = marker if omitted_hint is None else f"{marker}\n{omitted_hint}"
        detail = f"{head}\n{detail}"
    # The timeout cause leads the detail: the text report prints only the first 40
    # lines, and a chatty step can fill them before an appended hint is reached.
    timeout_hint = _stage_timeout_hint(combined)
    if timeout_hint is not None:
        detail = f"{timeout_hint}\n{detail}"
    toolcache_hint = _toolcache_permission_hint(combined)
    return detail if toolcache_hint is None else f"{detail}\n{toolcache_hint}"


_ACT_CONTENTION_PATTERN = re.compile(
    r"docker (?:pull|create)|failed to (?:pull|create container)|"
    r"toomanyrequests|context canceled|connection reset by peer|"
    r"server misbehaving|temporary failure",
    re.IGNORECASE,
)


def _is_act_contention_failure(detail: str) -> bool:
    return bool(_ACT_CONTENTION_PATTERN.search(detail))


def _run_act_stage(
    stage: str,
    base_cmd: Sequence[str],
    timeout: int,
    files: Sequence[str],
    repo_root: Path,
    *,
    linked_git: bool = False,
    full_stage: bool = False,
) -> StageResult:
    """Run an ``act`` invocation per workflow file, with act-limitation downgrade.

    A nonzero exit whose output carries a known act-only limitation signature
    (a missing .git in the container, an unpopulated ``pull_request`` event
    context, or an empty PR-context env var during a pull_request run) is a
    local environment gap, not a workflow defect: actionlint and the act dry-run
    already validated the workflow shape. Downgrade it to a passing stage with a
    ``[WARN]`` detail instead of a hard FAIL so the act limitation does not block
    an otherwise valid push. Every other nonzero exit still blocks.

    A stage timeout keeps blocking, but the detail gains a cause line from
    :func:`_with_cause_hints` instead of a bare ``TimeoutExpired``.

    ``linked_git`` mounts a writable copy of a linked worktree's git dir into
    the job containers (#6070). It is off for the dry run, which starts none.
    ``full_stage`` skips jobs act cannot judge: whole-suite runs (#6794) and
    reporters fed by a payload act cannot build.
    """
    if not linked_git:
        return _run_act_workflows(
            stage, base_cmd, timeout, files, repo_root, [], full_stage=full_stage
        )
    result = StageResult(stage, False, "")
    try:
        with _worktree_git_mount(repo_root) as mount_args:
            result = _run_act_workflows(
                stage,
                base_cmd,
                timeout,
                files,
                repo_root,
                mount_args,
                full_stage=full_stage,
            )
    except GitCopyCleanupError as exc:
        detail = f"{result.detail}\n{exc}" if result.detail else str(exc)
        return StageResult(stage, False, detail)
    except GitMountError as exc:
        return StageResult(stage, False, str(exc))
    return result


def _run_act_workflows(
    stage: str,
    base_cmd: Sequence[str],
    timeout: int,
    files: Sequence[str],
    repo_root: Path,
    mount_args: Sequence[str],
    *,
    full_stage: bool = False,
) -> StageResult:
    """Run ``base_cmd`` once per workflow file (and job), downgrading act limitations."""
    env = _act_env(repo_root)
    warnings: list[str] = []
    for wf in files:
        event = _select_act_event(repo_root / wf)
        for job_arg in _act_job_filters(repo_root, wf, warnings, full_stage=full_stage):
            cmd = [*base_cmd]
            if event is not None:
                cmd.append(event)
            cmd += [*job_arg, *mount_args, "-W", wf]
            rc, out, err = _run(cmd, timeout=timeout, cwd=repo_root, env=env)
            combined = (out + err).strip()
            captures = [(out, err)]
            # A run a known act limitation already explains is not contention.
            # act prints "docker pull" and "docker create" on every run, so the
            # contention pattern matches any failure; retrying a limitation only
            # adds a second, unrelated failure that then blocks the downgrade.
            if (
                rc != 0
                and _ACT_TIMEOUT_MARKER not in combined
                and _act_limitation_hint(combined, event) is None
                and _is_act_contention_failure(combined)
            ):
                retry_rc, retry_out, retry_err = _run(cmd, timeout=timeout, cwd=repo_root, env=env)
                if retry_rc == 0:
                    label = f"{wf} job {job_arg[1]}" if job_arg else wf
                    warnings.append(f"[WARN] {label}: retried once after act contention.")
                    continue
                captures.append((retry_out, retry_err))
                combined += "\n" + (retry_out + retry_err).strip()
                rc = retry_rc
            if rc == 0:
                continue
            # A timeout never downgrades. Since ``_run`` started returning the
            # partial output, a limitation signature can appear in a run that was
            # then killed mid-flight, and the workflow past that point was never
            # validated. Fail closed on the timeout instead of passing the stage
            # on a signature the run never got to finish disproving.
            if _ACT_TIMEOUT_MARKER not in combined:
                hint = _act_limitation_hint(combined, event)
                if hint is not None:
                    warnings.append(f"[WARN] {wf}: {hint} Set {_BYPASS_ENV}=true to silence.")
                    continue
            detail = "\nRetry after act contention also failed:\n".join(
                _redact_capture(capture, repo_root, [wf]) for capture in captures
            )
            return StageResult(stage, False, f"{wf}:\n{_with_cause_hints(detail)}")
    return StageResult(stage, True, "\n".join(warnings))


def _act_dryrun_stage(files: Sequence[str], repo_root: Path) -> StageResult:
    return _run_act_stage("gh act -n", ["gh", "act", "-n"], _ACT_DRYRUN_TIMEOUT, files, repo_root)


def _act_full_stage(
    files: Sequence[str], repo_root: Path, *, act_args: Sequence[str] = ()
) -> StageResult:
    return _run_act_stage(
        "gh act (full)",
        ["gh", "act", *act_args],
        _ACT_FULL_TIMEOUT,
        files,
        repo_root,
        linked_git=True,
        full_stage=True,
    )


def _space_checked_full_stage(files: Sequence[str], repo_root: Path) -> StageResult:
    """Run the full act stage, and let it pull the runner image only with room for it.

    ``gh act`` pulls by default even when the image is present, so a moved tag
    downloads it again. Without proven room, a present image runs with
    ``--pull=false`` and a ``[WARN]``, and a missing image stops the run. The
    check covers the runner image, not an image that a workflow names in
    ``container:`` or ``services:``. A run with no job left for act pulls
    nothing, so it needs no space.

    Returns:
        The result of the act stage.

    Raises:
        ImageSpaceError: the image is missing and has no proven room.
    """
    has_job = any(_act_job_filters(repo_root, wf, [], full_stage=True) for wf in files)
    problem = _image_space_problem() if has_job else None
    if problem is None:
        return _act_full_stage(files, repo_root)
    if not _runner_image_present():
        raise ImageSpaceError(problem)
    result = _act_full_stage(files, repo_root, act_args=["--pull=false"])
    warning = f"[WARN] {problem.cause} Ran with the image already on this host, without a pull."
    detail = f"{warning}\n{result.detail}" if result.detail else warning
    return StageResult(result.stage, result.ok, detail)


# --- Orchestration -------------------------------------------------------


def _tool_gap_report(report: Report, note: str) -> Report:
    """Resolve a missing-tool gap into a blocking or degraded Report.

    A tool gap is a missing actionlint, ``gh``, ``gh act`` extension, or Docker
    daemon: the local run cannot proceed, but the workflow itself is not proven
    broken. Where the environment cannot provision the tool (see
    :func:`_tool_gap_is_environmental`) the gap is an environment limitation,
    not a code defect, so the gate degrades to a logged warning (exit 0,
    ``degraded=True``) and the push proceeds. Everywhere
    else (a dev laptop, or CI where the tools are provisioned) the gap stays a
    blocking tool-unavailable failure (exit 3). The install hint in ``note`` is
    preserved either way.

    Issue #2548 item 3 introduced this degrade for the ``gh``/``gh act`` gap;
    Issue #3064 makes it the single DRY degrade path for every tool gap
    (actionlint and Docker included), so a container that cannot provision
    Docker or actionlint can still push a workflow edit while CI keeps the hard
    exit 3.
    """
    if _tool_gap_is_environmental():
        report.exit_code = 0
        report.degraded = True
        report.note = (
            f"{note} Managed environment detected; the missing tool cannot be "
            "provisioned here, so this gate is downgraded to a warning. CI "
            "still runs the full workflow check."
        )
        return report
    report.exit_code = 3
    report.note = note
    return report


def run_local_test(
    workflow_files: Sequence[str],
    repo_root: Path,
    *,
    full: bool = True,
) -> Report:
    """Run the ordered stages over ``workflow_files`` and return a Report.

    Short-circuits on the first failing stage. Reports a tool/environment gap
    as exit 3 so the caller can decide how loudly to block. A clean run over
    zero files is exit 0.
    """
    if os.environ.get(_BYPASS_ENV, "").strip().lower() in _TRUTHY:
        return Report(
            exit_code=0,
            bypassed=True,
            note=f"{_BYPASS_ENV} set; local workflow run skipped (logged).",
        )

    # Precondition: repo_root must exist. A direct caller (the tests, the
    # pre-PR runner) that passes a missing root is a configuration error
    # (exit 2), not a stage failure (exit 1). main() checks this too; the
    # check lives here so every caller of run_local_test gets the contract.
    if not repo_root.is_dir():
        return Report(exit_code=2, note=f"repo root not found: {repo_root}")

    files, path_error = _select_workflow_files(workflow_files, repo_root)
    if path_error is not None:
        return Report(exit_code=2, note=path_error)
    if not files:
        return Report(exit_code=0, note="no workflow files to test")

    # A changed workflow that references a secret absent from this environment
    # cannot run under act; act has nothing to supply. Rather than force a
    # manual bypass (the friction of Issue #2841), detect the gap and report it
    # as a distinct, audible skip (exit 4, "auth" per ADR-035: authentication
    # material is absent). A secret is available when it is in the process
    # environment or the act default secret file (repo-root .secrets).
    available = {
        name.upper() for name, value in os.environ.items() if _has_secret_value(value)
    } | _act_secret_file_keys(repo_root)
    available |= _ACT_BUILTIN_SECRETS
    runnable: list[str] = []
    secret_blocked: list[tuple[str, list[str]]] = []
    for rel in files:
        missing = _missing_secrets(repo_root / rel, available)
        if missing:
            secret_blocked.append((rel, missing))
        else:
            runnable.append(rel)

    if not runnable and not secret_blocked:
        # Defensive: partition covered every file, so this only trips if files
        # was empty (already handled by the earlier guard).
        return Report(exit_code=0)

    report = Report(exit_code=0)

    # Stage 1: actionlint runs on ALL changed workflows, including
    # secret-blocked ones. It is pure static analysis (syntax, expressions,
    # action refs) and needs no secrets or Docker, so a secret-blocked workflow
    # with a real syntax error must still be caught here; linting only the
    # runnable subset would let that error bypass the gate (Issue #2841 review).
    if not _have("actionlint"):
        return _tool_gap_report(
            report,
            "actionlint not installed. Install it "
            "(https://github.com/rhysd/actionlint) or set "
            f"{_BYPASS_ENV}=true to bypass for an unrunnable workflow.",
        )
    s1 = _actionlint_stage(files, repo_root)
    report.stages.append(s1)
    if not s1.ok:
        report.exit_code = 1
        return report

    if not runnable:
        # Every changed workflow needs a locally-absent secret: nothing can run
        # under act. actionlint already validated syntax above; skip only the
        # act run, audibly, instead of blocking on a manual bypass.
        report.exit_code = 4
        report.secret_skipped = True
        report.note = (
            "unrunnable-locally: changed workflow(s) reference secrets absent "
            "from this environment. actionlint passed; skipped the local act run. "
            "Provide them via a repo-root .secrets file or the environment."
        )
        return report

    inside_act = os.environ.get("ACT", "").strip().lower() == "true"
    if inside_act and runnable != [_PYTEST_WORKFLOW]:
        report.exit_code = 3
        report.note = "unrunnable-locally: nested act execution supports only the pytest workflow"
        return report

    local_pytest = runnable == [_PYTEST_WORKFLOW]
    if local_pytest:
        if full:
            local_stage = _local_pytest_stage(runnable, repo_root)
            report.stages.append(local_stage)
            if not local_stage.ok:
                report.exit_code = 1
                return report
        if secret_blocked:
            report.secret_skipped = True
            report.note = (
                "skipped workflows with secrets absent locally. CI runs them with the real secrets."
            )
        return report

    # Stage 2 (dry-run) needs gh act but not a running Docker daemon: act -n
    # only plans the run.
    if not _have("gh"):
        return _tool_gap_report(
            report,
            f"gh CLI not installed. Install it or set {_BYPASS_ENV}=true.",
        )
    if not _gh_act_available():
        return _tool_gap_report(
            report,
            "gh act extension not installed. Install it via "
            f"'gh extension install nektos/gh-act' or set {_BYPASS_ENV}=true.",
        )

    worktree_error = _unsupported_worktree_gitdir_error(repo_root)
    if worktree_error is not None:
        report.exit_code = 3
        report.note = worktree_error
        return report

    s2 = _act_dryrun_stage(runnable, repo_root)
    report.stages.append(s2)
    if not s2.ok:
        report.exit_code = 1
        return report

    # Stage 3 (full run) executes in Docker, so it needs a live daemon.
    if full:
        if not _docker_ready():
            if not _have("docker"):
                cause = "Docker is not installed"
            else:
                cause = "the Docker daemon is not running"
            note = (
                f"{cause}; the full gh act run cannot execute. Install/start "
                f"Docker or set {_BYPASS_ENV}=true to bypass an unrunnable "
                "workflow (or pass --no-full for the lint+dry-run tier)."
            )
            return _tool_gap_report(report, note)
        try:
            s3 = _space_checked_full_stage(runnable, repo_root)
        except ImageSpaceError as exc:
            report.exit_code = 3
            report.note = str(exc)
            return report
        report.stages.append(s3)
        if not s3.ok:
            report.exit_code = 1
            return report

    # Mixed batch: some workflows ran, others were skipped for absent secrets.
    # The runnable ones passed (exit 0 preserved); surface the skips in the note
    # so the developer sees which files CI will still exercise with real secrets.
    if secret_blocked:
        report.secret_skipped = True
        skip_note = (
            "skipped workflows with secrets absent locally. CI runs them with the real secrets."
        )
        report.note = f"{report.note} {skip_note}".strip() if report.note else skip_note

    return report


# --- Output --------------------------------------------------------------


def _format_text(report: Report) -> str:
    if report.bypassed:
        return f"workflow-local-test: BYPASSED ({report.note})"
    if report.degraded:
        return f"workflow-local-test: DEGRADED\n  {report.note}"
    if report.exit_code == 2:
        return f"workflow-local-test: CONFIG ERROR\n  {report.note}"
    if report.exit_code == 3:
        return f"workflow-local-test: TOOL UNAVAILABLE\n  {report.note}"
    if report.exit_code == 4:
        return f"workflow-local-test: SKIPPED (secrets absent locally)\n  {report.note}"
    if report.exit_code == 0:
        passed = ", ".join(s.stage for s in report.stages) or report.note
        lines = [f"workflow-local-test: OK ({passed})"]
        for s in report.stages:
            if s.ok and s.detail:
                for line in s.detail.splitlines()[:10]:
                    lines.append(f"  {line}")
        # A mixed batch (some workflows ran, some skipped for absent secrets)
        # sets note while stages exist; surface it so the skip is visible and
        # the hook can flag it rather than reporting a silent clean pass.
        if report.stages and report.note:
            lines.append(f"  note: {report.note}")
        return "\n".join(lines)
    lines = ["workflow-local-test: FAIL"]
    for s in report.stages:
        mark = "ok" if s.ok else "FAIL"
        lines.append(f"  [{mark}] {s.stage}")
        if not s.ok and s.detail:
            for line in s.detail.splitlines()[:40]:
                lines.append(f"      {line}")
    return "\n".join(lines)


def _format_json(report: Report) -> str:
    return json.dumps(
        {
            "exit_code": report.exit_code,
            "bypassed": report.bypassed,
            "degraded": report.degraded,
            "secret_skipped": report.secret_skipped,
            "note": report.note,
            "stages": [{"stage": s.stage, "ok": s.ok, "detail": s.detail} for s in report.stages],
        },
        indent=2,
        sort_keys=True,
    )


# --- CLI -----------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Run changed GitHub Actions workflows locally before push.",
    )
    p.add_argument(
        "--files",
        nargs="*",
        default=None,
        help="Workflow file paths to test (relative to repo root).",
    )
    p.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Override repo root (default: derived from script path).",
    )
    p.add_argument(
        "--no-full",
        action="store_true",
        help="Skip the full gh act execution stage (actionlint + dry-run only).",
    )
    p.add_argument("--format", choices=("text", "json"), default="text")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    restore_sigterm = _install_sigterm_handler()
    try:
        return _main(args)
    finally:
        restore_sigterm()


def _main(args: argparse.Namespace) -> int:
    repo_root = (args.repo_root or _REPO_ROOT).resolve()
    if not repo_root.is_dir():
        print(f"error: repo root not found: {repo_root}", file=sys.stderr)
        return 2

    files = args.files if args.files is not None else []
    report = run_local_test(files, repo_root, full=not args.no_full)

    if args.format == "json":
        print(_format_json(report))
    else:
        print(_format_text(report))
    return report.exit_code


if __name__ == "__main__":
    sys.exit(main())
