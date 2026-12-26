"""Run log (ledger) files for sol-loop: read, count rounds, write, and total.

One JSON file per run. The round count for a branch is the number of runs
with status ``ok`` or ``objection`` plus the number of open ``started`` runs,
all with that branch's key. ``gate`` writes a ``started`` run when it prints PROCEED, so a
round whose reply is never recorded still uses one of the rounds. A later run
for the same round (``record``, ``review``, ``unavailable``) names the started
file in its ``completes`` field. A completed ``started`` run no longer counts:
the ``ok`` or ``objection`` run takes its place, and a failed round (``unavailable``) frees it.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path

OUTCOMES = ("fixed", "disagree", "declined")
STARTED = "started"


def _counts_valid(counts: object) -> bool:
    """True when ``counts`` maps names to ints (bool excluded) or None."""
    return isinstance(counts, dict) and all(
        v is None or (isinstance(v, int) and not isinstance(v, bool)) for v in counts.values()
    )


def _is_valid_record(record: object) -> bool:
    """True when ``summarize`` can total this record without a TypeError."""
    if not isinstance(record, dict):
        return False
    if any(key in record and not isinstance(record[key], list) for key in ("findings", "dropped")):
        return False
    return "counts" not in record or _counts_valid(record["counts"])


def load_runs(log_dir: Path) -> tuple[list[tuple[Path, dict]], int]:
    """Read every run file in ``log_dir``. Returns (path, record) pairs and the unreadable count.

    A file that is not JSON, not an object, or has a ``findings`` or ``dropped``
    that is not a list, or ``counts`` that is not a map of ints, is unreadable.
    """
    records: list[tuple[Path, dict]] = []
    unreadable = 0
    for path in sorted(log_dir.glob("*.json")) if log_dir.is_dir() else []:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            record = None
        if _is_valid_record(record):
            records.append((path, record))
        else:
            unreadable += 1
    return records, unreadable


def _completed_names(records: list[tuple[Path, dict]]) -> set[str]:
    """File names of the ``started`` runs that a later run completed.

    Returns:
        The ``completes`` value of every record that has a string one.
    """
    return {r["completes"] for _, r in records if isinstance(r.get("completes"), str)}


def open_started(log_dir: Path, key: str) -> list[tuple[Path, dict]]:
    """Find the ``started`` runs for this branch that no later run completed.

    Returns:
        (path, record) pairs, possibly empty.
    """
    records, _ = load_runs(log_dir)
    completed = _completed_names(records)
    return [
        (p, r)
        for p, r in records
        if r.get("key") == key and r.get("status") == STARTED and p.name not in completed
    ]


def latest_open_started(log_dir: Path, key: str) -> tuple[Path, dict] | None:
    """Find the open ``started`` run with the highest round.

    Returns:
        The (path, record) pair, or None when no run is open.
    """
    runs = open_started(log_dir, key)
    return max(runs, key=lambda pr: (round_of(pr[1]), pr[0].name), default=None)


def round_of(record: dict) -> int:
    """Read the round of a ledger record, which is untrusted data.

    Returns:
        The round when it is an int (a bool is not), else 0.
    """
    value = record.get("round")
    return value if isinstance(value, int) and value.__class__ is not bool else 0


def prior_rounds(log_dir: Path, key: str) -> int:
    """Count the Sol rounds used for this branch: ok, objection, and open started runs."""
    records, _ = load_runs(log_dir)
    completed = _completed_names(records)
    return sum(
        1
        for p, r in records
        if r.get("key") == key
        and (
            r.get("status") in {"ok", "objection"}
            or (r.get("status") == STARTED and p.name not in completed)
        )
    )


def write_run_log(record: dict, log_dir: Path) -> Path | None:
    """Write one run record as its own new JSON file. Returns None when the write fails."""
    stamp = record["timestamp"].replace(":", "").replace("-", "")
    label = re.sub(r"[^A-Za-z0-9_.-]", "-", record["key"])
    stem = f"{stamp}-{label}-r{record['round']}-{record['status']}"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        for suffix in range(1000):
            target = log_dir / (f"{stem}-{suffix}.json" if suffix else f"{stem}.json")
            try:
                # Mode "x" fails when the file exists, so a racing run or a branch
                # name that maps to the same label never overwrites another log.
                with target.open("x", encoding="utf-8") as handle:
                    handle.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
            except FileExistsError:
                continue
            return target
    except OSError as exc:
        print(f"sol_loop: run log not written to {log_dir}: {exc}", file=sys.stderr)
    return None


def replace_run_log(path: Path, record: dict) -> str:
    """Replace an existing run log with ``record`` without ever truncating it first.

    The JSON goes to a sibling temp file, then ``os.replace`` swaps it in, so a
    failed write leaves the original bytes. The original's permission bits are
    kept. Returns "" on success, or the error text after removing the temp file.
    """
    temp: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
        ) as handle:
            temp = Path(handle.name)
            handle.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
        os.chmod(temp, stat.S_IMODE(path.stat().st_mode))
        os.replace(temp, path)
    except OSError as exc:
        if temp is not None:
            with contextlib.suppress(OSError):
                temp.unlink()
        return str(exc)
    return ""


def summarize(log_dir: Path) -> dict:
    """Total every run file in ``log_dir``."""
    records, unreadable = load_runs(log_dir)
    completed = _completed_names(records)
    # A completed started run is the same round as the run that completed it.
    runs = [r for p, r in records if p.name not in completed]
    totals: dict = {"runs": len(runs), "unreadable": unreadable}
    for status in ("ok", "objection", "skipped", "unavailable", "escalated", STARTED):
        totals[status] = sum(1 for r in runs if r.get("status") == status)
    for key in ("kept", "dropped", "sol_only", "overlap"):
        totals[key] = sum(int((r.get("counts") or {}).get(key) or 0) for r in runs)
    sol_only = [
        f for r in runs for f in r.get("findings", []) if isinstance(f, dict) and f.get("sol_only")
    ]
    totals["sol_only_outcomes"] = {
        outcome: sum(1 for f in sol_only if f.get("outcome", "open") == outcome)
        for outcome in (*OUTCOMES, "open")
    }
    return totals
