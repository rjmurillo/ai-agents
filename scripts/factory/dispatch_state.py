"""Hold one dispatcher state and the moves that keep it whole.

``dispatch_guard.py`` turns the facts of a cycle into these moves. Each move that ends a
worker frees its slot, records why, and gives the issue a route in the same state.
"""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta

from scripts.factory.dispatch_kinds import is_pending, is_unsettled, kind_of, recheck_of
from scripts.factory.dispatch_owed import latest, owe, reopen, seed_owed
from scripts.factory.dispatch_rules import (
    FINISHED_FIELDS,
    OUTAGE,
    SPENT,
    STATE_SCHEMA,
    WORKER_FIELDS,
    Evidence,
    InputError,
    Json,
    Row,
    check_bounds,
    check_exceptions,
    check_routes,
    is_count,
    public_failure,
    read_issue,
    read_moment,
    read_rows,
    read_section,
)

#: The ``launch`` mark of an owner that the program knows already.
SEEN = "seen"


def forget_outage_failures(bounds: Row) -> None:
    """Remove what an outage caused from the failures of one issue."""
    rows = bounds["failures"].items()
    bounds["failures"] = {mark: row for mark, row in rows if row.get("outcome") not in OUTAGE}


#: Fields of a source that its finished entry does not repeat.
_NOT_FINISHED = frozenset({"kind", "issue", "outcome", "runs"})


def _note_slot(row: Row, source: Row) -> bool:
    """Mark a cleared row that only a held train slot opens again.

    Returns:
        True when this failure shows that a recheck failed. A held slot and a pick do not,
        and neither does the late news of a failure from before the clear.
    """
    if source.get("held_slot"):
        if row["exited_at"] is not None:
            row["held_slot"] = True
        return False
    row.pop("held_slot", None)
    if source.get("from_pick"):
        return False
    at, since = source.get("at"), recheck_of(row).get("since")
    return not (at and since and read_moment(at, "at") < read_moment(since, "since"))


def shows_new_work(read: Row, still: Row) -> bool:
    # A failed GitHub read gives null, so null is never new work.
    progress = read.get("progress")
    return progress is not None and progress != still["progress"]


