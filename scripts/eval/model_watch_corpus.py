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
from typing import TYPE_CHECKING, NamedTuple

from model_watch_registry import (
    EXIT_CONFIG,
    MODEL_ID_RE,
    Corpus,
    CorpusError,
    JsonValue,
    RunCmd,
    WatchError,
    metric_at,
    parse_json,
    tail_text,
)
from model_watch_report import NOT_RECORDED, CorpusRow, MetricDiff

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

DRY_RUN_TIMEOUT_S = 600
FETCH_TIMEOUT_S = 900
LIVE_TIMEOUT_S = 90 * 60
RACED_REASON = "another run filed this model"
TIME_REASON = "not enough job time left for a live run"
#: The workflow's `timeout-minutes` in seconds. A test keeps it equal to the workflow.
JOB_BUDGET_S = 360 * 60
#: Job time kept free of live work: runner start, checkout, setup-python, the final
#: `gh issue edit`, and the artifact upload all sit outside the run clock.
JOB_RESERVE_S = 15 * 60
DEFAULT_TRANSPORT = "anthropic"
#: The names that select the built-in urllib Anthropic transport. A test keeps this equal to
#: DEFAULT_ANTHROPIC_NAMES in scripts/eval/_providers.py.
DEFAULT_TRANSPORT_NAMES = frozenset(
    {"", "anthropic", "anthropic-http", "anthropic-urllib", "claude-api"}
)
TRANSPORT_CHARS = 64


class CheckOptions(NamedTuple):
    """Inputs and switches for one `check` pass.

    `prepared` maps a corpus id to the reason its fetch failed, or "" when it
    succeeded, so each corpus is fetched once across all new models.
    `live_gate(model)` is asked right before a model's live runs. It returns
    None to go ahead, or the reason to defer the model: `RACED_REASON` when
    another run filed it since the pass began, `TIME_REASON` when the job
    clock leaves too little time for a live run.
    `transport` is the run's canonical transport name.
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


def live_budget_s(corpora: Sequence[Corpus]) -> int:
    """Bound the seconds one live model can take: every auto-run corpus, plus each fetch.

    Returns:
        The live and dry-run limits per corpus, plus one fetch limit per corpus that fetches.
    """
    enrolled = [corpus for corpus in corpora if corpus.auto_run]
    fetches = sum(1 for corpus in enrolled if corpus.prepare_fetch)
    return len(enrolled) * (LIVE_TIMEOUT_S + DRY_RUN_TIMEOUT_S) + fetches * FETCH_TIMEOUT_S


def canonical_transport(name: str) -> str:
    """Name a transport the same way for every spelling of the default.

    Returns:
        "anthropic" for the default transport, else the lowercase name.
    """
    lowered = name.strip().lower()[:TRANSPORT_CHARS]
    return DEFAULT_TRANSPORT if lowered in DEFAULT_TRANSPORT_NAMES else lowered


def run_transport(environ: Mapping[str, str]) -> str:
    """Read the run's transport from `EVAL_PROVIDER`, empty meaning the default.

    Returns:
        The canonical transport name.
    """
    return canonical_transport(environ.get("EVAL_PROVIDER", ""))


def baseline_transport(baseline: JsonValue) -> str | None:
    """Read the transport a saved baseline records in `meta.provider`.

    Returns:
        The canonical transport name, or None when the baseline records none.
    """
    meta = baseline.get("meta") if isinstance(baseline, dict) else None
    provider = meta.get("provider") if isinstance(meta, dict) else None
    match provider:
        case str() if provider.strip() and provider != NOT_RECORDED:
            return canonical_transport(provider)
        case _:
            return None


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


def _runner_argv(corpus: Corpus, model: str, extra: Sequence[str]) -> list[str]:
    if not MODEL_ID_RE.fullmatch(model):
        msg = f"model id {model!r} is not a plain id"
        raise WatchError(msg, EXIT_CONFIG)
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
        CorpusError: The run exited non-zero or wrote no readable results.
    """
    out = opts.out_dir / f"{corpus.id}--{model}.json"
    out.unlink(missing_ok=True)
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
    try:
        new = run_corpus(corpus, model, opts, run_cmd)
    except CorpusError as exc:
        return row_head(corpus, "FAILED") | {"reason": exc.reason} | seen
    diff = diff_metrics(corpus, baseline, new)
    failure = _live_failure(corpus, new)
    if failure is not None:
        return row_head(corpus, "FAILED") | {"reason": failure, "diff": diff} | seen
    status = "SMOKE" if opts.smoke and corpus.smoke_args else "RAN"
    return row_head(corpus, status) | {"diff": diff} | seen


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
