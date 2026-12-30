"""Find old rule text in every file of a repository, for change_record.py.

The sweep must not call a file clean when it did not read it, and it must not
miss a phrase because of how the file writes it. So a file, a link, or a folder
that cannot be read is an open item, and the text and the phrase are folded in
the same way before they are compared.
"""

from __future__ import annotations

import codecs
import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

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
_PROSE = frozenset({".adoc", ".markdown", ".md", ".mdc", ".mdx", ".rst", ".txt"})

# Marks that change how a word looks and not what it says.
_MARKS = dict.fromkeys(
    map(ord, "*`~\"'\u2018\u2019\u201c\u201d\u00ad\u200b\u200c\u200d\u2060\ufeff")
)
_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"), "-")
_LOOKS = {**_MARKS, **_DASHES}
_PROBE_NOISE = "_[]\\"
_BYTE_NOISE = b"*`~\"'" + _PROBE_NOISE.encode("ascii")

_ESCAPED_MARK = re.compile(r"\\([^\w\s])")
_ESCAPED_SPACE = re.compile(r"\\[nrt]")
_BREAK_TAG = re.compile(r"<br\s*/?>")
_STYLE_TAG = re.compile(r"</?(?:b|code|em|i|kbd|strong|u)>")
_LINK_TARGET = re.compile(r"\]\([^()\n]*\)|\]\[[^\]\n]*\]")
_LINK_EDGE = re.compile(r"\](?=[(\[])")
_EDGE_UNDERSCORE = re.compile(r"(?<!\w)_+|(?<!_)_+(?!\w)")
# A phrase can wrap onto a quoted, commented, or listed line.
_LINE_LEAD = re.compile(r"^[ \t>#/|+-]+", re.MULTILINE)

_QUOTE = re.compile(r"^\s*(?:>\s*)+")
_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s")
# A line that ends the paragraph above it: blank, heading, rule, fence, or table row.
_ALONE = re.compile(r"\s*(?:$|#|=+\s*$|(?:[-*_]\s*){3,}$|```|~~~)|.*\|")


class RecordError(ValueError):
    """The record or the repository cannot be read as documented."""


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
    count = int(env.get("GIT_CONFIG_COUNT") or 0)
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
    uncommitted: frozenset[str]
    # Folders that git could not open, so it could not list their files.
    closed: list[str]


def list_files(repo: Path) -> Files:
    """Tracked files plus new files that git does not ignore."""
    top = Path(_git(repo, "rev-parse", "--show-toplevel")[0].rstrip("\r\n")).resolve()
    if top != repo:
        # A sweep of one folder would call the whole repository clean.
        raise RecordError(f"--repo must be the repository root: {top}")
    listed, warnings = _git(repo, "ls-files", "-z", "-co", "--exclude-standard")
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
    return Files(
        names=sorted({name for name in listed.split("\0") if name}),
        uncommitted=frozenset(entry[3:] for entry in status.split("\0") if entry),
        closed=[line for line in warnings.splitlines() if "could not open directory" in line],
    )


def under(path: str, prefixes: list[str]) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for prefix in prefixes)


