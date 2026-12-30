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
import io
import json
import os
import re
import stat
import sys
import unicodedata
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any, TextIO

from _change_sweep import Files, Sweep, list_files, under
from _change_text import Phrase, RecordError, has_link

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
_DATE = re.compile(r"(?<!\d)[0-9]{4}-[0-9]{2}-[0-9]{2}(?!\d)")


def _printable(char: str) -> bool:
    """False for a control character and for half of a surrogate pair."""
    return unicodedata.category(char) not in {"Cc", "Cs"}


def _is_date(text: str) -> bool:
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _text(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RecordError(f"{where} must be a nonblank string")
    if any(char not in "\n\t" and not _printable(char) for char in value):
        raise RecordError(f"{where} must not hold control characters: {value!r}")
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
    text = _text(value, where)
    if not _DATE.fullmatch(text) or not _is_date(text):
        raise RecordError(f"{where} must be a YYYY-MM-DD date")


def _rel(value: Any, where: str) -> str:
    """A repository-relative POSIX path that stays inside the repository."""
    text = _text(value, where)
    path = PurePosixPath(text)
    outside = path.is_absolute() or ".." in path.parts or not path.parts
    if outside or any(char in text for char in "\\\n\t"):
        raise RecordError(f"{where} must be a relative path inside the repository: {text!r}")
    return path.as_posix()


def _check_evidence(record: dict[str, Any]) -> None:
    evidence = _items(record["evidence"], "evidence")
    kinds = set()
    for index, entry in enumerate(evidence):
        where = f"evidence[{index}]"
        fields = _fields(entry, where, ("kind", "ref", "date", "result"))
        if _text(fields["kind"], f"{where}.kind") not in KINDS:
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
        Phrase(_text(fields["must_contain"], f"{where}.must_contain"), f"{where}.must_contain")


def _check_retired(record: dict[str, Any]) -> None:
    for index, phrase in enumerate(_items(record["retired"], "retired")):
        Phrase(_text(phrase, f"retired[{index}]"), f"retired[{index}]")
        if has_link(phrase):
            # A copy can hold the same words with no link, or with another path.
            raise RecordError(
                f"retired[{index}] must hold the words or the link target, not a link: {phrase!r}"
            )
    if record["type"] in NEEDS_RETIRED and not record["retired"]:
        raise RecordError(f"{record['type']} must name at least one retired phrase")


def _check_history(record: dict[str, Any]) -> None:
    for index, entry in enumerate(_items(record["history"], "history")):
        where = f"history[{index}]"
        fields = _fields(entry, where, ("path", "marker"))
        fields["path"] = _rel(fields["path"], f"{where}.path")
        dates = _DATE.findall(_text(fields["marker"], f"{where}.marker"))
        if not any(_is_date(text) for text in dates):
            raise RecordError(f"{where}.marker must hold a real YYYY-MM-DD date")


def _check_exclude(record: dict[str, Any]) -> None:
    prefixes = enumerate(_items(record["exclude"], "exclude"))
    record["exclude"] = [_rel(prefix, f"exclude[{index}]") for index, prefix in prefixes]
    for entry in record["carriers"]:
        if under(entry["path"], record["exclude"]):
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


def _steps(repo: Path, name: str) -> list[Path]:
    """Each link in the repository on the way to a readable file, and the file.

    Git records each one on its own. The walk goes one part at a time, because
    `..` after a link means the folder above its target.
    """
    steps = []
    path = repo
    rest = list(reversed(PurePosixPath(name).parts))
    while rest:
        part = rest.pop()
        step = path.parent if part == ".." else path / part
        if not step.is_symlink():
            path = step
            continue
        if repo in step.parents:
            steps.append(step)
        target = Path(os.readlink(step))
        if target.is_absolute():
            path = Path(target.anchor)
            target = target.relative_to(path)
        rest += reversed(target.parts)
    return [*steps, path]


def _carriers(repo: Path, files: Files, record: dict[str, Any]) -> list[str]:
    committed = {repo / name for name in frozenset(files.names) - files.uncommitted}
    found = []
    for entry in record["carriers"]:
        name = entry["path"]
        try:
            path = (repo / name).resolve()
            if not path.is_relative_to(repo):
                raise RecordError(f"carrier leaves the repository: {name}")
            data = path.read_bytes() if stat.S_ISREG(path.stat().st_mode) else None
        except (FileNotFoundError, NotADirectoryError):
            data = None
        except (OSError, RuntimeError) as exc:
            # An older Python reports a loop of links as a RuntimeError.
            raise RecordError(f"cannot read the carrier {name}: {exc}") from exc
        if data is None:
            found.append(f"carrier-missing {name}")
            continue
        if not Phrase(entry["must_contain"], "must_contain").found_in(data):
            found.append(f"carrier-stale {name}: no text {entry['must_contain']!r}")
        elif not committed.issuperset(_steps(repo, name)):
            found.append(f"carrier-uncommitted {name}")
    return found


def _unproved(record: dict[str, Any]) -> list[str]:
    """Live copies with no read-back, and a verification that shows no change."""
    found = [
        f"live-carrier-unread {entry['name']}"
        for entry in record["live_carriers"]
        if not isinstance(entry["readback"], str) or not entry["readback"].strip()
    ]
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
    return found


def _once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Refuse a repeated key. JSON keeps the last one and drops the rest in silence."""
    names = [name for name, _ in pairs]
    if len(set(names)) != len(names):
        raise RecordError(f"a key stands twice in one object: {', '.join(names)}")
    return dict(pairs)


def _show(line: str, out: TextIO | None = None) -> None:
    """Print one item on one line. A file name can hold a newline or a terminal code."""
    hidden = {"Cc", "Cf", "Cs", "Zl", "Zp"}
    shown = (ascii(char)[1:-1] if unicodedata.category(char) in hidden else char for char in line)
    print("".join(shown), file=out or sys.stdout)


def _cmd_check(args: argparse.Namespace) -> int:
    record_path = Path(args.record).resolve()
    try:
        raw = json.loads(record_path.read_text(encoding="utf-8"), object_pairs_hook=_once)
    except (OSError, ValueError, RecursionError) as exc:
        raise RecordError(f"cannot read the record {args.record}: {exc}") from exc
    record = validate(raw)
    repo = Path(args.repo).resolve()
    files = list_files(repo)
    sweep = Sweep(
        repo=repo,
        files=files,
        phrases=[Phrase(text, "retired") for text in record["retired"]],
        history=record["history"],
        exclude=record["exclude"],
        skip=record_path,
    )
    sweep.run()
    found = _carriers(repo, files, record) + sweep.found + _unproved(record)
    for item in sweep.excluded:
        _show(f"EXCLUDED {item}")
    for item in found:
        _show(f"OPEN {item}")
    if found:
        print(f"CHANGED_NOT_PROPAGATED: {record['type']}, {len(found)} open")
        return 1
    changed = [name for name in files.uncommitted if (repo / name).resolve() != record_path]
    print(
        f"PROPAGATED: {record['type']}, {len(record['carriers'])} carriers, "
        f"{sweep.read} files swept, {len(changed)} with uncommitted changes"
    )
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
    if isinstance(sys.stdout, io.TextIOWrapper):
        # A console code page can lack a letter that a phrase or a path holds.
        sys.stdout.reconfigure(errors="backslashreplace")
    try:
        code: int = args.func(args)
        sys.stdout.flush()
    except RecordError as exc:
        _show(f"change_record: {exc}", sys.stderr)
        return 2
    except OSError as exc:
        # The reader left, or the disk is full. Python writes the rest again at exit.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        _show(f"change_record: cannot write the report: {exc}", sys.stderr)
        return 2
    return code


if __name__ == "__main__":
    raise SystemExit(main())
