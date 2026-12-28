#!/usr/bin/env python3
"""One enrolled corpus for one new model: fetch, plan, live re-run, diff (issue #8325).

`evaluate_corpus` returns one report row. A corpus step that fails raises
CorpusError inside this module and becomes a FAILED row, never an exception
out of it. A row that reached the live run carries the baseline's transport
and the run's transport, so a reader can tell a model change from a transport
change.

Stdlib only: this runs under a bare `python3` in CI.
"""

from __future__ import annotations

import sys
import time
from typing import TYPE_CHECKING, NamedTuple

from model_watch_registry import (
    EXIT_CONFIG,
    MODEL_ID_RE,
    Corpus,
    CorpusError,
    JsonValue,
    WatchError,
    parse_json,
)
from model_watch_report import CorpusRow, MetricDiff
from model_watch_transport import baseline_transport
from model_watch_values import NOT_RECORDED, RunCmd, metric_at, tail_text

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

DRY_RUN_TIMEOUT_S = 600
FETCH_TIMEOUT_S = 900
LIVE_TIMEOUT_S = 90 * 60
RACED_REASON = "another run filed this model"
TIME_REASON = "not enough job time left for a live run"
CREDENTIAL_REASON = (
    "live run needs EVAL_PROVIDER=claude-cli, or ANTHROPIC_API_KEY in the environment"
)
#: The workflow's `timeout-minutes` in seconds. A test keeps it equal to the workflow.
JOB_BUDGET_S = 360 * 60
#: Job time the live budget does not count: runner start, checkout, setup-python, the
#: claim create, the final or stop-notice edit, and the artifact upload.
JOB_RESERVE_S = 15 * 60


class CheckOptions(NamedTuple):
    """Inputs and switches for one `check` pass.

    `prepared` maps a corpus id to the reason its fetch failed, or "" when it
    succeeded, so each corpus is fetched once across all new models.
    `live_gate(model)` is asked right before a model's live runs. It returns
    None to go ahead, or the reason to defer the model: `RACED_REASON` when
    another run filed it since the pass began, `TIME_REASON` when the job
    clock leaves too little time for a live run, `CREDENTIAL_REASON` when the
    live run has no API key in the environment.
    `transport` is the run's canonical transport name. `clock` times each live
    row for `elapsed_s`. `notes` are report lines that explain the run's setup.
    """

    catalog: str
    out_dir: Path
    root: Path
    prepared: dict[str, str]
    live_gate: Callable[[str], str | None]
    transport: str
    live: bool = False
    smoke: bool = False
    forced: tuple[str, ...] = ()
    clock: Callable[[], float] = time.monotonic
    notes: tuple[str, ...] = ()


def live_budget_s(corpora: Sequence[Corpus]) -> int:
    """Bound the seconds one live model can take: every auto-run corpus, plus each fetch.

    Returns:
        The live and dry-run limits per corpus, plus one fetch limit per corpus that fetches.
    """
    enrolled = [corpus for corpus in corpora if corpus.auto_run]
    fetches = sum(1 for corpus in enrolled if corpus.prepare_fetch)
    return len(enrolled) * (LIVE_TIMEOUT_S + DRY_RUN_TIMEOUT_S) + fetches * FETCH_TIMEOUT_S


def prepare(corpus: Corpus, run_cmd: RunCmd) -> None:
    """Fetch the git refs the corpus reads.

    Raises:
        CorpusError: `git fetch` exited non-zero.
    """
    if not corpus.prepare_fetch:
        return
    result = run_cmd(["git", "fetch", "--quiet", "origin", *corpus.prepare_fetch], FETCH_TIMEOUT_S)
    if result.returncode != 0:
        msg = f"git fetch exit {result.returncode}: {tail_text(result.stderr)}"
        raise CorpusError(msg)


def _require_plain_id(model: str) -> None:
    if not MODEL_ID_RE.fullmatch(model):
        msg = f"model id {model!r} is not a plain id"
        raise WatchError(msg, EXIT_CONFIG)


def _runner_argv(corpus: Corpus, model: str, extra: Sequence[str]) -> list[str]:
    _require_plain_id(model)
    return [sys.executable, corpus.runner, *corpus.args, "--model", model, *extra]


def _planned_calls(stdout: str) -> int | None:
    try:
        data = parse_json(stdout)
    except ValueError:
        return None
    planned = data.get("planned_calls") if isinstance(data, dict) else None
    match planned:
        case bool():
            return None
        case int() if planned > 0:
            return planned
        case _:
            return None


def plan_corpus(corpus: Corpus, model: str, run_cmd: RunCmd) -> int:
    """Run the corpus's own `--dry-run` for `model`.

    Returns:
        The planned call count.

    Raises:
        CorpusError: The dry run failed or printed no positive `planned_calls`.
    """
    result = run_cmd(_runner_argv(corpus, model, ["--dry-run"]), DRY_RUN_TIMEOUT_S)
    if result.returncode != 0:
        msg = f"dry run exit {result.returncode}: {tail_text(result.stderr)}"
        raise CorpusError(msg)
    planned = _planned_calls(result.stdout)
    if planned is None:
        msg = f"dry run printed no planned_calls: {tail_text(result.stdout)}"
        raise CorpusError(msg)
    return planned


