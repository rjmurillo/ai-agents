"""Deterministic ADR checks for adr_drift.py: numbering, links, cited paths.

`adr_supersession.py` holds the supersession checks.

Stdlib only. Every check reads the working tree and never writes.

Conventions: filenames are `ADR-NNN-slug.md` or `NNNN-slug.md` with one to six
digits, as `adr_text.parse_name` reads them, and every ADR folder found is
scanned, not only the first. Two folders may reuse a number, so a bare number or
`ADR-N` resolves in the citing record's own folder first.
"""

from __future__ import annotations

import os
from collections import defaultdict
from collections.abc import Iterator, Sequence
from itertools import count, islice
from pathlib import Path
from typing import Any

from adr_corpus import (
    AdrDir,
    AdrDoc,
    AdrFile,
    Finding,
    Survey,
    cited_paths,
    find_h1,
    is_broken_link_target,
    is_missing_path,
    is_unparseable_name,
    make_finding,
    next_number,
    path_exists,
)
from adr_text import (
    LINKS,
    NUMBERING,
    adr_link_target,
    display_link_target,
    display_rel,
    h1_number,
    link_targets,
    prose_lines,
    rel_join,
    status_word,
)

ACTIVE_STATUSES = frozenset({"", "accepted", "proposed", "draft", "approved"})
GAP_EVIDENCE_CAP = 50
KIND_PROFILE = {
    "adr-duplicate-number": (NUMBERING, "high"),
    "adr-title-number-mismatch": (NUMBERING, "medium"),
    "adr-unparseable-name": (NUMBERING, "low"),
    "adr-number-gap": (NUMBERING, "low"),
    "adr-broken-link": (LINKS, "medium"),
    "adr-supersedes-missing-target": (LINKS, "medium"),
    "adr-supersession-not-reciprocal": (LINKS, "medium"),
    "adr-cited-path-missing": (LINKS, "low"),
}


def pad(number: int, folder: AdrDir) -> str:
    width = folder.files[-1].digits if folder.files else 3
    return f"{number:0{width}d}"


def deterministic_finding(
    kind: str, evidence: dict[str, Any], suggested_fix: str, key: Sequence[str]
) -> Finding:
    """A finding from a check that reads only files, so its confidence is deterministic."""
    group, severity = KIND_PROFILE[kind]
    return make_finding(kind, group, severity, "deterministic", evidence, suggested_fix, key)


def check_numbering(dirs: Sequence[AdrDir], docs: Sequence[AdrDoc]) -> list[Finding]:
    findings: list[Finding] = []
    # One counter for the whole repository, so no two suggested renames share a number.
    free = count(next_number(dirs))
    for folder in dirs:
        findings.extend(_duplicates(folder, free))
        findings.extend(_unparseable(folder))
        findings.extend(_gaps(folder))
    for doc in docs:
        mismatch = _title_mismatch(doc)
        if mismatch:
            findings.append(mismatch)
    return findings


def _duplicates(folder: AdrDir, free: Iterator[int]) -> list[Finding]:
    by_number: dict[int, list[AdrFile]] = defaultdict(list)
    for file in folder.files:
        by_number[file.number].append(file)
    findings = []
    for number, files in sorted(by_number.items()):
        if len(files) < 2:
            continue
        keep, *later = sorted(files, key=lambda f: f.path.name)
        renames = [(f.rel, pad(next(free), folder)) for f in later]
        steps = "; ".join(f"rename {rel} to number {new}" for rel, new in renames)
        fix = (
            f"Keep {keep.rel} as is; {steps} (next free in this repository)."
            " Update each renamed file's H1 and references."
        )
        evidence = {
            "path": later[0].rel,
            "paths": [f.rel for f in files],
            "number": number,
            "renames": [{"path": rel, "number": new} for rel, new in renames],
        }
        findings.append(
            deterministic_finding(
                "adr-duplicate-number",
                evidence,
                fix,
                (folder.rel, str(number)),
            )
        )
    return findings


def _unparseable(folder: AdrDir) -> list[Finding]:
    findings = []
    for name in folder.other_md:
        if not is_unparseable_name(name):
            continue
        rel = rel_join(folder.rel, name)
        fix = f"Rename {rel} to the folder convention, for example ADR-NNN-short-title.md."
        findings.append(
            deterministic_finding(
                "adr-unparseable-name",
                {"path": rel},
                fix,
                (rel,),
            )
        )
    return findings


