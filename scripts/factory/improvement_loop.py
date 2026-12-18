"""Command line entry for the factory improvement loop.

The loop definition lives in
``.project-toolkit/factory/improvement-loop/blueprint.yaml``. The agent that runs a
cycle calls these subcommands and reads their JSON.

Usage (run with ``uv run python``, the script imports PyYAML):
    uv run python scripts/factory/improvement_loop.py validate
    uv run python scripts/factory/improvement_loop.py queue
    uv run python scripts/factory/improvement_loop.py ledger [--append FILE] [--dry-run]
    uv run python scripts/factory/improvement_loop.py claim [--dry-run]
    uv run python scripts/factory/improvement_loop.py check-paths --base REF
    uv run python scripts/factory/improvement_loop.py scoreboard [--days N]

The subcommands live in ``loop_config``, ``loop_queue``, ``loop_ledger``,
``loop_paths``, and ``loop_scoreboard``. GitHub access is in ``loop_github``.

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
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

# The file runs as a script, so sys.path[0] is `scripts/factory` and the `scripts`
# package is unreachable without this.
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.factory.loop_config import cmd_validate  # noqa: E402
from scripts.factory.loop_core import (  # noqa: E402
    DEFAULT_BLUEPRINT,
    EXIT_AUTH,
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    JsonObject,
    LoopError,
)
from scripts.factory.loop_ledger import cmd_claim, cmd_ledger  # noqa: E402
from scripts.factory.loop_paths import cmd_check_paths  # noqa: E402
from scripts.factory.loop_queue import cmd_queue  # noqa: E402
from scripts.factory.loop_scoreboard import cmd_scoreboard  # noqa: E402

Handler = Callable[[argparse.Namespace], tuple[int, JsonObject]]

# Codes a github_core helper may raise through SystemExit that keep their meaning.
PRESERVED_SYSTEM_EXIT_CODES = (EXIT_CONFIG, EXIT_AUTH)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Factory improvement loop helpers.")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, handler: Handler, help_text: str) -> argparse.ArgumentParser:
        child = sub.add_parser(name, help=help_text)
        child.add_argument("--blueprint", type=Path, default=DEFAULT_BLUEPRINT)
        child.set_defaults(handler=handler)
        return child

    add("validate", cmd_validate, "Check the blueprint shape.")
    add("queue", cmd_queue, "Rank open friction issues.")
    ledger = add("ledger", cmd_ledger, "Read or append the cycle ledger.")
    ledger.add_argument("--append", metavar="FILE", help="CycleRecord JSON file to post.")
    ledger.add_argument("--dry-run", action="store_true", help="Print the comment, post nothing.")
    claim = add("claim", cmd_claim, "Post a claim so an overlapping run skips the cycle.")
    claim.add_argument("--dry-run", action="store_true", help="Print the comment, post nothing.")
    check = add("check-paths", cmd_check_paths, "Fail when a diff touches a protected path.")
    check.add_argument("--base", required=True, help="Base ref for the committed diff.")
    board = add("scoreboard", cmd_scoreboard, "Report loop metrics for a window.")
    board.add_argument("--days", type=int, default=None)
    board.add_argument("--cost-usd", type=float, default=None)
    board.add_argument("--agent-hours", type=float, default=None)
    return parser


def _fail(code: int, message: str, details: Sequence[str] = ()) -> int:
    error: JsonObject = {"error": message}
    if details:
        error["errors"] = list(details)
    print(json.dumps(error, indent=2))
    print(message, file=sys.stderr)
    return code


def _system_exit_code(exc: SystemExit) -> int:
    """github_core helpers exit with a code. Keep 2 and 4. Everything else is external."""
    code = exc.code
    if isinstance(code, int) and code in PRESERVED_SYSTEM_EXIT_CODES:
        return code
    return EXIT_EXTERNAL


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handler: Handler = args.handler
    try:
        code, payload = handler(args)
    except LoopError as exc:
        return _fail(exc.code, exc.message, exc.details)
    except SystemExit as exc:
        return _fail(
            _system_exit_code(exc),
            f"a github_core helper exited with code {exc.code}; the cause is on stderr",
        )
    except (subprocess.TimeoutExpired, OSError, RuntimeError) as exc:
        return _fail(EXIT_EXTERNAL, f"{type(exc).__name__}: {exc}")
    print(json.dumps(payload, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
