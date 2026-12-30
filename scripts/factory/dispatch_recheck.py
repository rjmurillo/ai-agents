"""Close an exception only after the step that failed runs again and passes.

June's clear lets the work continue. The row then holds a pending ``recheck``. The guard
sees some steps pass by itself: a healthy cycle, a free train slot, a live launch, and the
merge of the work. For a check, the runner gives a ``rechecked`` event that names the step,
the head, and a new run. A closed issue, a body edit, and a merge are not proof.
"""

from __future__ import annotations

import re

from scripts.factory.dispatch_rules import (
    DISPOSITIONS,
    DROPPED,
    InputError,
    Row,
    is_count,
    is_pending,
    read_moment,
    read_text,
    recheck_kind,
    recheck_of,
)
from scripts.factory.dispatch_state import DispatchState, reopen

_SHA = re.compile(r"[0-9a-f]{40}")
_RECEIPT = frozenset({"kind", "id", "step", "head", "run", "at", "result"})
#: Steps that the guard runs again in each cycle, so no count of failed tries applies.
_SELF_RUN = ("cycle", "merge_train")


class RecheckState(DispatchState):
    """A dispatcher state whose exceptions close with proof."""

    def _exception(self, event: Row) -> Row | None:
        wanted = read_text(event, "id", f"event {event['kind']}")
        rows: list[Row] = self.state["exceptions"]
        found = next((row for row in rows if row["id"] == wanted), None)
        if found is None:
            # An old message can name a row that expired, so it must not stop the cycle.
            self.decisions.append({"exception": wanted, "action": "no such exception"})
        return found

    def _on_clear(self, event: Row) -> None:
        by, evidence = (
            read_text(event, "by", "event clear"),
            read_text(event, "evidence", "event clear"),
        )
        disposition = event.get("disposition")
        held = disposition in DISPOSITIONS
        InputError.unless(held, f"event clear needs a disposition from {DISPOSITIONS}")
        since = event.get("at") or self.stamp
        read_moment(since, "clear 'at'")
        row = self._exception(event)
        if row is None:
            return
        self_run = recheck_kind(row) in _SELF_RUN
        drops = disposition == "close" and event.get("reason") in DROPPED and not self_run
        if row["exited_at"] is not None:
            if drops and is_pending(row):
                self._close(row, by, "close", evidence, "waived")
            return
        failed = recheck_of(row)["failed"]
        spent = failed >= self.limits["failed_rechecks"] and not self_run
        if spent and disposition in {"relaunch", "rewrite"}:
            self.decisions.append(
                {"exception": row["id"], "action": "clear refused", "failed_rechecks": failed}
            )
            return
        self._close(row, by, str(disposition), evidence, "waived" if drops else "pending")
        row["recheck"]["since"] = since
        if row["issue"] is not None:
            # Only June gives an issue a new budget. A worker can edit or close an issue, so
            # neither act does. The launch mark of a live worker stays.
            self._bounds(row["issue"]).update(worker_attempts=0, failures={}, cleared_at=self.stamp)
            self._restart_clocks(row["issue"])

    def _on_rechecked(self, event: Row) -> None:
        extra = sorted(set(event) - _RECEIPT)
        InputError.unless(not extra, f"event rechecked has fields that no receipt holds: {extra}")
        head, run = (read_text(event, key, "event rechecked") for key in ("head", "run"))
        InputError.unless(bool(_SHA.fullmatch(head)), "event rechecked needs a full SHA in 'head'")
        held = event.get("result") in {"passed", "failed"}
        InputError.unless(held, "event rechecked needs a 'result' of passed or failed")
        at = read_moment(event.get("at", ""), "rechecked 'at'")
        row = self._exception(event)
        if row is None:
            return
        if (
            not is_pending(row)
            or event.get("step") != row["step"]
            or run in _old_runs(row)
            or at < read_moment(row["recheck"]["since"], "recheck 'since'")
        ):
            self.decisions.append({"exception": row["id"], "action": "not a recheck"})
            return
        proof = {"head": head, "run": run, "at": event["at"]}
        if event["result"] == "passed":
            row["recheck"].update(result="passed", proof=proof)
        else:
            self._fail_recheck(row, [f"the recheck failed on {head}", run])

    def _fail_recheck(self, row: Row, evidence: list[str]) -> None:
        """Give the exception back to June, who hears of it in this cycle."""
        reopen(row, evidence)
        row["last_reported_at"] = None
        self._decide(row["issue"], row["name"], exception=row["id"])

    def _merge_of(self, issue: int | None, since: str) -> Row | None:
        """Find a merge of the issue that came after a moment.

        Returns:
            The finished entry, or None.
        """
        start = read_moment(since, "exception time")
        rows: list[Row] = self.state["finished"]
        merges = (row for row in reversed(rows) if _is_merge(row, issue))
        last = next((row for row in merges if row.get("finished_at")), None)
        held = last and read_moment(last["finished_at"], "merged 'finished_at'") >= start
        return last if held else None

    def _settle_rechecks(self) -> None:
        """Take the proof that the state holds already, and refuse a merge as proof of a check."""
        for row in [row for row in self.state["exceptions"] if is_pending(row)]:
            kind, issue, recheck = recheck_kind(row), row["issue"], row["recheck"]
            later = recheck["cycle"] != self.cycle
            worker = self._worker(issue) if issue is not None else None
            if kind == "merge_train" and later and (issue is None or not self._holds_train(issue)):
                # A slot that is still broken opened its row again before this point.
                recheck.update(result="passed", proof={"at": self.stamp})
            elif kind == "launch" and later and worker and worker.get("thread_id"):
                proof = {"at": self.stamp, "thread_id": worker["thread_id"]}
                recheck.update(result="passed", proof=proof)
            elif kind in {"launch", "work"}:
                merge = self._merge_of(issue, row["entered_at"])
                if merge:
                    keys = ("head", "pr", "thread_id")
                    proof = {
                        "at": merge["finished_at"],
                        **{k: merge[k] for k in keys if k in merge},
                    }
                    recheck.update(result="passed", proof=proof)
            elif kind == "check" and self._merge_of(issue, recheck["since"]):
                self._fail_recheck(row, [f"the work merged and {row['step']} has no recheck"])

    def _rechecks(self, issue: int) -> list[Row]:
        """List what the next worker of an issue must run again.

        Returns:
            The ID, the step, and the action of each recheck that has no result.
        """
        rows = [row for row in self.state["exceptions"] if row["issue"] == issue]
        for row in rows:
            if recheck_of(row)["result"] == "waived" and row["exited_at"]:
                # The issue is open again, so the step that its close skipped is due.
                row["recheck"].update(result="pending")
        return [
            {"id": row["id"], "step": row["step"], "run": self.rechecks[recheck_kind(row)]}
            for row in rows
            if is_pending(row)
        ]

    def _merged_for_good(self, issue: int, event: Row) -> bool:
        """Say whether a merge still settles the issue, and bound its returns.

        Returns:
            True when the issue merged and did not open again after that.
        """
        rows: list[Row] = self.state["finished"]
        merges = [row for row in rows if _is_merge(row, issue)]
        given = event.get("merged_at") or (merges[-1].get("finished_at") if merges else None)
        merged = read_moment(given, "pick 'merged_at'") if given else None
        opened = event.get("reopened_at")
        back = merged and opened and read_moment(opened, "pick 'reopened_at'") > merged
        if not back:
            return merged is not None
        count = event.get("merges", len(merges))
        InputError.unless(is_count(count, 0), "pick 'merges' needs a whole number")
        if (
            max(count, len(merges)) >= self.limits["merges_per_issue"]
            and not self._open_rows(issue)
            and not self._cleared_after(issue, merged)
        ):
            evidence = f"the issue opened again after {max(count, len(merges))} merges"
            self._raise(issue, "attempt_cap", evidence, {})
        return False


def _is_merge(row: Row, issue: int | None) -> bool:
    return (row.get("issue"), row.get("outcome")) == (issue, "merged")


def _old_runs(row: Row) -> list[str]:
    evidence = row["evidence"]
    runs = list(evidence) if isinstance(evidence, list) else [evidence]
    return [str(run) for run in (*runs, row["pointer"])]
