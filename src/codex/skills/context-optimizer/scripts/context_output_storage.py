"""Filesystem and Git index access for context output validation."""

from __future__ import annotations

import subprocess
from bisect import bisect_left
from collections import UserDict
from contextlib import contextmanager
from contextvars import ContextVar
from itertools import takewhile
from pathlib import Path
from typing import IO, TYPE_CHECKING, cast

from path_validation import get_repo_root, validate_path_within_repo

if TYPE_CHECKING:
    from collections.abc import Generator

_GIT = "git"
_INDEX_UNREADABLE = "Unable to read the Git index"
_INDEX_READER: ContextVar[subprocess.Popen[bytes] | None] = ContextVar("index_reader", default=None)


class _IndexListings(UserDict[Path, list[bytes]]):
    """Sorted index paths per repository, listed on the first read."""

    def __missing__(self, repo_root: Path) -> list[bytes]:
        self[repo_root] = _list_index(".", repo_root)
        return self[repo_root]


_INDEX_LISTINGS: ContextVar[_IndexListings | None] = ContextVar("index_listings", default=None)


@contextmanager
def shared_index_reader(repo_root: Path) -> Generator[None]:
    """Serve each staged read in the block from one Git process.

    A check reads over a hundred files. One process per file takes longer than
    the commit hook allows on a busy machine. The process reads the index once,
    so the index must not change inside the block. The block also lists the
    index once, not once per directory.

    Yields:
        Nothing.

    Raises:
        RuntimeError: Git does not start.
    """
    try:
        reader = subprocess.Popen(
            ["git", "cat-file", "--batch"],
            cwd=repo_root,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
    except OSError as error:
        raise RuntimeError(_INDEX_UNREADABLE) from error
    token = _INDEX_READER.set(reader)
    listings = _INDEX_LISTINGS.set(_IndexListings())
    try:
        yield
    finally:
        _INDEX_LISTINGS.reset(listings)
        _INDEX_READER.reset(token)
        reader.communicate()


def _next_answer(answers: IO[bytes]) -> bytes | None:
    """Read one answer of the shared Git process.

    Returns:
        The content of the file, or None when the index does not hold it.

    Raises:
        ValueError: The answer is cut short.
    """
    header = answers.readline()
    if header.endswith(b" missing\n"):
        return None
    content = answers.read(int(header.rpartition(b" ")[2]))
    if answers.read(1) != b"\n":
        raise ValueError(_INDEX_UNREADABLE)
    return content


def _read_shared(reader: subprocess.Popen[bytes], relative_path: str) -> bytes | None:
    """Read one staged file through the shared Git process.

    Returns:
        The content of the file, or None when the index does not hold it.

    Raises:
        RuntimeError: Git gives no complete answer.
    """
    # Both streams are pipes, so neither is None.
    requests = cast("IO[bytes]", reader.stdin)
    try:
        requests.write(f":{relative_path}\n".encode())
        requests.flush()
        return _next_answer(cast("IO[bytes]", reader.stdout))
    except (OSError, ValueError) as error:
        raise RuntimeError(_INDEX_UNREADABLE) from error


def _read_alone(relative_path: str, repo_root: Path) -> bytes | None:
    """Read one staged file with its own Git process.

    Returns:
        The content of the file, or None when Git cannot show it.

    Raises:
        RuntimeError: Git does not start.
    """
    try:
        result = subprocess.run(
            [_GIT, "show", f":{relative_path}"],
            cwd=repo_root,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise RuntimeError(_INDEX_UNREADABLE) from error
    return result.stdout if result.returncode == 0 else None


def _resolved_repo_root(repo_root: Path | None) -> Path:
    """Return an absolute repository root for filesystem and Git reads."""
    return (repo_root or get_repo_root()).resolve()


def _repo_relative_path(path: Path, repo_root: Path) -> str:
    """Return a validated path relative to the repository root."""
    return path.resolve().relative_to(repo_root.resolve()).as_posix()


def _read_staged_text(path: Path, repo_root: Path) -> str | None:
    """Read a UTF-8 file from the Git index, returning None when absent."""
    relative_path = _repo_relative_path(path, repo_root)
    reader = _INDEX_READER.get()
    # The shared process takes one path per line and drops a carriage return at the end.
    if reader is None or "\n" in relative_path or "\r" in relative_path:
        content = _read_alone(relative_path, repo_root)
    else:
        content = _read_shared(reader, relative_path)
    if content is None:
        return None
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"Git index file is not UTF-8: {path}") from error


def _list_index(relative_directory: str, repo_root: Path) -> list[bytes]:
    """List the index for one directory.

    Returns:
        Sorted paths.

    Raises:
        RuntimeError: Git does not start or reports an error.
    """
    try:
        result = subprocess.run(
            ["git", "ls-files", "--cached", "-z", "--", relative_directory],
            cwd=repo_root,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise RuntimeError("Unable to list the Git index") from error
    if result.returncode != 0:
        raise RuntimeError("Unable to list the Git index")
    return sorted(path for path in result.stdout.split(b"\0") if path)


def _index_paths(relative_directory: str, repo_root: Path) -> list[bytes]:
    """Read the index paths, from the one listing of a shared block when it is open.

    Returns:
        Sorted paths, for the whole index when a shared block is open.
    """
    listings = _INDEX_LISTINGS.get()
    if listings is None:
        return _list_index(relative_directory, repo_root)
    return listings[repo_root]


def _staged_paths_under(directory: Path, repo_root: Path) -> set[str]:
    """Return index paths below a validated directory."""
    relative_directory = _repo_relative_path(directory, repo_root)
    prefix = b"" if relative_directory == "." else f"{relative_directory}/".encode()
    paths = _index_paths(relative_directory, repo_root)
    below = takewhile(lambda path: path.startswith(prefix), paths[bisect_left(paths, prefix) :])
    return {path.decode("utf-8") for path in below}


def _detail_names(detail_dir: Path, repo_root: Path, staged: bool) -> set[str]:
    """Return direct detail entries from the index or worktree."""
    if staged:
        relative_dir = _repo_relative_path(detail_dir, repo_root)
        prefix = "" if relative_dir == "." else f"{relative_dir.rstrip('/')}/"
        return {
            path[len(prefix) :].split("/", 1)[0]
            for path in _staged_paths_under(detail_dir, repo_root)
            if not prefix or path.startswith(prefix)
        }
    if not detail_dir.exists() or not detail_dir.is_dir():
        return set()
    entries = list(detail_dir.iterdir())
    for entry in entries:
        validate_path_within_repo(entry, repo_root)
    return {entry.name for entry in entries}


def _output_files(output_root: Path, repo_root: Path, staged: bool) -> set[str]:
    """Return all file paths below an output root."""
    if staged:
        return _staged_paths_under(output_root, repo_root)
    if not output_root.exists():
        return set()
    if not output_root.is_dir():
        return {_repo_relative_path(output_root, repo_root)}
    files: set[str] = set()
    for path in output_root.rglob("*"):
        validate_path_within_repo(path, repo_root)
        if not path.is_dir():
            files.add(_repo_relative_path(path, repo_root))
    return files


def _read_text(path: Path, repo_root: Path, staged: bool) -> str | None:
    """Read a UTF-8 file from the index or worktree."""
    if staged:
        return _read_staged_text(path, repo_root)
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")


def _manifest_path_value(value: object, field: str) -> str:
    """Validate a manifest path value before resolving it."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Manifest field '{field}' must be a non-empty string")
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        raise PermissionError(f"Unsafe manifest path in '{field}': {value}")
    return path.as_posix()
