"""ADR supersession checks: edges read from each record, missing targets, back-edges.

Stdlib only. Every check reads the working tree and never writes.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple
from urllib.parse import quote

from adr_checks import deterministic_finding, linked_path
from adr_text import (
    EDGE_KEYS,
    STATUS_HEADING,
    adr_refs,
    display_link_target,
    frontmatter_refs,
    parse_name,
    prose_lines,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from adr_corpus import AdrDoc, Finding

EDGE_LINE = re.compile(
    r"^\s*(?:[-*>]\s+)*\**(supersedes|superseded[ -]by|status)\**\s*[:|-]\s*(.*)$", re.IGNORECASE
)
LINKED_EDGE = re.compile(
    r"^\s*(?:[-*>]\s+)*\**(supersedes|superseded[ -]by)\**\s+(?=\[)(.*)$", re.IGNORECASE
)
SUPERSEDED_BY_TEXT = re.compile(r"supersed\w{0,20}\s+by\s+(.*)", re.IGNORECASE)


@dataclass(frozen=True)
class Edge:
    kind: str
    number: int
    line: int | None
    target: str | None


def _frontmatter_edges(doc: AdrDoc) -> list[Edge]:
    found: list[Edge] = []
    for key, kind in EDGE_KEYS:
        raw = doc.frontmatter.get(key)
        items = raw if isinstance(raw, list) else [raw]
        line = doc.frontmatter_lines.get(key)
        for item in items:
            if isinstance(item, str):
                found.extend(Edge(kind, n, line, path) for n, path in frontmatter_refs(item))
    status = doc.frontmatter.get("status")
    by = SUPERSEDED_BY_TEXT.search(status) if isinstance(status, str) else None
    if by:
        line = doc.frontmatter_lines.get("status")
        found.extend(
            Edge("superseded_by", n, line, path) for n, path in frontmatter_refs(by.group(1))
        )
    return found


def edges(doc: AdrDoc) -> list[Edge]:
    """Supersession edges from frontmatter and Status-style prose.

    Frontmatter wins: when it declares an edge kind, prose edges of that kind are dropped,
    because prose often tells a longer chain ("superseded by ADR-91, later by ADR-92").
    An empty list declares the kind with no edges.
    """
    declared = _frontmatter_edges(doc)
    declared_kinds = {edge.kind for edge in declared}
    # An explicit list, even an empty one, is a statement: `supersedes: []` clears the edge.
    # `null` or a blank value is a template placeholder, so prose still speaks for that kind.
    declared_kinds |= {k for key, k in EDGE_KEYS if isinstance(doc.frontmatter.get(key), list)}
    found = list(declared)
    in_status = False
    for number, line in prose_lines(doc.lines, doc.body_start):
        if STATUS_HEADING.match(line):
            in_status = True
            continue
        if line.startswith("#"):
            in_status = False
        found.extend(
            e for e in _prose_edges(line, number, in_status) if e.kind not in declared_kinds
        )
    unique: dict[tuple[str, int, str | None], Edge] = {}
    for edge in found:
        unique.setdefault((edge.kind, edge.number, edge.target), edge)
    return list(unique.values())


def _edges_of(kind: str, text: str, line: int) -> list[Edge]:
    return [Edge(kind, n, line, path) for n, path in adr_refs(text, include_paths=False)]


def _prose_edges(line: str, number: int, in_status: bool) -> list[Edge]:
    match = EDGE_LINE.match(line) or LINKED_EDGE.match(line)
    if match:
        word, value = match.group(1).lower(), match.group(2)
        if word == "supersedes":
            return _edges_of("supersedes", value, number)
        if word.startswith("superseded"):
            return _edges_of("superseded_by", value, number)
        line = value
    elif not in_status:
        return []
    by = SUPERSEDED_BY_TEXT.search(line)
    return _edges_of("superseded_by", by.group(1), number) if by else []


def resolve_number(doc: AdrDoc, number: int, by_path: dict[str, AdrDoc]) -> AdrDoc | None:
    """The record `number` names from `doc`: its own folder first, else the only other match."""
    same = [
        d
        for d in by_path.values()
        if d.file.number == number and d.file.path.parent == doc.file.path.parent
    ]
    if same:
        return same[0]
    others = [d for d in by_path.values() if d.file.number == number]
    return others[0] if len(others) == 1 else None


class _AdrLookup(NamedTuple):
    by_path: dict[str, AdrDoc]
    aliases: dict[Path, Path]
    by_case: dict[str, tuple[AdrDoc, ...]]


def _folded_path(doc: AdrDoc) -> str:
    return str(doc.file.path).casefold()


def check_supersession(
    docs: Sequence[AdrDoc], aliases: dict[Path, Path], unread: Iterable[Path] = ()
) -> list[Finding]:
    """Return missing targets and back-edges. `unread` names files that were not read."""
    unread_files = {p: parsed[1] for p in unread if (parsed := parse_name(p.name))}
    by_case = {
        key: tuple(group) for key, group in groupby(sorted(docs, key=_folded_path), _folded_path)
    }
    lookup = _AdrLookup({str(doc.file.path): doc for doc in docs}, aliases, by_case)
    numbers = {doc.file.number for doc in docs}
    graph = {doc.file.rel: edges(doc) for doc in docs}
    findings: list[Finding] = []
    seen: set[str] = set()
    for doc in docs:
        for edge in graph[doc.file.rel]:
            if edge.target is None and edge.number == doc.file.number:
                continue
            target = _resolve_edge(doc, edge, lookup)
            if _names_unread(doc, edge, target, lookup, unread_files):
                continue
            # A bare number shared by other folders has no single target to check.
            if target is doc or (edge.target is None and target is None and edge.number in numbers):
                continue
            finding = (
                _missing_target(doc, edge)
                if target is None
                else _reciprocity(doc, edge, target, graph[target.file.rel], lookup)
            )
            if finding is not None and finding["id"] not in seen:
                seen.add(finding["id"])
                findings.append(finding)
    return findings


def _names_unread(
    doc: AdrDoc, edge: Edge, target: AdrDoc | None, lookup: _AdrLookup, unread: dict[Path, int]
) -> bool:
    # Whether the edge means a file that was not read, so nothing can be said about it.
    if edge.target is not None:
        return target is None and linked_path(doc, edge.target, lookup.aliases) in unread
    matches = [path for path, number in unread.items() if number == edge.number]
    if target is None:
        return bool(matches)
    # An unread file in the citing folder wins over a readable one in another folder.
    folder = doc.file.path.parent
    return target.file.path.parent != folder and any(path.parent == folder for path in matches)


def _resolve_edge(doc: AdrDoc, edge: Edge, lookup: _AdrLookup) -> AdrDoc | None:
    if edge.target is None:
        return resolve_number(doc, edge.number, lookup.by_path)
    path = linked_path(doc, edge.target, lookup.aliases)
    if match := lookup.by_path.get(str(path)):
        return match
    # Ask the filesystem about case variants only within the already scanned folder.
    variant = None
    try:
        for record in lookup.by_case.get(str(path).casefold(), ()):
            candidate = record.file.path
            if str(candidate.parent) == str(path.parent) and os.path.samestat(
                candidate.lstat(), path.lstat()
            ):
                variant = record
                break
    except (OSError, ValueError):
        return None
    return variant


def _missing_target(doc: AdrDoc, edge: Edge) -> Finding:
    evidence = {
        "path": doc.file.rel,
        "line": edge.line,
        "edge": edge.kind,
        "number": edge.number,
    }
    fix = f"Fix the number: no file holds ADR-{edge.number}. Drop the {edge.kind} edge if it is stale."
    key: tuple[str, ...] = (doc.file.rel, edge.kind, str(edge.number))
    if edge.target is not None:
        shown = display_link_target(edge.target)
        evidence["target"] = shown
        fix = f"Correct the path `{shown}` or drop the {edge.kind} edge if it is stale."
        key += (edge.target,)
    return deterministic_finding("adr-supersedes-missing-target", evidence, fix, key)


def _reciprocity(
    doc: AdrDoc,
    edge: Edge,
    target: AdrDoc,
    target_edges: list[Edge],
    lookup: _AdrLookup,
) -> Finding | None:
    """A back-edge counts only when it resolves from the target to the citing record."""
    number_resolves = resolve_number(target, doc.file.number, lookup.by_path) is doc
    if not number_resolves and edge.target is None:
        return None
    wanted = "superseded_by" if edge.kind == "supersedes" else "supersedes"
    if any(
        e.kind == wanted and e.number == doc.file.number and _resolve_edge(target, e, lookup) is doc
        for e in target_edges
    ):
        return None
    evidence = {
        "path": target.file.rel,
        "from": doc.file.rel,
        "edge": edge.kind,
        "missing_edge": wanted,
    }
    ref = f"ADR-{doc.file.number}"
    if not number_resolves:
        relative = Path(os.path.relpath(doc.file.path, target.file.path.parent)).as_posix()
        ref = f"[{ref}]({quote(relative, errors='surrogateescape')})"
    return deterministic_finding(
        "adr-supersession-not-reciprocal",
        evidence,
        _back_edge_fix(target, target_edges, wanted, ref),
        (target.file.rel, doc.file.rel, wanted),
    )


def _back_edge_fix(target: AdrDoc, edges: list[Edge], wanted: str, ref: str) -> str:
    labels = [key for key, kind in EDGE_KEYS if kind == wanted]
    if any(edge.kind == wanted and (edge.line or 0) > target.body_start for edge in edges):
        return f"Add `{labels[0]}: {ref}` to the body of {target.file.rel}."
    if ref.startswith("["):
        ref = f"'{ref}'"
    list_label = next(
        (key for key in labels if isinstance(target.frontmatter.get(key), list)), None
    )
    if list_label is not None:
        return f"Add `{ref}` to the existing `{list_label}` list in {target.file.rel}."
    label = next((key for key in labels if key in target.frontmatter), labels[0])
    value = target.frontmatter.get(label)
    if value not in {None, "", "null"}:
        return f"Convert `{label}` in {target.file.rel} to a list containing its current value and `{ref}`."
    return f"Set `{label}: {ref}` in the frontmatter of {target.file.rel}."