def read_baseline(corpus: Corpus, root: Path) -> JsonValue:
    """Load the saved baseline and check every metric path resolves in it.

    Returns:
        The baseline JSON.

    Raises:
        CorpusError: The baseline is unreadable or lacks a metric.
    """
    try:
        data = parse_json((root / corpus.baseline).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        msg = f"baseline unreadable: {exc}"
        raise CorpusError(msg) from exc
    missing = [name for name, path in corpus.metrics.items() if metric_at(data, path) is None]
    if missing:
        msg = f"baseline lacks metrics: {', '.join(missing)}"
        raise CorpusError(msg)
    return data


def diff_metrics(corpus: Corpus, baseline: JsonValue, new: JsonValue) -> list[MetricDiff]:
    """Compare each headline metric.

    Returns:
        One row per metric with the baseline value, the new value, and the change.
    """
    rows: list[MetricDiff] = []
    for name, path in corpus.metrics.items():
        old, now = metric_at(baseline, path), metric_at(new, path)
        delta = None if old is None or now is None else round(now - old, 4)
        rows.append({"metric": name, "baseline": old, "new": now, "delta": delta})
    return rows


def run_corpus(corpus: Corpus, model: str, opts: CheckOptions, run_cmd: RunCmd) -> JsonValue:
    """Run the corpus live for `model`.

    Returns:
        The results JSON the runner wrote.

    Raises:
        CorpusError: The old result could not be removed, or the run exited non-zero or
            wrote no readable results.
    """
    _require_plain_id(model)
    out = opts.out_dir / f"{corpus.id}--{model}.json"
    try:
        out.unlink(missing_ok=True)
    except OSError as exc:
        msg = f"cannot remove the old result {out.name}: {exc}"
        raise CorpusError(msg) from exc
    extra = ["--output", str(out), *(corpus.smoke_args if opts.smoke else ())]
    result = run_cmd(_runner_argv(corpus, model, extra), LIVE_TIMEOUT_S)
    if result.returncode != 0:
        msg = f"live run exit {result.returncode}: {tail_text(result.stderr)}"
        raise CorpusError(msg)
    try:
        return parse_json(out.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        msg = f"live run wrote no readable results: {exc}"
        raise CorpusError(msg) from exc


def _prepare_reason(corpus: Corpus, run_cmd: RunCmd) -> str:
    try:
        prepare(corpus, run_cmd)
    except CorpusError as exc:
        return str(exc.reason)
    return ""


def _prepare_once(corpus: Corpus, opts: CheckOptions, run_cmd: RunCmd) -> None:
    if corpus.id not in opts.prepared:
        opts.prepared.update({corpus.id: _prepare_reason(corpus, run_cmd)})
    if opts.prepared[corpus.id]:
        raise CorpusError(opts.prepared[corpus.id])


def row_head(corpus: Corpus, status: str) -> CorpusRow:
    return CorpusRow(corpus=corpus.id, baseline=corpus.baseline, status=status)


def _live_failure(corpus: Corpus, new: JsonValue) -> str | None:
    missing = next((path for path in corpus.metrics.values() if metric_at(new, path) is None), None)
    if missing is not None:
        return f"metric {missing} missing in the new result"
    counts = [n for path in corpus.error_paths if (n := metric_at(new, path)) is not None]
    if corpus.error_paths and not counts:
        return "no error_paths resolve in the new result"
    errored = int(sum(counts))
    return f"{errored} errored calls in the new result" if errored > 0 else None


def _run_live(
    corpus: Corpus, model: str, opts: CheckOptions, run_cmd: RunCmd, baseline: JsonValue
) -> CorpusRow:
    seen = {
        "baseline_transport": baseline_transport(baseline) or NOT_RECORDED,
        "transport": opts.transport,
    }
    started = opts.clock()
    new: JsonValue = None
    error: str | None = None
    try:
        new = run_corpus(corpus, model, opts, run_cmd)
    except CorpusError as exc:
        error = exc.reason
    elapsed = {"elapsed_s": round(opts.clock() - started)}
    if error is not None:
        return row_head(corpus, "FAILED") | {"reason": error} | seen | elapsed
    return _judge_live(corpus, opts, baseline, new) | seen | elapsed


def _judge_live(
    corpus: Corpus, opts: CheckOptions, baseline: JsonValue, new: JsonValue
) -> CorpusRow:
    diff = diff_metrics(corpus, baseline, new)
    failure = _live_failure(corpus, new)
    if failure is not None:
        return row_head(corpus, "FAILED") | {"reason": failure, "diff": diff}
    status = "SMOKE" if opts.smoke and corpus.smoke_args else "RAN"
    return row_head(corpus, status) | {"diff": diff}


def evaluate_corpus(corpus: Corpus, model: str, opts: CheckOptions, run_cmd: RunCmd) -> CorpusRow:
    """Plan one corpus for one new model, and with `opts.live` run it and diff it.

    Returns:
        The corpus row for the report. Only a row that reached the live run
        has `transport`.
    """
    if not corpus.auto_run:
        return row_head(corpus, "OPTED OUT") | {"reason": "auto_run is false in the registry"}
    try:
        baseline = read_baseline(corpus, opts.root)
        _prepare_once(corpus, opts, run_cmd)
        planned = plan_corpus(corpus, model, run_cmd)
    except CorpusError as exc:
        return row_head(corpus, "FAILED") | {"reason": exc.reason}
    if not opts.live:
        reason = "live re-run is off; pass --live to spend model calls"
        return row_head(corpus, "NOT RUN") | {"planned_calls": planned, "reason": reason}
    deferral = opts.live_gate(model)
    if deferral is not None:
        return row_head(corpus, "DEFERRED") | {"planned_calls": planned, "reason": deferral}
    return _run_live(corpus, model, opts, run_cmd, baseline) | {"planned_calls": planned}
