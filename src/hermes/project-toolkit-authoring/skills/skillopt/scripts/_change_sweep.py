"""Find old rule text in every file of a repository, for change_record.py.

The sweep must not call a file clean when it did not read it. So a file, a link,
or a folder that cannot be read is an open item.
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from _change_text import History, Phrase, RecordError, decode, folds

GIT_TIMEOUT_SECONDS = 120
# A git hook exports these, and each one would point git at another repository.
_GIT_LOCATION = frozenset(
    {
        "GIT_COMMON_DIR",
        "GIT_DIR",
        "GIT_INDEX_FILE",
        "GIT_NAMESPACE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_PREFIX",
        "GIT_WORK_TREE",
    }
)


def _git(
    repo: Path, *args: str, no_match: bool = False, blank: tuple[str, ...] = ()
) -> tuple[str, str]:
    """Run git and return its two outputs.

    `no_match` accepts exit 1 with no error text. `blank` names config keys to empty.
    """
    env = {key: value for key, value in os.environ.items() if key not in _GIT_LOCATION}
    env.update(LC_ALL="C", GIT_OPTIONAL_LOCKS="0")
    # A missing object makes git fetch, by a program that the repository can name.
    env.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")
    # Variables and not `-c`, because a key can hold an equals sign.
    given = env.get("GIT_CONFIG_COUNT") or "0"
    if not re.fullmatch("[0-9]{1,4}", given):
        raise RecordError(f"GIT_CONFIG_COUNT is not a count: {given!r}")
    count = int(given)
    for index, key in enumerate(blank, start=count):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = "false" if key.endswith(".required") else ""
    env["GIT_CONFIG_COUNT"] = str(count + len(blank))
    # The repository can name a program in core.fsmonitor, and git would run it.
    command = ["git", "-C", str(repo), "-c", "core.fsmonitor=false", *args]
    try:
        done = subprocess.run(
            command, capture_output=True, timeout=GIT_TIMEOUT_SECONDS, check=True, env=env
        )
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", "replace").strip()
        if no_match and exc.returncode == 1 and not detail:
            return "", ""
        raise RecordError(f"git {args[0]} failed in {repo}: {detail}") from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RecordError(f"git {args[0]} failed in {repo}: {exc}") from exc
    return (
        done.stdout.decode("utf-8", "surrogateescape"),
        done.stderr.decode("utf-8", "surrogateescape"),
    )


def _repository_filters(repo: Path) -> tuple[str, ...]:
    """The content filters that the repository's own config names.

    `git status` runs a filter to compare a changed file. The user's global
    filters are the user's choice. The ones in the repository can be anything.
    """
    listed, _ = _git(
        repo,
        "config",
        "-z",
        "--show-scope",
        "--name-only",
        "--get-regexp",
        r"^filter\..*\.(clean|smudge|process)$",
        no_match=True,
    )
    fields = listed.split("\0")
    keys = {
        key
        for scope, key in zip(fields[::2], fields[1::2], strict=False)
        if scope in {"local", "worktree"}
    }
    blank = tuple(sorted(keys | {key.rpartition(".")[0] + ".required" for key in keys}))
    for key in sorted(keys):
        # Git before 2.31 ignores the variables that blank a key.
        if _git(repo, "config", "--get", key, blank=blank)[0].strip():
            raise RecordError(f"this git cannot turn off {key}, so the check does not run")
    return blank


@dataclass(frozen=True)
class Files:
    """What git knows about the working tree."""

    names: list[str]
    # Changed files, and files with an index flag that hides a change from git.
    uncommitted: frozenset[str]
    # Folders that git could not open, so it could not list their files.
    closed: list[str]


def list_files(repo: Path) -> Files:
    """Tracked files plus new files that git does not ignore."""
    top = Path(_git(repo, "rev-parse", "--show-toplevel")[0].rstrip("\r\n")).resolve()
    if top != repo:
        # A sweep of one folder would call the whole repository clean.
        raise RecordError(f"--repo must be the repository root: {top}")
    listed, warnings = _git(repo, "ls-files", "-v", "-z", "-co", "--exclude-standard")
    status, _ = _git(
        repo,
        "status",
        "--porcelain=v1",
        "-z",
        "--no-renames",
        "--untracked-files=all",
        "--ignore-submodules=dirty",
        blank=_repository_filters(repo),
    )
    # Each entry is a one-letter tag, a space, and the name.
    entries = [(entry[0], entry[2:]) for entry in listed.split("\0") if entry]
    changed = {entry[3:] for entry in status.split("\0") if entry}
    # A small letter is assume-unchanged, and `S` is skip-worktree.
    hidden = {name for tag, name in entries if tag.islower() or tag == "S"}
    return Files(
        names=sorted({name for _, name in entries}),
        uncommitted=frozenset(changed | hidden),
        closed=[line for line in warnings.splitlines() if "could not open directory" in line],
    )


def under(path: str, prefixes: list[str]) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for prefix in prefixes)


@dataclass
class Sweep:
    """Search the listed files for every retired phrase."""

    repo: Path
    files: Files
    phrases: list[Phrase]
    history: list[dict[str, Any]]
    exclude: list[str]
    skip: Path
    found: list[str] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)
    read: int = 0

    def __post_init__(self) -> None:
        self._names = frozenset(self.files.names)
        self._folders = {
            parent.as_posix() for name in self._names for parent in PurePosixPath(name).parents
        }
        self._linked: dict[Path, bool] = {}

    def run(self) -> None:
        if not self.phrases:
            return
        for warning in self.files.closed:
            quoted = re.search(r"'(.*)'", warning)
            self._report(quoted.group(1).rstrip("/") if quoted else "", f"unreadable {warning}")
        for name in self.files.names:
            path = self.repo / name
            if path.name == self.skip.name and path.resolve() == self.skip:
                continue
            try:
                data = self._load(name, path)
            except (OSError, RuntimeError) as exc:
                # An older Python reports a loop of links as a RuntimeError.
                self._report(name, f"unreadable {name}: {getattr(exc, 'strerror', '') or exc}")
                continue
            if data is not None:
                self.read += 1
                self._search(name, data)

    def _report(self, name: str, item: str) -> None:
        (self.excluded if under(name, self.exclude) else self.found).append(item)

    def _load(self, name: str, path: Path) -> bytes | None:
        """The bytes of a file, or None when the sweep reads them under another name."""
        folder = path.parent
        if folder not in self._linked:
            self._linked[folder] = folder.resolve() != folder
        if self._linked[folder]:
            raise OSError("its folder is a link, so this is not the file that git lists")
        if path.is_symlink():
            target = path.resolve(strict=True)
            if not target.is_relative_to(self.repo):
                raise OSError("the link leaves the repository")
            inside = target.relative_to(self.repo).as_posix()
            listed = inside in self._names or inside in self._folders
            hidden = under(inside, self.exclude) or any(
                inside == "." or under(prefix, [inside]) for prefix in self.exclude
            )
            # An excluded target does not excuse a link to it that is not excluded.
            if listed and (under(name, self.exclude) or not hidden):
                return None
            if inside in self._folders:
                raise OSError("the link leads to excluded files")
        if path.is_dir():
            raise OSError("a nested repository or an unlisted folder is not swept")
        if path.exists() and not path.is_file():
            # A read of a pipe can wait without end.
            raise OSError("it is not a regular file")
        return path.read_bytes()

    def _search(self, name: str, data: bytes) -> None:
        markers = [entry["marker"] for entry in self.history if entry["path"] == name]
        # A file with two readings keeps a hit only when both readings excuse it.
        kept: dict[tuple[int, str], bool] = {}
        for text in decode(data):
            variants = folds(text)
            history = History(name, text, markers)
            for phrase in self.phrases:
                for first, last in phrase.lines(variants):
                    key = (first + 1, phrase.text)
                    kept[key] = kept.get(key, True) and history.excuses(first, last)
        for line, wording in sorted(key for key, excused in kept.items() if not excused):
            self._report(name, f"retired-text {name}:{line}: {wording}")