def decode(data: bytes) -> list[str]:
    """Each reading of a file that can hold text. More than one when the encoding is unknown."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return [data.decode("utf-16", "replace")]
    # UTF-16 with no mark holds a NUL beside each ASCII letter.
    data = data.replace(b"\0", b"")
    try:
        return [data.decode("utf-8-sig")]
    except UnicodeDecodeError:
        return [data.decode("utf-8", "replace"), data.decode("latin-1")]


def _newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _plain(text: str) -> str:
    """Fold case, letter forms, quotes, dashes, and emphasis marks. Keep each newline."""
    text = _newlines(text)
    if "\\" in text:
        text = _ESCAPED_MARK.sub(r"\1", text)
    if not text.isascii():
        text = unicodedata.normalize("NFKC", text)
    return text.casefold().translate(_LOOKS)


def _words(plain: str, *, targets: bool) -> str:
    """Remove line leads, tags, and link marks. Keep each newline.

    A link target can hold the old value, and it can also stand between two
    words of a phrase. The caller searches the text with and without targets.
    """
    text = _ESCAPED_SPACE.sub(" ", plain)
    text = _STYLE_TAG.sub("", _BREAK_TAG.sub(" ", text))
    text = _LINK_EDGE.sub(" ", text) if targets else _LINK_TARGET.sub("", text)
    for mark in "[]\\":
        text = text.replace(mark, "")
    return _LINE_LEAD.sub("", _EDGE_UNDERSCORE.sub("", text))


def _folds(plain: str) -> list[str]:
    """The text with link targets, and without them when that differs."""
    with_targets = _words(plain, targets=True)
    if "](" not in plain and "][" not in plain:
        return [with_targets]
    return [with_targets, _words(plain, targets=False)]


class Phrase:
    """One phrase, matched without regard to case, marks, or line breaks."""

    def __init__(self, text: str, where: str) -> None:
        self.text = text
        folded = _words(_plain(text), targets=True)
        words = folded.split()
        if not any(char.isalnum() for char in folded):
            raise RecordError(f"{where} must hold at least one word: {text!r}")
        body = r"\s+".join(re.escape(word) for word in words)
        # The fold removes `--` from `--strict` at a line start and nowhere else.
        lead = _LINE_LEAD.match(_plain(text).lstrip())
        if lead and not lead.group()[-1].isspace():
            body = f"(?:^|{re.escape(lead.group().split()[-1])}){body}"
        self.pattern = re.compile(body, re.MULTILINE)
        # A file that lacks one of these needs no pattern search.
        self.probes = frozenset(re.findall(r"[a-z0-9]+", folded))

    def lines(self, folds: list[str]) -> list[tuple[int, int]]:
        """The first and last line index of each match."""
        spans = set()
        for text in folds:
            for match in self.pattern.finditer(text):
                first = text.count("\n", 0, match.start())
                spans.add((first, first + match.group().count("\n")))
        return sorted(spans)

    def found_in(self, data: bytes) -> bool:
        return any(self.lines(_folds(_plain(text))) for text in decode(data))


def _block_ids(lines: list[str], prose: bool) -> list[int]:
    """Number the paragraph, list item, table row, or heading that holds each line."""
    ids: list[int] = []
    current = 0
    closed = True
    for line in lines:
        bare = _QUOTE.sub("", line)
        alone = not prose or _ALONE.match(bare) is not None
        if alone or closed or _ITEM.match(bare):
            current += 1
        ids.append(current)
        closed = alone
    return ids


def _is_prose(name: str) -> bool:
    path = PurePosixPath(name)
    return PurePosixPath(path.stem if path.suffix == ".tmpl" else path).suffix.lower() in _PROSE


class History:
    """The dated blocks of one file, where old text can stay."""

    def __init__(self, name: str, text: str, markers: list[str]) -> None:
        self.dated: set[int] = set()
        self.ids: list[int] = []
        if markers:
            lines = _newlines(text).split("\n")
            self.ids = _block_ids(lines, _is_prose(name))
            self.dated = {
                block
                for block, line in zip(self.ids, lines, strict=True)
                if any(marker in line for marker in markers)
            }

    def excuses(self, first: int, last: int) -> bool:
        """True when each block that the match touches carries a marker."""
        return bool(self.ids) and set(self.ids[first : last + 1]) <= self.dated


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
            except OSError as exc:
                self._report(name, f"unreadable {name}: {exc.strerror or exc}")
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
            if inside in self._names or inside in self._folders:
                return None
        if path.is_dir():
            raise OSError("a nested repository or an unlisted folder is not swept")
        return path.read_bytes()

    def _search(self, name: str, data: bytes) -> None:
        texts = decode(data)
        likely = self.phrases
        if data.isascii() or len(texts) > 1:
            # Letter forms that fold to ASCII cannot stand in these bytes.
            low = data.replace(b"\0", b"").lower().translate(None, _BYTE_NOISE)
            likely = [
                phrase
                for phrase in likely
                if all(probe.encode("ascii") in low for probe in phrase.probes)
            ]
        if not likely:
            return
        markers = [entry["marker"] for entry in self.history if entry["path"] == name]
        hits: dict[tuple[int, str], bool] = {}
        for text in texts:
            plain = _plain(text)
            low_text = plain.translate(dict.fromkeys(map(ord, _PROBE_NOISE)))
            here = [p for p in likely if all(probe in low_text for probe in p.probes)]
            if not here:
                continue
            history = History(name, text, markers)
            folds = _folds(plain)
            for phrase in here:
                for first, last in phrase.lines(folds):
                    kept = history.excuses(first, last)
                    key = (first + 1, phrase.text)
                    hits[key] = hits.get(key, True) and kept
        for (line, wording), kept in sorted(hits.items()):
            if not kept:
                self._report(name, f"retired-text {name}:{line}: {wording}")
