"""Find old rule text in every file of a repository, for change_record.py.

The sweep must not call a file clean when it did not read it. So a file, a link,
or a folder that cannot be read is an open item.
"""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, NoReturn

from change_schema import under
from change_text import History, Phrase, decode, folds

if TYPE_CHECKING:
    from change_git import Files
    from change_schema import Record


def _unread(reason: str) -> NoReturn:
    raise OSError(reason)


class Sweep:
    """Search the listed files for every retired phrase."""

    def __init__(self, repo: Path, files: Files, record: Record, skip: Path) -> None:
        self.found: list[str] = []
        self.excluded: list[str] = []
        self.read = 0
        self._repo = repo
        self._files = files
        self._phrases = [Phrase(text, "retired") for text in record["retired"]]
        self._history = record["history"]
        self._exclude = record["exclude"]
        self._skip = skip
        self._names = frozenset(files.names)
        self._folders = {
            parent.as_posix() for name in self._names for parent in PurePosixPath(name).parents
        }
        # Folders that no link leads to.
        self._real: set[Path] = set()

    def run(self) -> None:
        if not self._phrases:
            return
        for warning in self._files.closed:
            quoted = re.search(r"'(.*)'", warning)
            self._report(quoted.group(1).rstrip("/") if quoted else "", f"unreadable {warning}")
        for name in self._files.names:
            path = self._repo / name
            if path.name == self._skip.name and path.resolve() == self._skip:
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
        (self.excluded if under(name, self._exclude) else self.found).append(item)

    def _load(self, name: str, path: Path) -> bytes | None:
        # The bytes of a file, or None when the sweep reads them under another name.
        folder = path.parent
        if folder not in self._real:
            if folder.resolve() != folder:
                _unread("its folder is a link, so this is not the file that git lists")
            self._real.add(folder)
        if path.is_symlink():
            target = path.resolve(strict=True)
            if not target.is_relative_to(self._repo):
                _unread("the link leaves the repository")
            inside = target.relative_to(self._repo).as_posix()
            listed = inside in self._names or inside in self._folders
            hidden = under(inside, self._exclude) or any(
                inside == "." or under(prefix, [inside]) for prefix in self._exclude
            )
            # An excluded target does not excuse a link to it that is not excluded.
            if listed and (under(name, self._exclude) or not hidden):
                return None
            if inside in self._folders:
                _unread("the link leads to excluded files")
        if path.is_dir():
            _unread("a nested repository or an unlisted folder is not swept")
        if path.exists() and not path.is_file():
            # A read of a pipe can wait without end.
            _unread("it is not a regular file")
        return path.read_bytes()

    def _search(self, name: str, data: bytes) -> None:
        markers = [entry["marker"] for entry in self._history if entry["path"] == name]
        # A file with two readings keeps a hit only when both readings excuse it.
        kept: dict[tuple[int, str], bool] = {}
        for text in decode(data):
            variants = folds(text)
            history = History(name, text, markers)
            for phrase in self._phrases:
                for first, last in phrase.lines(variants):
                    key = (first + 1, phrase.text)
                    kept[key] = kept.get(key, True) and history.excuses(first, last)
        for line, wording in sorted(key for key, excused in kept.items() if not excused):
            self._report(name, f"retired-text {name}:{line}: {wording}")
