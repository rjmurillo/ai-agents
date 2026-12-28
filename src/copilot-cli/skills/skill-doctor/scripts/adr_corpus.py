"""Discover and parse ADR files for adr_drift.py.

Filenames follow `ADR-NNN-slug.md` or `NNNN-slug.md` with one to six digits, as
skill-bootstrap reads them, with a case-insensitive prefix and `-` or `_` after
the number. Discovery lists `.mdx`, `.adoc`, and date-named records
as rejected. A test pins the naming rules against skill-bootstrap.
"""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from errno import ELOOP, ENAMETOOLONG
from pathlib import Path
from stat import S_ISDIR, S_ISREG
from typing import Any, TypedDict

from adr_text import (
    ADR_MAX_BYTES,
    BACKTICK,
    DATE_PREFIX,
    UNREAD_NAME,
    clean_path,
    display_rel,
    doc_status,
    folder_rel,
    h1_number,
    parse_frontmatter,
    parse_name,
    prose_lines,
    rel_join,
)

# skill-bootstrap's adr_locate.py holds the same list. The template contract tests pin it.
KNOWN_DIRS = (
    ".project-toolkit/architecture",
    "docs/architecture",
    "docs/decisions",
    "docs/adr",
    "architecture/decisions",
    "doc/adr",
    "doc/decisions",
    "adr",
    "docs/adrs",
    "src/docs/adrs",
    "src/docs/adr",
    "docs/architecture/adr",
    "docs/architecture/decisions",
    "docs/rfcs",
    "docs/rfc",
    "rfcs",
    "rfc",
)
INDEX_STEMS = frozenset({"readme", "index", "adr-index", "adr-log"})


class Finding(TypedDict):
    id: str
    kind: str
    group: str
    severity: str
    confidence: str
    evidence: dict[str, Any]
    suggested_fix: str


def make_finding(
    kind: str,
    group: str,
    severity: str,
    confidence: str,
    evidence: dict[str, Any],
    suggested_fix: str,
    key: Sequence[str],
) -> Finding:
    """Build one finding. `key` names the evidence fields that identify it."""
    # surrogateescape: a file name with undecodable bytes reaches here as lone surrogates.
    joined = "\x1f".join((kind, *key)).encode("utf-8", errors="surrogateescape")
    digest = hashlib.sha256(joined).hexdigest()
    return {
        "id": digest[:12],
        "kind": kind,
        "group": group,
        "severity": severity,
        "confidence": confidence,
        "evidence": evidence,
        "suggested_fix": suggested_fix,
    }


@dataclass(frozen=True)
class AdrFile:
    path: Path
    rel: str
    convention: str
    number: int
    digits: int
    slug: str


@dataclass
class AdrDir:
    path: Path
    rel: str
    files: list[AdrFile]
    other_md: list[str]
    explicit: bool = False


@dataclass
class AdrDoc:
    file: AdrFile
    lines: list[str]
    frontmatter: dict[str, Any]
    frontmatter_lines: dict[str, int]
    body_start: int
    status: str


def is_template_name(name: str) -> bool:
    return "template" in name.lower()


def is_unparseable_name(name: str) -> bool:
    """Classify an unparsed Markdown name as ADR-shaped or incidental."""
    stem = name.lower().removesuffix(".md")
    if is_template_name(name) or stem in INDEX_STEMS:
        return False
    return re.match(r"(?:adr(?:[-_. ]|$)|(?:adr)?[0-9]+[-_])", stem) is not None


def within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


@dataclass
class Survey:
    """Folders found, plus what could not be used or read, so no gap is silent."""

    dirs: list[AdrDir] = field(default_factory=list)
    folder_aliases: dict[Path, Path] = field(default_factory=dict)
    markers: list[str] = field(default_factory=list)
    rejected: list[dict[str, str]] = field(default_factory=list)
    read_errors: list[dict[str, str]] = field(default_factory=list)
    # True when an existing folder or ADR file was refused, for resolving outside the
    # repository or its folder or for a format this scan does not read, so ADRs may
    # exist unread.
    adrs_refused: bool = False

    def record_read_error(self, rel: str, exc: OSError) -> None:
        """Retain the first read error for each repository-relative path."""
        if all(entry["path"] != rel for entry in self.read_errors):
            self.read_errors.append({"path": rel, "error": str(exc)})


def path_exists(path: Path) -> bool:
    """`Path.exists`, reading any OS error as missing, as Python 3.14 does.

    Before 3.14, a name longer than the OS allows raises instead, so one long name
    in an ADR or `.adr-dir` would end the scan.
    """
    try:
        return path.exists()
    except (OSError, ValueError):
        return False


def is_unaddressable(exc: OSError) -> bool:
    """Classify a filesystem probe failure.

    Returns:
        True for a missing path, invalid name, or link with no resolvable target.
    """
    return (
        isinstance(exc, (FileNotFoundError, NotADirectoryError))
        or exc.errno in {ELOOP, ENAMETOOLONG}
        # Windows: ERROR_INVALID_NAME and ERROR_CANT_RESOLVE_FILENAME.
        or getattr(exc, "winerror", None) in {123, 1921}
    )


