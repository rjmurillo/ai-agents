#!/usr/bin/env python3
"""Check that an instruction change reached every file that states the rule.

A change record is one JSON file: the change type, the evidence that settled
the change, the files that carry the new text, and the old phrases that no
living file may state. The check reads the record and the repository and
prints each open item. It edits nothing, and it never runs the command the
record names under `verification`.

Subcommand:
  check --repo DIR --record FILE   print open items, then one status line

Pure stdlib. Exit codes: 0 `PROPAGATED`, 1 `CHANGED_NOT_PROPAGATED` (at least
one open item), 2 usage, invalid record, or git error.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any

SCHEMA = "instruction-change/1"
# Each type names the evidence kinds that can settle it.
TYPES: dict[str, frozenset[str]] = {
    "ruling-reversal": frozenset({"ruling"}),
    "superseded-route": frozenset({"ruling", "audit"}),
    "escalation-path": frozenset({"ruling", "failure"}),
    "failure-rule": frozenset({"failure"}),
    "gate-threshold": frozenset({"measurement"}),
    "schema-drift": frozenset({"audit", "failure"}),
}
KINDS = frozenset({"ruling", "failure", "measurement", "audit"})
# These types replace text that exists, so the record must name the old text.
NEEDS_RETIRED = frozenset({"ruling-reversal", "superseded-route"})
KEYS = frozenset(
    {
        "schema",
        "type",
        "rule",
        "evidence",
        "carriers",
        "retired",
        "history",
        "exclude",
        "live_carriers",
        "verification",
    }
)
GIT_TIMEOUT_SECONDS = 60
_ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
# A phrase can wrap onto a quoted, commented, or listed line.
_GAP = r"\s+(?:[>#*/|-]+\s+)*"
_BLOCK_START = re.compile(r"\s*(?:$|#|\||(?:[-*+]|\d+[.)])\s)")


class RecordError(ValueError):
    """The record or the repository cannot be read as documented."""


def _text(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RecordError(f"{where} must be a nonblank string")
    return value


def _items(value: Any, where: str) -> list[Any]:
    if not isinstance(value, list):
        raise RecordError(f"{where} must be a list")
    return value


def _fields(value: Any, where: str, names: tuple[str, ...]) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != set(names):
        raise RecordError(f"{where} must hold exactly: {', '.join(names)}")
    return value


def _iso_date(value: Any, where: str) -> None:
    try:
        date.fromisoformat(_text(value, where))
    except ValueError as exc:
        raise RecordError(f"{where} must be a YYYY-MM-DD date") from exc


def _rel(value: Any, where: str) -> str:
    """A repository-relative POSIX path that stays inside the repository."""
    text = _text(value, where)
    path = PurePosixPath(text)
    if path.is_absolute() or "\\" in text or ".." in path.parts or not path.parts:
        raise RecordError(f"{where} must be a relative path inside the repository: {text}")
    return path.as_posix()


def _check_evidence(record: dict[str, Any]) -> None:
    evidence = _items(record["evidence"], "evidence")
    kinds = set()
    for index, entry in enumerate(evidence):
        where = f"evidence[{index}]"
        fields = _fields(entry, where, ("kind", "ref", "date", "result"))
        if fields["kind"] not in KINDS:
            raise RecordError(f"{where}.kind must be one of: {', '.join(sorted(KINDS))}")
        _text(fields["ref"], f"{where}.ref")
        _text(fields["result"], f"{where}.result")
        _iso_date(fields["date"], f"{where}.date")
        kinds.add(fields["kind"])
    allowed = TYPES[record["type"]]
    if not kinds & allowed:
        raise RecordError(f"{record['type']} needs evidence of kind: {', '.join(sorted(allowed))}")


def _check_carriers(record: dict[str, Any]) -> None:
    carriers = _items(record["carriers"], "carriers")
    if not carriers:
        raise RecordError("carriers must name at least one file")
    for index, entry in enumerate(carriers):
        where = f"carriers[{index}]"
        fields = _fields(entry, where, ("path", "must_contain"))
        fields["path"] = _rel(fields["path"], f"{where}.path")
        _text(fields["must_contain"], f"{where}.must_contain")


def _check_retired(record: dict[str, Any]) -> None:
    for index, phrase in enumerate(_items(record["retired"], "retired")):
        _text(phrase, f"retired[{index}]")
    if record["type"] in NEEDS_RETIRED and not record["retired"]:
        raise RecordError(f"{record['type']} must name at least one retired phrase")


def _check_history(record: dict[str, Any]) -> None:
    for index, entry in enumerate(_items(record["history"], "history")):
        where = f"history[{index}]"
        fields = _fields(entry, where, ("path", "marker"))
        fields["path"] = _rel(fields["path"], f"{where}.path")
        if not _ISO_DATE.search(_text(fields["marker"], f"{where}.marker")):
            raise RecordError(f"{where}.marker must hold a YYYY-MM-DD date")


def _check_exclude(record: dict[str, Any]) -> None:
    prefixes = enumerate(_items(record["exclude"], "exclude"))
    record["exclude"] = [_rel(prefix, f"exclude[{index}]") for index, prefix in prefixes]
    for entry in record["carriers"]:
        if _under(entry["path"], record["exclude"]):
            raise RecordError(f"exclude covers the carrier {entry['path']}")


def _check_live_carriers(record: dict[str, Any]) -> None:
    for index, entry in enumerate(_items(record["live_carriers"], "live_carriers")):
        fields = _fields(entry, f"live_carriers[{index}]", ("name", "readback"))
        _text(fields["name"], f"live_carriers[{index}].name")


def validate(record: Any) -> dict[str, Any]:
    """Return the record with clean paths, or raise RecordError."""
    if not isinstance(record, dict) or set(record) != KEYS:
        raise RecordError(f"the record must hold exactly: {', '.join(sorted(KEYS))}")
    if record["schema"] != SCHEMA:
        raise RecordError(f"schema must be {SCHEMA}")
    if not isinstance(record["type"], str) or record["type"] not in TYPES:
        raise RecordError(f"type must be one of: {', '.join(TYPES)}")
    _text(record["rule"], "rule")
    _check_evidence(record)
    _check_carriers(record)
    _check_retired(record)
    _check_history(record)
    _check_exclude(record)
    _check_live_carriers(record)
    _fields(record["verification"], "verification", ("command", "before", "after"))
    return record


def _phrase(text: str) -> re.Pattern[str]:
    return re.compile(_GAP.join(re.escape(word) for word in text.split()), re.IGNORECASE)


def _probe(text: str) -> bytes:
    """The longest ASCII word of a phrase: a file without it needs no pattern search."""
    words = [word for word in text.split() if word.isascii()]
    return max(words, key=len, default="").lower().encode("ascii")


def _block(lines: list[str], index: int) -> str:
    """The paragraph, list item, table row, or heading that holds a line."""
    start = index
    while start > 0 and not _BLOCK_START.match(lines[start]) and lines[start - 1].strip():
        start -= 1
    end = index + 1
    while end < len(lines) and not _BLOCK_START.match(lines[end]):
        end += 1
    return "\n".join(lines[start:end])


def _git(repo: Path, *args: str) -> str:
    command = ["git", "-C", str(repo), *args]
    try:
        done = subprocess.run(command, capture_output=True, timeout=GIT_TIMEOUT_SECONDS, check=True)
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", "replace").strip()
        raise RecordError(f"git {args[0]} failed in {repo}: {detail}") from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RecordError(f"git {args[0]} failed in {repo}: {exc}") from exc
    return done.stdout.decode("utf-8", "surrogateescape")


def _repo_files(repo: Path) -> list[str]:
    """Tracked files plus new files that git does not ignore."""
    top = Path(_git(repo, "rev-parse", "--show-toplevel").rstrip("\r\n")).resolve()
    if top != repo:
        # A sweep of one folder would call the whole repository clean.
        raise RecordError(f"--repo must be the repository root: {top}")
    listed = _git(repo, "ls-files", "-z", "-co", "--exclude-standard")
    return sorted({name for name in listed.split("\0") if name})


def _under(path: str, prefixes: list[str]) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for prefix in prefixes)


def _sweep(
    repo: Path, names: list[str], record: dict[str, Any], skip: Path
) -> tuple[list[str], list[str]]:
    """Open items and excluded hits for every retired phrase."""
    phrases = [(phrase, _probe(phrase), _phrase(phrase)) for phrase in record["retired"]]
    found: list[str] = []
    excluded: list[str] = []
    for name in names if phrases else []:
        path = repo / name
        # A link's target is read under its own name.
        if path.is_symlink() or not path.is_file() or path.resolve() == skip:
            continue
        shown = name.encode("utf-8", "backslashreplace").decode("utf-8")
        try:
            data = path.read_bytes()
        except OSError as exc:
            found.append(f"unreadable {shown}: {exc.strerror}")
            continue
        if b"\0" in data:
            continue
        lowered = data.lower()
        likely = [(phrase, pattern) for phrase, probe, pattern in phrases if probe in lowered]
        if not likely:
            continue
        text = data.decode("utf-8", "replace")
        markers = [entry["marker"] for entry in record["history"] if entry["path"] == name]
        for phrase, pattern in likely:
            for match in pattern.finditer(text):
                index = text.count("\n", 0, match.start())
                hit = f"{shown}:{index + 1}: {phrase}"
                if _under(name, record["exclude"]):
                    excluded.append(hit)
                    continue
                block = _block(text.split("\n"), index) if markers else ""
                if not any(marker in block for marker in markers):
                    found.append(f"retired-text {hit}")
    return found, excluded


def _carriers(repo: Path, record: dict[str, Any]) -> list[str]:
    found = []
    for entry in record["carriers"]:
        path = repo / entry["path"]
        if not path.resolve().is_relative_to(repo):
            raise RecordError(f"carrier leaves the repository: {entry['path']}")
        if not path.is_file():
            found.append(f"carrier-missing {entry['path']}")
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise RecordError(f"cannot read the carrier {entry['path']}: {exc}") from exc
        if not _phrase(entry["must_contain"]).search(text):
            found.append(f"carrier-stale {entry['path']}: no text {entry['must_contain']!r}")
    return found


def open_items(
    repo: Path, names: list[str], record: dict[str, Any], record_path: Path
) -> tuple[list[str], list[str]]:
    """Every open item, then every hit under an excluded path."""
    swept, excluded = _sweep(repo, names, record, record_path)
    found = _carriers(repo, record) + swept
    for entry in record["live_carriers"]:
        if not isinstance(entry["readback"], str) or not entry["readback"].strip():
            found.append(f"live-carrier-unread {entry['name']}")
    proof = record["verification"]
    blank = [
        key
        for key in ("command", "before", "after")
        if not isinstance(proof[key], str) or not proof[key].strip()
    ]
    if blank:
        found.append(f"verification-missing {', '.join(blank)}")
    elif proof["before"].strip() == proof["after"].strip():
        found.append("verification-flat: before and after are the same")
    return found, excluded


def _cmd_check(args: argparse.Namespace) -> int:
    record_path = Path(args.record).resolve()
    try:
        raw = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RecordError(f"cannot read the record {args.record}: {exc}") from exc
    record = validate(raw)
    repo = Path(args.repo).resolve()
    names = _repo_files(repo)
    found, excluded = open_items(repo, names, record, record_path)
    for hit in excluded:
        print(f"EXCLUDED {hit}")
    for item in found:
        print(f"OPEN {item}")
    if found:
        print(f"CHANGED_NOT_PROPAGATED: {record['type']}, {len(found)} open")
        return 1
    swept = len(names) if record["retired"] else 0
    print(f"PROPAGATED: {record['type']}, {len(record['carriers'])} carriers, {swept} files swept")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Check that an instruction change reached every file that states the rule.",
        epilog="exit codes: 0 PROPAGATED, 1 CHANGED_NOT_PROPAGATED, 2 usage or invalid record",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="print open items and the status")
    check.add_argument("--repo", required=True, help="repository root")
    check.add_argument("--record", required=True, help="change record JSON file")
    check.set_defaults(func=_cmd_check)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        code: int = args.func(args)
    except RecordError as exc:
        print(f"change_record: {exc}", file=sys.stderr)
        return 2
    return code


if __name__ == "__main__":
    raise SystemExit(main())
