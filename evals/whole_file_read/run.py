"""Count the ``Read`` calls that a hook refuses because they ask for a whole large file.

The clone, the scorer, and the arm loop are those of ``evals/deny_rule_batching``. The session
is different: it has only read-only tools and no shell. See README.md for the design.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

from evals.deny_rule_batching import run as runner
from scripts.recheck.tools import run_process, tail

if TYPE_CHECKING:
    from evals.deny_rule_batching.run import Case, Score, Settings

HERE = Path(__file__).resolve().parent
REFUSED = re.compile(r"over the one-read limit")
TOOLS = "Read,Grep,Glob,Agent"


def run_session(case: Case, sandbox: Path, settings: Settings) -> Score:
    """Answer one question in one session that can read files and start subagents.

    Returns:
        The score of the session.
    """
    no_login = settings.sandboxes / "no-gh-login"
    no_login.mkdir(parents=True, exist_ok=True)
    command = ["claudex", "-p", case["prompt"], "--output-format", "stream-json", "--verbose"]
    command += ["--no-session-persistence", "--strict-mcp-config", "--permission-mode", "dontAsk"]
    command += ["--tools", TOOLS, "--allowedTools", TOOLS]
    command += ["--max-budget-usd", str(settings.max_usd)]
    env = runner.session_env(settings, no_login)
    try:
        result = run_process(command, env=env, cwd=sandbox, timeout=settings.timeout)
    except TimeoutError as exc:
        row = runner.score("", case["answer"])
        row["ended"], row["stderr"] = "timeout", str(exc)
        return row
    row = runner.score(result.stdout, case["answer"])
    usable = result.code == 0 and settings.model in row["models"] and bool(row["hook"])
    row["valid"] = row["valid"] and usable
    row["stderr"] = "" if row["valid"] else tail(result.stderr)
    return row


def main(argv: list[str] | None = None) -> int:
    """Run one arm of these cases.

    Returns:
        The exit code of the shared runner.
    """
    with patch.multiple(runner, HERE=HERE, DENIED=REFUSED, run_session=run_session):
        return runner.main(argv)


if __name__ == "__main__":
    sys.exit(main())