def is_missing_path(path: Path, rel: str, survey: Survey) -> bool:
    """True only when `stat` shows nothing there. A permission or I/O error is recorded."""
    try:
        path.stat()
    except ValueError:
        return True
    except OSError as exc:
        missing = is_unaddressable(exc)
        if not missing:
            survey.record_read_error(rel, exc)
        return missing
    return False


def is_broken_link_target(path: Path, rel: str, survey: Survey) -> bool:
    try:
        return not S_ISREG(path.stat().st_mode)
    except ValueError:
        return True
    except OSError as exc:
        broken = is_unaddressable(exc)
        if not broken:
            survey.record_read_error(rel, exc)
        return broken


def path_is_dir(path: Path) -> bool:
    """`Path.is_dir`, reading any OS error as not a folder, like `path_exists`."""
    try:
        return path.is_dir()
    except (OSError, ValueError):
        return False


# `.adr-dir` holds one folder name; anything larger is not a marker.
MARKER_MAX_BYTES = 4096


def _is_file(path: Path, rel: str, survey: Survey) -> bool | None:
    """Whether `path` is a regular file, or None after recording a read error.

    It calls `stat` because `Path.is_file` reads a permission error as False on 3.14.
    """
    try:
        return S_ISREG(path.stat().st_mode)
    except ValueError as exc:
        survey.read_errors.append({"path": rel, "error": str(exc)})
    except OSError as exc:
        if is_unaddressable(exc):
            return False
        survey.record_read_error(rel, exc)
    return None


def _resolve(path: Path) -> Path | None:
    """The real path, or None. A NUL byte (a UTF-16 `.adr-dir`) raises ValueError."""
    try:
        return path.resolve()
    except (OSError, RuntimeError, ValueError):
        return None


def load_dir(path: Path, rel: str, survey: Survey, explicit: bool = False) -> AdrDir:
    """List one ADR folder, non-recursive. An entry that resolves outside the folder is rejected."""
    files: list[AdrFile] = []
    other: list[str] = []
    try:
        entries = sorted(path.iterdir(), key=lambda p: p.name)
    except OSError as exc:
        survey.read_errors.append({"path": display_rel(rel), "error": str(exc)})
        entries = []
    root = _resolve(path)
    for entry in entries:
        name = rel_join(rel, entry.name)
        if UNREAD_NAME.match(entry.name) and _is_file(entry, name, survey):
            survey.adrs_refused = True
            survey.rejected.append({"path": name, "reason": "a format this scan does not read"})
            continue
        if entry.suffix.lower() != ".md" or not _is_file(entry, name, survey):
            continue
        target = _resolve(entry)
        if root is None or target is None or not within(target, root):
            survey.adrs_refused = True
            survey.rejected.append({"path": name, "reason": "resolves outside the folder"})
            continue
        parsed = parse_name(entry.name)
        if parsed is None and DATE_PREFIX.match(entry.name):
            # A date-named record: skill-bootstrap may number it; these checks do not.
            survey.adrs_refused = True
            survey.rejected.append({"path": name, "reason": "a date-named record, not numbered"})
            continue
        if parsed is None:
            other.append(entry.name)
            continue
        files.append(AdrFile(entry, name, *parsed))
    files.sort(key=lambda f: (f.number, f.path.name))
    return AdrDir(path, rel, files, other, explicit)


def _marker_text(repo: Path, survey: Survey) -> str | None:
    """The `.adr-dir` text, or None. A symlink out of the repository, a device or FIFO,
    or a file over MARKER_MAX_BYTES is refused unread, so it cannot block or fill memory."""
    marker = repo / ".adr-dir"
    if not path_exists(marker):
        return None
    target = _resolve(marker)
    reason = "resolves outside the repository"
    if target is not None and within(target, repo):
        is_file = _is_file(target, ".adr-dir", survey)
        if is_file is None:
            return None
        reason = "" if is_file else "is not a regular file"
    if target is None or reason:
        survey.rejected.append({"path": ".adr-dir", "reason": reason})
        return None
    try:
        with target.open("rb") as handle:
            raw = handle.read(MARKER_MAX_BYTES + 1)
    except OSError as exc:
        survey.read_errors.append({"path": ".adr-dir", "error": str(exc)})
        return None
    if len(raw) > MARKER_MAX_BYTES:
        survey.rejected.append(
            {"path": ".adr-dir", "reason": f"larger than {MARKER_MAX_BYTES} bytes"}
        )
        return None
    return raw.decode("utf-8", errors="replace")


