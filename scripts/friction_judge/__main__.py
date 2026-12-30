"""Command line for one friction judge cycle.

Run from the repository root:

    uv run --frozen python -m scripts.friction_judge scan --run-dir DIR
    uv run --frozen python -m scripts.friction_judge ingest --run-dir DIR --verdicts FILE
    uv run --frozen python -m scripts.friction_judge file --run-dir DIR [--dry-run]
    uv run --frozen python -m scripts.friction_judge record --run-dir DIR --scan-started ISO
    uv run --frozen python -m scripts.friction_judge queue
    uv run --frozen python -m scripts.friction_judge recurrence --key KEY [--since ISO]
        [--until ISO] [--sessions N] [--merged-at ISO]

Each step prints one JSON object on stdout. ``queue`` is read-only: it prints the issue
queue health line, the drift findings, the unmilestoned issues, the orphan candidates,
the monthly changes-requested rate of merged pull requests, and the factory's attempts per
merged pull request in the last week. Drift is a finding in the JSON, not an exit code. So is
an outage of the rate read alone, or a dispatcher ledger that gives no attempts.
``recurrence`` is read-only too: it recounts one scorer pattern from the judge ledger, one
tool failure from the transcripts, or one red workflow from the Actions history, and lists
every run behind both counts. With ``--merged-at`` it tests whether fewer of the first 100
runs after a merge failed than chance gives, from the rate of the 7 days before it.

EXIT CODES (ADR-035):
    0 - Success. ``record`` exits 0 for every decision, abort included; read ``decision.action``.
    1 - Logic: the ledger records an abort, a verdict breaks its contract, a step
        ran out of order, a finding has no run total (``scan``) or a cost unit the
        factory loop does not know, or a body breaks
        friction schema v1 (``file`` and ``record`` create nothing; the error names each key).
    2 - Usage or configuration: bad arguments, unreadable config, an invalid factory loop
        blueprint, a run directory that is not empty or that an older judge scanned.
    3 - External: GitHub failed, or the source of a ``recurrence`` key is unavailable.
    4 - Authentication: GitHub rejected the credentials. ``queue`` still prints its report
        when only the rate read was denied.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.factory.loop_core import LoopError
from scripts.factory.violations_ledger import LedgerError
from scripts.friction_judge import cycle, queue_health, recount, recurrence, settlements
from scripts.friction_judge.filing_gate import FilingGateError
from scripts.friction_judge.findings import (
    CostUnitError,
    FindingCountsError,
    FindingsVersionError,
)
from scripts.friction_judge.github_io import GitHub, GitHubError, token_denied
from scripts.friction_judge.sources import iso_z
from scripts.friction_judge.transcripts import run_tokens, scan_transcript

if TYPE_CHECKING:
    from scripts.friction_judge.queue_health import QueueReport
    from scripts.friction_judge.schema import (
        Config,
        CycleRecord,
        DispatcherLedger,
        FilingPlan,
        IngestResult,
        JsonObject,
        MergeReport,
        PatternReport,
        ScanResult,
    )


def _pair(value: str) -> tuple[str, int]:
    key, sep, number = value.partition("=")
    if not sep or not number.isdigit():
        message = f"expected KEY=ISSUE_NUMBER, got {value!r}"
        raise argparse.ArgumentTypeError(message)
    return key, int(number)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="friction_judge",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", type=Path, default=cycle.DEFAULT_CONFIG)
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="read the sources and write findings and samples")
    scan.add_argument(
        "--run-dir", type=Path, required=True, help="new or empty directory outside the repository"
    )
    ingest = sub.add_parser("ingest", help="turn scorer verdicts into findings")
    ingest.add_argument("--run-dir", type=Path, required=True)
    ingest.add_argument("--verdicts", type=Path, required=True, help="JSON list of verdicts")
    file_cmd = sub.add_parser("file", help="dedupe and file the findings")
    file_cmd.add_argument("--run-dir", type=Path, required=True)
    file_cmd.add_argument("--dry-run", action="store_true")
    file_cmd.add_argument(
        "--duplicate", type=_pair, action="append", default=[], metavar="KEY=ISSUE"
    )
    file_cmd.add_argument("--file-anyway", action="append", default=[], metavar="KEY")
    rec = sub.add_parser("record", help="append the cycle to the ledger and decide the cadence")
    rec.add_argument("--run-dir", type=Path, required=True)
    rec.add_argument(
        "--scan-started",
        default="",
        help="ISO time the cycle started; earlier tokens in the transcript do not count",
    )
    rec.add_argument(
        "--scan-transcript",
        type=Path,
        help="this run's transcript; default: the one written since --scan-started",
    )
    rec.add_argument("--dry-run", action="store_true")
    sub.add_parser("queue", help="read the issue queue and report its health and drift")
    again = sub.add_parser("recurrence", help="recount one key from its source")
    again.add_argument(
        "--key",
        required=True,
        help="scorer:<scorer>:pattern:<pattern>, transcripts:tool-failure:<hash>, "
        "or actions:red:<workflow>",
    )
    again.add_argument(
        "--since",
        type=_utc,
        help="count rows from this ISO time on, without a session that has an earlier row",
    )
    again.add_argument(
        "--until",
        type=_utc,
        help="count rows that end before this ISO time; default: now",
    )
    again.add_argument("--sessions", type=int, help="count only the first N scored sessions")
    again.add_argument(
        "--merged-at",
        type=_utc,
        help="test the first 100 runs after this ISO time against the 7 days before it",
    )
    return parser


def _utc(value: str) -> str:
    # Row times are UTC with a Z, and they compare as text.
    return iso_z(datetime.fromisoformat(value).astimezone(UTC))


def _dispatcher_ledger(config: Config) -> DispatcherLedger | None:
    # The key is optional. A partial one would crash the report after every other read.
    if "dispatcher_ledger" not in config:
        return None
    ledger = config["dispatcher_ledger"]
    fields = cast("JsonObject", ledger if isinstance(ledger, dict) else {})
    numbers = [fields.get(key) for key in ("issue", "state_comment")]
    author = fields.get("author")
    if not all(isinstance(n, int) for n in numbers) or not isinstance(author, str) or not author:
        message = (
            "config dispatcher_ledger needs the integers issue and state_comment "
            f"and the string author, got {ledger!r}"
        )
        raise cycle.CycleError(message, 2)
    return ledger


def _recurrence(
    config: Config, gh: GitHub, now: datetime, args: argparse.Namespace
) -> PatternReport | MergeReport:
    host = recount.Host(config, gh, cycle.environment())
    period = recurrence.Period(args.since, args.until, args.sessions)
    if args.merged_at and any(period):
        message = "--merged-at sets both periods; it takes no --since, --until, or --sessions"
        raise cycle.CycleError(message, 2)
    try:
        if args.merged_at:
            return recount.compare(host, now, args.key, args.merged_at)
        return recount.report(host, now, args.key, period)
    except recount.SourceError as exc:
        raise cycle.CycleError(str(exc), 3) from exc
    except ValueError as exc:
        raise cycle.CycleError(str(exc), 2) from exc
    except GitHubError as exc:
        denied = exc.exit_code == queue_health.AUTH_EXIT or token_denied(str(exc))
        message = f"GitHub failed while counting: {exc}"
        raise cycle.CycleError(message, queue_health.AUTH_EXIT if denied else 3) from exc


def _dispatch(
    args: argparse.Namespace,
) -> (
    ScanResult | IngestResult | FilingPlan | CycleRecord | QueueReport | PatternReport | MergeReport
):
    config = cycle.load_config(args.config)
    gh = GitHub(
        config["repo"]["owner"], config["repo"]["name"], milestone=config["milestone_default"]
    )
    now = datetime.now(UTC)
    if args.command == "queue":
        ledger = _dispatcher_ledger(config)
        return queue_health.report(gh, now, config["release_milestone"], ledger)
    if args.command == "recurrence":
        return _recurrence(config, gh, now, args)
    if args.command == "scan":
        env = cycle.environment()
        return cycle.scan(config, gh, cycle.prepare_run_dir(args.run_dir), now, env)
    if args.command == "ingest":
        return cycle.ingest(config, args.run_dir, cycle.load_verdicts(args.verdicts))
    if args.command == "file":
        return cycle.file_findings(
            config,
            gh,
            args.run_dir,
            dry_run=args.dry_run,
            duplicates=dict(args.duplicate),
            file_anyway=set(args.file_anyway),
            env=cycle.environment(),
        )
    root_env = config["sources"]["transcripts"]["root_env"]
    started = datetime.fromisoformat(args.scan_started) if args.scan_started else None
    transcript = args.scan_transcript or scan_transcript(
        cycle.environment(), Path.cwd(), root_env, started
    )
    tokens: int | None = None
    if transcript:
        tokens = run_tokens(transcript, args.scan_started)
    return cycle.record(config, gh, args.run_dir, scan_tokens=tokens, now=now, dry_run=args.dry_run)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = _dispatch(args)
    except LoopError as exc:
        print(json.dumps({"error": str(exc), "details": exc.details}), file=sys.stderr)
        return exc.code
    except (cycle.CycleError, LedgerError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return exc.code
    except FilingGateError as exc:
        print(json.dumps({"error": str(exc), "findings": exc.problems}), file=sys.stderr)
        return 1
    except (CostUnitError, FindingCountsError, settlements.ReviewError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, FindingsVersionError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return queue_health.AUTH_EXIT if result.get("changes_requested_denied") else 0


if __name__ == "__main__":
    sys.exit(main())