class DispatchState:
    """The next dispatcher state while one set of facts applies to it."""

    def __init__(self, state: Row, facts: Row, config: Row) -> None:
        check_routes(config)
        held = state.get("schema", STATE_SCHEMA) == STATE_SCHEMA
        InputError.unless(held, f"the state is not {STATE_SCHEMA}")
        for key in ("active_workers", "finished"):
            # An empty list would hide lost data.
            InputError.unless(
                isinstance(state.get(key), list), f"the state needs a list in {key!r}"
            )
        self.facts = facts
        self.now = read_moment(facts.get("now", ""), "facts 'now'")
        self.cycle = str(facts.get("cycle") or "")
        InputError.unless(self.cycle, "facts 'cycle' needs the ID of this cycle")
        self.stamp = self.now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.limits: dict[str, int] = config["limits"]
        self.routes: dict[str, Row] = config["outcomes"]
        self.rechecks: dict[str, str] = config["rechecks"]
        self.state = copy.deepcopy(state)
        lists = ("active_workers", "finished", "exceptions")
        self.state.update({key: read_rows(self.state, key) for key in lists})
        for row in self.state["active_workers"]:
            read_issue(row, "a row of active_workers")
        check_exceptions(self.state["exceptions"])
        seed_owed(self.state["exceptions"])
        check_bounds(read_section(self.state, "issue_bounds"))
        self.train = read_section(self.state, "merge_train")
        read_section(self.train, "active")
        read_rows(self.train, "waiting")
        cycles = self.state["guard_cycles"] = dict(read_section(self.state, "guard_cycles"))
        if cycles.get("current") != self.cycle:
            cycles.update(before=cycles.get("current"), current=self.cycle)
        self.cycles: Row = cycles
        self.decisions: list[Row] = []
        self.ended_now: set[int] = set()
        self._seed_bounds()
        if self.state.get("mode") == "live":
            self._hide_errors()

    def _seed_bounds(self) -> None:
        # The first run counts the workers that ended, and trusts the workers that started,
        # before this program existed.
        if "issue_bounds" in self.state:
            return
        held = self.state.get("mode") != "live" or isinstance(self.facts.get("history"), list)
        InputError.unless(held, "the first run on a live state needs 'history', or [] for none")
        self.state["issue_bounds"] = {}
        ended: list[Row] = list(self.state["finished"])
        for row in read_rows(self.facts, "history"):
            # An interrupted move to the archive leaves copies of an entry.
            if row not in ended:
                ended.append(row)
        for row in ended:
            if row.get("outcome") in SPENT:
                self._bounds(read_issue(row, "a row of finished"))["worker_attempts"] += 1
        for row in self._launched():
            self._bounds(row["issue"]).update(launch=SEEN)

    def _hide_errors(self) -> None:
        """Remove the error text from ``failures``, because the live record is public."""
        rows = self.state.get("failures") or []
        InputError.unless(isinstance(rows, list), "failures is not a list")
        if rows:
            self.state["failures"] = [public_failure(row) for row in rows]

    def _launched(self) -> list[Row]:
        pending = self.state.get("pending_launch")
        if not pending:
            return list(self.state["active_workers"])
        InputError.unless(isinstance(pending, dict), "pending_launch is not an object")
        read_issue(pending, "pending_launch")
        return [*self.state["active_workers"], pending]

    def _bounds(self, issue: int) -> Row:
        row: Row = self.state["issue_bounds"].setdefault(
            str(issue), {"worker_attempts": 0, "failures": {}}
        )
        return row

    def _tick(self, counter: Row) -> int:
        """Count this cycle once, however many times the runner calls the program in it.

        Returns:
            The number of cycles that the counter holds now.
        """
        if counter.get("cycle") != self.cycle:
            counter["cycle"] = self.cycle
            counter.setdefault("cycles", 0)
            counter["cycles"] += 1
        return int(counter["cycles"])

    def _worker(self, issue: int) -> Row | None:
        workers: list[Row] = self.state["active_workers"]
        return next((row for row in workers if row["issue"] == issue), None)

    def _is_current(self, issue: int, thread: str | None) -> bool:
        # A thread can be the worker that owns the issue now, or an earlier one.
        owner = (self._worker(issue) or {}).get("thread_id")
        if not owner and thread and self._ended_entry(issue, thread):
            return False
        return not owner or not thread or owner == thread

    def _ended_entry(self, issue: int, thread: str | None) -> Row | None:
        rows: list[Row] = self.state["finished"]
        same = [row for row in rows if (row.get("issue"), row.get("thread_id")) == (issue, thread)]
        return same[-1] if same else None

    def _holds_train(self, issue: int) -> bool:
        return read_section(self.train, "active").get("issue") == issue

    def _release_train(self, issue: int, thread: str) -> None:
        """Free the active train slot when it names the merged thread."""
        active = read_section(self.train, "active")
        if (active.get("issue"), active.get("thread_id")) == (issue, thread):
            self.train["active"] = None

    def _watch_train(self) -> None:
        """Tell June about an active train slot with no live worker, because it stops the train."""
        active = read_section(self.train, "active")
        if not active:
            return
        issue = active["issue"] if is_count(active.get("issue"), 1) else None
        live = issue is not None and self._worker(issue) is not None
        if issue is None or not (live and self._is_current(issue, active.get("thread_id"))):
            self._raise_train(issue, "the train slot names no live worker", {"held_slot": True})

    def _raise_train(self, issue: int | None, evidence: str, source: Row) -> None:
        """Open the exception of the train slot with the failed step that last stuck its holder.

        The step of the row is its key, so the failed step has its own field. A source
        with no ``step`` key keeps the name that the row has, and a null step clears it. A
        failure below its bound does not reach this row. The row still owes each step.
        """
        slot: Row = {"step": "merge_train", "slot": True}
        kept = {"pointer", "head", "at", "held_slot"}
        slot |= {key: value for key, value in source.items() if key in kept}
        row = self._raise(issue, "unknown", evidence, slot)
        if "step" in source:
            owe(row, source["step"], kind_of("unknown", source), source, self._at(source))
        row["failed_step"] = source.get("step", row.get("failed_step"))
        if row["failed_step"]:
            row["evidence"] = f"{evidence}, last stuck on failed step: {row['failed_step']}"

    def _waits_for_train(self, issue: int) -> bool:
        waiting = any(row.get("issue") == issue for row in read_rows(self.train, "waiting"))
        return waiting and not self._holds_train(issue)

    def _rows_of(self, issue: int) -> list[Row]:
        rows: list[Row] = self.state["exceptions"]
        return [row for row in rows if row["issue"] == issue]

    def _open_rows(self, issue: int) -> list[Row]:
        return [row for row in self._rows_of(issue) if row["exited_at"] is None]

    def _cleared_after(self, issue: int, since: datetime | None) -> bool:
        # A clear counts only when June gave it after the last abandon of the issue.
        cleared = self._bounds(issue).get("cleared_at")
        since = since or datetime.min.replace(tzinfo=UTC)
        return bool(cleared and read_moment(cleared, "bounds 'cleared_at'") > since)

    def _decide(self, issue: int | None, outcome: str, **more: Json) -> None:
        route = self.routes[outcome]
        self.decisions.append(
            {"issue": issue, "outcome": outcome, "route": route["route"], "to": route["to"], **more}
        )

    def _raise(self, issue: int | None, name: str, evidence: Evidence, source: Row) -> Row:
        """Open an exception, or count it again when the same one is already open.

        Returns:
            The open row.
        """
        step = source.get("step")
        key = (issue, name, step)
        rows: list[Row] = self.state["exceptions"]
        same = [row for row in rows if (row["issue"], row["name"], row["step"]) == key]
        kind = kind_of(name, source)
        if same and (
            same[-1]["exited_at"] is None or is_unsettled(same[-1]) or self._flaps(same[-1])
        ):
            row = same[-1]
            counts = _note_slot(row, source)
            owe(row, step, kind, source, self._at(source))
            reopen(row, evidence, self.stamp, counts=counts)
            self._tick(row["seen"])
            self._decide(issue, name, exception=row["id"])
            return row
        label = f"{name}:{issue if issue is not None else source.get('step')}:{self.stamp}"
        taken = sum(str(row["id"]).startswith(label) for row in rows)
        row = {
            "id": f"{label}:{taken}" if taken else label,
            "issue": issue,
            "name": name,
            "entered_at": self.stamp,
            "failed_at": self._at(source),
            "exited_at": None,
            "pointer": source.get("pointer"),
            "step": source.get("step"),
            "head": source.get("head"),
            "evidence": evidence,
            "seen": {"cycle": self.cycle, "cycles": 1},
            "last_reported_at": None,
            "cleared": None,
        }
        owe(row, step, kind, source, self._at(source))
        rows.append(row)
        self._decide(issue, name, exception=row["id"])
        return row

    def _at(self, source: Row) -> str:
        return str(source.get("at") or self.stamp)

    def _flaps(self, row: Row) -> bool:
        # A failed cycle that comes back within a day opens its row again.
        closed = self.now - read_moment(row["exited_at"], "exception 'exited_at'")
        return row["name"] == "cycle_failed" and closed < timedelta(
            hours=self.limits["report_hours"]
        )

    def _close(self, row: Row, by: str, disposition: str, evidence: Evidence) -> None:
        """Take a row from June. Each step that failed still has to pass."""
        live = [worker for worker in self._launched() if worker["issue"] == row["issue"]]
        live.append(row.get("pending_launch") or {})
        row["recheck"] = {
            **recheck_of(row),
            "result": "pending",
            # A launch passes only with a worker that is not one of these.
            "launches": [w[k] for w in live for k in ("thread_id", "launch_cycle") if w.get(k)],
            "since": self.stamp,
            "cycle": self.cycle,
        }
        row["exited_at"] = self.stamp
        row["cleared"] = {"by": by, "disposition": disposition, "evidence": evidence}

    def _finish(self, issue: int, outcome: str, reason: str, source: Row) -> bool:
        """Move a worker to ``finished``, which frees its slot in this same state.

        Returns:
            False when the issue has no active worker, so a replayed fact changes nothing.
        """
        worker = self._worker(issue)
        if worker is None:
            self.decisions.append({"issue": issue, "outcome": reason, "action": "ignored"})
            return False
        self._record(worker, outcome, reason, source)
        self._forget_launch(issue)
        if "waiting" in self.train:
            waiting = read_rows(self.train, "waiting")
            self.train["waiting"] = [row for row in waiting if row.get("issue") != issue]
        self.ended_now.add(issue)
        return True

    def _record(self, worker: Row, outcome: str, reason: str, source: Row) -> None:
        entry: Row = {"issue": worker["issue"], "outcome": outcome, "finished_at": self.stamp}
        if outcome == "merged":
            entry["seen_at"] = self.stamp
        entry.update({k: worker[k] for k in WORKER_FIELDS if worker.get(k)})
        entry.update({k: v for k, v in source.items() if k not in _NOT_FINISHED})
        if reason != outcome:
            entry["reason"] = reason
        if outcome == "abandoned":
            entry.setdefault("abandoned_at", entry["finished_at"])
        workers = self.state["active_workers"]
        self.state["active_workers"] = [row for row in workers if row is not worker]
        self.state["finished"].append(entry)

    def _forget_launch(self, issue: int) -> None:
        for key in ("launch", "live"):
            self._bounds(issue).pop(key, None)

    def _hold_launch(self, issue: int) -> None:
        """Move a launch with no known result to its exception, so the queue can move on."""
        pending = self.state.get("pending_launch")
        if pending and pending.get("issue") == issue:
            self._open_rows(issue)[-1]["pending_launch"] = pending
            self.state["pending_launch"] = None
            self._forget_launch(issue)

    def _holds_grant(self, issue: int, reason: str, source: Row) -> bool:
        """Keep the slot of a worker whose merge grant can still act, and tell June.

        Returns:
            True when the worker keeps its slot.
        """
        held = self._holds_train(issue)
        if held:
            self._raise_train(issue, f"{reason} while the worker holds the train", source)
        return held

    def _stall(self, issue: int, reason: str, source: Row) -> None:
        """End an attempt as stalled and send the issue to its route, or to June at the cap."""
        if self._holds_grant(issue, reason, source):
            return
        if not self._finish(issue, "stalled", reason, source):
            return
        bounds = self._bounds(issue)
        bounds["worker_attempts"] += 1
        evidence = source.get("evidence")
        if self.routes[reason]["route"] == "exception":
            self._raise(issue, reason, evidence, source)
        elif bounds["worker_attempts"] >= self.limits["worker_attempts_per_issue"]:
            self._raise(issue, "attempt_cap", evidence, source)
        else:
            self._decide(issue, reason, worker_attempts=bounds["worker_attempts"])

    def _merge_late(self, issue: int, entry: Row, source: Row) -> None:
        """Record a merge from a worker that this program ended before its PR merged."""
        entry.pop("reason", None)
        entry.pop("abandoned_at", None)
        fields = {k: v for k, v in source.items() if k in FINISHED_FIELDS and v}
        # The merge can be older than the exception that its late news settles.
        entry.update({"finished_at": self.stamp, **fields, "outcome": "merged"})
        entry["seen_at"] = self.stamp
        self._bounds(issue).update(worker_attempts=0, failures={})
        self._decide(issue, "merged")

    def _reads(self) -> dict[int, Row]:
        rows = read_rows(self.facts, "workers")
        return {read_issue(row, "a row of workers"): row for row in rows}

    def _forget_before_new_work(self) -> None:
        """Remove the old provider failures of each worker that has new work on GitHub.

        New work shows that runs start. This goes before the failures of this cycle, so an
        old outage and one new failure do not end a worker that made progress.
        """
        for issue, read in self._reads().items():
            still = (self._worker(issue) or {}).get("stillness")
            if still and shows_new_work(read, still):
                forget_outage_failures(self._bounds(issue))

    def _restart_clocks(self, issue: int) -> None:
        """Give the live worker of a cleared issue its whole bound again."""
        worker = self._worker(issue)
        if worker is None:
            return
        worker.pop("silence", None)
        if "stillness" in worker:
            worker["stillness"] = {"progress": worker["stillness"]["progress"]}

    def _stopped_early(self, events: list[Row]) -> bool:
        # A cycle that failed before it could read the workers picks nothing.
        failed = any(
            row["name"] == "cycle_failed" and row["seen"]["cycle"] == self.cycle
            for row in self.state["exceptions"]
        )
        return failed and not any(event["kind"] == "pick" for event in events)

    def _close_recovered_cycles(self) -> None:
        """Close the failed cycles after one whole cycle in which nothing failed."""
        rows = [
            row
            for row in self.state["exceptions"]
            if row["name"] == "cycle_failed" and (row["exited_at"] is None or is_pending(row))
        ]
        recent = (self.cycles["current"], self.cycles["before"])
        if not any(row["seen"]["cycle"] in recent for row in rows):
            for row in rows:
                if row["exited_at"] is None:
                    self._close(row, "next healthy cycle", "close", self.stamp)
                proof = {"proof": {"at": self.stamp}}
                row["owed"] = [{**owed, **proof} for owed in row["owed"]]
                row["recheck"].update(result="passed", settled=True)

    def _is_old(self, row: Row) -> bool:
        at = latest(*(row[key] for key in ("exited_at", "kept_at") if key in row))
        keep = timedelta(days=self.limits["closed_exception_days"])
        return self.now - read_moment(at, "exception 'exited_at'") >= keep

    def _prune(self) -> None:
        for row in self.state["exceptions"]:
            # A pass is for one head, so its days start when the last worker is gone.
            if row["issue"] is not None and self._worker(row["issue"]) and is_unsettled(row):
                row["kept_at"] = self.stamp
        self.state["exceptions"] = [
            row
            for row in self.state["exceptions"]
            if row["exited_at"] is None or is_pending(row) or not self._is_old(row)
        ]
        self.state["issue_bounds"] = {
            issue: row
            for issue, row in self.state["issue_bounds"].items()
            if row["worker_attempts"]
            or row["failures"]
            or set(row) - {"worker_attempts", "failures"}
        }

    def _reports(self) -> list[Row]:
        # June did not see these exceptions yet, or did not see an open one for a day. A
        # recheck that nobody runs comes back to June too, so it never waits in silence.
        wait = timedelta(hours=self.limits["report_hours"])
        slow = timedelta(days=self.limits["pending_recheck_days"])
        due = [
            row
            for row in self.state["exceptions"]
            if row["last_reported_at"] is None
            or (
                (row["exited_at"] is None or is_pending(row))
                and self.now - read_moment(row["last_reported_at"], "last report")
                >= (slow if is_pending(row) else wait)
            )
        ]
        keys = ("id", "issue", "name", "entered_at", "exited_at", "seen", "evidence")
        return [{**{key: row[key] for key in keys}, "recheck": row.get("recheck")} for row in due]