def _gaps(folder: AdrDir) -> list[Finding]:
    numbers = sorted({f.number for f in folder.files})
    if len(numbers) < 2:
        return []
    missing_count = numbers[-1] - numbers[0] + 1 - len(numbers)
    if missing_count == 0:
        return []
    present = set(numbers)
    # Walk only far enough to fill the evidence cap: the span can be large.
    shown = list(
        islice((n for n in range(numbers[0], numbers[-1]) if n not in present), GAP_EVIDENCE_CAP)
    )
    evidence = {
        "path": display_rel(folder.rel),
        "missing_count": missing_count,
        "missing": shown,
        "truncated": missing_count > GAP_EVIDENCE_CAP,
    }
    fix = "None needed. Report only: gaps are usually withdrawn or renumbered records."
    return [deterministic_finding("adr-number-gap", evidence, fix, (folder.rel,))]


def _title_mismatch(doc: AdrDoc) -> Finding | None:
    h1 = find_h1(doc)
    if h1 is None:
        return None
    line, text = h1
    found = h1_number(text)
    if found is None or found == doc.file.number:
        return None
    evidence = {
        "path": doc.file.rel,
        "line": line,
        "h1_number": found,
        "filename_number": doc.file.number,
    }
    fix = (
        f"Make the H1 on line {line} of {doc.file.rel} name {doc.file.number}, "
        "the number in the filename, or rename the file to match the H1."
    )
    return deterministic_finding(
        "adr-title-number-mismatch",
        evidence,
        fix,
        (doc.file.rel, str(found)),
    )


def check_links(docs: Sequence[AdrDoc], survey: Survey) -> list[Finding]:
    by_number: dict[int, list[AdrFile]] = defaultdict(list)
    for folder in survey.dirs:
        for file in folder.files:
            by_number[file.number].append(file)
    findings: list[Finding] = []
    seen: set[tuple[str, int, str]] = set()
    adr_folders = {folder.path: folder.rel for folder in survey.dirs}
    for doc in docs:
        for number, text in prose_lines(doc.lines, doc.body_start):
            for raw in link_targets(text):
                parsed = adr_link_target(raw)
                if parsed is None:
                    continue
                target, adr_number = parsed
                resolved = linked_path(doc, target, survey.folder_aliases)
                key = (doc.file.rel, number, target)
                folder_rel = adr_folders.get(resolved.parent)
                if folder_rel is None or key in seen:
                    continue
                seen.add(key)
                if is_broken_link_target(resolved, rel_join(folder_rel, resolved.name), survey):
                    holders = by_number.get(adr_number, [])
                    findings.append(
                        _broken_link(doc, number, target, adr_number, holders, resolved)
                    )
    return findings


def linked_path(doc: AdrDoc, target: str, aliases: dict[Path, Path]) -> Path:
    path = Path(os.path.normpath(doc.file.path.parent / target))
    return aliases.get(path.parent, path.parent) / path.name


def _broken_link(
    doc: AdrDoc, line: int, target: str, number: int, holders: list[AdrFile], resolved: Path
) -> Finding:
    # Two folders may reuse a number, so the linked folder's record comes first.
    near = [file for file in holders if file.path.parent == resolved.parent]
    matches = near or holders
    if len(matches) == 1:
        fix = f"Point the link at {matches[0].rel}, the file that holds ADR-{number}."
    elif matches:
        shown = ", ".join(sorted(file.rel for file in matches))
        fix = f"Several files hold ADR-{number}: {shown}. Point the link at the record the text means."
    else:
        fix = f"No file holds ADR-{number}. Remove the link or restore that record."
    evidence = {"path": doc.file.rel, "line": line, "target": target, "number": number}
    evidence["target"] = display_link_target(target)
    return deterministic_finding(
        "adr-broken-link", evidence, fix, (doc.file.rel, str(line), target)
    )


def check_cited_paths(repo: Path, docs: Sequence[AdrDoc], survey: Survey) -> list[Finding]:
    findings: list[Finding] = []
    for doc in docs:
        word = status_word(doc.status)
        # A status with no word is unrecognized, not blank, so it is not checked.
        if word not in ACTIVE_STATUSES or (doc.status.strip() and not word):
            continue
        for line, path in cited_paths(doc):
            first = path.split("/", 1)[0]
            if not path_exists(repo / first) or not is_missing_path(repo / path, path, survey):
                continue
            if not is_missing_path(doc.file.path.parent / path, path, survey):
                continue
            evidence = {"path": doc.file.rel, "line": line, "cited": path}
            fix = (
                f"Update {doc.file.rel} line {line}: `{path}` no longer exists. "
                "Name the file's current path, or drop the citation. Supersede the record only if"
                " the decision itself changed."
            )
            findings.append(
                deterministic_finding(
                    "adr-cited-path-missing",
                    evidence,
                    fix,
                    (doc.file.rel, path),
                )
            )
    return findings
