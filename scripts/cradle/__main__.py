"""Check Cradle run records.

Usage:
    python -m scripts.cradle validate RECORD [RECORD ...]

Exit codes: 0 each record is valid, 1 a record is invalid, 2 a wrong argument or
a file that does not open.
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
    code = 0
    for path in parser.parse_args(argv).records:
        try:
            load(path)
        except RecordError as exc:
            print(exc, file=sys.stderr)
            code = max(code, 1)
        except OSError as exc:
            print(exc, file=sys.stderr)
            code = 2
        else:
            print(f"valid: {path}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
