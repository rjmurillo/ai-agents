"""Build `served.json` for `wv_pipeline confirm-models` from an export of the provider log.

Two subcommands:

    sessions --runs <dir>
        Print the session id of each attempt in a run folder, one per line, from
        `facts.session` of each `record.json`. An attempt with no session is skipped.
    export --rows <file> --out <served.json>
        Read hub log rows (JSON lines with `session_id`, `models`, `tokens`, `errors`,
        `efforts`) and write the mapping that `confirm-models` reads: each session id maps to
        `{"models": [...], "tokens": N, "errors": N, "efforts": [...]}`.

The rows come from the query in the README ("Served-model export"). The export refuses a row
that is not a JSON object, a session id that is empty or appears two times, a `models` or
`efforts` value that is not a list of text, and a `tokens` or `errors` value that is not an
integer. A row that fails stops the export with no file written.

Exit codes: 0 done, 2 an input row or file is invalid.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from .wv_records import load_records, write_json
from .wv_types import HarnessError, json_count

if TYPE_CHECKING:
    from .wv_types import Doc, Json

LISTS = ("models", "efforts")
COUNTS = ("tokens", "errors")


def _is_count(value: Json) -> bool:
    count = json_count(value)
    return count is not None and count >= 0


def _entry(row: Json, where: str) -> tuple[str, Doc]:
    """Check one log row and return its session id and its served entry.

    Returns:
        The session id and `{"models", "tokens", "errors", "efforts"}`.

    Raises:
        HarnessError: The row has an empty session id, a list that is not a list of text, or a
            count that is not a whole number of 0 or more. The message names `where`.
    """
    if not isinstance(row, dict):
        msg = f"{where}: the row is not a JSON object"
        raise HarnessError(msg)
    session = row.get("session_id")
    if not isinstance(session, str) or not session:
        msg = f"{where}: session_id is missing or empty"
        raise HarnessError(msg)
    for key in LISTS:
        value = row.get(key)
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            msg = f"{where}: {key} must be a list of text, got {value!r}"
            raise HarnessError(msg)
    for key in COUNTS:
        if not _is_count(row.get(key)):
            msg = f"{where}: {key} must be an integer of 0 or more, got {row.get(key)!r}"
            raise HarnessError(msg)
    served = {key: row[key] for key in ("models", "tokens", "errors", "efforts")}
    return session, served


def build_served(lines: list[str]) -> Doc:
    """Build the `served.json` mapping from the JSON lines of a log export.

    Blank lines are skipped.

    Returns:
        The mapping from session id to served entry.

    Raises:
        HarnessError: A line is not JSON, a row is invalid, or a session id appears two times.
    """
    served: Doc = {}
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        where = f"line {number}"
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            msg = f"{where}: not valid JSON: {exc}"
            raise HarnessError(msg) from exc
        session, entry = _entry(row, where)
        if session in served:
            msg = f"{where}: session_id {session} appears two times"
            raise HarnessError(msg)
        served[session] = entry
    return served


def session_ids(runs: Path) -> list[str]:
    """List the session ids of the attempts under a run folder, in folder order.

    Returns:
        One id for each attempt whose `facts.session` is a non-empty text. Each id is listed
        one time.
    """
    ids: list[str] = []
    for _folder, record in load_records(runs):
        session = (record.get("facts") or {}).get("session")
        if isinstance(session, str) and session and session not in ids:
            ids.append(session)
    return ids


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sessions").add_argument("--runs", type=Path, required=True)
    export = sub.add_parser("export")
    export.add_argument("--rows", type=Path, required=True)
    export.add_argument("--out", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run a subcommand.

    Returns:
        0 done, 2 an input row or file is invalid.
    """
    args = _parser().parse_args(argv)
    try:
        if args.cmd == "sessions":
            for session in session_ids(args.runs):
                print(session)
            return 0
        served = build_served(args.rows.read_text(encoding="utf-8").splitlines())
        write_json(args.out, served)
    except (HarnessError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"{len(served)} sessions written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
