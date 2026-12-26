#!/usr/bin/env python3
"""The `check` pass for `model_watch.py` (issue #8325): caps, claims, and the report.

With `--file-issues`, a live run files each model's issue as a claim right
before the model's first live corpus run, after the issue list is read again
(a model another run filed is DEFERRED; GitHub has no create-if-absent call, so
the claim narrows the race to about one `gh` round trip) and after a run clock
check (a model is DEFERRED when the time since `check` started plus one live
budget exceeds the job budget minus `JOB_RESERVE_S`), and replaces the body
with the final report when the model's corpora finish. A failed claim raises before any spend.
A failed final edit marks the model `claimed`, leaves a notice that the run
finished (no re-run advice), records `issue_error`, keeps going, and makes the
run exit 3. A non-live run files after the rows. A
`--smoke` run files nothing. A model with a FAILED row that never reached a
live run (dry run, baseline, or fetch, all free) is not filed, so the next run
retries it; it also leaves the live slot to the next target. A model with a
claim keeps its issue even when a row FAILED, so a model gets at most one
automatic paid attempt; its issue says how to re-run it by hand, and the job
exits 1. A model with no API key on the default transport is DEFERRED
before its claim and not filed. Any error, in or before the model loop, still
writes the report files with an `error` field, and edits each unfinished claim to a stop notice.
"""

from __future__ import annotations

import datetime as dt
import sys
from typing import TYPE_CHECKING, NamedTuple

from model_watch_catalog import Fetch, forced_models, load_catalog, scan
from model_watch_corpus import RACED_REASON, CheckOptions, evaluate_corpus, row_head
from model_watch_registry import Corpus, NewModel, Registry, WatchError
from model_watch_report import (
    CorpusRow,
    ModelEntry,
    ProviderCount,
    Report,
    make_out_dir,
    progress_line,
    run_url,
    write_outputs,
)
from model_watch_run import redact_text

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from model_watch_gate import LiveGate
    from model_watch_issues import GitHubIssues
    from model_watch_values import RunCmd

MAX_LIVE_MODELS_PER_RUN = 1
MAX_PLANNED_MODELS_PER_RUN = 5
LIVE_CAP_REASON = f"live cap of {MAX_LIVE_MODELS_PER_RUN} model per run; the next run picks it up"
PLAN_CAP_REASON = (
    f"plan cap of {MAX_PLANNED_MODELS_PER_RUN} models per run; the next run picks it up"
)
UNFILED_STATUSES = frozenset({"DEFERRED", "SMOKE"})


class Tools(NamedTuple):
    """The seams one `check` pass calls through."""

    run_cmd: RunCmd
    fetch: Fetch
    issues: GitHubIssues | None
    gate: LiveGate
    # Registry, model id, and ISO date to the "Recorded behavior" line.
    fidelity: Callable[[Registry, str, str], str | None]


def _release_order(model: NewModel) -> tuple[bool, str, str]:
    return (model.release_date == "unknown", model.release_date, model.model)


def _defer_reason(opts: CheckOptions, tools: Tools, index: int) -> str:
    """Say why the model at `index` is not evaluated, or "" when it is.

    The plan cap counts models evaluated. The live slot is taken only by a
    model that reached a live run, so a model that failed its free steps
    leaves it for the next target.

    Returns:
        The reason, or "" when the model is evaluated.
    """
    if opts.forced:
        return ""
    if opts.live and tools.gate.slot_taken():
        return LIVE_CAP_REASON
    if index >= MAX_PLANNED_MODELS_PER_RUN:
        return PLAN_CAP_REASON
    return ""


def _deferred_rows(corpora: list[Corpus], reason: str) -> list[CorpusRow]:
    return [row_head(corpus, "DEFERRED") | {"reason": reason} for corpus in corpora]


def _stop_after_failed_edit(
    model: str, url: str, error: str, opts: CheckOptions, tools: Tools
) -> str:
    """Try a notice so the claim does not stay "in progress" after a failed final edit.

    Returns:
        The final edit error, plus the notice error when the notice failed too.
    """
    if tools.issues is None:
        return error
    try:
        tools.issues.note_edit_failed(model, url, opts.out_dir, error)
    except (WatchError, OSError) as exc:
        return f"{error}; notice failed: {exc}"
    return error


def _finalize(
    entry: ModelEntry, url: str, opts: CheckOptions, tools: Tools, checked_at: str
) -> None:
    if tools.issues is None:
        return
    try:
        tools.issues.finalize(entry, url, opts.out_dir, checked_at)
    except (WatchError, OSError) as exc:
        entry["issue"] = "claimed"
        entry["issue_error"] = _stop_after_failed_edit(entry["model"], url, str(exc), opts, tools)
    else:
        entry["issue"] = "filed"
    tools.gate.release_claim(entry["model"])


def _close_claims(report: Report, opts: CheckOptions, tools: Tools) -> None:
    """Best effort: give each claim that has no final edit a stop notice.

    A failed edit is recorded in the report error and never masks the original.
    """
    issues = tools.issues
    if issues is None:
        return
    error = report["error"]
    failures = []
    for model, url in tools.gate.open_claims().items():
        try:
            issues.stop_claim(model, url, opts.out_dir, error)
        except (WatchError, OSError) as exc:
            failures.append(f"claim edit for {model} failed: {exc}")
    tools.gate.clear_claims()
    report["error"] = "; ".join([report["error"], *failures])


