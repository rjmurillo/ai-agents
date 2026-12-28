"""Check Cradle run records.

Usage:
    python -m scripts.cradle validate RECORD [RECORD ...]

Exit codes: 0 each record is valid, 1 a record is unreadable or invalid, 2 a
wrong argument.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.cradle.record import RecordError, load


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.cradle")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("validate", help="check records against the format")
    check.add_argument("records", nargs="+", type=Path)
    failed = False
    for path in parser.parse_args(argv).records:
        try:
            load(path)
        except RecordError as exc:
            print(exc, file=sys.stderr)
            failed = True
        else:
            print(f"valid: {path}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
