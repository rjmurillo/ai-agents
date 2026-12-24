"""Follow an agent-vs-baseline run from a second terminal (issue #8322).

`runs.jsonl` holds one record per finished task, but it cannot say which unit
the transport bills in or whether the run is over. The runner publishes both in
`watch.json` beside it (`RunStatus`). The watcher only reads (`watch_run`).

The sibling imports need `scripts/eval` on `sys.path`, which
`scripts/eval/eval-agent-vs-baseline.py` provides.
"""

from __future__ import annotations

import json
import sys
import time
from functools import partial
from itertools import groupby
from operator import attrgetter
from typing import TYPE_CHECKING, NamedTuple

import _plan_runner
import _report_aggregator
import _run_persistence
import actionability_io

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

STATUS_FILENAME = "watch.json"
STATUS_SCHEMA_VERSION = 1
POLL_SECONDS = 1.0
IDLE_NOTICE_POLLS = 300
MAX_EXIT_CODE = 255
# A resume can change transport, so one run can mix billing units.
UNKNOWN_BASIS = "unknown"
_ROW = "{:<32} {:>5} {:>10}  {}"

JsonObject = dict[str, object]


class Status(NamedTuple):
    """What the runner last published. `exit_code` is None while a run is active."""

    basis: str | None = None
    exit_code: int | None = None
    report_written: bool = False


class UnreadableRunError(Exception):
    """A file of the run does not hold what the runner writes."""

    def __init__(self, path: Path, detail: str) -> None:
        super().__init__(f"{path}: {detail}")


def _read_object(path: Path) -> JsonObject | None:
    read_text = partial(path.read_text, encoding="utf-8")
    try:
        value = json.loads(actionability_io.retry_windows_sharing(read_text))
    except FileNotFoundError:
        return None
    except ValueError as exc:
        raise UnreadableRunError(path, str(exc)) from exc
    match value:
        case dict():
            return value
        case _:
            raise UnreadableRunError(path, "not a JSON object")


def _status_from_report(report_path: Path) -> Status:
    """Describe a run that predates `watch.json` from its report.

    Returns:
        An active status when no report exists, else a finished one.

    Raises:
        UnreadableRunError: The report does not say how the run ended.
    """
    if not report_path.exists():
        return Status()
    path = report_path.with_name("report.json")
    report = _read_object(path)
    match report:
        case None:
            raise UnreadableRunError(path, "missing")
        case {"recommendation": "halt-due-to-flakiness" | "form-factor-invalid"}:
            exit_code = 1
        case {"spend_ceiling": {"incomplete": True}, "error_count": int(errors)} if errors:
            exit_code = 1
        case _:
            exit_code = 0
    return Status(str(report.get("cost_basis", UNKNOWN_BASIS)), exit_code, report_written=True)


def read_status(run_dir: Path, report_path: Path) -> Status:
    """Read the published status, or infer one for an older run.

    Returns:
        The status of the run.

    Raises:
        UnreadableRunError: `watch.json`, or the report of an older run,
            does not hold what the runner writes.
    """
    path = run_dir / STATUS_FILENAME
    published = _read_object(path)
    match published:
        case None:
            return _status_from_report(report_path)
        case {"schemaVersion": bool()} | {"exit_code": bool()}:
            # A JSON true would match int() below.
            pass
        case {
            "schemaVersion": int(version),
            "cost_basis": str() | None as basis,
            "exit_code": int() | None as exit_code,
            "report_written": bool() as report_written,
        } if version == STATUS_SCHEMA_VERSION and (exit_code or 0) in range(MAX_EXIT_CODE + 1):
            return Status(basis, exit_code, report_written)
    raise UnreadableRunError(path, "not a run status")


def _modified_ns(path: Path) -> int | None:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return None