def _read_marker(repo: Path, survey: Survey) -> Path | None:
    """Return the folder named by an adr-tools `.adr-dir` file, or record why it is unusable."""
    text = _marker_text(repo, survey)
    if text is None:
        return None
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    if not first:
        survey.rejected.append({"path": ".adr-dir", "reason": "names no folder"})
        return None
    alias = Path(os.path.normpath(repo / first))
    candidate = _resolve(repo / first)
    if candidate is None or not within(candidate, repo):
        if candidate is not None and path_is_dir(candidate):
            survey.adrs_refused = True
        survey.rejected.append(
            {"path": ".adr-dir", "reason": f"target {first} resolves outside the repository"}
        )
        return None
    if not path_is_dir(candidate):
        survey.rejected.append(
            {"path": ".adr-dir", "reason": f"target {first} is not a directory or is missing"}
        )
        return None
    if alias != candidate and within(alias, repo):
        survey.folder_aliases[alias] = candidate
    return candidate


def _known_folder(repo: Path, rel: str, survey: Survey) -> Path | None:
    """The resolved known folder when it exists inside the repository, else None."""
    link = repo / rel
    path: Path | None
    try:
        path = link.resolve(strict=True)
        if not S_ISDIR(path.stat().st_mode):
            path = None
    except RuntimeError:
        # Path.resolve raised RuntimeError for symlink loops before Python 3.13.
        path = None
    except OSError as exc:
        if not is_unaddressable(exc):
            survey.record_read_error(rel, exc)
            return None
        path = None
    if path is None:
        if link.is_symlink():
            survey.rejected.append({"path": rel, "reason": "symlink target is missing"})
        return None
    if not within(path, repo):
        survey.adrs_refused = True
        survey.rejected.append({"path": rel, "reason": "resolves outside the repository"})
        return None
    return path


def find_adr_dirs(repo: Path) -> Survey:
    """Find ADR folders and the markers that led to them.

    A valid `.adr-dir` is authoritative and the only folder returned. Otherwise
    every known folder that holds a numbered ADR, an unparseable ADR name, or a
    template counts. An in-repository symlink is read once under its real path,
    which is the path git logs. A second name for the same folder is skipped, as
    skill-bootstrap's `adr_locate._accept` skips a folder it has seen.
    """
    repo = repo.resolve()
    survey = Survey()
    marker = _read_marker(repo, survey)
    if marker is not None:
        rel = folder_rel(marker.relative_to(repo).as_posix())
        survey.dirs.append(load_dir(marker, rel, survey, explicit=True))
        survey.markers.append(".adr-dir")
    seen: set[Path] = set()
    for name in KNOWN_DIRS:
        alias = repo / name
        if marker is not None:
            if alias != marker and _resolve(alias) == marker:
                survey.folder_aliases[alias] = marker
            continue
        path = _known_folder(repo, name, survey)
        if path is not None and alias != path:
            survey.folder_aliases[alias] = path
        if path is None or path in seen:
            continue
        seen.add(path)
        rel = folder_rel(path.relative_to(repo).as_posix())
        loaded = load_dir(path, rel, survey)
        templates = [n for n in loaded.other_md if is_template_name(n)]
        if loaded.files or templates or any(map(is_unparseable_name, loaded.other_md)):
            survey.dirs.append(loaded)
        survey.markers.extend(f"template:{rel_join(rel, name)}" for name in templates)
    return survey


def next_number(dirs: Sequence[AdrDir]) -> int:
    """One more than the highest ADR number across every folder, or 1 when none."""
    numbers = [f.number for folder in dirs for f in folder.files]
    return (max(numbers) + 1) if numbers else 1


def find_h1(doc: AdrDoc) -> tuple[int, str] | None:
    """First H1 that carries an ADR number, as (line number, text)."""
    for number, text in prose_lines(doc.lines, doc.body_start):
        if text.startswith("# ") and h1_number(text) is not None:
            return number, text.rstrip()
    return None


def read_doc(file: AdrFile) -> AdrDoc:
    """Read and parse one ADR file. Raises OSError when it cannot be read or is too large."""
    size = file.path.stat().st_size
    if size > ADR_MAX_BYTES:
        raise OSError(f"{size} bytes, over the {ADR_MAX_BYTES}-byte limit for one ADR")
    text = file.path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    frontmatter, key_lines, body_start = parse_frontmatter(lines)
    status = doc_status(frontmatter, lines, body_start)
    return AdrDoc(file, lines, frontmatter, key_lines, body_start, status)


def read_docs(survey: Survey) -> list[AdrDoc]:
    """Read every ADR file. An unreadable file is recorded in `survey.read_errors`."""
    docs: list[AdrDoc] = []
    for folder in survey.dirs:
        for file in folder.files:
            try:
                docs.append(read_doc(file))
            except OSError as exc:
                survey.record_read_error(file.rel, exc)
    return docs


def cited_paths(doc: AdrDoc) -> list[tuple[int, str]]:
    """Backticked repo-relative paths in prose, as (line, path), first sighting only."""
    seen: set[str] = set()
    found: list[tuple[int, str]] = []
    for number, line in prose_lines(doc.lines, doc.body_start):
        for token in BACKTICK.findall(line):
            path = clean_path(token)
            if path is not None and path not in seen:
                seen.add(path)
                found.append((number, path))
    return found
