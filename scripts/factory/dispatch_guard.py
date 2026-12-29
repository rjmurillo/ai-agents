"""Route each factory worker outcome and bound the attempts of each issue.

The dispatcher is a model that follows ``dispatcher.md``. It reports facts to this
program. The program decides where the work goes and writes the next dispatcher state, so
a cap or a route never depends on the judgment of a worker or of the runner.

``routes.json`` next to ``dispatcher.md`` holds the limits and one route for each
outcome. The program adds these fields to the state (README, "State contract"):

- ``issue_bounds``: for each issue, the workers that ended without a merge and the IDs of
  each failure signature. A new cycle does not restart them.
- ``exceptions``: work that has no automatic route. June owns each open row.
- ``guard_cycles``: this cycle and the one before it, and the last cycle that read every
  active worker.
- ``silence`` and ``stillness`` on a worker, and ``reason`` on a new finished entry.

The clocks count healthy cycles, not hours, so an outage or a paused schedule never ends
a worker.

The ledger is public, so a failure is stored as a hash of its error text, never the text.

The file needs only the standard library, so a host can run it with no install::

    python3 scripts/factory/dispatch_guard.py --state S --facts F --out O

Exit codes: 0 decided (a refused pick is a normal decision), 2 the state, the facts, or
the config is not valid, 3 a file cannot be read or written.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_IO = 3

Row = dict[str, Any]

DEFAULT_ROUTES = (
    Path(__file__).resolve().parents[2] / ".project-toolkit/factory/dispatcher/routes.json"
)
ROUTES_SCHEMA = "factory-dispatch-routes/v1"
STATE_SCHEMA = "factory-dispatcher-state/v1"
ROUTES = frozenset({"done", "retry", "fresh_worker", "takeover", "exception"})
LIMITS = (
    "worker_attempts_per_issue",
    "same_failure",
    "runs_without_handoff",
    "cycles_without_progress",
    "unreadable_cycles",
    "all_unreadable_cycles",
    "report_hours",
    "closed_exception_days",
)
#: How a runner may say that an attempt ended. Any other word goes to the exception state.
ENDED = ("merged", "abandoned", "stalled")
#: How a runner may say that one run failed.
FAILED = ("failed", "never_started", "provider_failure", "launch_rejected", "launch_unresolved")
#: Failures with no cause in their text, so any two of them on one step are the same failure.
NO_CAUSE = ("never_started", "launch_rejected", "launch_unresolved")
#: Failures that an outage causes, so an outage removes them from the counts.
OUTAGE = ("never_started", "provider_failure")
#: Outcomes that only this program gives.
DERIVED = (
    "same_failure",
    "unreadable",
    "unreadable_open_pr",
    "no_handoff",
    "attempt_cap",
    "repeat_failure",
    "unguarded_launch",
    "cycle_failed",
    "unknown",
)
OUTCOMES = frozenset(ENDED + FAILED + DERIVED)
DISPOSITIONS = ("relaunch", "rewrite", "close", "blocked_human")
#: What an ``ended`` event may add to the finished entry, because the ledger is public.
FINISHED_FIELDS = frozenset(
    {"abandoned_at", "attempt_receipt", "evidence", "finished_at", "head", "pointer", "pr", "step"}
)
EXCEPTION_FIELDS = frozenset(
    {
        "id",
        "issue",
        "name",
        "entered_at",
        "exited_at",
        "pointer",
        "step",
        "head",
        "evidence",
        "seen",
        "last_reported_at",
        "cleared",
    }
)
#: The order in which one set of facts applies. A pick comes last, so it sees every result.
EVENT_ORDER = ("reported", "clear", "ended", "failure", "cycle_failed", "issue_closed", "pick")

_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
# Values that change on each try: IDs, dates, clock times, durations, try counts, long numbers.
_VOLATILE = re.compile(
    r"""\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b
      | \b\d{4}-\d{2}-\d{2}(?:[t ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:z|[+-]\d{2}:?\d{2})?)?
      | \b\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:\s*[ap]m)?\b
      | \b(?:attempt|try|retry)\s*\#?\d+(?:\s*(?:/|of)\s*\d+)?
      | \b\d+(?:\.\d+)?\s*(?:ms|milliseconds?|s|secs?|seconds?|m|mins?|minutes?|h|hrs?|hours?)\b
      | \b(?=[0-9a-f]*\d)[0-9a-f]{7,64}\b
      | \b\d{4,}\b""",
    re.VERBOSE,
)


class InputError(ValueError):
    """The state, the facts, or the config breaks its contract. The message names the part."""


def signature(error: str, *scope: str) -> str:
    """Give two failures the same name when only volatile values differ.

    Returns:
        A short hash of the scope, such as a step, and of the error text without its
        volatile values.
    """
    parts = [" ".join(_VOLATILE.sub("#", part.lower()).split()) for part in (*scope, error)]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:12]


def _known(outcome: object) -> str:
    """Give a known outcome as it is and any other word as a hash, for the public ledger."""
    return str(outcome) if outcome in ENDED + FAILED else signature(str(outcome))


def _moment(value: object, name: str) -> datetime:
    if not isinstance(value, str):
        raise InputError(f"{name} needs a UTC time, not {value!r}")
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise InputError(f"{name} needs a UTC time, not {value!r}") from exc
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _rows(owner: Row, key: str) -> list[Row]:
    value = owner.get(key)
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise InputError(f"{key} is not a list of objects")
    return value


def _issue(row: Row, name: str) -> int:
    value = row.get("issue")
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise InputError(f"{name} needs a positive number in 'issue', not {value!r}")
    return value


def _text(row: Row, key: str, name: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{name} needs text in {key!r}")
    return value


def _section(owner: Row, key: str) -> Row:
    value = owner.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise InputError(f"{key} is not an object")
    return value


def _check_exceptions(rows: list[Row]) -> None:
    for row in rows:
        lost = EXCEPTION_FIELDS - set(row)
        if lost or not isinstance(row["seen"], dict) or "cycle" not in row["seen"]:
            raise InputError(f"exception {row.get('id')!r} is not complete: {sorted(lost)}")
    if len({str(row["id"]) for row in rows}) != len(rows):
        raise InputError("two exceptions have the same id")


def _check_bounds(bounds: Row) -> None:
    for issue, row in bounds.items():
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("worker_attempts"), int)
            or not isinstance(row.get("failures"), dict)
            or not all(isinstance(f, dict) and "runs" in f for f in row["failures"].values())
        ):
            raise InputError(f"issue_bounds of {issue} is not complete")


def check_routes(config: Row) -> None:
    """Check that the config bounds every loop and routes every outcome.

    Raises:
        InputError: a limit or an outcome has no usable value.
    """
    if config.get("schema") != ROUTES_SCHEMA:
        raise InputError(f"the routes config is not {ROUTES_SCHEMA}")
    limits, outcomes = config.get("limits"), config.get("outcomes")
    if not isinstance(limits, dict) or not isinstance(outcomes, dict):
        raise InputError("the routes config needs 'limits' and 'outcomes'")
    for name in LIMITS:
        value = limits.get(name)
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise InputError(f"limit {name} needs a whole number above 0, not {value!r}")
    if set(outcomes) != OUTCOMES:
        raise InputError(f"these outcomes differ: {sorted(set(outcomes) ^ OUTCOMES)}")
    for name, row in outcomes.items():
        if not isinstance(row, dict) or row.get("route") not in ROUTES or not row.get("to"):
            raise InputError(f"outcome {name} needs a 'to' and a route from {sorted(ROUTES)}")


class Guard:
    """One application of a set of facts to one dispatcher state."""

    def __init__(self, state: Row, facts: Row, config: Row) -> None:
        check_routes(config)
        if state.get("schema", STATE_SCHEMA) != STATE_SCHEMA:
            raise InputError(f"the state is not {STATE_SCHEMA}")
        if not isinstance(state.get("active_workers"), list):
            raise InputError("the state needs a list in 'active_workers'")
        self.facts = facts
        self.now = _moment(facts.get("now"), "facts 'now'")
        self.cycle = str(facts.get("cycle") or "")
        if not self.cycle:
            raise InputError("facts 'cycle' needs the ID of this cycle")
        self.stamp = self.now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.limits: dict[str, int] = config["limits"]
        self.routes: dict[str, Row] = config["outcomes"]
        self.state = copy.deepcopy(state)
        for key in ("active_workers", "finished", "exceptions"):
            self.state[key] = _rows(self.state, key)
        for row in self.state["active_workers"]:
            _issue(row, "a row of active_workers")
        _check_exceptions(self.state["exceptions"])
        _check_bounds(_section(self.state, "issue_bounds"))
        self.train = _section(self.state, "merge_train")
        _section(self.train, "active")
        _rows(self.train, "waiting")
        cycles = self.state["guard_cycles"] = dict(_section(self.state, "guard_cycles"))
        if cycles.get("current") != self.cycle:
            cycles.update(before=cycles.get("current"), current=self.cycle)
        self.cycles: Row = cycles
        self.decisions: list[Row] = []
        self.ended_now: set[int] = set()
        self._seed_bounds()

    def _seed_bounds(self) -> None:
        # The first run counts the workers that ended, and trusts the workers that started,
        # before this program existed.
        if "issue_bounds" not in self.state:
            self.state["issue_bounds"] = {}
            for row in self.state["finished"]:
                if row.get("outcome") in ("stalled", "abandoned"):
                    self._bounds(_issue(row, "a row of finished"))["worker_attempts"] += 1
            for row in self._launched():
                self._bounds(row["issue"])["launch"] = "before the guard"

    def _launched(self) -> list[Row]:
        pending = self.state.get("pending_launch")
        if not pending:
            return list(self.state["active_workers"])
        if not isinstance(pending, dict):
            raise InputError("pending_launch is not an object")
        _issue(pending, "pending_launch")
        return [*self.state["active_workers"], pending]

    def _bounds(self, issue: int) -> Row:
        row: Row = self.state["issue_bounds"].setdefault(
            str(issue), {"worker_attempts": 0, "failures": {}}
        )
        return row

    def _tick(self, counter: Row) -> int:
        """Count this cycle once, however many times the runner calls the program in it."""
        if counter.get("cycle") != self.cycle:
            counter["cycle"] = self.cycle
            counter["cycles"] = counter.get("cycles", 0) + 1
        return int(counter["cycles"])

    def _worker(self, issue: int) -> Row | None:
        workers: list[Row] = self.state["active_workers"]
        return next((row for row in workers if row["issue"] == issue), None)

    def _holds_train(self, issue: int) -> bool:
        return _section(self.train, "active").get("issue") == issue

    def _waits_for_train(self, issue: int) -> bool:
        waiting = any(row.get("issue") == issue for row in _rows(self.train, "waiting"))
        return waiting and not self._holds_train(issue)

    def _open_rows(self, issue: int) -> list[Row]:
        rows: list[Row] = self.state["exceptions"]
        return [row for row in rows if row["exited_at"] is None and row["issue"] == issue]

    def _decide(self, issue: int | None, outcome: str, **more: object) -> None:
        route = self.routes[outcome]
        self.decisions.append(
            {"issue": issue, "outcome": outcome, "route": route["route"], "to": route["to"], **more}
        )

    def _raise(self, issue: int | None, name: str, evidence: object, source: Row) -> None:
        """Open an exception, or count it again when the same one is already open."""
        key = (issue, name, source.get("step"))
        rows: list[Row] = self.state["exceptions"]
        same = [row for row in rows if (row["issue"], row["name"], row["step"]) == key]
        if same and (same[-1]["exited_at"] is None or self._flaps(same[-1])):
            row = same[-1]
            row.update(evidence=evidence, exited_at=None, cleared=None)
            self._tick(row["seen"])
            self._decide(issue, name, exception=row["id"])
            return
        label = f"{name}:{issue if issue is not None else source.get('step')}:{self.stamp}"
        taken = sum(str(row["id"]).startswith(label) for row in rows)
        row = {
            "id": f"{label}:{taken}" if taken else label,
            "issue": issue,
            "name": name,
            "entered_at": self.stamp,
            "exited_at": None,
            "pointer": source.get("pointer"),
            "step": source.get("step"),
            "head": source.get("head"),
            "evidence": evidence,
            "seen": {"cycle": self.cycle, "cycles": 1},
            "last_reported_at": None,
            "cleared": None,
        }
        rows.append(row)
        self._decide(issue, name, exception=row["id"])

    def _flaps(self, row: Row) -> bool:
        """Tell if a failed cycle comes back within a day, which reopens its row."""
        closed = self.now - _moment(row["exited_at"], "exception 'exited_at'")
        return row["name"] == "cycle_failed" and closed < timedelta(
            hours=self.limits["report_hours"]
        )

    def _close(self, row: Row, by: str, disposition: str, evidence: object) -> None:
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
            waiting = _rows(self.train, "waiting")
            self.train["waiting"] = [row for row in waiting if row.get("issue") != issue]
        self.ended_now.add(issue)
        return True

    def _record(self, worker: Row, outcome: str, reason: str, source: Row) -> None:
        entry: Row = {"issue": worker["issue"], "outcome": outcome, "finished_at": self.stamp}
        entry.update({k: worker[k] for k in ("thread_id", "pr", "attempts") if worker.get(k)})
        entry.update({k: v for k, v in source.items() if k not in ("kind", "issue", "outcome")})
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

    def _holds_grant(self, issue: int, reason: str, source: Row) -> bool:
        """Keep the slot of a worker whose merge grant can still act, and tell June."""
        if self._holds_train(issue):
            self._raise(issue, "unknown", f"{reason} while the worker holds the train", source)
            return True
        return False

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

    def _on_reported(self, event: Row) -> None:
        at = event.get("at") or self.stamp
        _moment(at, "reported 'at'")
        row = self._exception(event)
        if row is not None:
            row["last_reported_at"] = at

    def _exception(self, event: Row) -> Row | None:
        wanted = _text(event, "id", f"event {event['kind']}")
        rows: list[Row] = self.state["exceptions"]
        found = next((row for row in rows if row["id"] == wanted), None)
        if found is None:
            # An old message can name a row that expired, so it must not stop the cycle.
            self.decisions.append({"exception": wanted, "action": "no such exception"})
        return found

    def _on_clear(self, event: Row) -> None:
        by, evidence = _text(event, "by", "event clear"), _text(event, "evidence", "event clear")
        if event.get("disposition") not in DISPOSITIONS:
            raise InputError(f"event clear needs a disposition from {DISPOSITIONS}")
        row = self._exception(event)
        if row is None or row["exited_at"] is not None:
            return
        self._close(row, by, event["disposition"], evidence)
        if row["issue"] is not None:
            # Only June gives an issue a new budget. A worker can edit or close an issue, so
            # neither act does. The launch mark of a live worker stays.
            self._bounds(row["issue"]).update(worker_attempts=0, failures={}, cleared_at=self.stamp)

    def _on_ended(self, event: Row) -> None:
        issue, outcome = _issue(event, "event ended"), event.get("outcome")
        thread = _text(event, "thread_id", "event ended")
        extra = set(event) - FINISHED_FIELDS - {"kind", "issue", "outcome", "thread_id"}
        if extra:
            raise InputError(
                f"event ended has fields that no finished entry holds: {sorted(extra)}"
            )
        source = {key: value for key, value in event.items() if value is not None}
        source.setdefault("evidence", [])
        for key in ("finished_at", "abandoned_at"):
            if key in source:
                _moment(source[key], f"ended {key!r}")
        if not self._is_current(issue, thread):
            earlier = self._ended_entry(issue, thread)
            if outcome == "merged" and earlier and earlier["outcome"] != "merged":
                self._merge_late(issue, earlier, source)
                return
            self.decisions.append({"issue": issue, "outcome": _known(outcome), "action": "ignored"})
            return
        if outcome == "merged":
            if self._finish(issue, "merged", "merged", source):
                self.state["issue_bounds"].pop(str(issue), None)
                self._decide(issue, "merged")
        elif outcome == "abandoned":
            if self._holds_grant(issue, "abandoned", source):
                return
            if self._finish(issue, "abandoned", "abandoned", source):
                self._bounds(issue)["worker_attempts"] += 1
                self._raise(issue, "abandoned", source["evidence"], source)
        elif outcome == "stalled":
            self._stall(issue, "stalled", source)
        else:
            self._stall(issue, "unknown", {**source, "reported_as": _known(outcome)})

    def _is_current(self, issue: int, thread: object) -> bool:
        """Tell if a thread is the worker that owns the issue now, not an earlier one."""
        owner = (self._worker(issue) or {}).get("thread_id")
        if not owner and thread and self._ended_entry(issue, thread):
            return False
        return not owner or not thread or owner == thread

    def _ended_entry(self, issue: int, thread: object) -> Row | None:
        rows: list[Row] = self.state["finished"]
        same = [row for row in rows if (row.get("issue"), row.get("thread_id")) == (issue, thread)]
        return same[-1] if same else None

    def _merge_late(self, issue: int, entry: Row, source: Row) -> None:
        """Record a merge from a worker that this program ended before its PR merged."""
        entry.pop("reason", None)
        entry.pop("abandoned_at", None)
        fields = {k: v for k, v in source.items() if k in FINISHED_FIELDS and v}
        entry.update({"finished_at": self.stamp, **fields, "outcome": "merged"})
        self._bounds(issue).update(worker_attempts=0, failures={})
        self._decide(issue, "merged")

    def _on_failure(self, event: Row) -> None:
        issue, run = _issue(event, "event failure"), _text(event, "id", "event failure")
        outcome, error = event.get("outcome"), _text(event, "error", "event failure")
        if outcome == "launch_unresolved":
            # A replay keeps its request ID, so the cycle tells two lost replies apart.
            run = f"{run} in cycle {self.cycle}"
        scope = (str(outcome), str(event.get("step")))
        mark = signature("" if outcome in NO_CAUSE else error, *scope)
        known = _known(outcome)
        if self.state.get("quota_outage"):
            self.decisions.append({"issue": issue, "outcome": known, "action": "quota_outage"})
            return
        failures: Row = self._bounds(issue)["failures"]
        if any(run in entry["runs"] for entry in failures.values()):
            self.decisions.append({"issue": issue, "outcome": known, "action": "ignored"})
            return
        runs = failures.setdefault(mark, {"outcome": known, "runs": []})["runs"]
        runs.append(run)
        source = {
            "pointer": event["id"],
            "step": event.get("step"),
            "head": event.get("head"),
            "evidence": [f"failure {mark} in {len(runs)} runs", *runs],
        }
        ended = issue in self.ended_now or not self._is_current(issue, event.get("thread_id"))
        if len(runs) >= self.limits["same_failure"] and not ended:
            if self._worker(issue) is None:
                self._raise(issue, "repeat_failure", source["evidence"], source)
                self._hold_launch(issue)
            else:
                self._stall(issue, "same_failure" if outcome in FAILED else "unknown", source)
        elif outcome not in FAILED:
            self._raise(issue, "unknown", source["evidence"], source)
        elif ended:
            self.decisions.append({"issue": issue, "outcome": known, "action": "counted"})
        else:
            self._decide(issue, str(outcome), signature=mark, count=len(runs))

    def _hold_launch(self, issue: int) -> None:
        """Move a launch with no known result to its exception, so the queue can move on."""
        pending = self.state.get("pending_launch")
        if pending and pending.get("issue") == issue:
            self._open_rows(issue)[-1]["pending_launch"] = pending
            self.state["pending_launch"] = None
            self._forget_launch(issue)

    def _on_cycle_failed(self, event: Row) -> None:
        name = _text(event, "source", "event cycle_failed")
        if not _SLUG.match(name):
            raise InputError(f"event cycle_failed needs a short lowercase source, not {name!r}")
        mark = signature(_text(event, "error", "event cycle_failed"))
        evidence = f"{name} failed, signature {mark}, last at {self.stamp}"
        self._raise(None, "cycle_failed", evidence, {**event, "step": f"cycle:{name}"})

    def _on_issue_closed(self, event: Row) -> None:
        issue = _issue(event, "event issue_closed")
        for row in self._open_rows(issue):
            self._close(row, "issue closed", "close", event.get("evidence"))

    def _on_pick(self, event: Row) -> None:
        issue = _issue(event, "event pick")
        edited, given = event.get("body_edited_at"), event.get("abandoned_at")
        edited_at = _moment(edited, "pick 'body_edited_at'") if edited else None
        abandoned = [row for row in self._open_rows(issue) if row["name"] == "abandoned"]
        last: Row = next(
            (r for r in reversed(self.state["finished"]) if r.get("issue") == issue), {}
        )
        if last.get("outcome") == "abandoned":
            given = last.get("abandoned_at")
        since = _moment(given, "pick 'abandoned_at'") if given else None
        if edited_at and since and edited_at > since:
            for row in abandoned:
                self._close(row, "issue body edit", "rewrite", edited)
        elif (last.get("outcome") == "abandoned" or since) and not (
            self._open_rows(issue) or self._cleared_after(issue, since)
        ):
            # An abandon from before this program has no exception row, and nobody owns it.
            # The same is true when the issue closed and opened again after the abandon.
            self._raise(issue, "abandoned", last.get("evidence"), {})
        bounds = self._bounds(issue)
        if bounds["worker_attempts"] >= self.limits["worker_attempts_per_issue"]:
            if not self._open_rows(issue):
                self._raise(issue, "attempt_cap", "the issue is at its attempt cap", {})
        blocked = [row["id"] for row in self._open_rows(issue)]
        owned = any(row["issue"] == issue for row in self._launched())
        owned = owned or self._holds_train(issue)
        frozen = self.state.get("quota_outage") or not self.facts["relay_ok"]
        launch = not blocked and not owned and not frozen
        if launch:
            bounds["launch"] = self.cycle
        elif not owned:
            bounds.pop("launch", None)
        self.decisions.append(
            {
                "issue": issue,
                "action": "launch" if launch else "refuse",
                "exceptions": blocked,
                "earlier_threads": [
                    row["thread_id"]
                    for row in self.state["finished"]
                    if row.get("issue") == issue and row.get("thread_id")
                ],
            }
        )

    def _cleared_after(self, issue: int, since: datetime | None) -> bool:
        """Tell if June cleared the issue after its last abandon, not after an earlier one."""
        cleared = self._bounds(issue).get("cleared_at")
        if not cleared:
            return False
        return since is None or _moment(cleared, "bounds 'cleared_at'") > since

    def _check_launches(self) -> None:
        """Find each launch and each end that did not go through this program."""
        self._end_extra_workers()
        live = {row["issue"]: row.get("thread_id") for row in self.state["active_workers"]}
        for key, bounds in list(self.state["issue_bounds"].items()):
            if "live" in bounds and bounds["live"] != live.get(int(key), "no worker"):
                self._forget_launch(int(key))
                bounds["worker_attempts"] += 1
                self.decisions.append(
                    {"issue": int(key), "action": "counted an end that the guard did not write"}
                )
        for row in self._launched():
            bounds = self._bounds(row["issue"])
            if "launch" not in bounds:
                bounds["launch"] = "not allowed"
                evidence = "the state holds a launch with no launch decision"
                self._raise(
                    row["issue"], "unguarded_launch", evidence, {"pointer": row.get("thread_id")}
                )
        for issue, thread in live.items():
            self._bounds(issue)["live"] = thread

    def _end_extra_workers(self) -> None:
        """Keep one worker for each issue, the one that this program knew first."""
        kept: dict[int, Row] = {}
        for row in self.state["active_workers"]:
            known = self._bounds(row["issue"]).get("live")
            if row["issue"] not in kept or (known and row.get("thread_id") == known):
                kept[row["issue"]] = row
        for row in list(self.state["active_workers"]):
            issue, thread = row["issue"], row.get("thread_id")
            if row is kept[issue]:
                continue
            source: Row = {
                "evidence": [f"thread {thread} is a second worker for the issue"],
                "pointer": thread,
            }
            self._record(row, "stalled", "unguarded_launch", source)
            self._bounds(issue)["worker_attempts"] += 1
            self._raise(issue, "unguarded_launch", source["evidence"], source)

    def _forget_outage_failures(self, issue: int | None = None) -> None:
        """Remove what an outage caused, for one issue or for all of them."""
        rows = self.state["issue_bounds"]
        for bounds in rows.values() if issue is None else [self._bounds(issue)]:
            bounds["failures"] = {
                mark: entry
                for mark, entry in bounds["failures"].items()
                if entry.get("outcome") not in OUTAGE
            }

    def _read_workers(self) -> None:
        reads = {_issue(row, "a row of workers"): row for row in _rows(self.facts, "workers")}
        workers = list(self.state["active_workers"])
        missing = [row["issue"] for row in workers if row["issue"] not in reads]
        if missing:
            raise InputError(f"'workers' has no row for active workers {missing}")
        self.cycles["workers_read"] = self.cycle
        if self.state.get("quota_outage"):
            return
        silent = [row for row in workers if reads[row["issue"]].get("readable") is not True]
        hidden = len(silent) > 1 and len(silent) == len(workers)
        if hidden:
            # One cause can hide every worker, so June hears now and the workers get longer.
            self._on_cycle_failed({"source": "t3_read", "error": "no worker thread was readable"})
        for worker in workers:
            read = reads[worker["issue"]]
            moved = self._note_progress(worker, read)
            if read.get("readable") is True:
                worker.pop("silence", None)
                self._read_stillness(worker, read)
            else:
                self._read_silence(worker, read, hidden=hidden, moved=moved)

    def _note_progress(self, worker: Row, read: Row) -> bool:
        """Restart the clock of a worker when GitHub shows new work from it."""
        still, progress = worker.get("stillness"), read.get("progress")
        if still is not None and progress in (None, still["progress"]):
            # A failed GitHub read gives null, so null is never new work.
            return False
        # The runs of a worker with no work on GitHub count from its first run. Null means
        # that the thread was unreadable, so the next good read sets the start.
        start = read.get("run_count") if progress else 0
        worker["stillness"] = {"progress": progress, "run": start}
        if still is None:
            return False
        # A worker that pushes has runs that start, so its old provider failures are over.
        self._forget_outage_failures(worker["issue"])
        return True

    def _read_silence(self, worker: Row, read: Row, *, hidden: bool, moved: bool) -> None:
        """Count an unreadable cycle, and end the worker at a bound.

        ``cycles`` counts all of them. ``alone`` leaves out the cycles that hid every
        worker, so the end of a shared cause does not end each worker that it hid.
        """
        issue = worker["issue"]
        if moved:
            worker.pop("silence", None)
        silence = worker.setdefault("silence", {"since": self.stamp, "alone": 0})
        if not hidden and silence.get("cycle") != self.cycle:
            silence["alone"] = silence.get("alone", 0) + 1
        cycles = self._tick(silence)
        if (
            silence["alone"] < self.limits["unreadable_cycles"]
            and cycles < self.limits["all_unreadable_cycles"]
        ):
            self.decisions.append({"issue": issue, "action": "wait", "unreadable_cycles": cycles})
            return
        thread = worker.get("thread_id")
        since = silence["since"]
        source: Row = {
            "evidence": [
                f"thread {thread} was unreadable in {cycles} cycles, {since} to {self.stamp}"
            ],
            "pointer": thread,
        }
        open_pr = read["open_pr"] if "open_pr" in read else worker.get("pr")
        if open_pr:
            source["pr"] = open_pr
        self._stall(issue, "unreadable_open_pr" if "pr" in source else "unreadable", source)

    def _read_stillness(self, worker: Row, read: Row) -> None:
        issue, runs = worker["issue"], read.get("run_count")
        if isinstance(runs, bool) or not isinstance(runs, int) or runs < 0:
            raise InputError(f"the read of worker {issue} needs a whole number in 'run_count'")
        if self._waits_for_train(issue):
            worker.pop("stillness")
            return
        still = worker["stillness"]
        if still["run"] is None:
            still["run"] = runs
        cycles, idle = self._tick(still), runs - still["run"]
        if (
            idle >= self.limits["runs_without_handoff"]
            or cycles >= self.limits["cycles_without_progress"]
        ):
            evidence = [f"no new work on GitHub in {idle} runs and {cycles} cycles"]
            self._stall(
                issue, "no_handoff", {"evidence": evidence, "pointer": worker.get("thread_id")}
            )

    def _close_recovered_cycles(self) -> None:
        """Close the failed cycles after one whole cycle in which nothing failed."""
        rows = [
            row
            for row in self.state["exceptions"]
            if row["name"] == "cycle_failed" and row["exited_at"] is None
        ]
        recent = (self.cycles["current"], self.cycles["before"])
        if not any(row["seen"]["cycle"] in recent for row in rows):
            for row in rows:
                self._close(row, "next healthy cycle", "close", self.stamp)

    def _prune(self) -> None:
        keep = timedelta(days=self.limits["closed_exception_days"])
        self.state["exceptions"] = [
            row
            for row in self.state["exceptions"]
            if row["exited_at"] is None
            or self.now - _moment(row["exited_at"], "exception 'exited_at'") < keep
        ]

        self.state["issue_bounds"] = {
            issue: row
            for issue, row in self.state["issue_bounds"].items()
            if row["worker_attempts"] or row["failures"] or len(row) > 2
        }

    def _reports(self) -> list[Row]:
        """List the exceptions that June has not seen, or has not seen for a day."""
        wait = timedelta(hours=self.limits["report_hours"])
        due = []
        for row in self.state["exceptions"]:
            last = row["last_reported_at"]
            if last is None:
                due.append(row)
            elif row["exited_at"] is None and self.now - _moment(last, "last report") >= wait:
                due.append(row)
        keys = ("id", "issue", "name", "entered_at", "exited_at", "seen", "evidence")
        return [{key: row[key] for key in keys} for row in due]

    def _needs_read(self) -> bool:
        return (
            bool(self.state["active_workers"])
            and not self.state.get("quota_outage")
            and self.cycles.get("workers_read") != self.cycle
        )

    def run(self) -> Row:
        """Apply the facts.

        Returns:
            The decisions, and the exceptions to report to June.

        Raises:
            InputError: a fact breaks its contract. The caller must not store the state.
        """
        relay_ok = self.facts.get("relay_ok")
        if not isinstance(relay_ok, bool):
            raise InputError("facts 'relay_ok' must be true or false")
        events = list(_rows(self.facts, "events"))
        if not relay_ok:
            events.append(
                {"kind": "cycle_failed", "source": "t3", "error": "the T3 relay gave no answer"}
            )
        for event in events:
            if event.get("kind") not in EVENT_ORDER:
                raise InputError(f"event kind {event.get('kind')!r} is not one of {EVENT_ORDER}")
        if self.state.get("quota_outage"):
            self._forget_outage_failures()
        self._check_launches()
        for kind in EVENT_ORDER:
            if kind == "issue_closed" and relay_ok:
                if "workers" in self.facts:
                    self._read_workers()
                elif self._needs_read():
                    raise InputError("the first call of a cycle needs 'workers'")
            for event in events:
                if event["kind"] == kind:
                    getattr(self, f"_on_{kind}")(event)
        self._close_recovered_cycles()
        self._prune()
        return {"decisions": self.decisions, "reports": self._reports()}


def _load(path: Path) -> Row:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"{path.name} is not UTF-8 JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise InputError(f"{path.name} does not hold a JSON object")
    return value


def _store(path: Path, state: Row) -> None:
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    temporary = Path(name)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(state, stream, indent=2)
            stream.write("\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    """Run the command line.

    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(description="Route worker outcomes and bound attempts.")
    parser.add_argument("--state", type=Path, required=True, help="the current state, as JSON")
    parser.add_argument("--facts", type=Path, required=True, help="what this cycle read, as JSON")
    parser.add_argument("--out", type=Path, required=True, help="where the next state goes")
    parser.add_argument("--routes", type=Path, default=DEFAULT_ROUTES)
    args = parser.parse_args(argv)
    try:
        guard = Guard(_load(args.state), _load(args.facts), _load(args.routes))
        result = guard.run()
        _store(args.out, guard.state)
    except InputError as exc:
        print(f"dispatch_guard: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except OSError as exc:
        print(f"dispatch_guard: {exc}", file=sys.stderr)
        return EXIT_IO
    print(json.dumps(result, indent=2))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
