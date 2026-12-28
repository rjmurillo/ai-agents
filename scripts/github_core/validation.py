"""Input validation: GitHub name validation, path traversal prevention."""

from __future__ import annotations

import os
import re
from pathlib import Path

# Owner: alphanumeric + hyphens, 1-39 chars, cannot start/end with hyphen
_OWNER_PATTERN = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]{0,37}[a-zA-Z0-9])?$")

# Repo: alphanumeric, hyphens, underscores, periods, 1-100 chars
_REPO_PATTERN = re.compile(r"^[a-zA-Z0-9._-]{1,100}$")

# `.` and `..` are the two names GitHub refuses outright, because both are
# directory aliases. Callers interpolate these values into URL paths, so a
# name that means "parent directory" must not reach that position. Longer
# dot runs such as `...` are legal repository names and stay allowed.
_DIRECTORY_ALIASES = frozenset({".", ".."})

_TRAVERSAL_PATTERN = re.compile(r"\.\.[/\\]")


def is_github_name_valid(name: str, name_type: str) -> bool:
    """Validate a GitHub owner or repository name.

    Prevents command injection (CWE-78) by enforcing GitHub naming rules.

    Args:
        name: The name to validate.
        name_type: Either "owner" or "repo" (case-insensitive).

    Returns:
        True if the name conforms to GitHub's rules.
    """
    if not name or not name.strip():
        return False

    if name in _DIRECTORY_ALIASES:
        return False

    normalized = name_type.lower()
    if normalized == "owner":
        return bool(_OWNER_PATTERN.match(name))
    if normalized == "repo":
        return bool(_REPO_PATTERN.match(name))

    return False


def is_safe_file_path(path: str, allowed_base: str | None = None) -> bool:
    """Validate that a file path does not traverse outside allowed boundaries.

    Prevents path traversal attacks (CWE-22).

    Args:
        path: The file path to validate.
        allowed_base: Base directory paths must stay within. When ``None``,
            the repository root is used, falling back to the working directory
            only when git confirms there is no repository. A filesystem root
            written as one (``/`` or ``C:\\``) contains every path on it.

    Returns:
        True if the resolved path stays within the allowed base. False when the
        containment base cannot be established, because a check that silently
        answers a different question is worse than one that refuses to answer.
        False also when the base only resolves to a filesystem root (a default,
        blank or relative base, or a symlink): such a base bounds nothing, and
        no caller chose it.
    """
    if "\0" in path or _TRAVERSAL_PATTERN.search(path):
        return False

    # Read before the default is filled in: only a caller can name a root.
    named_base = Path(allowed_base) if allowed_base is not None else None
    try:
        if allowed_base is None:
            from scripts.github_core.repo import REPO_ROOT_NOT_A_REPO, resolve_repo_root

            repo_root, reason = resolve_repo_root()
            if repo_root is not None:
                allowed_base = str(repo_root)
            elif reason == REPO_ROOT_NOT_A_REPO:
                # Git answered: there is no repository. The working directory
                # is then the only boundary available, and it is a fact rather
                # than a guess.
                allowed_base = os.getcwd()
            else:
                # Git could not answer. The repo root is unknown, not known to
                # be absent, so there is no base to check containment against.
                return False
        target = Path(path).resolve()
        base = Path(allowed_base).resolve()
        if base == Path(base.anchor):
            # `root` is empty for a Windows base that names only a drive or host.
            is_named_root = (
                named_base is not None
                and bool(named_base.root)
                and named_base == Path(named_base.anchor)
            )
            return is_named_root and target.is_relative_to(base)
        resolved_path, resolved_base = str(target), str(base)
        return resolved_path == resolved_base or resolved_path.startswith(resolved_base + os.sep)
    except (OSError, ValueError):
        return False


def _candidate_temp_roots() -> list[str]:
    """Return all temp-directory roots a mktemp-style command may use.

    macOS resolves TMPDIR to a per-user /var/folders/.../T/ path. mktemp -t
    may place files under /tmp or /private/tmp depending on PATH and shell.
    Linux GNU mktemp obeys TMPDIR consistently. Collect every plausible
    base so reply staging works under all shells.
    """
    import tempfile

    roots: list[str] = []
    seen: set[str] = set()
    for candidate in (
        os.environ.get("TMPDIR"),
        tempfile.gettempdir(),
        "/tmp",
        "/private/tmp",
    ):
        if not candidate:
            continue
        try:
            resolved = str(Path(candidate).resolve())
        except (OSError, ValueError):
            continue
        if resolved not in seen and Path(resolved).exists():
            seen.add(resolved)
            roots.append(resolved)
    return roots


