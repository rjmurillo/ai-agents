# taste-lint: ignore file-size -- mutation_child_env sits beside purge_bytecode (issue #7980).
"""Isolate mutation harness edits in disposable git worktrees.

The active worktree is never mutated. A marker in the worktree-specific git
directory records the scratch worktree and every affected tracked path. Normal
completion, exceptions, timeouts, SIGINT, and SIGTERM remove the scratch
worktree and marker. SIGKILL leaves the marker so pre-push can fail before
running validators from an unverified tree.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import FrameType
from typing import Any, TextIO

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.testing import mutation_workspace_git, mutation_workspace_recovery  # noqa: E402

scratch_directory = mutation_workspace_git.scratch_directory
_allowed_scratch_roots = mutation_workspace_git.allowed_scratch_roots
MutationWorkspaceError = mutation_workspace_git.MutationWorkspaceError
marker_directory = mutation_workspace_git.marker_directory
tracked_repository_path = mutation_workspace_git.tracked_repository_path
_add_worktree = mutation_workspace_git.add_worktree
_git_root = mutation_workspace_git.git_root
_relative_target = mutation_workspace_git.relative_target
_remove_worktree = mutation_workspace_git.remove_worktree
_unlock_stale_worktree = mutation_workspace_git.unlock_stale_worktree
_discard_half_created_worktree = mutation_workspace_recovery.discard_half_created_worktree
_require_git_stdout = mutation_workspace_git.require_git_stdout
_run_git = mutation_workspace_git.run_git

EXIT_OK = 0
EXIT_BLOCKED = 1
EXIT_EXTERNAL_ERROR = 3
MARKER_SCHEMA_VERSION = 1


class MutationInterrupted(SystemExit):
    """Raised on a catchable termination signal so cleanup can run."""


@dataclass(frozen=True, slots=True)
class TargetSnapshot:
    """Hash of one active-worktree path before the mutation run."""

    path: str
    sha256: str


@dataclass(frozen=True, slots=True)
class MutationWorkspace:
    """Scratch worktree and durable marker for one mutation run."""

    root: Path
    marker_path: Path
    targets: tuple[TargetSnapshot, ...]


@dataclass(slots=True)
class _SignalState:
    cleaning_up: bool = False
    pending_signal: int | None = None


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def purge_bytecode(root: Path) -> None:
    """Delete Python bytecode caches below an isolated worktree path."""
    for pycache in sorted(root.rglob("__pycache__"), reverse=True):
        if pycache.is_dir():
            shutil.rmtree(pycache)


def mutation_child_env() -> dict[str, str]:
    """Build the environment for a child process a mutation harness starts.

    ``purge_bytecode`` clears only ``__pycache__`` below the mutated tree. A child that
    inherits ``PYTHONPYCACHEPREFIX`` can import a stale ``.pyc`` from the prefix tree and
    grade a mutant for the wrong reason (issues #7791, #7980).

    Returns:
        A copy of ``os.environ`` without ``PYTHONPYCACHEPREFIX`` and with
        ``PYTHONDONTWRITEBYTECODE=1``.
    """
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPYCACHEPREFIX"}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def run_mutation_child(cmd: Sequence[str], repo_root: Path) -> subprocess.CompletedProcess[str]:
    """Run ``cmd`` in ``repo_root`` with the environment from ``mutation_child_env``.

    Returns:
        The finished process with captured UTF-8 text output. A nonzero exit does not raise.
    """
    return subprocess.run(
        list(cmd),
        cwd=repo_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=mutation_child_env(),
        check=False,
    )


def run_mutation_pytest(repo_root: Path, tests: Sequence[str]) -> int:
    """Purge bytecode below ``repo_root``, then run ``tests`` fail-fast as a mutation child.

    Returns:
        The pytest exit code.
    """
    purge_bytecode(repo_root)
    cmd = [sys.executable, "-m", "pytest", *tests, "-x", "-q"]
    return run_mutation_child(cmd, repo_root).returncode


def apply_mutant(original: bytes, old: bytes, new: bytes) -> bytes:
    """Replace the one occurrence of ``old``; raise ``PATTERN-AMBIGUOUS`` for zero or many."""
    count = original.count(old)
    if count != 1:
        raise ValueError(f"PATTERN-AMBIGUOUS: {count} matches, need exactly 1: {old!r}")
    return original.replace(old, new, 1)


def apply_mutant_status(original: bytes, old: bytes, new: bytes) -> tuple[bytes, str]:
    """Replace the one occurrence of ``old`` and report how the replacement went.

    Harness outcomes: DEAD (tests caught the mutant), SURVIVED (tests missed it),
    DID-NOT-APPLY (pattern absent or no byte changed).

    Returns:
        ``(mutated, "OK")`` on success, or ``(original, "DID-NOT-APPLY")`` when ``old`` is absent.

    Raises:
        ValueError: ``old`` occurs more than once, or the replacement changes no byte.
    """
    count = original.count(old)
    if count == 0:
        return original, "DID-NOT-APPLY"
    if count > 1:
        raise ValueError(
            f"PATTERN-AMBIGUOUS: pattern appears {count} times (need exactly 1): {old!r}"
        )
    mutated = original.replace(old, new, 1)
    if mutated == original:
        raise ValueError(f"Mutation produced byte-identical output for: {old!r}")
    return mutated, "OK"


def _snapshot_targets(repo_root: Path, targets: Sequence[Path | str]) -> tuple[TargetSnapshot, ...]:
    if not targets:
        raise MutationWorkspaceError("at least one mutation target is required")
    relative_paths = sorted({_relative_target(repo_root, target) for target in targets})
    return tuple(
        TargetSnapshot(path=path.as_posix(), sha256=_sha256(repo_root / path))
        for path in relative_paths
    )


def _head_object(repo_root: Path, path: str) -> str | None:
    """Return the object id ``HEAD`` records for ``path``, or None when ``HEAD`` lacks it."""
    entry = _run_git(repo_root, "--literal-pathspecs", "ls-tree", "HEAD", "--", path)
    if entry.returncode != 0:
        raise MutationWorkspaceError(
            f"cannot read mutation target from HEAD {path}: {entry.stderr.strip()}"
        )
    return entry.stdout.split()[2] if entry.stdout.strip() else None


def _exists_at(repo_root: Path, path: str) -> bool:
    """Return True when ``path`` itself exists, not a file reached through a symlinked parent."""
    parents = (repo_root / parent for parent in Path(path).parents)
    return os.path.lexists(repo_root / path) and not any(p.is_symlink() for p in parents)


def _holds_object(repo_root: Path, path: str, head_object: str, *, exact_bytes: bool) -> bool:
    """Return True when the file or symlink at ``path`` holds the content of ``head_object``."""
    target = repo_root / path
    if target.is_symlink():
        link = _run_git(repo_root, "cat-file", "blob", head_object)
        return link.returncode == 0 and os.readlink(target) == link.stdout
    if not target.is_file():
        return False
    active_object = _require_git_stdout(
        repo_root,
        "hash-object",
        *(("--no-filters",) if exact_bytes else ()),
        "--",
        path,
        error=f"cannot hash active mutation target {path}",
    )
    return active_object == head_object


def _is_clean(repo_root: Path, *paths: str) -> bool:
    """Return True when git reports no tracked change under ``paths``, or anywhere without one."""
    status = _run_git(
        repo_root,
        "--literal-pathspecs",
        "status",
        "--porcelain=v1",
        "--untracked-files=no",
        "--",
        *paths,
    )
    if status.returncode != 0:
        raise MutationWorkspaceError(
            f"cannot inspect mutation target state {' '.join(paths)}: {status.stderr.strip()}"
        )
    return not status.stdout


def _target_matches_head(repo_root: Path, path: str, *, exact_bytes: bool = False) -> bool:
    """Return True when the index and the working tree both hold the ``HEAD`` state of ``path``.

    ``git status`` alone is not proof: it skips paths flagged assume-unchanged or
    skip-worktree, so the content is hashed too. Git normalizes line endings and runs
    clean filters before it compares; ``exact_bytes`` also refuses a difference those hide.
    A path that is absent everywhere matches. When a commit removed the path or made it a
    symlink, its content may now sit at another path, so the whole tracked tree must be clean.
    """
    if not _is_clean(repo_root, path):
        return False
    head_object = _head_object(repo_root, path)
    exists = _exists_at(repo_root, path)
    if (not exists or (repo_root / path).is_symlink()) and not _is_clean(repo_root):
        return False
    if head_object is None or not exists:
        return head_object is None and not exists
    return _holds_object(repo_root, path, head_object, exact_bytes=exact_bytes)


def _require_targets_match_head(repo_root: Path, targets: Sequence[TargetSnapshot]) -> None:
    for target in targets:
        if not _target_matches_head(repo_root, target.path):
            raise MutationWorkspaceError(
                f"mutation target has uncommitted changes: {target.path}. "
                "Commit or stash it before running the harness."
            )


def _marker_payload(
    repo_root: Path,
    scratch_root: Path,
    targets: Sequence[TargetSnapshot],
) -> dict[str, Any]:
    return {
        "schema_version": MARKER_SCHEMA_VERSION,
        "pid": os.getpid(),
        "repo_root": str(repo_root),
        "scratch_worktree": str(scratch_root),
        "targets": [{"path": target.path, "sha256": target.sha256} for target in targets],
    }


def _write_marker(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def _mark_run_finished(path: Path, payload: dict[str, Any]) -> None:
    finished_payload = {**payload, "pid": None}
    replacement = path.with_name(f".{path.name}.{uuid.uuid4().hex}.finished")
    _write_marker(replacement, finished_payload)
    os.replace(replacement, path)


def _validate_active_targets(
    repo_root: Path, targets: Sequence[TargetSnapshot]
) -> list[tuple[str, str]]:
    states: list[tuple[str, str]] = []
    for target in targets:
        path = repo_root / target.path
        if not path.is_file():
            states.append((target.path, "MISSING"))
        elif _sha256(path) != target.sha256:
            states.append((target.path, "MODIFIED"))
        else:
            states.append((target.path, "UNCHANGED"))
    return states


def _require_active_targets_unchanged(repo_root: Path, targets: Sequence[TargetSnapshot]) -> None:
    changed = [
        f"{path} [{state}]"
        for path, state in _validate_active_targets(repo_root, targets)
        if state != "UNCHANGED"
    ]
    if changed:
        joined = ", ".join(changed)
        raise MutationWorkspaceError(
            f"active mutation targets changed during isolated run: {joined}"
        )


def _require_targets_recoverable(repo_root: Path, targets: Sequence[TargetSnapshot]) -> None:
    """Refuse recovery while a target may hold a leftover mutant.

    A target that differs from its snapshot is safe when it matches ``HEAD``: a commit or
    a rebase changed it after the harness died (issue #7809).
    """
    uncommitted = [
        f"{path} [{state}]"
        for path, state in _validate_active_targets(repo_root, targets)
        if state != "UNCHANGED" and not _target_matches_head(repo_root, path, exact_bytes=True)
    ]
    if uncommitted:
        raise MutationWorkspaceError(
            f"mutation targets differ from both the marker and HEAD: {', '.join(uncommitted)}. "
            "The difference may be a leftover mutant. Inspect it with "
            "`git status -- <path>` and `git diff HEAD -- <path>`, commit or restore the "
            "path, then rerun recover. See docs/runbooks/local-hook-failure.md."
        )


def _install_signal_handlers(state: _SignalState) -> dict[int, Any]:
    def handle_signal(signum: int, _frame: FrameType | None) -> None:
        if state.cleaning_up:
            state.pending_signal = signum
            return
        state.cleaning_up = True
        raise MutationInterrupted(128 + signum)

    previous: dict[int, Any] = {}
    for signum in (signal.SIGINT, signal.SIGTERM):
        try:
            previous[signum] = signal.getsignal(signum)
            signal.signal(signum, handle_signal)
        except ValueError:
            return {}
    return previous


def _restore_signal_handlers(previous: dict[int, Any]) -> None:
    for signum, handler in previous.items():
        signal.signal(signum, handler)


def _cleanup_workspace(
    repo_root: Path,
    scratch_root: Path,
    marker_path: Path,
    snapshots: Sequence[TargetSnapshot],
    payload: dict[str, Any],
    signal_state: _SignalState,
    body_error: BaseException | None,
) -> None:
    signal_state.cleaning_up = True
    cleanup_errors: list[str] = []
    try:
        _remove_worktree(repo_root, scratch_root)
    except (MutationWorkspaceError, OSError) as exc:
        cleanup_errors.append(str(exc))
    try:
        _require_active_targets_unchanged(repo_root, snapshots)
    except (MutationWorkspaceError, OSError) as exc:
        cleanup_errors.append(str(exc))

    if not cleanup_errors:
        try:
            marker_path.unlink(missing_ok=True)
        except OSError as exc:
            cleanup_errors.append(f"cannot remove mutation marker: {exc}")

    if cleanup_errors:
        try:
            _mark_run_finished(marker_path, payload)
        except OSError as exc:
            cleanup_errors.append(f"cannot mark mutation run finished: {exc}")
        if body_error is None:
            if signal_state.pending_signal is not None:
                raise MutationInterrupted(128 + signal_state.pending_signal)
            raise MutationWorkspaceError("; ".join(cleanup_errors))
    if body_error is None and signal_state.pending_signal is not None:
        raise MutationInterrupted(128 + signal_state.pending_signal)


@contextmanager
def isolated_mutation_worktree(
    repo_root: Path,
    targets: Sequence[Path | str],
) -> Iterator[MutationWorkspace]:
    """Yield a detached worktree where mutation targets can be changed safely."""
    root = _git_root(repo_root)
    snapshots = _snapshot_targets(root, targets)
    _require_targets_match_head(root, snapshots)
    run_id = uuid.uuid4().hex
    scratch_parent = scratch_directory(root)
    scratch_root = scratch_parent / run_id
    marker_path = marker_directory(root) / f"{run_id}.json"
    workspace = MutationWorkspace(
        root=scratch_root,
        marker_path=marker_path,
        targets=snapshots,
    )
    payload = _marker_payload(root, scratch_root, snapshots)

    signal_state = _SignalState()
    previous_handlers = _install_signal_handlers(signal_state)
    body_error: BaseException | None = None
    cleanup_completed = False
    try:
        try:
            _write_marker(marker_path, payload)
            _add_worktree(root, scratch_root)
            yield workspace
        except BaseException as exc:
            body_error = exc
            raise
        finally:
            _cleanup_workspace(
                root,
                scratch_root,
                marker_path,
                snapshots,
                payload,
                signal_state,
                body_error,
            )
            cleanup_completed = True
    except MutationInterrupted as exc:
        if not cleanup_completed:
            _cleanup_workspace(
                root,
                scratch_root,
                marker_path,
                snapshots,
                payload,
                signal_state,
                exc,
            )
        raise
    finally:
        _restore_signal_handlers(previous_handlers)


def _read_marker(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MutationWorkspaceError(f"cannot read marker {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise MutationWorkspaceError(f"marker is not a JSON object: {path}")
    if payload.get("schema_version") != MARKER_SCHEMA_VERSION:
        raise MutationWorkspaceError(f"unsupported marker schema: {path}")
    return payload


def _read_target_snapshots(payload: dict[str, Any], marker: Path) -> tuple[TargetSnapshot, ...]:
    raw_targets = payload.get("targets")
    if not isinstance(raw_targets, list) or not raw_targets:
        raise MutationWorkspaceError(f"marker has no targets: {marker}")

    targets: list[TargetSnapshot] = []
    for raw in raw_targets:
        if not isinstance(raw, dict):
            raise MutationWorkspaceError(f"marker target is not an object: {marker}")
        path = raw.get("path")
        digest = raw.get("sha256")
        if not isinstance(path, str) or not path:
            raise MutationWorkspaceError(f"marker target path is invalid: {marker}")
        if not isinstance(digest, str) or len(digest) != 64:
            raise MutationWorkspaceError(f"marker target hash is invalid: {marker}")
        relative = Path(path)
        if relative.is_absolute() or ".." in relative.parts:
            raise MutationWorkspaceError(f"marker target escapes repository: {path}")
        targets.append(TargetSnapshot(path=relative.as_posix(), sha256=digest))
    return tuple(targets)


def _marker_files(repo_root: Path) -> list[Path]:
    directory = marker_directory(repo_root)
    try:
        return sorted(directory.iterdir())
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise MutationWorkspaceError(
            f"cannot inspect mutation marker directory {directory}: {exc}"
        ) from exc


def _pid_is_running(raw_pid: object) -> bool:
    if isinstance(raw_pid, bool) or not isinstance(raw_pid, int) or raw_pid <= 0:
        return False
    try:
        os.kill(raw_pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _print_marker(
    repo_root: Path,
    marker: Path,
    payload: dict[str, Any],
    stream: TextIO,
) -> None:
    targets = _read_target_snapshots(payload, marker)
    process_state = "running" if _pid_is_running(payload.get("pid")) else "not running"
    print(f"marker: {marker}", file=stream)
    print(f"process: {payload.get('pid')} ({process_state})", file=stream)
    print(f"scratch worktree: {payload.get('scratch_worktree')}", file=stream)
    print("affected tracked paths:", file=stream)
    for path, state in _validate_active_targets(repo_root, targets):
        print(f"  - {path} [{state}]", file=stream)


def check_markers(repo_root: Path, stream: TextIO | None = None) -> int:
    """Fail closed when any mutation workspace marker remains."""
    output = stream or sys.stderr
    root = _git_root(repo_root)
    markers = _marker_files(root)
    if not markers:
        return EXIT_OK

    print("ERROR: incomplete mutation harness state; push blocked.", file=output)
    for marker in markers:
        try:
            payload = _read_marker(marker)
            _print_marker(root, marker, payload, output)
        except MutationWorkspaceError as exc:
            print(f"marker: {marker} [INVALID: {exc}]", file=output)
    print(
        "Run `uv run --frozen python -m scripts.testing.mutation_workspace recover` "
        "after the mutation process stops.",
        file=output,
    )
    return EXIT_BLOCKED


def _scratch_root_from_marker(repo_root: Path, payload: dict[str, Any], marker: Path) -> Path:
    raw_path = payload.get("scratch_worktree")
    if not isinstance(raw_path, str) or not raw_path:
        raise MutationWorkspaceError(f"marker scratch worktree is invalid: {marker}")
    scratch = Path(raw_path).resolve()
    allowed_roots = _allowed_scratch_roots(repo_root)
    if not any(scratch.is_relative_to(root) for root in allowed_roots):
        raise MutationWorkspaceError(
            f"marker scratch worktree is outside {allowed_roots[0]}: {scratch}"
        )
    return scratch


def recover_marker(
    repo_root: Path,
    marker: Path,
    stream: TextIO | None = None,
) -> int:
    """Recover one stale marker after verifying active targets."""
    output = stream or sys.stderr
    root = _git_root(repo_root)
    marker_root = marker_directory(root)
    resolved_marker = marker.resolve()
    if resolved_marker.parent != marker_root:
        print(f"ERROR: marker is outside {marker_root}: {marker}", file=output)
        return EXIT_BLOCKED
    try:
        payload = _read_marker(resolved_marker)
        if _pid_is_running(payload.get("pid")):
            raise MutationWorkspaceError(f"mutation process {payload.get('pid')} is still running")
        targets = _read_target_snapshots(payload, resolved_marker)
        _require_targets_recoverable(root, targets)
        scratch = _scratch_root_from_marker(root, payload, resolved_marker)
        marker_mtime = resolved_marker.stat().st_mtime
        _unlock_stale_worktree(root, scratch, marker_mtime)
        for discarded in _discard_half_created_worktree(root, scratch, marker_mtime):
            print(f"removed half-created worktree state: {discarded}", file=output)
        _remove_worktree(root, scratch)
        resolved_marker.unlink(missing_ok=True)
        print(f"recovered mutation workspace: {scratch}", file=output)
    except (MutationWorkspaceError, OSError) as exc:
        print(f"ERROR: cannot recover {resolved_marker}: {exc}", file=output)
        return EXIT_BLOCKED
    return EXIT_OK


def recover_markers(repo_root: Path, stream: TextIO | None = None) -> int:
    """Remove stale scratch worktrees after verifying active targets."""
    output = stream or sys.stderr
    failures = [
        marker
        for marker in _marker_files(_git_root(repo_root))
        if recover_marker(repo_root, marker, output) != EXIT_OK
    ]
    return EXIT_BLOCKED if failures else EXIT_OK


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "recover"), nargs="?", default="check")
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "recover":
            return recover_markers(args.repo_root)
        return check_markers(args.repo_root)
    except MutationWorkspaceError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL_ERROR


if __name__ == "__main__":
    sys.exit(main())
