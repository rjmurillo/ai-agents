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
import stat
import sys
import unicodedata
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, TextIO

from change_git import list_files
from change_schema import once, validate
from change_sweep import Sweep
from change_text import Phrase, RecordError, refuse

if TYPE_CHECKING:
    from change_git import Files
    from change_schema import Carrier, Json, Record


def _steps(repo: Path, name: str) -> list[Path]:
    # Each link on the way to a readable file, and the file. Git records each one
    # on its own, and none outside the repository. The walk goes one part at a
    # time, because `..` after a link means the folder above its target.
    steps = []
    path = repo
    rest = list(reversed(PurePosixPath(name).parts))
    while rest:
        part = rest.pop()
        step = path.parent if part == ".." else path / part
        if not step.is_symlink():
            path = step
            continue
        steps.append(step)
        target = step.readlink()
        if target.is_absolute():
            path = Path(target.anchor)
            target = target.relative_to(path)
        rest += reversed(target.parts)
    return [*steps, path]


def _carrier_data(repo: Path, name: str) -> bytes | None:
    # The bytes of a carrier, or None when no regular file has the name.
    path = repo / name
    data = None
    try:
        if not path.resolve().is_relative_to(repo):
            refuse(f"carrier leaves the repository: {name}")
        if stat.S_ISREG(path.stat().st_mode):
            data = path.read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, RuntimeError) as exc:
        # An older Python reports a loop of links as a RuntimeError.
        refuse(f"cannot read the carrier {name}: {exc}", exc)
    return data


def _carrier_item(repo: Path, committed: set[Path], entry: Carrier) -> str:
    # The open item of one carrier, or nothing.
    name = entry["path"]
    data = _carrier_data(repo, name)
    if data is None:
        return f"carrier-missing {name}"
    if not Phrase(entry["must_contain"], "must_contain").found_in(data):
        return f"carrier-stale {name}: no text {entry['must_contain']!r}"
    if not committed.issuperset(_steps(repo, name)):
        return f"carrier-uncommitted {name}"
    return ""


def _carriers(repo: Path, files: Files, carriers: list[Carrier]) -> list[str]:
    committed = {repo / name for name in frozenset(files.names) - files.uncommitted}
    items = [_carrier_item(repo, committed, entry) for entry in carriers]
    return [item for item in items if item]


def _said(value: Json) -> str:
    # The text of a proof field. A value that is not text proves nothing.
    return value.strip() if isinstance(value, str) else ""


def _unproved(record: Record) -> list[str]:
    # Live copies with no read-back, and a verification that shows no change.
    found = [
        f"live-carrier-unread {entry['name']}"
        for entry in record["live_carriers"]
        if not _said(entry["readback"])
    ]
    proof = {key: _said(record["verification"][key]) for key in ("command", "before", "after")}
    blank = [key for key, text in proof.items() if not text]
    if blank:
        found.append(f"verification-missing {', '.join(blank)}")
    elif proof["before"] == proof["after"]:
        found.append("verification-flat: before and after are the same")
    return found


def _show(line: str, out: TextIO | None = None) -> None:
    """Print one item on one line. A file name can hold a newline or a terminal code."""
    hidden = {"Cc", "Cf", "Cs", "Zl", "Zp"}
    shown = (ascii(char)[1:-1] if unicodedata.category(char) in hidden else char for char in line)
    print("".join(shown), file=out or sys.stdout)


def _cmd_check(args: argparse.Namespace) -> int:
    record_path = Path(args.record).resolve()
    try:
        raw = json.loads(record_path.read_text(encoding="utf-8"), object_pairs_hook=once)
    except (OSError, ValueError, RecursionError) as exc:
        refuse(f"cannot read the record {args.record}: {exc}", exc)
    record = validate(raw)
    repo = Path(args.repo).resolve()
    files = list_files(repo)
    sweep = Sweep(repo, files, record, record_path)
    sweep.run()
    found = _carriers(repo, files, record["carriers"]) + sweep.found + _unproved(record)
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