def _candidate_git_dir_roots() -> list[str]:
    """Return the git dir for the current working directory, if one exists.

    In a linked worktree ``git rev-parse --git-dir`` returns the worktree-
    specific path (e.g. ``.git/worktrees/wt-4055/``), which is a safe scratch
    location for transient reply bodies when ``/tmp`` is unavailable and the
    working tree must stay clean of untracked files.

    Returns an empty list when git is not available or the cwd is not inside
    a repository.
    """
    import subprocess

    try:
        result = subprocess.run(
            ["git", "rev-parse", "--git-dir"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        if result.returncode != 0:
            return []
        git_dir = result.stdout.strip()
        if not git_dir:
            return []
        resolved = str(Path(git_dir).resolve())
        if Path(resolved).is_dir():
            return [resolved]
    except (OSError, subprocess.TimeoutExpired):
        pass
    return []


# Kernel pseudo-filesystems. Their files can expose the process environment,
# which holds the GitHub token, so no body file may come from them.
_PSEUDO_FILESYSTEM_ROOTS = (Path("/proc"), Path("/sys"), Path("/dev"))
# A plain tmpfs some hosts use as TMPDIR, so it stays allowed under /dev.
_DEV_SHM = Path("/dev/shm")


def is_pseudo_filesystem_path(resolved: Path) -> bool:
    """Return True when a resolved path is under ``/proc``, ``/sys`` or ``/dev``.

    ``/dev/shm`` and paths below it are allowed. Only POSIX has these mounts,
    so a Windows path never matches.
    """
    if os.name == "nt":
        return False
    if _DEV_SHM in resolved.parents:
        return False
    return any(resolved == root or root in resolved.parents for root in _PSEUDO_FILESYSTEM_ROOTS)


def body_file_repo_root() -> Path | None:
    """Return the resolved repo root of the working directory, else None.

    Unlike :func:`is_safe_file_path`, this never falls back to the working
    directory when git finds no repository. A body file is sent to GitHub,
    and the working directory is no boundary for that (issue #6916).
    """
    from scripts.github_core.repo import resolve_repo_root

    repo_root, _reason = resolve_repo_root()
    if repo_root is None:
        return None
    try:
        return Path(repo_root).resolve()
    except (OSError, ValueError):
        return None


def is_allowed_body_file_path(path: str) -> bool:
    """Return True when a body or comment file sits under an approved root.

    This is the one containment rule for every skill script that reads a body
    or comment file and sends it to GitHub (issue #6667). It never exits, so
    a caller that owns an output envelope can report the failure in its own
    shape. :func:`assert_valid_body_file` is the exiting wrapper.

    Approved roots, checked in this order: the repository root of the working
    directory, every temp root from :func:`_candidate_temp_roots`, the git dir
    from :func:`_candidate_git_dir_roots`. Outside a repository there is no
    repo root, and the working directory is never a root: it can be any
    directory, such as ``/`` (issue #6916). A path under a kernel
    pseudo-filesystem (see :func:`is_pseudo_filesystem_path`) is refused under
    every root. No caller adds roots, so every script
    accepts the same paths. A relative-path base such as ``GITHUB_WORKSPACE`` only
    resolves the path and never widens the roots. Paths are resolved before the
    prefix test, so a symlink under an approved root that points elsewhere is
    rejected. The caller owns the existence check.

    Every body-file script then reads its file through
    :func:`read_body_file_text`, which applies this rule and the stricter
    location and open checks (owner decision D14, 2026-10-24, issue #6667;
    issue #6919). ``new_pr.py`` and ``edit_pr_body.py`` refuse the git dir
    there; the others keep it.

    Args:
        path: The file path to check.

    Returns:
        True when the resolved path stays within an approved root.
    """
    if _TRAVERSAL_PATTERN.search(path):
        return False
    try:
        if is_pseudo_filesystem_path(Path(path).resolve()):
            return False
    except (OSError, ValueError):
        return False

    repo_root = body_file_repo_root()
    roots = [
        *([str(repo_root)] if repo_root is not None else []),
        *_candidate_temp_roots(),
        *_candidate_git_dir_roots(),
    ]
    # A root that is the filesystem root bounds nothing, so it never counts.
    return any(
        Path(root) != Path(Path(root).anchor) and is_safe_file_path(path, root) for root in roots
    )


def read_body_file_text(
    path: str,
    base: str | Path | None = None,
    *,
    allow_git_dir: bool = False,
) -> str:
    """Read a body file through the strict shared reader in ``body_file``.

    See :func:`github_core.body_file.read_body_file_text` for the checks.
    """
    from scripts.github_core.body_file import read_body_file_text as _read  # avoid cycle

    return _read(path, base, allow_git_dir=allow_git_dir)


def assert_valid_body_file(body_file: str, allowed_base: str | None = None) -> None:
    """Validate a body file parameter for safe file access.

    Raises SystemExit if the file does not exist or escapes the allowed base.

    When allowed_base is None, accepts paths within either the repo root or
    any plausible system temp directory (TMPDIR, tempfile.gettempdir(), /tmp,
    or /private/tmp) or the repository git dir. The git-dir path supports
    transient reply bodies in linked worktrees where /tmp is unavailable and
    untracked files in the working tree are undesirable. The rule itself lives
    in :func:`is_allowed_body_file_path`.

    An explicit allowed_base also refuses every path that
    :func:`is_pseudo_filesystem_path` matches, whatever the base is.

    Args:
        body_file: The file path to validate.
        allowed_base: Optional base directory restriction.
    """
    from scripts.github_core.api import error_and_exit  # lazy import to avoid cycle

    if not Path(body_file).exists():
        error_and_exit(f"Body file not found: {body_file}", 2)

    if allowed_base is not None:
        # A root base contains the pseudo filesystems, so refuse them by name.
        if is_pseudo_filesystem_path(Path(body_file).resolve()) or not is_safe_file_path(
            body_file, allowed_base
        ):
            error_and_exit(f"Body file path traversal not allowed: {body_file}", 2)
        return

    if not is_allowed_body_file_path(body_file):
        error_and_exit(f"Body file path traversal not allowed: {body_file}", 2)


def escaped_newline_body_error(body: str | None) -> str | None:
    """Detect a body whose line breaks arrived as literal backslash-n text.

    A caller that builds a Markdown body in a shell without escape
    interpretation, or in a language that passes the string through
    verbatim, sends the two characters backslash and n where a newline was
    meant. ``gh`` writes them literally and GitHub renders the whole body as
    one unbroken paragraph, losing every heading, list and table. Nothing
    errors, so the corruption is only visible to a human reading the
    rendered result later.

    The signal is the conjunction, not either half alone. A body may
    legitimately mention a backslash-n sequence inside a code fence while
    still carrying real line breaks, and that case must keep working. Only a
    body that has the sequence *and* no line break at all was, with near
    certainty, meant to have newlines.

    ``strip()`` guards the common single-line-plus-trailing-newline shape,
    which is what the two issues that prompted this check actually looked
    like.

    ``None`` is a live input, not just a test shape: edit_issue_body.py
    declares ``--body`` with ``default=None``, so the annotation has to
    admit it. mypy caught the narrower version on the diff-line ratchet.

    Args:
        body: The inline body text as received from the caller.

    Returns:
        An operator-facing message naming the remedy, or None when the body
        is fine.
    """
    if not body:
        return None
    count = body.count("\\n")
    if count == 0 or "\n" in body.strip():
        return None
    return (
        f"Body carries {count} literal backslash-n sequence(s) and no line "
        "break, so GitHub would render it as one unbroken paragraph and drop "
        "every heading, list and table. Write the body to a file and pass "
        "--body-file, which cannot express this error."
    )


def inline_body_error(body: str | None) -> str | None:
    """Return the first problem with an inline ``--body``, or None.

    Every skill script that accepts ``--body`` has to reject the same two
    shapes: a body that is empty or whitespace-only, and a body whose line
    breaks are literal backslash-n (see
    :func:`escaped_newline_body_error`). Keeping both checks here means a
    caller spends one branch instead of two, which matters because the
    ``main`` functions that host them are already past the complexity
    ceiling and carry a ``noqa: C901``.

    Args:
        body: The inline body text as received from the caller.

    Returns:
        An operator-facing message, or None when the body is usable.
    """
    if not body or not body.strip():
        return "Body cannot be empty."
    return escaped_newline_body_error(body)


def resolved_body_error(body: str | None, *, from_file: bool) -> str | None:
    """Return the first problem with a resolved body, or None.

    An inline ``--body`` gets both checks of :func:`inline_body_error`. A
    ``--body-file`` body gets only the empty check: the escaped-newline check
    exists to steer an inline body to a file, and a file can quote a literal
    backslash-n on purpose, such as a Python bytes literal in inline code
    (issue #6940). ``new_pr_review_comment.py`` follows the same split.

    Args:
        body: The body text, inline or read from the file.
        from_file: True when the body came from ``--body-file``.

    Returns:
        An operator-facing message, or None when the body is usable.
    """
    if not from_file:
        return inline_body_error(body)
    if not body or not body.strip():
        return "Body cannot be empty."
    return None
