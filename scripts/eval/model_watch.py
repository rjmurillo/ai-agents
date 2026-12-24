#!/usr/bin/env python3
"""Re-run the pinned eval corpora when a pinned provider ships a new model (issue #8325).

The registry (`evals/model-watch/registry.json`) names the pinned providers,
the model ids already seen, and the enrolled corpora with their saved
baselines. `check` reads a public model catalog and finds each id in a pinned
family that is not known yet and has no watch issue. For each new id it plans
every enrolled corpus with the corpus runner's own `--dry-run`. With `--live`
it runs the corpus and diffs the headline metrics against the saved baseline,
for at most MAX_LIVE_MODELS_PER_RUN detected models per run, oldest release
first; the rest report DEFERRED and the next run picks them up.
`MODEL_WATCH_LIVE=true` in the environment has the same effect as `--live`,
so a CI repository variable can opt in to spend. Without either, the re-run
is reported as NOT RUN, never as a result.

The catalog is third-party data. A model id must match a strict pattern before
it reaches an argv, and nothing runs through a shell. A catalog that cannot be
read is UNAVAILABLE (exit 3), never "no new model". Child output is redacted
before it reaches a report.

With `--file-issues`, each model's issue is filed as soon as its corpora
finish, unless a row FAILED or was DEFERRED. Such a model has no issue, so the
next scheduled run finds it again.

Subcommands:
    check      detect new models, then plan or run each enrolled corpus
    auto-runs  list enrolled corpora; `auto-runs off <id>` or `on <id>` sets the opt out

Exit codes (AGENTS.md):
    0 - ok, including "no new model"
    1 - a corpus plan or live re-run failed, or its output was unreadable or lacked a metric
    2 - config: bad registry or bad argument
    3 - external: catalog unavailable or malformed, or a GitHub call failed
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from model_watch_registry import (
    DEFAULT_REGISTRY,
    EXIT_CONFIG,
    MODEL_ID_RE,
    Corpus,
    CorpusError,
    Fetch,
    JsonValue,
    NewModel,
    Registry,
    RunCmd,
    WatchError,
    detect,
    fetch_url,
    forced_models,
    load_catalog,
    load_registry,
    metric_at,
    parse_json,
    tail_text,
)
from model_watch_report import (
    CorpusRow,
    GitHubIssues,
    MetricDiff,
    ModelEntry,
    Report,
    render_report,
    write_outputs,
)
from model_watch_run import redacting, run_command

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

EXIT_OK = 0
EXIT_FAILED = 1

DRY_RUN_TIMEOUT_S = 600
FETCH_TIMEOUT_S = 900
LIVE_TIMEOUT_S = 90 * 60
LIVE_ENV = "MODEL_WATCH_LIVE"
MAX_LIVE_MODELS_PER_RUN = 1
UNFILED_STATUSES = frozenset({"FAILED", "DEFERRED", "SMOKE"})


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


class CheckOptions(NamedTuple):
    """Inputs and switches for one `check` pass.

    `prepared` maps a corpus id to the reason its fetch failed, or "" when it
    succeeded, so each corpus is fetched once across all new models.
    """

    catalog: str
    out_dir: Path
    root: Path
    prepared: dict[str, str]
    live: bool = False
    smoke: bool = False
    forced: tuple[str, ...] = ()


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


def _head(corpus: Corpus, status: str) -> CorpusRow:
    return CorpusRow(corpus=corpus.id, baseline=corpus.baseline, status=status)


def evaluate_corpus(corpus: Corpus, model: str, opts: CheckOptions, run_cmd: RunCmd) -> CorpusRow:
    """Plan one corpus for one new model, and with `opts.live` run it and diff it.

    Returns:
        The corpus row for the report.
    """
    if not corpus.auto_run:
        return _head(corpus, "OPTED OUT") | {"reason": "auto_run is false in the registry"}
    try:
        baseline = read_baseline(corpus, opts.root)
        _prepare_once(corpus, opts, run_cmd)
        planned = plan_corpus(corpus, model, run_cmd)
    except CorpusError as exc:
        return _head(corpus, "FAILED") | {"reason": exc.reason}
    if not opts.live:
        reason = "live re-run is off; pass --live to spend model calls"
        return _head(corpus, "NOT RUN") | {"planned_calls": planned, "reason": reason}
    try:
        new = run_corpus(corpus, model, opts, run_cmd)
    except CorpusError as exc:
        return _head(corpus, "FAILED") | {"planned_calls": planned, "reason": exc.reason}
    return _live_row(corpus, opts, planned, diff_metrics(corpus, baseline, new), new)


def _live_failure(corpus: Corpus, new: JsonValue) -> str | None:
    missing = next((path for path in corpus.metrics.values() if metric_at(new, path) is None), None)
    if missing is not None:
        return f"metric {missing} missing in the new result"
    counts = [n for path in corpus.error_paths if (n := metric_at(new, path)) is not None]
    if corpus.error_paths and not counts:
        return "no error_paths resolve in the new result"
    errored = int(sum(counts))
    return f"{errored} errored calls in the new result" if errored > 0 else None


def _live_row(
    corpus: Corpus, opts: CheckOptions, planned: int, diff: list[MetricDiff], new: JsonValue
) -> CorpusRow:
    failure = _live_failure(corpus, new)
    if failure is not None:
        return _head(corpus, "FAILED") | {"planned_calls": planned, "reason": failure, "diff": diff}
    status = "SMOKE" if opts.smoke and corpus.smoke_args else "RAN"
    return _head(corpus, status) | {"planned_calls": planned, "diff": diff}


class Tools(NamedTuple):
    """The seams one `check` pass calls through."""

    run_cmd: RunCmd
    fetch: Fetch
    issues: GitHubIssues | None


def _release_order(model: NewModel) -> tuple[bool, str, str]:
    return (model.release_date == "unknown", model.release_date, model.model)


def _deferred_rows(corpora: list[Corpus]) -> list[CorpusRow]:
    reason = f"live cap of {MAX_LIVE_MODELS_PER_RUN} model per run; the next run picks it up"
    return [_head(corpus, "DEFERRED") | {"reason": reason} for corpus in corpora]


def _file_issue(entry: ModelEntry, opts: CheckOptions, tools: Tools, checked_at: str) -> None:
    statuses = {row["status"] for row in entry["corpora"]}
    if tools.issues is None or entry["has_issue"] or statuses & UNFILED_STATUSES:
        return
    if not tools.issues.file_if_new(entry, opts.out_dir, checked_at):
        entry["has_issue"] = True


def check(
    registry: Registry, opts: CheckOptions, tools: Tools, environ: Mapping[str, str]
) -> tuple[Report, bool]:
    """Run one full pass, filing each model's issue as soon as its corpora finish.

    `opts.forced` names model ids to re-run even when they are known or
    already have a watch issue, such as a model first seen while live re-runs
    were off. The catalog is not read for them, they are not capped, and no
    second issue is filed. A live run on a detected pass evaluates the first
    MAX_LIVE_MODELS_PER_RUN models by release date; the rest are DEFERRED.
    The report files are written even when a later model raises.

    Returns:
        The report, and whether any corpus FAILED.
    """
    handled = tools.issues.handled_models() if tools.issues else set()
    if opts.forced:
        targets, source = forced_models(registry, opts.forced), "not read (--model)"
    else:
        found = detect(registry, load_catalog(opts.catalog, tools.fetch), handled)
        targets, source = sorted(found, key=_release_order), opts.catalog
    report = Report(
        checked_at=dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%MZ"),
        catalog=source,
        live=opts.live,
        new_models=[],
    )
    try:
        for index, new in enumerate(targets):
            capped = opts.live and not opts.forced and index >= MAX_LIVE_MODELS_PER_RUN
            rows = (
                _deferred_rows(registry.corpora)
                if capped
                else [evaluate_corpus(c, new.model, opts, tools.run_cmd) for c in registry.corpora]
            )
            entry = ModelEntry(**new._asdict(), has_issue=new.model in handled, corpora=rows)
            report["new_models"].append(entry)
            _file_issue(entry, opts, tools, report["checked_at"])
    finally:
        write_outputs(report, opts.out_dir, environ)
    failed = any(row["status"] == "FAILED" for m in report["new_models"] for row in m["corpora"])
    return report, failed


def cmd_check(
    args: argparse.Namespace, run_cmd: RunCmd, fetch: Fetch, environ: Mapping[str, str]
) -> int:
    """Run `check`.

    Returns:
        1 when any corpus FAILED, else 0.

    Raises:
        WatchError: `--smoke` was given without live mode (exit code 2).
    """
    registry = load_registry(Path(args.registry))
    live = args.live or environ.get(LIVE_ENV, "").strip().lower() == "true"
    if args.smoke and not live:
        msg = "--smoke needs --live"
        raise WatchError(msg, EXIT_CONFIG)
    opts = CheckOptions(
        catalog=args.catalog or registry.catalog_url,
        out_dir=Path(args.out_dir),
        root=Path(args.root),
        prepared={},
        live=live,
        smoke=args.smoke,
        forced=tuple(dict.fromkeys(args.model)),
    )
    opts.out_dir.mkdir(parents=True, exist_ok=True)
    safe_run = redacting(run_cmd, environ)
    issues = GitHubIssues(safe_run, args.repo) if args.file_issues else None
    report, failed = check(registry, opts, Tools(safe_run, fetch, issues), environ)
    print(render_report(report), end="")
    return EXIT_FAILED if failed else EXIT_OK


def cmd_auto_runs(args: argparse.Namespace) -> int:
    """List corpora, or set one corpus's `auto_run` and write the registry back.

    Returns:
        0 on success.

    Raises:
        WatchError: The corpus id is missing or unknown (exit code 2).
    """
    registry = load_registry(Path(args.registry))
    if args.action is None:
        for corpus in registry.corpora:
            print(f"{corpus.id}\t{'on' if corpus.auto_run else 'off'}\t{corpus.baseline}")
        return EXIT_OK
    matches = [c for c in registry.raw["corpora"] if args.corpus and c.get("id") == args.corpus]
    if not matches:
        known = [c.id for c in registry.corpora]
        msg = f"auto-runs {args.action} needs a known corpus id; known: {known}"
        raise WatchError(msg, EXIT_CONFIG)
    matches[0]["auto_run"] = args.action == "on"
    registry.path.write_text(json.dumps(registry.raw, indent=2) + "\n", encoding="utf-8")
    print(f"{args.corpus}\t{args.action}")
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser.

    Returns:
        The parser with the `check` and `auto-runs` subcommands.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", maxsplit=1)[0])
    parser.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    sub = parser.add_subparsers(dest="command", required=True)
    chk = sub.add_parser("check", help="detect new models, then plan or run each enrolled corpus")
    chk.add_argument(
        "--catalog", help="https URL or local JSON file; default is the registry catalog_url"
    )
    chk.add_argument("--out-dir", default="model-watch-out")
    chk.add_argument(
        "--root", default=".", help="repository root that baseline paths resolve against"
    )
    chk.add_argument(
        "--live", action="store_true", help="spend model calls: run each planned corpus"
    )
    chk.add_argument(
        "--smoke", action="store_true", help="in live mode, run each corpus's smoke_args subset"
    )
    chk.add_argument(
        "--file-issues",
        action="store_true",
        help="skip models with a watch issue; file one per new model",
    )
    chk.add_argument(
        "--model",
        action="append",
        default=[],
        help="re-run this id even if known or filed; repeatable; skips the catalog",
    )
    chk.add_argument("--repo", help="owner/name for gh; default is the current repository")
    auto = sub.add_parser(
        "auto-runs", help="list corpora, or turn one corpus's auto re-run on or off"
    )
    auto.add_argument("action", nargs="?", choices=["on", "off"])
    auto.add_argument("corpus", nargs="?")
    return parser


def main(
    argv: Sequence[str] | None = None,
    run_cmd: RunCmd = run_command,
    fetch: Fetch = fetch_url,
    environ: Mapping[str, str] | None = None,
) -> int:
    """Parse arguments and run one subcommand.

    Returns:
        The exit code from the module docstring.
    """
    args = build_parser().parse_args(argv)
    try:
        if args.command == "check":
            return cmd_check(args, run_cmd, fetch, environ if environ is not None else os.environ)
        return cmd_auto_runs(args)
    except WatchError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return int(exc.exit_code)


if __name__ == "__main__":
    sys.exit(main())