class RunStatus:
    """Publish a run's billing unit and completion for a watcher.

    Publishing never stops a paid run: a failed read or write is a warning.
    """

    def __init__(self) -> None:
        self._target: tuple[Path, Path] | None = None
        self._earlier_report: int | None = None
        self._basis: str | None = None
        self._published_basis: str | None = None

    def start(self, run_dir: Path, report_path: Path, *, has_records: bool) -> None:
        """Mark the run active, keeping the billing unit of resumed records."""
        self._target = (run_dir, report_path)
        self._earlier_report = _modified_ns(report_path)
        if has_records:
            try:
                self._basis = read_status(run_dir, report_path).basis or UNKNOWN_BASIS
            except (OSError, UnreadableRunError) as exc:
                print(f"warning: the billing unit is unknown: {exc}", file=sys.stderr)
                self._basis = UNKNOWN_BASIS
        self._publish()

    def bill(self, basis: str) -> None:
        """Name the unit of the next record before that record is written."""
        self._basis = basis if self._basis in {None, basis} else UNKNOWN_BASIS
        if self._basis != self._published_basis:
            self._publish()

    def finish(self, exit_code: int) -> None:
        """Mark the run over. Does nothing when the run never started."""
        self._publish(exit_code)

    def _publish(self, exit_code: int | None = None) -> None:
        if self._target is None:
            return
        run_dir, report_path = self._target
        status = {
            "schemaVersion": STATUS_SCHEMA_VERSION,
            "cost_basis": self._basis,
            "exit_code": exit_code,
            # A resume can fail and leave the report of an earlier attempt.
            "report_written": _modified_ns(report_path) != self._earlier_report,
        }
        try:
            actionability_io.atomic_write_text(run_dir / STATUS_FILENAME, json.dumps(status) + "\n")
        except OSError as exc:
            print(f"warning: --watch cannot follow this run: {exc}", file=sys.stderr)
        else:
            self._published_basis = self._basis


def _cost_per_task(
    model_id: str, records: list[_run_persistence.RunRecord], basis: str | None
) -> str:
    match basis:
        case "requests":
            return f"{sum(record.attempts for record in records) / len(records):.2f} requests"
        case "usd":
            tokens_in = sum(record.tokens_in for record in records)
            tokens_out = sum(record.tokens_out for record in records)
            try:
                cost = _plan_runner.estimate_cost_usd(model_id, tokens_in, tokens_out)
            except _plan_runner.UnsupportedModelError:
                return UNKNOWN_BASIS
            return f"${cost / len(records):.6f}"
        case _:
            return UNKNOWN_BASIS


def render_models(records: list[_run_persistence.RunRecord], basis: str | None) -> list[str]:
    """Build one row per model.

    Returns:
        A header and the rows, or no lines when there are no records.
    """
    if not records:
        return []
    lines = [_ROW.format("Model", "Tasks", "Mean score", "Est. cost/task")]
    by_model = attrgetter("model_id")
    for model_id, group in groupby(sorted(records, key=by_model), by_model):
        tasks = list(group)
        score = sum(map(_report_aggregator.per_run_pass_rate, tasks)) / len(tasks)
        cost = _cost_per_task(model_id, tasks, basis)
        lines.append(_ROW.format(model_id, len(tasks), f"{score:.1%}", cost))
    return lines


def _read_records(path: Path) -> list[_run_persistence.RunRecord]:
    try:
        records: list[_run_persistence.RunRecord] = actionability_io.retry_windows_sharing(
            lambda: list(_run_persistence.read_records(path))
        )
    except (_run_persistence.SchemaVersionError, _run_persistence.MalformedRunRecordError) as exc:
        raise UnreadableRunError(path, str(exc)) from exc
    return records


def watch_run(run_dir: Path, report_path: Path, emit: Callable[[str], None]) -> int:
    """Print the per-model view each time it changes, until the run is over.

    Returns:
        The exit code the runner recorded.
    """
    shown = None
    idle_polls = 0
    while True:
        # Status first: the runner publishes the end after its last record, so
        # the records read next are complete when the status says finished.
        status = read_status(run_dir, report_path)
        records = _read_records(run_dir / _run_persistence.RUNS_FILENAME)
        view = render_models(records, status.basis)
        if not view and status.exit_code is None:
            view = [f"Waiting for a task in {run_dir}"]
        idle_polls += 1
        if view != shown:
            for line in view:
                emit(line)
            sys.stdout.flush()
            shown = view
            idle_polls = 0
        if status.exit_code is not None:
            if status.report_written:
                emit(f"Report: {report_path}")
            if status.exit_code:
                print(f"error: the run exited with code {status.exit_code}", file=sys.stderr)
            return status.exit_code
        if idle_polls and idle_polls % IDLE_NOTICE_POLLS == 0:
            minutes = round(idle_polls * POLL_SECONDS / 60)
            print(f"note: no change for {minutes} minutes, is the run alive?", file=sys.stderr)
        time.sleep(POLL_SECONDS)
