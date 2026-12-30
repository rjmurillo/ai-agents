"""Close an exception only after the step that failed runs again and passes.

June's clear lets the work continue. The row then holds a pending ``recheck``. The guard
sees some steps pass by itself: a healthy cycle, a free train slot, a live launch, and the
merge of the work. For a check, the runner gives a ``rechecked`` event that names the step,
the head, and a new run. A closed issue and a body edit prove nothing, and a merge never
proves a check.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from scripts.factory.dispatch_kinds import (
    DROPPED,
    FROM_PICK,
    SELF_RUN,
    is_bounded,
    is_pending,
    is_unsettled,
    recheck_of,
)
from scripts.factory.dispatch_owed import fail_check, has_unproved_merge, latest, reopen, unmet
from scripts.factory.dispatch_rules import (
    DISPOSITIONS,
    InputError,
    Row,
    is_count,
    read_moment,
    read_section,
    read_text,
)
from scripts.factory.dispatch_state import DispatchState

if TYPE_CHECKING:
    from datetime import datetime

_SHA = re.compile(r"[0-9a-f]{40}")
_RECEIPT = frozenset({"kind", "id", "step", "head", "run", "at", "result"})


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
        at = event.get("at")
        since = at or self.stamp
        read_moment(since, "clear 'at'")
        row = self._exception(event)
        if row is None:
            return
        drops = disposition == "close" and event.get("reason") in DROPPED and is_bounded(row)
        if row["exited_at"] is not None and not (drops and recheck_of(row)["result"] == "pending"):
            given = recheck_of(row).get("relaunch_at")
            if given and disposition != "relaunch" and at and _is_after(at, given):
                row["recheck"]["relaunch_at"] = None
            return
        # The runner reads each clear again, and each clear counts once. A clear from before
        # the last failed recheck does not cover that failure.
        covered = [t for t in (row.get("reopened_at"), recheck_of(row).get("clear_at")) if t]
        if covered and not (at and _is_after(at, latest(*covered))):
            self.decisions.append({"exception": row["id"], "action": "old clear"})
            return
        if self._is_spent(row) and disposition in {"relaunch", "rewrite"}:
            failed = recheck_of(row)["failed"]
            refused = recheck_of(row).get("refused_at")
            if refused is None or _is_after(since, refused):
                # June must hear once that this clear changed nothing.
                row["recheck"]["refused_at"] = since
                row["last_reported_at"] = None
            self.decisions.append(
                {"exception": row["id"], "action": "clear refused", "failed_rechecks": failed}
            )
            return
        was_open = row["exited_at"] is None
        self._close(row, by, str(disposition), evidence)
        row["recheck"].update(since=since, clear_at=since, dropped=drops)
        # A row with no rechecks left takes no relaunch, so there only a released label counts.
        lets = disposition == ("blocked_human" if self._is_spent(row) else "relaunch")
        row["recheck"]["relaunch_at"] = since if lets else None
        if was_open and row["issue"] is not None:
            # Only June gives an issue a new budget. A worker can edit or close an issue, so
            # neither act does. The launch mark of a live worker stays.
            self._bounds(row["issue"]).update(worker_attempts=0, failures={}, cleared_at=self.stamp)
            self._restart_clocks(row["issue"])

    def _is_spent(self, row: Row) -> bool:
        return bool(recheck_of(row)["failed"] >= self.limits["failed_rechecks"] and is_bounded(row))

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
        checks = (o for o in row["owed"] if (o["step"], o["kind"]) == (step, "check"))
        owed = next(checks, None)
        # A receipt can come while June still owns the row. It counts from June's clear.
        waits = row["exited_at"] is None or is_unsettled(row)
        if owed is None or not waits or not _is_new_run(owed, event):
            self.decisions.append({"exception": row["id"], "action": "not a recheck"})
        elif event["result"] == "passed":
            owed["passes"][head] = {"run": run, "at": event["at"]}
        else:
            # One red run fails each cleared row of the issue that owes this check.
            rows = self._rows_of(row["issue"])
            failed = [one for one in rows if _fails(one, step, event["at"])]
            # Late news is no failed recheck, but it still cancels each older pass.
            fail_check(rows, {"step": step, "pointer": run}, event["at"])
            for one in failed:
                self._fail_recheck(one, [f"the recheck failed on {head}", run])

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
        settled = bool(since and merged and since <= merged)
        if edited_at and since and edited_at > since:
            for row in abandoned:
                # An edit from before the row came to June is no new decision.
                came = row.get("abandoned_at") or row["entered_at"]
                came = latest(came, row.get("reopened_at") or came)
                used = edited_at <= read_moment(came, "exception time")
                if not (used or self._is_spent(row)):
                    self._close(row, "issue body edit", "rewrite", edited)
        elif (last.get("outcome") == "abandoned" or since) and not (
            settled or self._open_rows(issue) or self._cleared_after(issue, since)
        ):
            # An abandon from before this program has no exception row, and nobody owns it.
            # The same is true when the issue closed and opened again after the abandon.
            self._raise(issue, "abandoned", last.get("evidence"), FROM_PICK)

    def _fail_recheck(self, row: Row, evidence: list[str], *, counts: bool = True) -> None:
        """Give the exception back to June, who hears of it in this cycle."""
        row.pop("held_slot", None)
        reopen(row, evidence, self.stamp, counts=counts)
        self._decide(row["issue"], row["name"], exception=row["id"])

    def _settle_rechecks(self) -> None:
        """Compare each step that a row owes with the proof that the state holds."""
        for row in self.state["exceptions"]:
            if row["exited_at"] is not None and not is_unsettled(row):
                continue
            merged = self._note_merge(row)
            if row["exited_at"] is None and not self._free_train(row):
                continue
            recheck = row["recheck"]
            self._prove(row)
            left = unmet(row)
            if merged and has_unproved_merge(row):
                steps = ", ".join(str(owed["step"]) for owed in left if owed["kind"] == "check")
                head = row["merge"].get("head")
                self._fail_recheck(row, [f"the work merged on {head} with no pass of {steps}"])
                continue
            must = [owed for owed in left if owed["kind"] in SELF_RUN or not recheck.get("dropped")]
            recheck["result"] = "pending" if must else ("waived" if left else "passed")
            # A pass can move to a newer head until the work merges.
            checks = any(owed["kind"] == "check" for owed in row["owed"])
            recheck["settled"] = not left and ("merge" in row or not checks)

    def _note_merge(self, row: Row) -> bool:
        """Copy the newest merge of the work since the exception to its row.

        Returns:
            True when the row did not hold this merge yet.
        """
        rows: list[Row] = self.state["finished"]
        merges = [m for m in rows if _is_merge(m, row["issue"]) and m.get("finished_at")]
        if row["issue"] is None or not merges:
            return False
        last = max(merges, key=lambda merge: read_moment(merge["finished_at"], "merged"))
        old: Row = row.get("merge") or {}
        # A second `ended` event can name the head that the first one left out.
        repaired = bool(old and last.get("head") and not old.get("head"))
        newer = repaired or not old or _is_after(last["finished_at"], old["finished_at"])
        began = row.get("failed_at") or row["entered_at"]
        # A failure on the merged head is about that merge, also when it has no time.
        same = bool(last.get("head")) and last["head"] == row.get("head")
        if (_is_after(began, _seen_at(last)) and not same) or not newer:
            return False
        # A recheck compares the merged head, so a new merge that hides it proves nothing.
        known = last.get("head") or last.get("seen_at") != self.stamp or not is_bounded(row)
        InputError.unless(bool(known), "event ended needs the merged 'head' for an exception")
        keys = ("finished_at", "seen_at", "head")
        row["merge"] = {key: value for key, value in last.items() if key in keys}
        return True

    def _prove(self, row: Row) -> None:
        """Record the pass of each step that the guard sees by itself."""
        recheck = row["recheck"]
        worker = self._worker(row["issue"]) if row["issue"] is not None else None
        later = recheck["cycle"] != self.cycle
        for owed in unmet(row):
            kind = owed["kind"]
            if kind == "merge_train" and later and self._is_free(row):
                owed["proof"] = {"at": self.stamp}
            elif kind == "launch" and worker and _is_new_worker(worker, recheck):
                owed["proof"] = {"at": self.stamp, "thread_id": worker["thread_id"]}
            elif kind in {"launch", "work"} and _is_merged_after(row, owed["failed_at"]):
                owed["proof"] = dict(row["merge"])

    def _is_free(self, row: Row) -> bool:
        if row["issue"] is not None:
            return not self._holds_train(row["issue"])
        active = read_section(self.train, "active")
        return not active or is_count(active.get("issue"), 1)

    def _free_train(self, row: Row) -> bool:
        """Close a row that June cleared while the slot was held, when the slot is free.

        Returns:
            True when the row is closed. Any other failure of the train is new to June.
        """
        if not row.get("held_slot") or not self._is_free(row):
            return False
        cleared_in = row["recheck"]["cycle"]
        self._close(row, "free train slot", "close", self.stamp)
        row["recheck"]["cycle"] = cleared_in
        return True

    def _revive(self, issue: int) -> None:
        """Make the steps that June dropped due again, because the issue is a pick again."""
        for row in self._rows_of(issue):
            if recheck_of(row)["result"] == "waived":
                row["recheck"].update(result="pending", dropped=False)
            cleared = row.get("cleared") or {}
            released = cleared.get("disposition") == "blocked_human"
            closed = row["exited_at"] is not None and is_pending(row)
            if closed and self._is_spent(row) and not released:
                # A plain close of June lets a pass still come, but it starts no new worker.
                # A pick after a `blocked_human` clear comes only when the label is released.
                self._fail_recheck(row, ["no failed recheck is left"], counts=False)

    def _rechecks(self, issue: int) -> list[Row]:
        """List what the next worker of an issue must run again.

        Returns:
            The ID, the step, and the action of each step that has no pass.
        """
        return [
            {"id": row["id"], "step": owed["step"], "run": self.rechecks[owed["kind"]]}
            for row in self._rows_of(issue)
            if is_pending(row)
            for owed in unmet(row)
        ]

    def _owed_runs(self, issue: int) -> set[str]:
        """Find each failed run that a row holds, because a clear removes the failures.

        Returns:
            The run IDs. A replay of one of them is not a new failure.
        """
        rows = self._rows_of(issue)
        return {run for row in rows for owed in row["owed"] for run in owed["runs"]}

    def _last_merge(self, issue: int, event: Row) -> datetime | None:
        rows: list[Row] = self.state["finished"]
        if event.get("merged_at"):
            return read_moment(event["merged_at"], "pick 'merged_at'")
        # A late merge stamps an early entry, so the order of the list is not the order in time.
        times = [row.get("finished_at") for row in rows if _is_merge(row, issue)]
        return max((read_moment(time, "merged") for time in times if time), default=None)

    def _merged_for_good(self, issue: int, event: Row) -> bool:
        """Say whether a merge still settles the issue, and bound its returns.

        Returns:
            True when the issue merged and did not open again after that.
        """
        rows = [row for row in self.state["finished"] if _is_merge(row, issue)]
        # Nothing shows that the issue opened again after a merge with no time.
        unsure = not event.get("merged_at") and not all(row.get("finished_at") for row in rows)
        merged, opened = self._last_merge(issue, event), event.get("reopened_at")
        if unsure or merged is None:
            return unsure
        back = opened is not None and read_moment(opened, "pick 'reopened_at'") > merged
        if back:
            self._bound_returns(issue, event, merged)
        return not back

    def _bound_returns(self, issue: int, event: Row, merged: datetime) -> None:
        held = is_count(event.get("merges"), 1)
        InputError.unless(held, "a pick that opened again needs its 'merges'")
        known = sum(_is_merge(row, issue) for row in self.state["finished"])
        count = max(event["merges"], known)
        if (
            count >= self.limits["merges_per_issue"]
            and not self._open_rows(issue)
            and not self._may_return(issue, count, merged)
        ):
            evidence = f"the issue opened again after {count} merges"
            row = self._raise(issue, "attempt_cap", evidence, FROM_PICK)
            row["merges"] = count
            # A relaunch from before this cap was about something else.
            recheck_of(row)["relaunch_at"] = None

    def _may_return(self, issue: int, count: int, merged: datetime) -> bool:
        # Only June's relaunch of this cap lets the issue pass it, and only until it merges
        # again. No event sets 'merges', so a failed step of any name does not count.
        caps = [row for row in self._rows_of(issue) if row.get("merges") == count]
        given = [recheck_of(row).get("relaunch_at") for row in caps]
        return any(at and read_moment(at, "clear 'at'") > merged for at in given)


def _is_merge(row: Row, issue: int | None) -> bool:
    return (row.get("issue"), row.get("outcome")) == (issue, "merged")


def _is_after(at: str, other: str) -> bool:
    return read_moment(at, "exception time") > read_moment(other, "exception time")


def _is_merged_after(row: Row, at: str) -> bool:
    if "merge" not in row or not row["merge"].get("head"):
        return False
    return not _is_after(at, _seen_at(row["merge"]))


def _seen_at(merge: Row) -> str:
    # The news of a merge can come much later than the merge.
    return latest(merge["finished_at"], merge.get("seen_at") or merge["finished_at"])


def _is_new_run(owed: Row, event: Row) -> bool:
    """Say whether a run shows something that the row does not know yet.

    Returns:
        False for a known run, and for a pass from before the last failure or before a newer
        pass on the same head.
    """
    passes = owed["passes"]
    if event["run"] in {*owed["runs"], *(passed["run"] for passed in passes.values())}:
        return False
    older = [passed["at"] for head, passed in passes.items() if head == event["head"]]
    newer = [owed["failed_at"], *older]
    return event["result"] == "failed" or not any(_is_after(at, event["at"]) for at in newer)


def _fails(row: Row, step: str, at: str) -> bool:
    # A red run is the recheck of a row only after June cleared the row.
    owed = [o for o in row["owed"] if (o["step"], o["kind"]) == (step, "check")]
    cleared = row["exited_at"] is not None and is_unsettled(row)
    return bool(owed and cleared and not _is_late(row, owed[0], at))


def _is_late(row: Row, owed: Row, at: str) -> bool:
    # A red run from before June's clear, or before a newer pass, is not the recheck.
    cleared = recheck_of(row).get("since") or at
    newer = [cleared, *(passed["at"] for passed in owed["passes"].values())]
    return any(_is_after(other, at) for other in newer)


def _is_new_worker(worker: Row, recheck: Row) -> bool:
    marks = [worker.get("thread_id"), worker.get("launch_cycle")]
    return all(marks) and not set(marks) & set(recheck["launches"])
