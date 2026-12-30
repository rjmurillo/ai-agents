"""Record each step that an exception owes, from its failure to its pass.

A row keeps a list in ``owed``. Each failure adds its step, or takes the pass of that step
back. Nothing removes a step, so a later failure, a clear, or a new exit never hides one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from scripts.factory.dispatch_kinds import is_unsettled, kind_of, recheck_of
from scripts.factory.dispatch_rules import read_moment

if TYPE_CHECKING:
    from scripts.factory.dispatch_rules import Evidence, Json, Row


def latest(*times: str) -> str:
    return max(times, key=lambda at: read_moment(at, "exception time"))


def owe(row: Row, step: str | None, kind: str, source: Row, at: str) -> None:
    """Add a failed step to a row, or date its last failure again."""
    owed: list[Row] = row.setdefault("owed", [])
    known = [o for o in owed if (o["step"], o["kind"]) == (step, kind)]
    if not known:
        known = [{"step": step, "kind": kind, "failed_at": at, "runs": [], "passes": {}}]
        owed.extend(known)
    found = known[0]
    found["failed_at"] = latest(at, found["failed_at"])
    found.pop("proof", None)
    named: Json = source.get("runs") or source.get("evidence") or []
    runs = [*(named if isinstance(named, list) else [named]), source.get("pointer")]
    found["runs"] = list(dict.fromkeys([*found["runs"], *(str(run) for run in runs if run)]))


def fail_check(rows: list[Row], source: Row, at: str) -> None:
    """Date a check again in each row that still owes it.

    A failure can open another row, or only add to a count. An older pass must not close
    the first row then.
    """
    if kind_of("failure", source) != "check":
        return
    for row in rows:
        waits = row["exited_at"] is None or is_unsettled(row)
        if waits and any((o["step"], o["kind"]) == (source["step"], "check") for o in row["owed"]):
            owe(row, source["step"], "check", source, at)


def _legacy_steps(row: Row) -> list[tuple[str | None, str]]:
    # A closed row from before ``owed`` owes nothing.
    name, step = row["name"], row["step"]
    if row["exited_at"] is not None:
        return []
    if step != "merge_train":
        return [(step, kind_of(name, {"step": step, "launch": step == "launch"}))]
    failed: str | None = row.get("failed_step")
    return [(step, "merge_train"), *([(failed, "check")] if failed else [])]


def seed_owed(rows: list[Row]) -> None:
    """Give each open row from before ``owed`` the steps that its own fields name."""
    for row in rows:
        if "owed" not in row:
            steps = _legacy_steps(row)
            row["owed"] = []
            for step, kind in steps:
                owe(row, step, kind, row, row["entered_at"])


def reopen(row: Row, evidence: Evidence, stamp: str, *, counts: bool = True) -> None:
    """Give a row back to June. A step that failed again after a clear counts once."""
    if row["exited_at"] is not None:
        # June has not seen this failure, so an older clear does not cover it. A clear that
        # came while this cycle ran is later than the stamp of the cycle.
        row["reopened_at"] = latest(stamp, recheck_of(row).get("since") or stamp)
        if row["name"] != "cycle_failed":
            row["last_reported_at"] = None
        if "recheck" in row:
            failed = row["recheck"]["failed"] + int(counts)
            row["recheck"].update(result="failed", failed=failed, dropped=False, settled=False)
    row.update(evidence=evidence, exited_at=None, cleared=None)


def is_met(row: Row, owed: Row) -> bool:
    """Say whether a step passed after its last failure.

    Returns:
        For a check of merged work, True only for a pass on the head that merged.
    """
    if owed["kind"] != "check":
        return "proof" in owed
    failed_at = read_moment(owed["failed_at"], "owed 'failed_at'")
    heads = {
        head
        for head, passed in owed["passes"].items()
        if read_moment(passed["at"], "pass 'at'") >= failed_at
    }
    return row["merge"].get("head") in heads if "merge" in row else bool(heads)


def unmet(row: Row) -> list[Row]:
    return [owed for owed in row["owed"] if not is_met(row, owed)]
