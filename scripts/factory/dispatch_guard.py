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

``dispatch_rules.py`` holds the outcomes and the input checks, and ``dispatch_state.py``
holds the state and its moves. The three files need only the standard library, so a host
can run them from a checkout with no install::

    python3 scripts/factory/dispatch_guard.py --state S --facts F --out O

Exit codes: 0 decided (a refused pick is a normal decision), 2 the state, the facts, or
the config is not valid, 3 a file cannot be read or written.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.factory.dispatch_rules import (
    DISPOSITIONS,
    FAILED,
    FINISHED_FIELDS,
    NO_CAUSE,
    InputError,
    Row,
    known_word,
    read_issue,
    read_moment,
    read_rows,
    read_text,
    signature,
)
from scripts.factory.dispatch_state import DispatchState

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_IO = 3

DEFAULT_ROUTES = (
    Path(__file__).resolve().parents[2] / ".project-toolkit/factory/dispatcher/routes.json"
)
#: The order in which one set of facts applies. A pick comes last, so it sees every result.
EVENT_ORDER = ("reported", "clear", "ended", "failure", "cycle_failed", "issue_closed", "pick")

_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")


class Guard(DispatchState):
    """One application of a set of facts to one dispatcher state."""

    def _on_reported(self, event: Row) -> None:
        at = event.get("at") or self.stamp
        read_moment(at, "reported 'at'")
        row = self._exception(event)
        if row is not None:
            row["last_reported_at"] = at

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
            self._restart_clocks(row["issue"])

    def _on_ended(self, event: Row) -> None:
        issue, outcome = read_issue(event, "event ended"), event.get("outcome")
        source = self._end_source(event)
        if not self._is_current(issue, read_text(event, "thread_id", "event ended")):
            self._on_stale_end(issue, outcome, source)
        elif outcome == "merged":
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
            self._stall(issue, "unknown", {**source, "reported_as": known_word(outcome)})

    def _end_source(self, event: Row) -> Row:
        """Check what an ``ended`` event adds to the public ledger, and drop its null fields."""
        extra = set(event) - FINISHED_FIELDS - {"kind", "issue", "outcome", "thread_id"}
        if extra:
            raise InputError(
                f"event ended has fields that no finished entry holds: {sorted(extra)}"
            )
        source = {key: value for key, value in event.items() if value is not None}
        source.setdefault("evidence", [])
        for key in ("finished_at", "abandoned_at"):
            if key in source:
                read_moment(source[key], f"ended {key!r}")
        return source

    def _on_stale_end(self, issue: int, outcome: object, source: Row) -> None:
        """Take a late merge from a thread that does not own the issue, and nothing else."""
        earlier = self._ended_entry(issue, source["thread_id"])
        if outcome == "merged" and earlier and earlier["outcome"] != "merged":
            self._merge_late(issue, earlier, source)
            return
        word = known_word(outcome)
        self.decisions.append({"issue": issue, "outcome": word, "action": "ignored"})

    def _on_failure(self, event: Row) -> None:
        issue, run = read_issue(event, "event failure"), read_text(event, "id", "event failure")
        outcome, error = event.get("outcome"), read_text(event, "error", "event failure")
        if outcome == "launch_unresolved":
            # A replay keeps its request ID, so the cycle tells two lost replies apart.
            run = f"{run} in cycle {self.cycle}"
        scope = (str(outcome), str(event.get("step")))
        mark = signature("" if outcome in NO_CAUSE else error, *scope)
        known = known_word(outcome)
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

    def _on_cycle_failed(self, event: Row) -> None:
        name = read_text(event, "source", "event cycle_failed")
        if not _SLUG.match(name):
            raise InputError(f"event cycle_failed needs a short lowercase source, not {name!r}")
        mark = signature(read_text(event, "error", "event cycle_failed"))
        evidence = f"{name} failed, signature {mark}, last at {self.stamp}"
        self._raise(None, "cycle_failed", evidence, {**event, "step": f"cycle:{name}"})

    def _on_issue_closed(self, event: Row) -> None:
        issue = read_issue(event, "event issue_closed")
        for row in self._open_rows(issue):
            self._close(row, "issue closed", "close", event.get("evidence"))
        if not any(row["issue"] == issue for row in self._launched()):
            # The attempts stay, so a worker that closes its issue gains no budget. A lost
            # launch keeps its count, because its reservation still holds the queue.
            self._bounds(issue)["failures"] = {}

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
        if edited_at and since and edited_at > since:
            for row in abandoned:
                self._close(row, "issue body edit", "rewrite", edited)
        elif (last.get("outcome") == "abandoned" or since) and not (
            self._open_rows(issue) or self._cleared_after(issue, since)
        ):
            # An abandon from before this program has no exception row, and nobody owns it.
            # The same is true when the issue closed and opened again after the abandon.
            self._raise(issue, "abandoned", last.get("evidence"), {})

    def _on_pick(self, event: Row) -> None:
        issue = read_issue(event, "event pick")
        self._settle_abandon(issue, event)
        bounds = self._bounds(issue)
        if bounds["worker_attempts"] >= self.limits["worker_attempts_per_issue"]:
            if not self._open_rows(issue):
                self._raise(issue, "attempt_cap", "the issue is at its attempt cap", {})
        owned = any(row["issue"] == issue for row in self._launched())
        if self._holds_train(issue) and not owned:
            evidence = "the issue holds the merge train and has no worker"
            self._raise(issue, "unknown", evidence, {"step": "merge_train"})
        blocked = [row["id"] for row in self._open_rows(issue)]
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

    def _check_launches(self) -> None:
        """Find each launch and each end that did not go through this program."""
        self._end_extra_workers()
        live = {row["issue"]: row.get("thread_id") for row in self.state["active_workers"]}
        launched = {row["issue"] for row in self._launched()}
        for key, bounds in list(self.state["issue_bounds"].items()):
            if bounds.get("launch") != self.cycle and int(key) not in launched:
                # A decision that nobody used ends with its cycle.
                bounds.pop("launch", None)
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

    def _read_workers(self) -> None:
        reads = {
            read_issue(row, "a row of workers"): row for row in read_rows(self.facts, "workers")
        }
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
        return still is not None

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
            # The wait restarts the clock. The progress stays, so a push still shows.
            worker["stillness"] = {"progress": worker["stillness"]["progress"], "run": runs}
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

    def _needs_read(self) -> bool:
        return (
            bool(self.state["active_workers"])
            and not self.state.get("quota_outage")
            and self.cycles.get("workers_read") != self.cycle
        )

    def _events(self, relay_ok: bool) -> list[Row]:
        """List the events of the facts, with a failed cycle when T3 gave no answer."""
        events = list(read_rows(self.facts, "events"))
        if not relay_ok:
            events.append(
                {"kind": "cycle_failed", "source": "t3", "error": "the T3 relay gave no answer"}
            )
        for event in events:
            if event.get("kind") not in EVENT_ORDER:
                raise InputError(f"event kind {event.get('kind')!r} is not one of {EVENT_ORDER}")
        return events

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
        events = self._events(relay_ok)
        if self.state.get("quota_outage"):
            self._forget_outage_failures()
        self._check_launches()
        for kind in EVENT_ORDER:
            if kind == "failure" and relay_ok:
                self._forget_before_new_work()
            if kind == "issue_closed" and relay_ok:
                if "workers" in self.facts:
                    self._read_workers()
                elif self._needs_read() and not self._stopped_early(events):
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
