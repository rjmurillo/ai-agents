"""Read and write the traveler record of one issue: every step of its work in one list.

The record lives in append-only comments on the issue in rjmurillo/ai-agents. The contract
is ``.project-toolkit/factory/dispatcher/traveler-record.md``. Every
command prints JSON.

Usage:
    uv run python scripts/factory/traveler.py show --issue N
    uv run python scripts/factory/traveler.py sync --state-file F [--dry-run]
    uv run python scripts/factory/traveler.py record --issue N --kind K --lane L [...]

EXIT CODES (ADR-035):
    0 - ok
    1 - logic error (an event value is not public or not valid)
    2 - config error (unreadable state file, unknown issue)
    3 - external error (GitHub refused or did not answer)
    4 - auth error (`gh` has no sign-in, or another account)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.ci import merge_tree_materialization as git_runner
from scripts.factory import traveler_events as te
from scripts.factory import traveler_state as ts
from scripts.factory.dispatch_rules import signature
from scripts.factory.dispatcher_state import load_state, save_state
from scripts.factory.loop_core import (
    EXIT_AUTH,
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    Json,
    JsonObject,
    LoopError,
)
from scripts.factory.loop_github import GH_TIMEOUT_SECONDS, gh_call

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    Handler = Callable[[argparse.Namespace], tuple[int, JsonObject]]

SYNC_STEP = "traveler_sync"
# The issues that one sync tries. The rest wait for the next cycle.
MAX_ISSUES = 20
HANG = "timed out"
# The pointer of these kinds does not name the thing that happened.
NEEDS_KEY = ("outcome", "exception_enter", "exception_exit", "config_change")


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def call(args: list[str]) -> Json:
    """Run ``gh``, and report a hang or a missing program like any other GitHub failure.

    Returns:
        The JSON reply.

    Raises:
        LoopError: Exit 3 or 4.
    """
    try:
        return gh_call(args)
    except git_runner.subprocess.TimeoutExpired as exc:
        message = f"gh {HANG} after {GH_TIMEOUT_SECONDS} seconds"
        raise LoopError(EXIT_EXTERNAL, message) from exc
    except OSError as exc:
        message = "cannot run gh. Install the GitHub CLI"
        raise LoopError(EXIT_EXTERNAL, message) from exc


def fetch_record(issue: int) -> te.Record:
    """Read every comment of an issue and join its traveler events.

    Returns:
        The joined record.

    Raises:
        LoopError: Exit 2 when the issue does not exist, and 3 or 4 when GitHub fails.
    """
    endpoint = f"repos/{te.REPO}/issues/{issue}/comments?per_page=100"
    try:
        pages = call(["api", endpoint, "--paginate", "--slurp"])
    except LoopError as exc:
        if "HTTP 404" in exc.message:
            message = f"issue {issue} does not exist in {te.REPO}. Check the number"
            raise LoopError(EXIT_CONFIG, message) from exc
        raise
    rows = [row for page in cast("list[list[JsonObject]]", pages) for row in page]
    return te.fold(rows)


def check_account() -> None:
    """Refuse to post from another account, because a reader rejects such a comment.

    Raises:
        LoopError: Exit 4 when ``gh`` uses another account.
    """
    user = call(["api", "user"])
    login = user.get("login") if isinstance(user, dict) else None
    if login != te.AUTHOR:
        message = f"gh uses the account {login!r}. Run `gh auth switch --user {te.AUTHOR}`"
        raise LoopError(EXIT_AUTH, message)


def post(issue: int, events: list[JsonObject]) -> list[Json]:
    """Post events to an issue.

    Returns:
        The URL of each new comment.
    """
    urls: list[Json] = []
    for body in te.bodies(events, issue):
        endpoint = f"repos/{te.REPO}/issues/{issue}/comments"
        reply = call(["api", endpoint, "-X", "POST", "-f", f"body={body}"])
        urls.append(reply.get("html_url") if isinstance(reply, dict) else None)
    return urls


def cmd_show(args: argparse.Namespace) -> tuple[int, JsonObject]:
    record = fetch_record(args.issue)
    payload = {
        "issue": args.issue,
        "last_recorded_at": record.last_recorded_at,
        "events": record.events,
        "gaps": te.find_gaps(record.events),
        "conflicts": record.conflicts,
        "rejected": record.rejected,
    }
    return EXIT_OK, cast("JsonObject", payload)


def _event_key(args: argparse.Namespace) -> str:
    # `--key` makes the event unique, or a value from the pointer does.
    if args.kind == "verdict" and not (args.pointer and args.head and args.result):
        message = "verdict needs --pointer, --head and --result"
        raise LoopError(EXIT_LOGIC, message)
    page = re.match(rf"{re.escape(te.REPO_URL)}/pull/(\d+)", args.pointer or "")
    number = page[1] if page else None
    derived = {
        "verdict": f"{args.lane}:{args.head}:{args.pointer}",
        "pr": number,
        "merge": number,
        **dict.fromkeys(NEEDS_KEY),
    }
    key = args.key or derived.get(args.kind, args.pointer)
    if key is None:
        needs = "a pull request URL as --pointer, or --key"
        needs = needs if args.kind in {"pr", "merge"} else "--key"
        message = f"{args.kind} needs {needs}. traveler-record.md names the key of each kind"
        raise LoopError(EXIT_LOGIC, message)
    return str(key)


def cmd_record(args: argparse.Namespace) -> tuple[int, JsonObject]:
    """Post one event from a lane that has no state file, or correct a recorded value.

    Returns:
        The exit code and the report.

    Raises:
        LoopError: Exit 1 for a value that is missing or not public, 2 for an issue that does
            not exist, and 3 or 4 when GitHub fails.
    """
    key = _event_key(args)
    names = ("at", "pointer", "result", "head", "config_version", "thread", "detail")
    fields = {name: getattr(args, name) for name in names}
    if args.kind == "outcome":
        if not (args.result and te.utc_time(args.at)):
            message = "outcome needs --result, and the finish time with a time zone as --at"
            raise LoopError(EXIT_LOGIC, message)
        # The ID of a recorded outcome names the one to correct.
        known_ids = {row["id"] for row in fetch_record(args.issue).events}
        if f"outcome:{key}" not in known_ids:
            key = te.outcome_key(key, args.result, args.at)
    event = te.make_event(args.kind, key, args.lane, utc_now(), **fields)
    known = {row["id"]: row for row in fetch_record(args.issue).events}.get(event["id"])
    kept = {name: value for name, value in event.items() if value is not None}
    same = known is not None and {**known, **kept, "recorded_at": None} == {
        **known,
        "recorded_at": None,
    }
    posted: list[Json] = []
    if not same and not args.dry_run:
        check_account()
        posted = post(args.issue, [event])
    return EXIT_OK, {"event": event, "already_recorded": same, "posted": posted}


def _ends_sync(errors: list[LoopError]) -> bool:
    # True when the next issue would meet the same failure as the last one.
    last = errors[-1]
    shared = any(text in last.message.lower() for text in ("rate limit", "cannot run gh"))
    # One hang can belong to one issue. Two cost a minute and point at GitHub.
    hangs = sum(HANG in error.message for error in errors)
    return last.code == EXIT_AUTH or shared or hangs > 1


def _note_failure(state: JsonObject, now: str, problems: list[str]) -> bool:
    """Keep one `failures` row for the sync, so a repeated failure does not fill the list.

    The row has the shape that the dispatch guard keeps. The state is public, and `gh` can name
    a local file in its error, so a hash stands for the text.

    Returns:
        True when the list changed.
    """
    rows = state.get("failures")
    if not problems or not isinstance(rows, list):
        return False
    row: JsonObject = {
        "at": now,
        "source": "traveler",
        "step": SYNC_STEP,
        "count": len(problems),
        "signature": signature("; ".join(problems)),
    }
    older = [item for item in rows if isinstance(item, dict) and item.get("step") == SYNC_STEP]
    if any({**item, "at": now} == row for item in older):
        return False
    state["failures"] = [*(item for item in rows if item not in older), row]
    return True


def _post_new(issue: int, events: list[JsonObject], *, check: bool, dry_run: bool) -> list[Json]:
    # Gives the IDs of the events that the issue did not have.
    fresh = te.unrecorded(fetch_record(issue), events)
    if fresh and not dry_run:
        if check:
            check_account()
        post(issue, fresh)
    return [row["id"] for row in fresh]


def _post_due(
    due: list[int], events: dict[int, list[JsonObject]], *, dry_run: bool
) -> tuple[JsonObject, list[int], dict[int, LoopError]]:
    """Post the new events of each due issue.

    Returns:
        The posted event IDs by issue, the issues that this sync did not try, and the error
        of each issue that failed.
    """
    posted: JsonObject = {}
    waiting = due[MAX_ISSUES:]
    errors: dict[int, LoopError] = {}
    for index, issue in enumerate(due[:MAX_ISSUES]):
        try:
            new = _post_new(issue, events[issue], check=not posted, dry_run=dry_run)
            posted |= {str(issue): new} if new else {}
        except LoopError as exc:
            errors[issue] = LoopError(exc.code, f"issue {issue}: {exc.message}")
            if _ends_sync(list(errors.values())):
                waiting = due[index + 1 :]
                break
    return posted, waiting, errors


def _confirmed(
    old: JsonObject, digests: JsonObject, waiting: list[int], failed: Iterable[int]
) -> JsonObject:
    """Decide which digests the state keeps.

    An issue that this sync did not try keeps its old digest. It loses an old failure mark, so
    the next sync takes it before the issues that failed now.

    Returns:
        The digest for each issue, empty for one that failed.
    """
    # A list keeps the order of the saved keys the same in each run.
    untried = [str(issue) for issue in waiting]
    kept = {name: old[name] for name in untried if old.get(name)}
    tried = {name: value for name, value in digests.items() if name not in untried}
    return {**tried, **kept, **{str(issue): "" for issue in failed}}


def cmd_sync(args: argparse.Namespace) -> tuple[int, JsonObject]:
    """Post what the state record knows and the issues do not.

    An issue whose events did not change since the last confirmed sync costs no GitHub call.

    Returns:
        The exit code and the report.
    """
    state = load_state(args.state_file)
    now = utc_now()
    saved = state.data.get("traveler_sync")
    old = saved if isinstance(saved, dict) else {}
    since = str(old.get("since") or ts.first_time(state.data, now))
    projection = ts.project(state.data, now, since)
    digests: JsonObject = {str(issue): te.digest(rows) for issue, rows in projection.events.items()}
    due = [issue for issue in projection.events if old.get(str(issue)) != digests[str(issue)]]
    # An issue that failed last time goes last, so it cannot hold the others back.
    due.sort(key=lambda issue: (str(issue) in old and not old[str(issue)], issue))
    posted, waiting, errors = _post_due(due, projection.events, dry_run=args.dry_run)
    if not args.dry_run:
        confirmed = {"since": since, **_confirmed(old, digests, waiting, errors)}
        problems = [f"issue {issue}: {error.message}" for issue, error in errors.items()]
        problems += [text for text in projection.warnings if ts.NO_FINISH_TIME not in text]
        if _note_failure(state.data, now, problems) or confirmed != old:
            state.data["traveler_sync"] = confirmed
            save_state(state)
    payload = {
        "posted": posted,
        "unchanged": len(digests) - len(due),
        "skipped_old": projection.skipped_old,
        "failed": list(errors),
        "waiting": cast("list[Json]", waiting),
        "warnings": projection.warnings,
        "error": "; ".join(error.message for error in errors.values()) or None,
        "next": "Store the state and continue the cycle. The next sync tries the other issues."
        if errors
        else None,
    }
    if not errors:
        return EXIT_OK, cast("JsonObject", payload)
    # Exit 2 means that the file did not change, and here the sync saved it.
    signed_out = any(error.code == EXIT_AUTH for error in errors.values())
    return EXIT_AUTH if signed_out else EXIT_EXTERNAL, cast("JsonObject", payload)


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with one subparser per command.

    Returns:
        The parser.
    """
    parser = argparse.ArgumentParser(description="Read and write the traveler record of an issue.")
    sub = parser.add_subparsers(dest="command", required=True)
    show = sub.add_parser("show", help="print every recorded step of one issue, and the gaps")
    show.set_defaults(handler=cmd_show)
    sync = sub.add_parser("sync", help="post the new events of a dispatcher state record")
    sync.set_defaults(handler=cmd_sync)
    sync.add_argument("--state-file", type=Path, required=True, help="state JSON or ledger body")
    record = sub.add_parser("record", help="post one event, for a lane with no state file")
    record.set_defaults(handler=cmd_record)
    for command in (show, record):
        command.add_argument("--issue", type=int, required=True, help="the issue number")
    record.add_argument("--kind", choices=te.KINDS, required=True)
    record.add_argument("--lane", required=True, help="a router.yaml route, or the role that acted")
    record.add_argument("--pointer", help="a page in this repo, a T3 thread or run ID, or a SHA")
    record.add_argument("--key", help="what makes the event unique; most kinds take the pointer")
    record.add_argument("--at", help="when it happened, as an ISO time with a time zone")
    record.add_argument("--result", help="for example approve, changes, merged or abandoned")
    record.add_argument("--head", help="the full PR head SHA, for a verdict or a merge")
    record.add_argument("--config-version", help="the full config version SHA")
    record.add_argument("--thread", help="the thread of a run_start, as its dispatch names it")
    record.add_argument("--detail", help="one word, such as a run kind or an exception name")
    for command in (sync, record):
        command.add_argument("--dry-run", action="store_true", help="post and write nothing")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command and print its JSON.

    Returns:
        The ADR-035 exit code. A failure prints its reason on stderr too.
    """
    args = build_parser().parse_args(argv)
    handler: Handler = args.handler
    try:
        code, payload = handler(args)
    except LoopError as exc:
        cause = f" ({exc.__cause__})" if isinstance(exc.__cause__, OSError | ValueError) else ""
        code, payload = exc.code, {"error": exc.message + cause}
    except OSError as exc:
        code, payload = EXIT_CONFIG, {"error": f"cannot write the state file: {exc}"}
    if payload.get("error"):
        print(payload["error"], file=sys.stderr)
    print(json.dumps(payload, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
