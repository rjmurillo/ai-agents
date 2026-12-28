"""The rows of the failure corpus and the outcome that settles each one (issue #8336).

``corpus.jsonl`` holds one row per candidate. A row with status ``ready`` is a case:
its log is in ``logs/<id>.log``, and ``class`` and ``targets`` are its answer. Any
other status names the screen that dropped the candidate.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.ci_diagnosis import grade

ROOT = Path(__file__).resolve().parents[2]
SUITE = ROOT / "evals" / "ci-diagnosis"
CORPUS = "corpus.jsonl"
LOGS = "logs"
RUNS = "runs"

READY = "ready"
DERIVE, HELDOUT = "derive", "heldout"
SPLITS = (DERIVE, HELDOUT)
#: Failures from this day on are held out. The cut was fixed before the first scored run.
HELDOUT_FROM = "2026-12-05"

Record = dict[str, Any]


class CorpusError(ValueError):
    """The corpus on disk cannot be used."""


def split_of(case: Record) -> str:
    """Return the split of a case. The date of the failure decides, not its answer."""
    return HELDOUT if case["failed_at"][:10] >= HELDOUT_FROM else DERIVE


def read_rows(path: Path) -> list[Record]:
    """Read a JSON-lines file.

    Raises:
        CorpusError: The file is missing, is not UTF-8, or has a line that is no object.
    """
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
        rows = [json.loads(line) for line in lines if line.strip()]
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        message = f"cannot read {path}: {exc}"
        raise CorpusError(message) from exc
    if not all(isinstance(row, dict) for row in rows):
        message = f"{path} has a line that is not an object"
        raise CorpusError(message)
    return rows


def write_rows(path: Path, rows: list[Record]) -> None:
    """Write rows as JSON lines, in the given order."""
    text = "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows)
    path.write_text(text, encoding="utf-8", newline="\n")


def check_case(case: Record) -> None:
    """Refuse a ready row that the grader could not use.

    Raises:
        CorpusError: A field is missing, or the class or the targets cannot be graded.
    """
    missing = [
        key
        for key in ("id", "commit", "base", "check", "failed_at", "class", "targets", "proof")
        if key not in case
    ]
    if missing:
        message = f"case {case.get('id')} has no {', '.join(missing)}"
        raise CorpusError(message)
    if case["class"] not in grade.CLASSES:
        message = f"case {case['id']} has the unknown class {case['class']}"
        raise CorpusError(message)
    if case["class"] in {grade.DEFECT, grade.FLAKE} and not case["targets"]:
        message = f"case {case['id']} needs a target: its class has a file at fault"
        raise CorpusError(message)


def load_cases(suite: Path) -> dict[str, Record]:
    """Return each ready case by its id.

    Raises:
        CorpusError: The corpus is unreadable, a case is unusable, or an id repeats.
    """
    cases: dict[str, Record] = {}
    for row in read_rows(suite / CORPUS):
        if row.get("status") != READY:
            continue
        check_case(row)
        if row["id"] in cases:
            message = f"the id {row['id']} repeats"
            raise CorpusError(message)
        cases[row["id"]] = row
    return cases


def read_log(suite: Path, case_id: str) -> str:
    """Return the log a case shows.

    Raises:
        CorpusError: The log is missing or is not UTF-8.
    """
    path = suite / LOGS / f"{case_id}.log"
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        message = f"cannot read {path}: {exc}"
        raise CorpusError(message) from exc
