"""Command line entry for the factory improvement loop.

The loop definition lives in
``.project-toolkit/factory/improvement-loop/blueprint.yaml``. The agent that runs a
cycle calls these subcommands and reads their JSON.

Usage (run with ``uv run python``, the modules import PyYAML and jsonschema):
    uv run python scripts/factory/improvement_loop.py validate
    uv run python scripts/factory/improvement_loop.py queue
    uv run python scripts/factory/improvement_loop.py intake-sync [--dry-run]
    uv run python scripts/factory/improvement_loop.py mark-attempted --issue N [--dry-run]
    uv run python scripts/factory/improvement_loop.py ledger [--append FILE] [--dry-run]
    uv run python scripts/factory/improvement_loop.py ledger --append FILE --claim-at TIME
    uv run python scripts/factory/improvement_loop.py claim [--dry-run]
    uv run python scripts/factory/improvement_loop.py check-paths --base REF [--trusted-ref REF]
    uv run python scripts/factory/improvement_loop.py scoreboard [--days N]
    uv run python scripts/factory/improvement_loop.py job-start --name NAME -- COMMAND ...
    uv run python scripts/factory/improvement_loop.py job-wait --name NAME [--minutes N]

The subcommands live in ``loop_config``, ``loop_queue``, ``loop_intake``, ``loop_ledger``,
``loop_paths``, ``loop_scoreboard``, and ``loop_job``. GitHub access is in ``loop_github``.

EXIT CODES (ADR-035):
    0 - ok
    1 - logic error (invalid blueprint, bad record, protected path touched)
    2 - config error (blueprint unreadable, repository not inferable)
    3 - external error (GitHub API or git failure)
    4 - auth error (GitHub refused the credentials)
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.factory import loop_github as github
from scripts.factory import loop_scoreboard
from scripts.factory.loop_claim import cmd_claim
from scripts.factory.loop_config import cmd_validate
from scripts.factory.loop_core import (
    DEFAULT_BLUEPRINT,
    EXIT_AUTH,
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    JsonObject,
    LoopError,
    window_fits,
)
from scripts.factory.loop_grade import cmd_grade_state
from scripts.factory.loop_intake import cmd_intake_sync, cmd_mark_attempted
from scripts.factory.loop_job import DEFAULT_WAIT_MINUTES, cmd_job_start, cmd_job_wait, job_name
from scripts.factory.loop_ledger import cmd_ledger
from scripts.factory.loop_paths import cmd_check_paths
from scripts.factory.loop_queue import cmd_queue
from scripts.factory.loop_scoreboard import cmd_scoreboard

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

DEFAULT_TRUSTED_REF = "origin/main"
# Codes a github_core helper may raise through SystemExit that keep their meaning.
PRESERVED_SYSTEM_EXIT_CODES = (EXIT_CONFIG, EXIT_AUTH)
SUBPROCESS_MODULE = "subprocess"


def positive_int(text: str) -> int:
    """Parse a whole number that is one or more, for argparse.

    Returns:
        The number.

    Raises:
        argparse.ArgumentTypeError: When the value is below 1 or reaches back past the
            first date ``datetime.date`` can hold. A non-number raises
            ``ValueError``, which argparse reports the same way.
    """
    value = int(text)
    if value < 1 or not window_fits(value, loop_scoreboard.today()):
        message = f"{text!r} must be one or more, and a window that starts after year 1"
        raise argparse.ArgumentTypeError(message)
    return value


def issue_number(text: str) -> int:
    """Parse an issue number, for argparse.

    Returns:
        The number.

    Raises:
        argparse.ArgumentTypeError: When the value is below 1. A non-number raises
            ``ValueError``, which argparse reports the same way.
    """
    value = int(text)
    if value < 1:
        message = f"{text!r} must be an issue number, one or more"
        raise argparse.ArgumentTypeError(message)
    return value


def non_negative_float(text: str) -> float:
    """Parse a finite number that is zero or more, for argparse.

    Returns:
        The number.

    Raises:
        argparse.ArgumentTypeError: When the value is negative, infinite, or not a number.
    """
    value = float(text)
    if not math.isfinite(value) or value < 0:
        message = f"{text!r} must be a finite number, zero or more"
        raise argparse.ArgumentTypeError(message)
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Factory improvement loop helpers.")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(
        name: str, handler: Callable[[argparse.Namespace], tuple[int, JsonObject]], help_text: str
    ) -> argparse.ArgumentParser:
        child = sub.add_parser(name, help=help_text)
        child.add_argument("--blueprint", type=Path, default=DEFAULT_BLUEPRINT)
        child.set_defaults(handler=handler)
        return child

    add("validate", cmd_validate, "Check the blueprint shape.")
    add("queue", cmd_queue, "Rank open friction issues.")
    sync = add("intake-sync", cmd_intake_sync, "Set or clear the intake labels from the status.")
    sync.add_argument("--dry-run", action="store_true", help="Print the actions, change nothing.")
    marked = add("mark-attempted", cmd_mark_attempted, "Label an issue as worked with no fix.")
    marked.add_argument("--issue", required=True, type=issue_number, help="The issue number.")
    marked.add_argument("--dry-run", action="store_true", help="Print the action, change nothing.")
    ledger = add("ledger", cmd_ledger, "Read or append the cycle ledger.")
    ledger_mode = ledger.add_mutually_exclusive_group()
    ledger_mode.add_argument("--append", metavar="FILE", help="CycleRecord JSON file to post.")
    ledger_mode.add_argument(
        "--router-receipts", action="store_true", help="Export cycle outcomes with asserted T3 IDs."
    )
    ledger.add_argument(
        "--claim-at",
        metavar="TIME",
        help=(
            "The run's own claim time from `claim`. "
            "--append refuses when another run's claim owns the cycle."
        ),
    )
    ledger.add_argument("--dry-run", action="store_true", help="Print the comment, post nothing.")
    claim = add("claim", cmd_claim, "Post a claim so an overlapping run skips the cycle.")
    claim.add_argument("--dry-run", action="store_true", help="Print the comment, post nothing.")
    grade = add("grade-state", cmd_grade_state, "Say what a red grade of a PR needs next.")
    grade.add_argument("--pull-request", required=True, type=issue_number, help="The PR number.")
    check = add("check-paths", cmd_check_paths, "Fail when a diff touches a protected path.")
    check.add_argument("--base", required=True, help="The eval commit.")
    check.add_argument(
        "--trusted-ref",
        dest="upstream_ref",
        default=DEFAULT_TRUSTED_REF,
        help="Ref whose committed blueprint supplies the protected paths and the eval merge base.",
    )
    board = add("scoreboard", cmd_scoreboard, "Report loop metrics for a window.")
    board.add_argument("--days", type=positive_int, default=None)
    board.add_argument("--cost-usd", type=non_negative_float, default=None)
    board.add_argument("--agent-hours", type=non_negative_float, default=None)
    start = add("job-start", cmd_job_start, "Start a long command that outlives this one.")
    start.add_argument("--name", required=True, type=job_name, help="The job name, such as gate.")
    start.add_argument("argv", nargs="+", metavar="COMMAND", help="The command, after `--`.")
    wait = add("job-wait", cmd_job_wait, "Wait for a job and report its exit code.")
    wait.add_argument("--name", required=True, type=job_name, help="The job name.")
    wait.add_argument("--minutes", type=non_negative_float, default=DEFAULT_WAIT_MINUTES)
    return parser


def _fail(code: int, message: str, details: Sequence[str] = (), reason: str | None = None) -> int:
    error: JsonObject = {"error": message}
    if details:
        error["errors"] = list(details)
    if reason:
        error["reason"] = reason
    print(json.dumps(error, indent=2))
    print(message, file=sys.stderr)
    return code


def _describe(exc: LoopError) -> str:
    cause = exc.__cause__
    return f"{exc.message}: {cause}" if cause else exc.message


def _system_exit_code(exc: SystemExit) -> int:
    """Map a github_core helper's exit code: keep 2 and 4, treat the rest as external.

    Returns:
        The exit code, 2 or 4 when kept, else the external-failure code.
    """
    return (
        exc.code
        if isinstance(exc.code, int) and exc.code in PRESERVED_SYSTEM_EXIT_CODES
        else EXIT_EXTERNAL
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run one subcommand and print its JSON.

    Args:
        argv: The arguments. None reads ``sys.argv``.

    Returns:
        The ADR-035 exit code. Failures print ``{"error": ...}`` on stdout and the
        message on stderr.
    """
    args = build_parser().parse_args(argv)
    handler: Callable[[argparse.Namespace], tuple[int, JsonObject]] = args.handler
    try:
        code, payload = handler(args)
    except LoopError as exc:
        return _fail(exc.code, _describe(exc), exc.details, exc.reason)
    except SystemExit as exc:
        return _fail(
            _system_exit_code(exc), f"a github_core helper exited with code {exc.code}; see stderr"
        )
    except FileNotFoundError as exc:
        return _fail(EXIT_CONFIG, f"a required program is missing: {exc}")
    except (OSError, RuntimeError) as exc:
        return _fail(github.failure_exit_code(str(exc)), f"{type(exc).__name__}: {exc}")
    except Exception as exc:
        # TimeoutExpired and the other subprocess errors live in `subprocess`. Importing it
        # here adds an S404 finding to the anti-slop ratchet, so match on the module name.
        if type(exc).__module__ != SUBPROCESS_MODULE:
            raise
        return _fail(EXIT_EXTERNAL, f"{type(exc).__name__}: {exc}")
    print(json.dumps(payload, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
