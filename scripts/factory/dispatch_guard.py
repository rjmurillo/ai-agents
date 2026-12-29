"""Route each factory worker outcome and bound the attempts of each issue.

The dispatcher is a model that follows ``dispatcher.md``. It reports facts to this
program. The program decides where the work goes and writes the next dispatcher state, so
a cap or a route never depends on the judgment of a worker or of the runner.

``routes.json`` next to ``dispatcher.md`` holds the limits and one route for each
outcome. The program adds these fields to the state (README, "State contract"):

- ``issue_bounds``: for each issue, the workers that ended without a merge and the IDs of
  each failure signature. A new cycle does not restart them.
- ``exceptions``: work that has no automatic route. June owns each open row.
- ``workers_read_in``: the last cycle that read every active worker.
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
    "report_hours",
    "closed_exception_days",
)
#: How a runner may say that an attempt ended. Any other word goes to the exception state.
ENDED = ("merged", "abandoned", "stalled")
#: How a runner may say that one run failed.
FAILED = ("failed", "never_started", "provider_failure", "launch_rejected", "launch_unresolved")
#: Failures with no cause in their text, so any two of them on one step are the same failure.
NO_CAUSE = ("never_started", "launch_rejected", "launch_unresolved")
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
        if not isinstance(self.state["issue_bounds"], dict):
            raise InputError("issue_bounds is not an object")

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
        active = (self.state.get("merge_train") or {}).get("active")
        return isinstance(active, dict) and active.get("issue") == issue

    def _waits_for_train(self, issue: int) -> bool:
        waiting = (self.state.get("merge_train") or {}).get("waiting") or []
        return self._holds_train(issue) or any(row.get("issue") == issue for row in waiting)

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
        step = source.get("step")
        rows: list[Row] = self.state["exceptions"]
        for row in rows:
            if row["exited_at"] is None and (row["issue"], row["name"], row["step"]) == (
                issue,
                name,
                step,
            ):
                self._tick(row["seen"])
                row["evidence"] = evidence
                self._decide(issue, name, exception=row["id"])
                return
        owner = issue if issue is not None else step
        row = {
            "id": f"{name}:{owner}:{self.stamp}",
            "issue": issue,
            "name": name,
            "entered_at": self.stamp,
            "exited_at": None,
            "pointer": source.get("pointer"),
            "step": step,
            "head": source.get("head"),
            "evidence": evidence,
            "seen": {"cycle": self.cycle, "cycles": 1},
            "last_reported_at": None,
            "cleared": None,
        }
        rows.append(row)
        self._decide(issue, name, exception=row["id"])

    def _close(self, row: Row, by: str, disposition: str, evidence: object) -> None:
        row["exited_at"] = self.stamp
        row["cleared"] = {"by": by, "disposition": disposition, "evidence": evidence}
        issue = row["issue"]
        if issue is None:
            return
        # A clear gives the issue a new budget. The launch mark of a live worker stays.
        self._bounds(issue).update(worker_attempts=0, failures={}, cleared_at=self.stamp)

    def _finish(self, issue: int, outcome: str, reason: str, source: Row) -> bool:
        """Move a worker to ``finished``, which frees its slot in this same state.

        Returns:
            False when the issue has no active worker, so a replayed fact changes nothing.
        """
        worker = self._worker(issue)
        if worker is None:
            self.decisions.append({"issue": issue, "outcome": reason, "action": "ignored"})
            return False
        entry: Row = {"issue": issue, "outcome": outcome, "finished_at": self.stamp}
        for key in ("thread_id", "pr", "attempts"):
            if key in worker:
                entry[key] = worker[key]
        entry.update({k: v for k, v in source.items() if k not in ("kind", "issue", "outcome")})
        if reason != outcome:
            entry["reason"] = reason
        if outcome == "abandoned":
            entry.setdefault("abandoned_at", self.stamp)
        self.state["active_workers"].remove(worker)
        self._bounds(issue).pop("launch", None)
        self.state["finished"].append(entry)
        train = self.state.get("merge_train")
        if isinstance(train, dict) and isinstance(train.get("waiting"), list):
            train["waiting"] = [row for row in train["waiting"] if row.get("issue") != issue]
        self.ended_now.add(issue)
        return True

    def _stall(self, issue: int, reason: str, source: Row) -> None:
        """End an attempt as stalled and send the issue to its route, or to June at the cap."""
        if self._holds_train(issue):
            # A grant can still merge, so the slot stays reserved and June looks at it.
            self._raise(issue, "unknown", f"{reason} while the worker holds the train", source)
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
        row = self._exception(event)
        row["last_reported_at"] = event.get("at") or self.stamp
        _moment(row["last_reported_at"], "reported 'at'")

    def _exception(self, event: Row) -> Row:
        wanted = _text(event, "id", f"event {event['kind']}")
        rows: list[Row] = self.state["exceptions"]
        found = next((row for row in rows if row["id"] == wanted), None)
        if found is None:
            raise InputError(f"event {event['kind']} names no exception: {wanted}")
        return found

    def _on_clear(self, event: Row) -> None:
        row = self._exception(event)
        by, evidence = _text(event, "by", "event clear"), _text(event, "evidence", "event clear")
        if event.get("disposition") not in DISPOSITIONS:
            raise InputError(f"event clear needs a disposition from {DISPOSITIONS}")
        if row["exited_at"] is None:
            self._close(row, by, event["disposition"], evidence)

    def _on_ended(self, event: Row) -> None:
        issue, outcome = _issue(event, "event ended"), event.get("outcome")
        source = {**event, "evidence": event.get("evidence") or []}
        if outcome == "merged":
            if self._finish(issue, "merged", "merged", source):
                self.state["issue_bounds"].pop(str(issue), None)
                self._decide(issue, "merged")
        elif outcome == "abandoned":
            if self._finish(issue, "abandoned", "abandoned", source):
                self._bounds(issue)["worker_attempts"] += 1
                self._raise(issue, "abandoned", source["evidence"], source)
        elif outcome == "stalled":
            self._stall(issue, "stalled", source)
        else:
            self._stall(issue, "unknown", {**source, "reported_as": str(outcome)[:40]})

    def _on_failure(self, event: Row) -> None:
        issue, run = _issue(event, "event failure"), _text(event, "id", "event failure")
        outcome, error = event.get("outcome"), _text(event, "error", "event failure")
        if outcome == "launch_unresolved":
            # A replay keeps its request ID, so the cycle tells two lost replies apart.
            run = f"{run} in cycle {self.cycle}"
        scope = (str(outcome), str(event.get("step")))
        mark = signature("" if outcome in NO_CAUSE else error, *scope)
        if self.state.get("quota_outage"):
            self.decisions.append({"issue": issue, "outcome": outcome, "action": "quota_outage"})
            return
        failures: dict[str, list[str]] = self._bounds(issue)["failures"]
        if any(run in runs for runs in failures.values()):
            self.decisions.append({"issue": issue, "outcome": outcome, "action": "ignored"})
            return
        runs = failures.setdefault(mark, [])
        runs.append(run)
        source = {
            "pointer": run,
            "step": event.get("step"),
            "head": event.get("head"),
            "evidence": [f"failure {mark} in {len(runs)} runs", *runs],
        }
        if outcome not in FAILED:
            self._raise(issue, "unknown", source["evidence"], source)
        elif len(runs) < self.limits["same_failure"] or issue in self.ended_now:
            self._decide(issue, str(outcome), signature=mark, count=len(runs))
        elif self._worker(issue) is None:
            self._raise(issue, "repeat_failure", source["evidence"], source)
            self._hold_launch(issue)
        else:
            self._stall(issue, "same_failure", source)

    def _hold_launch(self, issue: int) -> None:
        """Move a launch with no known result to its exception, so the queue can move on."""
        pending = self.state.get("pending_launch")
        if pending and pending.get("issue") == issue:
            self._open_rows(issue)[-1]["pending_launch"] = pending
            self.state["pending_launch"] = None
            self._bounds(issue).pop("launch", None)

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
        if not any(row["issue"] == issue for row in self._launched()):
            self.state["issue_bounds"].pop(str(issue), None)

    def _on_pick(self, event: Row) -> None:
        issue = _issue(event, "event pick")
        if self.state["active_workers"] and self.state.get("workers_read_in") != self.cycle:
            raise InputError("a pick needs a read of every active worker in the same cycle")
        times = {
            key: _moment(event[key], f"pick {key!r}") if event.get(key) else None
            for key in ("body_edited_at", "abandoned_at")
        }
        self._reopen_old_abandon(issue, **times)
        edited_at = times["body_edited_at"]
        for row in self._open_rows(issue):
            entered = _moment(row["entered_at"], "exception 'entered_at'")
            if row["name"] == "abandoned" and edited_at and edited_at > entered:
                self._close(row, "issue body edit", "rewrite", event["body_edited_at"])
        bounds = self._bounds(issue)
        if bounds["worker_attempts"] >= self.limits["worker_attempts_per_issue"]:
            if not self._open_rows(issue):
                self._raise(issue, "attempt_cap", "the issue is at its attempt cap", {})
        blocked = [row["id"] for row in self._open_rows(issue)]
        owned = any(row["issue"] == issue for row in self._launched())
        launch = not blocked and not owned and self.facts["relay_ok"]
        if launch:
            bounds["launch"] = self.cycle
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

    def _reopen_old_abandon(
        self, issue: int, body_edited_at: datetime | None, abandoned_at: datetime | None
    ) -> None:
        # An abandon from before this program has no exception row, and nobody owns it.
        entries = [row for row in self.state["finished"] if row.get("issue") == issue]
        last = entries[-1] if entries else {}
        if last.get("outcome") == "abandoned" and last.get("abandoned_at"):
            abandoned_at = _moment(last["abandoned_at"], "finished 'abandoned_at'")
        elif last.get("outcome") != "abandoned" and abandoned_at is None:
            return
        if self._open_rows(issue) or self._bounds(issue).get("cleared_at"):
            return
        if abandoned_at and body_edited_at and body_edited_at > abandoned_at:
            return
        self._raise(issue, "abandoned", last.get("evidence"), {})

    def _check_launches(self) -> None:
        """Show June each launch that this program did not allow."""
        for row in self._launched():
            bounds = self._bounds(row["issue"])
            if "launch" not in bounds:
                bounds["launch"] = "not allowed"
                evidence = "the state holds a launch with no launch decision"
                self._raise(
                    row["issue"], "unguarded_launch", evidence, {"pointer": row.get("thread_id")}
                )

    def _read_workers(self) -> None:
        reads = {_issue(row, "a row of workers"): row for row in _rows(self.facts, "workers")}
        workers = list(self.state["active_workers"])
        missing = [row["issue"] for row in workers if row["issue"] not in reads]
        if missing:
            raise InputError(f"'workers' has no row for active workers {missing}")
        self.state["workers_read_in"] = self.cycle
        if self.state.get("quota_outage"):
            return
        silent = [row for row in workers if reads[row["issue"]].get("readable") is not True]
        if len(silent) > 1 and len(silent) == len(workers):
            # One cause hides every worker, so no single worker gets the blame.
            self._on_cycle_failed({"source": "t3_read", "error": "no worker thread was readable"})
            return
        for worker in workers:
            read = reads[worker["issue"]]
            moved = self._note_progress(worker, read)
            if read.get("readable") is True:
                worker.pop("silence", None)
                self._read_stillness(worker, read)
            else:
                self._read_silence(worker, read, moved=moved)

    def _note_progress(self, worker: Row, read: Row) -> bool:
        """Restart the clock of a worker when GitHub shows new work from it."""
        still, progress = worker.get("stillness"), read.get("progress")
        if still is not None and progress == still["progress"]:
            return False
        runs = read.get("run_count")
        # The runs of a worker with no work on GitHub count from its first run.
        worker["stillness"] = {"progress": progress, "run": runs if progress and runs else 0}
        return still is not None

    def _read_silence(self, worker: Row, read: Row, *, moved: bool) -> None:
        issue = worker["issue"]
        if moved:
            worker.pop("silence", None)
        silence = worker.setdefault("silence", {"since": self.stamp})
        cycles = self._tick(silence)
        if cycles < self.limits["unreadable_cycles"]:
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
        if read.get("open_pr") or worker.get("pr"):
            source["pr"] = read.get("open_pr") or worker.get("pr")
        self._stall(issue, "unreadable_open_pr" if "pr" in source else "unreadable", source)

    def _read_stillness(self, worker: Row, read: Row) -> None:
        issue, runs = worker["issue"], read.get("run_count")
        if isinstance(runs, bool) or not isinstance(runs, int) or runs < 0:
            raise InputError(f"the read of worker {issue} needs a whole number in 'run_count'")
        if self._waits_for_train(issue):
            worker.pop("stillness")
            return
        still = worker["stillness"]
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
        for row in self.state["exceptions"]:
            if row["name"] == "cycle_failed" and row["exited_at"] is None:
                if row["seen"]["cycle"] != self.cycle:
                    self._close(row, "next healthy cycle", "close", self.stamp)

    def _prune(self) -> None:
        keep = timedelta(days=self.limits["closed_exception_days"])
        self.state["exceptions"] = [
            row
            for row in self.state["exceptions"]
            if row["exited_at"] is None
            or self.now - _moment(row["exited_at"], "exception 'exited_at'") < keep
        ]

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
        for kind in EVENT_ORDER:
            if kind == "issue_closed":
                self._check_launches()
                if relay_ok and "workers" in self.facts:
                    self._read_workers()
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
