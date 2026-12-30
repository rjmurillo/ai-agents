"""Close an exception only after the step that failed runs again and passes.

June's clear lets the work continue. The row then holds a pending ``recheck``. The guard
sees some steps pass by itself: a healthy cycle, a free train slot, a live launch, and the
merge of the work. For a check, the runner gives a ``rechecked`` event that names the step,
the head, and a new run. A closed issue, a body edit, and a merge are not proof.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from scripts.factory.dispatch_kinds import (
    DROPPED,
    is_pending,
    recheck_kind,
    recheck_of,
    recheck_step,
)
from scripts.factory.dispatch_rules import (
    DISPOSITIONS,
    InputError,
    Row,
    is_count,
    read_moment,
    read_section,
    read_text,
)
from scripts.factory.dispatch_state import DispatchState, latest, reopen

if TYPE_CHECKING:
    from datetime import datetime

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
        opened = row.get("reopened_at")
        if opened and not (
            event.get("at") and read_moment(since, "clear 'at'") > read_moment(opened, "reopen")
        ):
            # The runner reads each clear again, and this one is older than the failed recheck.
            self.decisions.append({"exception": row["id"], "action": "old clear"})
            return
        if self._is_spent(row) and disposition in {"relaunch", "rewrite"}:
            failed = recheck_of(row)["failed"]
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

    def _is_spent(self, row: Row) -> bool:
        failed = recheck_of(row)["failed"] >= self.limits["failed_rechecks"]
        return bool(failed and recheck_kind(row) not in _SELF_RUN)

    def _on_rechecked(self, event: Row) -> None:
        extra = sorted(set(event) - _RECEIPT)
        InputError.unless(not extra, f"event rechecked has fields that no receipt holds: {extra}")
        head, run, step = (
            read_text(event, key, "event rechecked") for key in ("head", "run", "step")
        )
        InputError.unless(bool(_SHA.fullmatch(head)), "event rechecked needs a full SHA in 'head'")
        held = event.get("result") in {"passed", "failed"}
        InputError.unless(held, "event rechecked needs a 'result' of passed or failed")
        read_moment(event.get("at", ""), "rechecked 'at'")
        row = self._exception(event)
        if row is None:
            return
        if (
            not _takes_receipt(row)
            or step != recheck_step(row)
            or run in _old_runs(row)
            or self._is_old(row, event)
        ):
            self.decisions.append({"exception": row["id"], "action": "not a recheck"})
            return
        proof = {"head": head, "run": run, "at": event["at"]}
        if event["result"] == "passed":
            row["recheck"].update(result="passed", proof=proof)
            merge = self._merge_of(row["issue"], _failed_at(row))
            if merge and merge.get("head") == head:
                row["recheck"]["merged"] = head
        else:
            row["failed_at"] = latest(event["at"], _failed_at(row))
            self._fail_recheck(row, [f"the recheck failed on {head}", run])

    def _is_old(self, row: Row, event: Row) -> bool:
        """Say whether a run is too old to show that the step works now.

        Returns:
            False for a run after June's clear, and for a pass that came after the last
            failure, unless the work merged on another head.
        """
        at, failed_at = read_moment(event["at"], "rechecked 'at'"), _failed_at(row)
        if at >= read_moment(_last_proof(row), "recheck 'since'"):
            return False
        merge = self._merge_of(row["issue"], failed_at)
        elsewhere = merge is not None and merge.get("head") != event["head"]
        too_early = at < read_moment(failed_at, "exception 'failed_at'")
        return "proof" in row["recheck"] or event["result"] == "failed" or elsewhere or too_early

    def _settle_abandon(self, issue: int, event: Row) -> None:
        """Close the abandon after a body edit, or make sure that June owns it."""
        edited, given = event.get("body_edited_at"), event.get("abandoned_at")
        edited_at = read_moment(edited, "pick 'body_edited_at'") if edited else None
        abandoned = [row for row in self._open_rows(issue) if row["name"] == "abandoned"]
        last: Row = next(
            (r for r in reversed(self.state["finished"]) if r.get("issue") == issue), {}
        )
        if last.get("outcome") == "abandoned":
            given = last.get("abandoned_at")
        since = read_moment(given, "pick 'abandoned_at'") if given else None
        merged = self._last_merge(issue, event)
        if since and merged and since <= merged:
            # The merge settled this abandon.
            return
        if edited_at and since and edited_at > since:
            for row in abandoned:
                if not self._is_spent(row):
                    self._close(row, "issue body edit", "rewrite", edited)
        elif (last.get("outcome") == "abandoned" or since) and not (
            self._open_rows(issue) or self._cleared_after(issue, since)
        ):
            # An abandon from before this program has no exception row, and nobody owns it.
            # The same is true when the issue closed and opened again after the abandon.
            self._raise(issue, "abandoned", last.get("evidence"), {})

    def _fail_recheck(self, row: Row, evidence: list[str]) -> None:
        """Give the exception back to June, who hears of it in this cycle."""
        row.pop("held_slot", None)
        reopen(row, evidence, self.stamp)
        self._decide(row["issue"], row["name"], exception=row["id"])

    def _merge_of(self, issue: int | None, since: str, *, seen: bool = False) -> Row | None:
        """Find a merge of the issue that came, or that the guard saw, after a moment.

        Returns:
            The finished entry, or None.
        """
        start = read_moment(since, "exception time")
        rows: list[Row] = self.state["finished"]
        merges = (row for row in reversed(rows) if _is_merge(row, issue))
        last = next((row for row in merges if row.get("finished_at")), None)
        if last is None:
            return None
        at = last["finished_at"]
        # The news of a merge can come much later than the merge.
        at = latest(at, last.get("seen_at") or at) if seen else at
        return last if read_moment(at, "merged 'finished_at'") >= start else None

    def _settle_rechecks(self) -> None:
        """Take the proof that the state holds already, and refuse a merge as proof of a check."""
        for row in self.state["exceptions"]:
            if row["exited_at"] and recheck_kind(row) == "check" and "recheck" in row:
                self._match_merge(row)
            if row["step"] == "merge_train" and row["exited_at"] is None and "recheck" in row:
                self._free_train(row)
        for row in [row for row in self.state["exceptions"] if is_pending(row)]:
            kind, issue, recheck = recheck_kind(row), row["issue"], row["recheck"]
            later = recheck["cycle"] != self.cycle
            worker = self._worker(issue) if issue is not None else None
            if kind == "merge_train" and later and self._is_free(row):
                # A slot that is still broken opened its row again before this point.
                recheck.update(result="passed", proof={"at": self.stamp})
            elif kind == "launch" and later and worker and _is_new(worker, recheck):
                proof = {"at": self.stamp, "thread_id": worker["thread_id"]}
                recheck.update(result="passed", proof=proof)
            elif kind in {"launch", "work"}:
                merge = self._merge_of(issue, row["entered_at"], seen=True)
                if merge:
                    keys = ("head", "pr", "thread_id")
                    proof = {
                        "at": merge["finished_at"],
                        **{k: merge[k] for k in keys if k in merge},
                    }
                    recheck.update(result="passed", proof=proof)

    def _is_free(self, row: Row) -> bool:
        if row["issue"] is not None:
            return not self._holds_train(row["issue"])
        active = read_section(self.train, "active")
        return not active or is_count(active.get("issue"), 1)

    def _free_train(self, row: Row) -> None:
        # June cleared this row while the slot was held, and the runner freed the slot later.
        # Any other failure of the train is new to June.
        if row.get("held_slot") and self._is_free(row):
            # The step that stuck the holder still has to pass.
            result = "passed" if recheck_kind(row) == "merge_train" else "pending"
            self._close(row, "free train slot", "close", self.stamp, result)

    def _match_merge(self, row: Row) -> None:
        """Compare the head that passed a check with the head that merged."""
        recheck = row["recheck"]
        since, proof = recheck["since"], recheck.get("proof")
        if proof:
            # A pass from before the clear must match each merge after the last failure.
            old = latest(proof["at"], since) != proof["at"]
            merge = self._merge_of(row["issue"], _failed_at(row) if old else since, seen=True)
        else:
            merge = self._merge_of(row["issue"], since)
        if merge is None or "merged" in recheck:
            return
        merged, passed = merge.get("head"), proof and proof["head"]
        if merged and merged == passed:
            recheck["merged"] = merged
        else:
            evidence = f"{recheck_step(row)} passed on {passed}, and the work merged on {merged}"
            self._fail_recheck(row, [evidence])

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
            {"id": row["id"], "step": recheck_step(row), "run": self.rechecks[recheck_kind(row)]}
            for row in rows
            if is_pending(row)
        ]

    def _last_merge(self, issue: int, event: Row) -> datetime | None:
        rows: list[Row] = self.state["finished"]
        merges = [row.get("finished_at") for row in rows if _is_merge(row, issue)]
        given = event.get("merged_at") or (merges[-1] if merges else None)
        return read_moment(given, "pick 'merged_at'") if given else None

    def _merged_for_good(self, issue: int, event: Row) -> bool:
        """Say whether a merge still settles the issue, and bound its returns.

        Returns:
            True when the issue merged and did not open again after that.
        """
        rows: list[Row] = self.state["finished"]
        merges = [row for row in rows if _is_merge(row, issue)]
        merged = self._last_merge(issue, event)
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


def _failed_at(row: Row) -> str:
    return str(row.get("failed_at") or row["entered_at"])


def _last_proof(row: Row) -> str:
    recheck = recheck_of(row)
    proof = recheck.get("proof")
    return str(proof["at"] if proof else recheck["since"])


def _takes_receipt(row: Row) -> bool:
    # A pass can move to a newer head until the work merges.
    recheck = recheck_of(row)
    waits = recheck["result"] in {"pending", "passed"} and "merged" not in recheck
    return waits and recheck_kind(row) == "check"


def _is_new(worker: Row, recheck: Row) -> bool:
    thread = worker.get("thread_id")
    return bool(thread) and thread != recheck.get("thread_id")


def _old_runs(row: Row) -> list[str]:
    evidence = row["evidence"]
    runs = list(evidence) if isinstance(evidence, list) else [evidence]
    proof = recheck_of(row).get("proof")
    return [str(run) for run in (*runs, row["pointer"], proof and proof["run"])]
