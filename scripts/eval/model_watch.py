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
`MODEL_WATCH_LIVE=true` has the same effect as `--live` on a by-hand run. The
workflow sets neither: CI makes no live runs, and a live run is a subscription
run (`EVAL_PROVIDER=claude-cli`). Without either, the re-run reports NOT RUN.

The catalog is third-party data. A model id must match a strict pattern before
it reaches an argv, and nothing runs through a shell. A catalog that cannot be
read is UNAVAILABLE (exit 3), never "no new model". Child output is redacted
and escaped before it reaches a report.

With `--file-issues` each model gets a watch issue (with `--file-issues-ref`,
only on that ref or a schedule); `model_watch_check.py` owns
the claim, cap, and stop rules and its docstring states them.

Subcommands:
    check      detect new models, then plan or run each enrolled corpus
    auto-runs  list enrolled corpora; `auto-runs off <id>` or `on <id>` sets the opt out

Exit codes (AGENTS.md):
    0 - ok, including "no new model"
    1 - a corpus plan or live re-run failed, or its output was unreadable or lacked a metric
    2 - config: bad registry, bad argument, or an --out-dir or report that cannot be written
    3 - external: catalog unavailable or malformed, or a GitHub call failed
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING

from model_watch_catalog import Fetch, fetch_url
from model_watch_check import Tools, check
from model_watch_corpus import CREDENTIAL_REASON, CheckOptions, live_budget_s
from model_watch_fidelity import fidelity_line
from model_watch_gate import GateConfig, LiveGate
from model_watch_issues import GitHubIssues
from model_watch_registry import (
    DEFAULT_REGISTRY,
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    WatchError,
    load_registry,
)
from model_watch_report import md_code, render_report, run_url
from model_watch_run import redacting, run_command
from model_watch_transport import DEFAULT_TRANSPORT, has_api_key, run_transport

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from model_watch_report import Report
    from model_watch_values import RunCmd

EXIT_OK = 0
EXIT_FAILED = 1

LIVE_ENV = "MODEL_WATCH_LIVE"
REF_ENV, EVENT_ENV = "GITHUB_REF", "GITHUB_EVENT_NAME"
CREDENTIAL_WARNING = (
    "::warning title=model-watch::live run needs EVAL_PROVIDER=claude-cli; new models were deferred"
)


def _keyless(environ: Mapping[str, str]) -> bool:
    """Say whether the default Anthropic transport would run with no API key.

    Returns:
        True when the transport is the default one and no API key is found.
    """
    return run_transport(environ) == DEFAULT_TRANSPORT and not has_api_key(environ)


def _issue_note(args: argparse.Namespace, environ: Mapping[str, str]) -> str:
    """Explain why this run files no watch issues.

    `--file-issues-ref REF` files only when `GITHUB_REF` equals REF or the run is
    a schedule (GitHub runs those on the default branch), else report-only.

    Returns:
        The note for the report, or "" when the run may file issues.
    """
    target, ref = args.file_issues_ref, environ.get(REF_ENV, "")
    scheduled = environ.get(EVENT_ENV) == "schedule"
    if not args.file_issues or target is None or ref == target or scheduled:
        return ""
    where = md_code(ref) or "an unknown ref"
    return f"issues not filed: this run is on {where}, not {md_code(target)}"


def _credential_deferred(report: Report) -> bool:
    return any(
        row.get("reason") == CREDENTIAL_REASON
        for model in report["new_models"]
        for row in model["corpora"]
    )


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
        WatchError: `--smoke` without live mode, or an unusable `--out-dir` or report (exit 2).
    """
    registry = load_registry(Path(args.registry))
    live = args.live or environ.get(LIVE_ENV, "").strip().lower() == "true"
    if args.smoke and not live:
        msg = "--smoke needs --live"
        raise WatchError(msg, EXIT_CONFIG)
    safe_run = redacting(run_cmd, environ)
    note = _issue_note(args, environ)
    issues = None
    if args.file_issues and not note:
        issues = GitHubIssues(safe_run, args.repo, run_url(environ))
    forced = tuple(dict.fromkeys(args.model))
    out_dir = Path(args.out_dir)
    config = GateConfig(
        out_dir,
        bool(forced),
        not args.smoke,
        live_budget_s(registry.corpora),
        clock,
        _keyless(environ),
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
        clock=clock,
        notes=(note,) if note else (),
    )
    tools = Tools(safe_run, fetch, issues, gate, fidelity_line)
    report, failed = check(registry, opts, tools, environ)
    print(render_report(report), end="")
    if _credential_deferred(report):
        print(CREDENTIAL_WARNING)
    code = EXIT_FAILED if failed else EXIT_OK
    if any("issue_error" in model for model in report["new_models"]):
        code = EXIT_EXTERNAL
    return code


def _fill(handle: int, text: str) -> None:
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write(text)


def write_registry(path: Path, text: str) -> None:
    """Replace the registry file in one step: write a sibling temp file, then `os.replace`.

    Raises:
        WatchError: The write or the replace failed; the old file is untouched (exit code 2).
    """
    tmp: Path | None = None
    try:
        handle, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        tmp = Path(name)
        _fill(handle, text)
        tmp.chmod(path.stat().st_mode & 0o777)
        tmp.replace(path)
    except OSError as exc:
        if tmp is not None:
            with contextlib.suppress(OSError):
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
        "--file-issues-ref",
        metavar="REF",
        help="with --file-issues, file only on a schedule or when GITHUB_REF is REF; else report",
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
