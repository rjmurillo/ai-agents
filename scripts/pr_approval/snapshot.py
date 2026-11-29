"""Read-only PR evidence snapshot.

The parser is tolerant: a missing or wrongly typed field becomes ``None`` and
the engine holds on it. A snapshot is data. Nothing here fetches from GitHub.
"""

from __future__ import annotations

import datetime
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

T = TypeVar("T")

FILE_STATUSES = frozenset({"added", "modified", "removed", "renamed", "copied", "changed"})
REVIEW_STATES = frozenset({"APPROVED", "CHANGES_REQUESTED", "COMMENTED", "DISMISSED", "PENDING"})
MERGEABLE_STATES = frozenset({"MERGEABLE", "CONFLICTING", "UNKNOWN"})


def _int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _str(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _bool(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _table(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _items(section: dict[str, Any]) -> list[dict[str, Any]] | None:
    items = section.get("items")
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        return None
    return items


@dataclass(frozen=True)
class ChangedFile:
    path: str | None
    previous_path: str | None
    status: str | None
    additions: int | None
    deletions: int | None
    binary: bool | None
    patch_present: bool | None
    touches_code_fence: bool | None


@dataclass(frozen=True)
class Review:
    reviewer_id: int | None
    state: str | None
    commit_id: str | None
    submitted_at: str | None


@dataclass(frozen=True)
class Label:
    name: str | None


@dataclass(frozen=True)
class RequiredCheck:
    context: str | None
    app_id: int | None


@dataclass(frozen=True)
class CheckResult:
    context: str | None
    app_id: int | None
    conclusion: str | None
    head_sha: str | None


@dataclass(frozen=True)
class Section(Generic[T]):
    """A list of evidence plus the collector's completeness claim."""

    complete: bool
    items: tuple[T, ...]


@dataclass(frozen=True)
class Snapshot:
    repository_id: int | None
    default_branch: str | None
    default_branch_sha: str | None
    number: int | None
    state: str | None
    draft: bool | None
    head_sha: str | None
    head_repository_id: int | None
    base_ref: str | None
    base_sha: str | None
    merge_base_sha: str | None
    mergeable: str | None
    author_id: int | None
    files: Section[ChangedFile]
    labels: Section[Label]
    reviews: Section[Review]
    unresolved_threads: int | None
    threads_complete: bool
    required_checks: Section[RequiredCheck]
    check_results: Section[CheckResult]
    repo_stop: bool | None


class _Timestamp(str):
    """Marker type: a string in the exact form ``YYYY-MM-DDTHH:MM:SSZ``."""


_TIMESTAMP_SHAPE = "dddd-dd-ddTdd:dd:ddZ"
_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

_FILE_TYPES: dict[str, type] = {
    "path": str,
    "previous_path": str,
    "status": str,
    "additions": int,
    "deletions": int,
    "binary": bool,
    "patch_present": bool,
    "touches_code_fence": bool,
}
_LABEL_TYPES: dict[str, type] = {"name": str}
_REVIEW_TYPES: dict[str, type] = {
    "reviewer_id": int,
    "state": str,
    "commit_id": str,
    "submitted_at": _Timestamp,
}
_REQUIRED_TYPES: dict[str, type] = {"context": str, "app_id": int}
_RESULT_TYPES: dict[str, type] = {"context": str, "app_id": int, "conclusion": str, "head_sha": str}


# Keys whose absence or null makes an item unusable as evidence. Other keys may
# be null: the engine holds on them where they matter.
_FILE_REQUIRED = frozenset({"path", "status"})
_LABEL_REQUIRED = frozenset({"name"})
_REVIEW_REQUIRED = frozenset({"reviewer_id", "state", "submitted_at"})


def _review_required(item: dict[str, Any]) -> frozenset[str]:
    """A PENDING review carries no decision, and GitHub may omit its ``submitted_at``."""
    if item.get("state") == "PENDING":
        return _REVIEW_REQUIRED - {"submitted_at"}
    return _REVIEW_REQUIRED


_REQUIRED_CHECK_REQUIRED = frozenset({"context"})
_RESULT_REQUIRED = frozenset({"context", "conclusion", "head_sha"})


def _has_timestamp_shape(value: object) -> bool:
    if not isinstance(value, str) or len(value) != len(_TIMESTAMP_SHAPE):
        return False
    for char, shape in zip(value, _TIMESTAMP_SHAPE, strict=True):
        if shape == "d":
            if char not in "0123456789":
                return False
        elif char != shape:
            return False
    return True


def is_timestamp(value: object) -> bool:
    """True only for a real UTC instant written ``YYYY-MM-DDTHH:MM:SSZ`` with ASCII digits.

    The shape check alone passes month 13 or hour 99, and string order of such a
    value could place it after a real review. The calendar check closes that.
    """
    if not isinstance(value, str) or not _has_timestamp_shape(value):
        return False
    try:
        datetime.datetime.strptime(value, _TIMESTAMP_FORMAT)
    except ValueError:
        return False
    return True


def _field_ok(value: object, expected: type) -> bool:
    if expected is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if expected is _Timestamp:
        return is_timestamp(value)
    if expected is str:
        return isinstance(value, str) and bool(value)
    return isinstance(value, bool)


def _well_typed(item: dict[str, Any], types: dict[str, type], required: frozenset[str]) -> bool:
    """A required key that is absent or null, or any field of the wrong type, is malformed."""
    for key, expected in types.items():
        value = item.get(key)
        if value is None:
            if key in required:
                return False
            continue
        if not _field_ok(value, expected):
            return False
    return True


def _section(
    raw: object,
    build: Callable[[dict[str, Any]], T],
    types: dict[str, type],
    required: frozenset[str] | Callable[[dict[str, Any]], frozenset[str]],
) -> Section[T]:
    """Parse one evidence list. Any malformed item marks the section incomplete.

    ``required`` is a fixed key set, or a function of the item for keys whose
    requirement depends on the item's own state.
    """
    table = _table(raw)
    items = _items(table)
    if items is None:
        return Section(False, ())
    required_of = required if callable(required) else (lambda _item: required)
    complete = table.get("complete") is True and all(
        _well_typed(i, types, required_of(i)) for i in items
    )
    return Section(complete, tuple(build(item) for item in items))


def parse_snapshot(raw: object) -> Snapshot:
    """Build a ``Snapshot`` from decoded JSON. Never raises on bad fields."""
    root = _table(raw)
    repo = _table(root.get("repository"))
    pr = _table(root.get("pull_request"))
    author = _table(pr.get("author"))
    threads = _table(root.get("review_threads"))
    checks = _table(root.get("checks"))
    stops = _table(root.get("stops"))
    return Snapshot(
        repository_id=_int(repo.get("id")),
        default_branch=_str(repo.get("default_branch")),
        default_branch_sha=_str(repo.get("default_branch_sha")),
        number=_int(pr.get("number")),
        state=_str(pr.get("state")),
        draft=_bool(pr.get("draft")),
        head_sha=_str(pr.get("head_sha")),
        head_repository_id=_int(pr.get("head_repository_id")),
        base_ref=_str(pr.get("base_ref")),
        base_sha=_str(pr.get("base_sha")),
        merge_base_sha=_str(pr.get("merge_base_sha")),
        mergeable=_str(pr.get("mergeable")),
        author_id=_int(author.get("id")),
        files=_section(
            root.get("files"),
            lambda f: ChangedFile(
                path=_str(f.get("path")),
                previous_path=_str(f.get("previous_path")),
                status=_str(f.get("status")),
                additions=_int(f.get("additions")),
                deletions=_int(f.get("deletions")),
                binary=_bool(f.get("binary")),
                patch_present=_bool(f.get("patch_present")),
                touches_code_fence=_bool(f.get("touches_code_fence")),
            ),
            _FILE_TYPES,
            _FILE_REQUIRED,
        ),
        labels=_section(
            root.get("labels"),
            lambda item: Label(_str(item.get("name"))),
            _LABEL_TYPES,
            _LABEL_REQUIRED,
        ),
        reviews=_section(
            root.get("reviews"),
            lambda r: Review(
                _int(r.get("reviewer_id")),
                _str(r.get("state")),
                _str(r.get("commit_id")),
                r.get("submitted_at") if is_timestamp(r.get("submitted_at")) else None,
            ),
            _REVIEW_TYPES,
            _review_required,
        ),
        unresolved_threads=_int(threads.get("unresolved")),
        threads_complete=threads.get("complete") is True,
        required_checks=_section(
            checks.get("required"),
            lambda c: RequiredCheck(_str(c.get("context")), _int(c.get("app_id"))),
            _REQUIRED_TYPES,
            _REQUIRED_CHECK_REQUIRED,
        ),
        check_results=_section(
            checks.get("results"),
            lambda c: CheckResult(
                _str(c.get("context")),
                _int(c.get("app_id")),
                _str(c.get("conclusion")),
                _str(c.get("head_sha")),
            ),
            _RESULT_TYPES,
            _RESULT_REQUIRED,
        ),
        repo_stop=_bool(stops.get("repository")),
    )