def _file_issue(entry: ModelEntry, opts: CheckOptions, tools: Tools, checked_at: str) -> None:
    claim_url = tools.gate.claim_url(entry["model"])
    if claim_url is not None:
        _finalize(entry, claim_url, opts, tools, checked_at)
        return
    rows = entry["corpora"]
    statuses = {row["status"] for row in rows}
    free_failure = "FAILED" in statuses and not any("transport" in row for row in rows)
    if tools.issues is None or entry["issue"] != "none" or opts.smoke:
        return
    if statuses & UNFILED_STATUSES or free_failure:
        return
    filed = tools.issues.file_if_new(entry, opts.out_dir, checked_at)
    entry["issue"] = "filed" if filed else "existing"


def _select_targets(
    registry: Registry, opts: CheckOptions, tools: Tools, handled: set[str], report: Report
) -> list[NewModel]:
    targets: list[NewModel]
    if opts.forced:
        report["catalog"] = "not read (--model)"
        targets = forced_models(registry, opts.forced)
    else:
        scanned = scan(registry, load_catalog(opts.catalog, tools.fetch), handled)
        report["providers"] = [ProviderCount(**p._asdict()) for p in scanned.providers]
        targets = sorted(scanned.models, key=_release_order)
    return targets


def _entry(new: NewModel, rows: list[CorpusRow], *, existing: bool) -> ModelEntry:
    raced = any(row.get("reason") == RACED_REASON for row in rows)
    issue = "existing" if existing or raced else "none"
    return ModelEntry(**new._asdict(), issue=issue, corpora=rows)


def _evaluate_all(
    registry: Registry, new: NewModel, opts: CheckOptions, tools: Tools, rows: list[CorpusRow]
) -> None:
    """Evaluate each corpus into `rows`, with one stderr progress line per finished row."""
    for corpus in registry.corpora:
        row = evaluate_corpus(corpus, new.model, opts, tools.run_cmd)
        rows.append(row)
        print(progress_line(new.model, row), file=sys.stderr, flush=True)


def _record_partial(
    new: NewModel, rows: list[CorpusRow], report: Report, handled: set[str], tools: Tools
) -> None:
    """Keep the rows already paid for, and the claim URL, in a stopped run's report."""
    entry = _entry(new, rows, existing=new.model in handled)
    claim_url = tools.gate.claim_url(new.model)
    if claim_url is not None:
        entry["issue"] = "claimed"
        entry["claim_url"] = claim_url
    report["new_models"].append(entry)


def _run_models(registry: Registry, opts: CheckOptions, tools: Tools, report: Report) -> None:
    handled = tools.issues.handled_models() if tools.issues else set()
    tools.gate.set_known(handled)
    for index, new in enumerate(_select_targets(registry, opts, tools, handled, report)):
        rows: list[CorpusRow] = []
        if reason := _defer_reason(opts, tools, index):
            rows = _deferred_rows(registry.corpora, reason)
        else:
            try:
                _evaluate_all(registry, new, opts, tools, rows)
            except Exception:
                _record_partial(new, rows, report, handled, tools)
                raise
        entry = _entry(new, rows, existing=new.model in handled)
        # The entry goes in first, so a fault in the grade cannot drop paid rows.
        report["new_models"].append(entry)
        if line := tools.fidelity(registry, new.model, report["checked_at"][:10]):
            entry["fidelity"] = line
        _file_issue(entry, opts, tools, report["checked_at"])


def check(
    registry: Registry, opts: CheckOptions, tools: Tools, environ: Mapping[str, str]
) -> tuple[Report, bool]:
    """Run one full pass, filing each model's issue as soon as its corpora finish.

    `opts.forced` names model ids to re-run even when they are known or
    already have a watch issue, such as a model first seen while live re-runs
    were off. The catalog is not read for them, they are not capped, and no
    second issue is filed. An unusable output directory stops the pass first,
    with exit code 2 and no report. Any later error, before or inside the
    model loop, is written to the report's `error` field and the report files
    are written before it propagates. If that write fails too, the earlier
    error still propagates and the write failure goes to stderr.

    Returns:
        The report, and whether any corpus FAILED.

    Raises:
        WatchError: The output directory or the report cannot be written, and no
            earlier error is propagating (exit code 2).
    """
    report = Report(
        checked_at=dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%MZ"),
        catalog=opts.catalog,
        live=opts.live,
        providers=[],
        new_models=[],
    )
    if link := run_url(environ):
        report["run_url"] = link
    if opts.notes:
        report["notes"] = list(opts.notes)
    make_out_dir(opts.out_dir)
    tools.gate.start()
    try:
        _run_models(registry, opts, tools, report)
    except Exception as exc:
        report["error"] = redact_text(str(exc) or type(exc).__name__, environ)
        _close_claims(report, opts, tools)
        raise
    finally:
        if tools.issues is not None and (note := tools.issues.milestone_note()):
            report.setdefault("notes", []).append(note)
        try:
            write_outputs(report, opts.out_dir, environ)
        except WatchError as write_error:
            if "error" not in report:
                raise
            # An earlier error is propagating: keep it, and name the failed write.
            print(f"model-watch: {write_error}", file=sys.stderr)
    failed = any(row["status"] == "FAILED" for m in report["new_models"] for row in m["corpora"])
    return report, failed
