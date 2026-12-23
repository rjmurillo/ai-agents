#!/usr/bin/env python3
"""Re-run the pinned eval corpora when a pinned provider ships a new model (issue #8325).

The registry (`evals/model-watch/registry.json`) names the pinned providers,
the model ids already seen, and the enrolled corpora with their saved
baselines. `check` reads a public model catalog and finds each id in a pinned
family that is not known yet and has no watch issue. For each new id it plans
every enrolled corpus with the corpus runner's own `--dry-run`. With `--live`
it runs the corpus and diffs the headline metrics against the saved baseline.
`MODEL_WATCH_LIVE=true` in the environment has the same effect as `--live`,
so a CI repository variable can opt in to spend. Without either, the re-run
is reported as NOT RUN, never as a result.

The catalog is third-party data. A model id must match a strict pattern before
it reaches an argv, and nothing runs through a shell. A catalog that cannot be
read is UNAVAILABLE (exit 3), never "no new model".

Subcommands:
    check      detect new models, then plan or run each enrolled corpus
    auto-runs  list enrolled corpora; `auto-runs off <id>` or `on <id>` sets the opt out

Exit codes (AGENTS.md):
    0 - ok, including "no new model"
    1 - a corpus plan or live re-run failed, or its output was unreadable
    2 - config: bad registry or bad argument
    3 - external: catalog unavailable or malformed, or a GitHub call failed
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from model_watch_registry import (
    DEFAULT_REGISTRY,
    MODEL_ID_RE,
    ConfigError,
    Corpus,
    ExternalError,
    Fetch,
    Registry,
    RunCmd,
    RunResult,
    detect,
    fetch_url,
    forced_models,
    load_catalog,
    load_registry,
    metric_at,
    tail_text,
)
from model_watch_report import GitHubIssues, render_report, write_outputs

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3

DRY_RUN_TIMEOUT_S = 600
FETCH_TIMEOUT_S = 900
LIVE_TIMEOUT_S = 3 * 3600
LIVE_ENV = "MODEL_WATCH_LIVE"
_REPO_ROOT = Path(__file__).resolve().parents[2]


def run_command(argv: Sequence[str], timeout_s: int) -> RunResult:
    """Run one argv through the shared runner, which stops the whole process tree on timeout.

    Returns:
        The exit code (-1 on a timeout or a missing executable) and the captured output.
    """
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    runner = importlib.import_module("scripts.validation.subprocess_runner")
    code, out, err = runner.run_subprocess(list(argv), timeout=timeout_s)
    return RunResult(int(code), str(out), str(err))


def prepare(corpus: Corpus, run_cmd: RunCmd) -> str | None:
    """Fetch the git refs the corpus reads.

    Returns:
        An error string, or None on success.
    """
    if not corpus.prepare_fetch:
        return None
    result = run_cmd(["git", "fetch", "--quiet", "origin", *corpus.prepare_fetch], FETCH_TIMEOUT_S)
    if result.returncode != 0:
        return f"git fetch exit {result.returncode}: {tail_text(result.stderr)}"
    return None


def _runner_argv(corpus: Corpus, model: str, extra: Sequence[str]) -> list[str]:
    if not MODEL_ID_RE.match(model):
        msg = f"model id {model!r} is not a plain id"
        raise ConfigError(msg)
    return [sys.executable, corpus.runner, *corpus.args, "--model", model, *extra]


def _planned_calls(stdout: str) -> int | None:
    try:
        planned = json.loads(stdout).get("planned_calls")
    except (json.JSONDecodeError, AttributeError):
        return None
    return (
        planned
        if isinstance(planned, int) and not isinstance(planned, bool) and planned > 0
        else None
    )


def plan_corpus(corpus: Corpus, model: str, run_cmd: RunCmd) -> dict[str, Any]:
    """Run the corpus's own `--dry-run` for `model`.

    Returns:
        A row with status PLANNED and the planned call count, or FAILED and a reason.
    """
    result = run_cmd(_runner_argv(corpus, model, ["--dry-run"]), DRY_RUN_TIMEOUT_S)
    if result.returncode != 0:
        return {
            "status": "FAILED",
            "reason": f"dry run exit {result.returncode}: {tail_text(result.stderr)}",
        }
    planned = _planned_calls(result.stdout)
    if planned is None:
        return {
            "status": "FAILED",
            "reason": f"dry run printed no planned_calls: {tail_text(result.stdout)}",
        }
    return {"status": "PLANNED", "planned_calls": planned}


def read_baseline(corpus: Corpus, root: Path) -> tuple[dict[str, Any] | None, str | None]:
    """Load the saved baseline and check every metric path resolves in it.

    Returns:
        The baseline JSON and None, or None and an error string.
    """
    try:
        data = json.loads((root / corpus.baseline).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"baseline unreadable: {exc}"
    missing = [name for name, path in corpus.metrics.items() if metric_at(data, path) is None]
    if missing:
        return None, f"baseline lacks metrics: {', '.join(missing)}"
    return data, None


def diff_metrics(
    corpus: Corpus, baseline: dict[str, Any], new: dict[str, Any]
) -> list[dict[str, Any]]:
    """Compare each headline metric.

    Returns:
        One row per metric with the baseline value, the new value, and the change.
    """
    rows = []
    for name, path in corpus.metrics.items():
        old, now = metric_at(baseline, path), metric_at(new, path)
        delta = None if old is None or now is None else round(now - old, 4)
        rows.append({"metric": name, "baseline": old, "new": now, "delta": delta})
    return rows


@dataclass
class CheckOptions:
    """Inputs and switches for one `check` pass."""

    catalog: str
    out_dir: Path
    root: Path
    live: bool = False
    smoke: bool = False
    forced: tuple[str, ...] = ()
    prepared: dict[str, str | None] = field(default_factory=dict)


def run_corpus(
    corpus: Corpus, model: str, opts: CheckOptions, run_cmd: RunCmd
) -> tuple[dict[str, Any] | None, str]:
    """Run the corpus live for `model`.

    Returns:
        The results JSON and "", or None and an error string.
    """
    out = opts.out_dir / f"{corpus.id}--{model}.json"
    extra = ["--output", str(out), *(corpus.smoke_args if opts.smoke else ())]
    result = run_cmd(_runner_argv(corpus, model, extra), LIVE_TIMEOUT_S)
    if result.returncode != 0:
        return None, f"live run exit {result.returncode}: {tail_text(result.stderr)}"
    try:
        text = out.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return None, f"live run wrote no readable results: {exc}"
    try:
        return json.loads(text), ""
    except json.JSONDecodeError as exc:
        return None, f"live run wrote no readable results: {exc}"


def _prepare_once(corpus: Corpus, opts: CheckOptions, run_cmd: RunCmd) -> str | None:
    if corpus.id not in opts.prepared:
        opts.prepared[corpus.id] = prepare(corpus, run_cmd)
    return opts.prepared[corpus.id]


def evaluate_corpus(
    corpus: Corpus, model: str, opts: CheckOptions, run_cmd: RunCmd
) -> dict[str, Any]:
    """Plan one corpus for one new model, and with `opts.live` run it and diff it.

    Returns:
        The corpus row for the report.
    """
    row: dict[str, Any] = {"corpus": corpus.id, "baseline": corpus.baseline}
    if not corpus.auto_run:
        return row | {"status": "OPTED OUT", "reason": "auto_run is false in the registry"}
    baseline, error = read_baseline(corpus, opts.root)
    error = error or _prepare_once(corpus, opts, run_cmd)
    if error or baseline is None:
        return row | {"status": "FAILED", "reason": error or "no baseline"}
    row |= plan_corpus(corpus, model, run_cmd)
    if row["status"] != "PLANNED":
        return row
    if not opts.live:
        return row | {
            "status": "NOT RUN",
            "reason": "live re-run is off; pass --live to spend model calls",
        }
    new, error = run_corpus(corpus, model, opts, run_cmd)
    if new is None:
        return row | {"status": "FAILED", "reason": error}
    status = "SMOKE" if opts.smoke and corpus.smoke_args else "RAN"
    return row | {"status": status, "diff": diff_metrics(corpus, baseline, new)}


def check(
    registry: Registry,
    opts: CheckOptions,
    run_cmd: RunCmd,
    fetch: Fetch,
    issues: GitHubIssues | None,
) -> tuple[dict[str, Any], bool]:
    """Run one full pass.

    `opts.forced` names model ids to re-run even when they are known or
    already have a watch issue, such as a model first seen while live re-runs
    were off. The catalog is not read for them, and no second issue is filed.

    Returns:
        The report, and whether any corpus FAILED.
    """
    handled = issues.handled_models() if issues else set()
    if opts.forced:
        targets, source = forced_models(registry, opts.forced), "not read (--model)"
    else:
        targets, source = detect(registry, load_catalog(opts.catalog, fetch), handled), opts.catalog
    models = []
    for new in targets:
        rows = [evaluate_corpus(c, new.model, opts, run_cmd) for c in registry.corpora]
        models.append({**new.__dict__, "has_issue": new.model in handled, "corpora": rows})
    report = {
        "checked_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%MZ"),
        "catalog": source,
        "live": opts.live,
        "new_models": models,
    }
    return report, any(row["status"] == "FAILED" for m in models for row in m["corpora"])


def cmd_check(
    args: argparse.Namespace, run_cmd: RunCmd, fetch: Fetch, environ: Mapping[str, str]
) -> int:
    """Run `check`.

    Returns:
        1 when any corpus FAILED, else 0.

    Raises:
        ConfigError: `--smoke` was given without live mode.
    """
    registry = load_registry(Path(args.registry))
    live = args.live or environ.get(LIVE_ENV, "").strip().lower() == "true"
    if args.smoke and not live:
        msg = "--smoke needs --live"
        raise ConfigError(msg)
    opts = CheckOptions(
        catalog=args.catalog or registry.catalog_url,
        out_dir=Path(args.out_dir),
        root=Path(args.root),
        live=live,
        smoke=args.smoke,
        forced=tuple(args.model),
    )
    opts.out_dir.mkdir(parents=True, exist_ok=True)
    issues = GitHubIssues(run_cmd, args.repo) if args.file_issues else None
    report, failed = check(registry, opts, run_cmd, fetch, issues)
    write_outputs(report, opts.out_dir, issues, environ)
    print(render_report(report), end="")
    return EXIT_FAILED if failed else EXIT_OK


def cmd_auto_runs(args: argparse.Namespace) -> int:
    """List corpora, or set one corpus's `auto_run` and write the registry back.

    Returns:
        0 on success.

    Raises:
        ConfigError: The corpus id is missing or unknown.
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
        raise ConfigError(msg)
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
            return cmd_check(args, run_cmd, fetch, os.environ if environ is None else environ)
        return cmd_auto_runs(args)
    except ConfigError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except ExternalError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL


if __name__ == "__main__":
    sys.exit(main())
