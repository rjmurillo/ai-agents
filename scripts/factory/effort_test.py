"""Assign and report the worker effort test: Opus 5.6 at medium effort against high effort.

    uv run --frozen python -m scripts.factory.effort_test assign --project <id> --key <key>
    uv run --frozen python -m scripts.factory.effort_test query --project <id>
    uv run --frozen python -m scripts.factory.effort_test report --project <id>

``assign`` prints the model selection for the launch and the line for the launch brief. It
applies the stop rule first. The key is ``issue-<number>``, or the branch name of a lane
without an issue. It is never a title: other people write titles, and a shell runs a part of
some. Each command reads the T3 database of this computer, or the one that ``--database`` names.
``query`` prints the hub query for the spend, for the gateway's ``run_query`` tool. It holds
native session IDs, so keep its output private. ``report`` prints counts only. With
``--list`` it lists the threads without a test line and the handoffs instead. Keep that output
private too.

EXIT CODES (ADR-035):
    0: done
    2: wrong arguments, or a definition or an input file that cannot be used
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast

import yaml

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.factory.effort_test_arms import arm
from scripts.factory.effort_test_config import EffortTest, Route, lane_key, read_test
from scripts.factory.effort_test_lanes import HARDER, PREFIX, QUOTA, STOPPED, read_lanes
from scripts.factory.effort_test_report import (
    must_stop,
    read_usage,
    render,
    sort_lanes,
    usage_call,
    verdict,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from scripts.factory.effort_test_report import Sorted
    from scripts.factory.loop_core import JsonObject

ROUTER_FOLDER = Path(__file__).resolve().parents[2] / ".project-toolkit/factory/router"
DATABASE = Path.home() / ".t3/userdata/statev2.sqlite"
EXIT_OK = 0
EXIT_CONFIG = 2
#: Why a worker lane stays out of the test. Each such lane keeps the route it has without it.
EXCLUSIONS = (HARDER, QUOTA)


def assign(test: EffortTest, key: str, excluded: Collection[str] = ()) -> JsonObject:
    """Choose the launch route of one worker lane.

    The caller adds ``stopped`` to ``excluded`` when the stop rule holds.

    Returns:
        ``model_selection`` for the T3 launch, and ``brief_line`` for the launch brief. The
        selection is null for a quota route, because the quota policy owns that one. There
        is always a line, so a quoted issue never ends a brief in the place of the record.
    """
    reasons = set(excluded) or (set() if test.active else {STOPPED})
    picked = None if reasons else test.arm_for(key)
    chosen = test.harder if HARDER in reasons else test.default
    if picked:
        chosen = Route(test.instance, test.model, picked)
    option = "reasoningEffort" if chosen.instance == "codex" else "effort"
    selection: JsonObject = {
        "instanceId": chosen.instance,
        "model": chosen.model,
        "options": {option: chosen.effort},
    }
    listed = ",".join(sorted(reasons))
    part = f"arm={picked}" if picked else f"excluded={listed}"
    return {
        "arm": picked,
        "excluded": listed or None,
        "model_selection": None if QUOTA in reasons else selection,
        "brief_line": f"{PREFIX} id={test.id} {part} key={key}",
    }


def _sorted(args: argparse.Namespace, test: EffortTest) -> Sorted:
    return sort_lanes(read_lanes(args.database, args.project), test)


def _cmd_assign(args: argparse.Namespace, test: EffortTest) -> str:
    key, found = lane_key(args.key), _sorted(args, test)
    control, treatment = (arm(e, found.arms[e], test.model, {}) for e in test.arms)
    excluded = set(args.exclude) or ({STOPPED} if must_stop(treatment, test) else set())
    state = {"state": verdict(control, treatment, test)}
    return json.dumps(assign(test, key, excluded) | state, indent=2)


def _cmd_query(args: argparse.Namespace, test: EffortTest) -> str:
    call = usage_call(_sorted(args, test))
    if call is None:
        message = "no lane of the test has a session yet"
        raise ValueError(message)
    return json.dumps(call)


def private_list(found: Sorted) -> str:
    """List skipped launches, then handoffs, one JSON object per line.

    Other people write titles. JSON escapes the control characters in them.

    Returns:
        The list. It holds thread IDs and titles, so it is private.
    """
    groups = (("skipped", found.skipped), ("handoff", found.handoffs))
    keys = ("created_at", "connection", "thread", "title")
    return "\n".join(
        json.dumps({"kind": kind} | {key: getattr(lane, key) for key in keys})
        for kind, lanes in groups
        for lane in lanes
    )


def _cmd_report(args: argparse.Namespace, test: EffortTest) -> str:
    if args.list:
        return private_list(_sorted(args, test))
    usage = read_usage(args.usage.read_text(encoding="utf-8"), test) if args.usage else {}
    read = f"Test {test.id}, read at {datetime.now(UTC):%Y-%m-%d %H:%M} UTC."
    return f"{render(_sorted(args, test), test, usage)}\n\n{read}"


def build_parser() -> argparse.ArgumentParser:
    """Define the command line.

    Returns:
        The parser. Its ``run`` default is the command.
    """
    parser = argparse.ArgumentParser(description="Run the worker effort test.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run, text in (
        ("assign", _cmd_assign, "choose the route of one worker lane"),
        ("query", _cmd_query, "print the hub query for the spend (private)"),
        ("report", _cmd_report, "compare the arms"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument(
            "--database", type=Path, default=DATABASE, help="the T3 state database"
        )
        command.add_argument("--project", required=True, help="the T3 project ID")
        command.set_defaults(run=run)
        if name == "assign":
            command.add_argument("--key", required=True, help="issue-<number> or a branch name")
            command.add_argument(
                "--exclude",
                action="append",
                choices=EXCLUSIONS,
                default=[],
                help="why the lane stays out of the test; give it once per reason",
            )
        if name == "report":
            kind = command.add_mutually_exclusive_group()
            kind.add_argument("--usage", type=Path, help="the saved answer of the hub query")
            kind.add_argument(
                "--list",
                action="store_true",
                help="list the skipped launches and the handoffs, not the arms (private)",
            )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line.

    Returns:
        The exit code, as the module docstring describes it.
    """
    args = build_parser().parse_args(argv)
    try:
        print(cast("str", args.run(args, read_test(ROUTER_FOLDER))))
    except (
        AttributeError,
        KeyError,
        OSError,
        TypeError,
        ValueError,
        sqlite3.Error,
        yaml.YAMLError,
    ) as error:
        print(f"effort_test: {type(error).__name__}: {error}", file=sys.stderr)
        return EXIT_CONFIG
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
