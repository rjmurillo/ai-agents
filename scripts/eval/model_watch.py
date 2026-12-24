#!/usr/bin/env python3
"""Re-run the pinned eval corpora when a pinned provider ships a new model (issue #8325).

The registry (`evals/model-watch/registry.json`) names the pinned providers,
the model ids already seen, and the enrolled corpora with their saved
baselines. `check` reads a public model catalog and finds each id in a pinned
family that is not known yet and has no watch issue. For each new id it plans
every enrolled corpus with the corpus runner's own `--dry-run`, for at most
MAX_PLANNED_MODELS_PER_RUN detected models per run. With `--live` it runs the
corpus and diffs the headline metrics against the saved baseline, for at most
MAX_LIVE_MODELS_PER_RUN model per run: the live slot goes to the first model
that reaches a live run, so a model failing its free steps does not use it.
Both caps take the oldest release first; the rest report DEFERRED and the next
run picks them up.
`MODEL_WATCH_LIVE=true` in the environment has the same effect as `--live`,
so a CI repository variable can opt in to spend. Without either, the re-run
is reported as NOT RUN, never as a result.

The catalog is third-party data. A model id must match a strict pattern before
it reaches an argv, and nothing runs through a shell. A catalog that cannot be
read is UNAVAILABLE (exit 3), never "no new model". Child output is redacted
and escaped before it reaches a report.

With `--file-issues`, a live run files each model's issue as a claim right
before the model's first live corpus run, after the issue list is read again
(a model another run filed is DEFERRED; GitHub has no create-if-absent call, so
the claim narrows the race to about one `gh` round trip) and after a run clock
check (a model is DEFERRED when the time since `check` started plus one live
budget exceeds the job budget minus a 15 min reserve), and replaces the body with the final
report when the model's corpora finish. A failed claim raises before any spend.
A failed final edit marks the model `claimed`, records `issue_error`, keeps
going, and makes the run exit 3. A non-live run files after the rows. A
`--smoke` run files nothing. A model with a FAILED row that never reached a
live run (dry run, baseline, or fetch, all free) is not filed, so the next run
retries it; it also leaves the live slot to the next target. A model with a
claim keeps its issue even when a row FAILED, so a model gets at most one
automatic paid attempt; its issue says how to re-run it by hand, and the job
exits 1. Any error, in or before the model loop, still writes the report files
with an `error` field, and edits each unfinished claim to a stop notice.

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
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from model_watch_catalog import Fetch, fetch_url, forced_models, load_catalog, scan
from model_watch_corpus import (
    RACED_REASON,
    CheckOptions,
    evaluate_corpus,
    live_budget_s,
    row_head,
    run_transport,
)
from model_watch_gate import GateConfig, LiveGate
from model_watch_registry import (
    DEFAULT_REGISTRY,
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    Corpus,
    NewModel,
    Registry,
    RunCmd,
    WatchError,
    load_registry,
)
from model_watch_report import (
    CorpusRow,
    GitHubIssues,
    ModelEntry,
    ProviderCount,
    Report,
    render_report,
    write_outputs,
)
from model_watch_run import redact_text, redacting, run_command

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

EXIT_OK = 0
EXIT_FAILED = 1

LIVE_ENV = "MODEL_WATCH_LIVE"
MAX_LIVE_MODELS_PER_RUN = 1
MAX_PLANNED_MODELS_PER_RUN = 5
UNFILED_STATUSES = frozenset({"DEFERRED", "SMOKE"})


class Tools(NamedTuple):
    """The seams one `check` pass calls through."""

    run_cmd: RunCmd
    fetch: Fetch
    issues: GitHubIssues | None
    gate: LiveGate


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
        return f"live cap of {MAX_LIVE_MODELS_PER_RUN} model per run; the next run picks it up"
    if index >= MAX_PLANNED_MODELS_PER_RUN:
        return f"plan cap of {MAX_PLANNED_MODELS_PER_RUN} models per run; the next run picks it up"
    return ""


def _deferred_rows(corpora: list[Corpus], reason: str) -> list[CorpusRow]:
    return [row_head(corpus, "DEFERRED") | {"reason": reason} for corpus in corpora]


def _stop_after_failed_edit(
    model: str, url: str, error: str, opts: CheckOptions, tools: Tools
) -> str:
    """Try a stop notice so the claim does not stay "in progress" after a failed final edit.

    Returns:
        The final edit error, plus the notice error when the notice failed too.
    """
    if tools.issues is None:
        return error
    try:
        tools.issues.stop_claim(model, url, opts.out_dir, error)
    except (WatchError, OSError) as exc:
        return f"{error}; stop notice failed: {exc}"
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
    registry: Registry,
    new: NewModel,
    opts: CheckOptions,
    tools: Tools,
    partial: tuple[list[CorpusRow], Report, set[str]],
) -> None:
    """Evaluate each corpus into `rows`; on an exception, record the finished rows first.

    A stopped run keeps the rows already paid for, and the claim URL, in the report.
    """
    rows, report, handled = partial
    try:
        for corpus in registry.corpora:
            rows += [evaluate_corpus(corpus, new.model, opts, tools.run_cmd)]
    except Exception:
        entry = _entry(new, rows, existing=new.model in handled)
        claim_url = tools.gate.claim_url(new.model)
        if claim_url is not None:
            entry["issue"] = "claimed"
            entry["claim_url"] = claim_url
        report["new_models"].append(entry)
        raise


def _run_models(registry: Registry, opts: CheckOptions, tools: Tools, report: Report) -> None:
    handled = tools.issues.handled_models() if tools.issues else set()
    tools.gate.set_known(handled)
    for index, new in enumerate(_select_targets(registry, opts, tools, handled, report)):
        rows: list[CorpusRow] = []
        if reason := _defer_reason(opts, tools, index):
            rows = _deferred_rows(registry.corpora, reason)
        else:
            _evaluate_all(registry, new, opts, tools, (rows, report, handled))
        entry = _entry(new, rows, existing=new.model in handled)
        report["new_models"].append(entry)
        _file_issue(entry, opts, tools, report["checked_at"])


def check(
    registry: Registry, opts: CheckOptions, tools: Tools, environ: Mapping[str, str]
) -> tuple[Report, bool]:
    """Run one full pass, filing each model's issue as soon as its corpora finish.

    `opts.forced` names model ids to re-run even when they are known or
    already have a watch issue, such as a model first seen while live re-runs
    were off. The catalog is not read for them, they are not capped, and no
    second issue is filed. Any error, before or inside the model loop, is
    written to the report's `error` field and the report files are written
    before it propagates.

    Returns:
        The report, and whether any corpus FAILED.
    """
    report = Report(
        checked_at=dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%MZ"),
        catalog=opts.catalog,
        live=opts.live,
        providers=[],
        new_models=[],
    )
    tools.gate.start()
    try:
        _run_models(registry, opts, tools, report)
    except Exception as exc:
        report["error"] = redact_text(str(exc) or type(exc).__name__, environ)
        _close_claims(report, opts, tools)
        raise
    finally:
        write_outputs(report, opts.out_dir, environ)
    failed = any(row["status"] == "FAILED" for m in report["new_models"] for row in m["corpora"])
    return report, failed


def cmd_check(
    args: argparse.Namespace,
    run_cmd: RunCmd,
    fetch: Fetch,
    environ: Mapping[str, str],
    clock: Callable[[], float],
) -> int:
    """Run `check`.

    Returns:
        3 when a final issue edit failed, else 1 when any corpus FAILED, else 0.

    Raises:
        WatchError: `--smoke` was given without live mode (exit code 2).
    """
    registry = load_registry(Path(args.registry))
    live = args.live or environ.get(LIVE_ENV, "").strip().lower() == "true"
    if args.smoke and not live:
        msg = "--smoke needs --live"
        raise WatchError(msg, EXIT_CONFIG)
    safe_run = redacting(run_cmd, environ)
    issues = GitHubIssues(safe_run, args.repo) if args.file_issues else None
    forced = tuple(dict.fromkeys(args.model))
    out_dir = Path(args.out_dir)
    config = GateConfig(
        out_dir, bool(forced), not args.smoke, live_budget_s(registry.corpora), clock
    )
    gate = LiveGate(issues, config)
    opts = CheckOptions(
        catalog=args.catalog or registry.catalog_url,
        out_dir=out_dir,
        root=Path(args.root),
        prepared={},
        live_gate=gate,
        transport=run_transport(environ),
        live=live,
        smoke=args.smoke,
        forced=forced,
    )
    opts.out_dir.mkdir(parents=True, exist_ok=True)
    report, failed = check(registry, opts, Tools(safe_run, fetch, issues, gate), environ)
    print(render_report(report), end="")
    code = EXIT_FAILED if failed else EXIT_OK
    if any("issue_error" in model for model in report["new_models"]):
        code = EXIT_EXTERNAL
    return int(code)


def write_registry(path: Path, text: str) -> None:
    """Replace the registry file in one step: write a sibling temp file, then `os.replace`.

    Raises:
        WatchError: The write or the replace failed; the old file is untouched (exit code 2).
    """
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(name)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
        tmp.chmod(path.stat().st_mode & 0o777)
        tmp.replace(path)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        msg = f"cannot write registry {path}: {exc}"
        raise WatchError(msg, EXIT_CONFIG) from exc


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
    write_registry(registry.path, json.dumps(registry.raw, indent=2) + "\n")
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
    clock: Callable[[], float] = time.monotonic,
) -> int:
    """Parse arguments and run one subcommand; `clock` times the run for the job budget.

    Returns:
        The exit code from the module docstring.
    """
    args = build_parser().parse_args(argv)
    try:
        if args.command == "check":
            env = environ if environ is not None else os.environ
            return cmd_check(args, run_cmd, fetch, env, clock)
        return cmd_auto_runs(args)
    except WatchError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return int(exc.exit_code)


if __name__ == "__main__":
    sys.exit(main())
