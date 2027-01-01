"""Start a Claude Code agent in the jail and read what it used."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_proof.process import Setup

if TYPE_CHECKING:
    from scripts.factory.loop_proof.sandbox import Sandbox

LATE = "stopped after"
PROVIDER = "provider error"
GATEWAY = ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN")
EXPORT = "BACKLOG_EXPORT"
HUB_SETTINGS = Path.home() / ".claude-hub/settings.json"


class Agent(NamedTuple):
    """A pinned model, its effort, and its time limit."""

    model: str
    effort: str
    seconds: float


class Answer(NamedTuple):
    """The end of one agent run."""

    session: str
    text: str
    error: str
    tokens: dict[str, dict[str, float]]


# The loop agent waits for the heavy jobs of the host, and one turn can take hours.
LOOP = Agent("claude-opus-5-6", "high", 12 * 3600)
WORKER = Agent("claude-haiku-5-5", "medium", 900)


def gateway(config: Path = HUB_SETTINGS) -> dict[str, str]:
    """Find the model gateway of this host: the environment first, then the hub settings.

    Returns:
        The variables for an agent. They go through the environment, never into a file.
    """
    held = json.loads(config.read_text(encoding="utf-8"))["env"] if config.exists() else {}
    return {name: os.environ.get(name) or held[name] for name in GATEWAY}


def ask(box: Sandbox, agent: Agent, task: tuple[str, Path], extra: dict[str, str]) -> Answer:
    """Run one agent to its end in the jail.

    Returns:
        Its answer, or the error that stopped it.
    """
    prompt, folder = task
    command = [
        *box.bridge, "claude", "--print", "--output-format", "json", "--strict-mcp-config",
        "--dangerously-skip-permissions", "--model", agent.model, "--effort", agent.effort,
    ]  # fmt: skip
    done = box.execute(command, folder, Setup(None, {**gateway(), **extra}, prompt, agent.seconds))
    if done.code is None:
        return Answer("", "", f"{LATE} {agent.seconds:.0f} seconds", {})
    try:
        shown = json.loads(done.out)
    except json.JSONDecodeError:
        return Answer("", "", f"exit {done.code}: {(done.err or done.out).strip()[-500:]}", {})
    # A dead connection has no status.
    dead = "without an answer" if shown.get("terminal_reason") == "api_error" else ""
    status = shown.get("api_error_status") or dead
    error = (f"{PROVIDER} {status}" if status else shown["subtype"]) if shown["is_error"] else ""
    return Answer(shown["session_id"], shown.get("result") or "", error, shown["modelUsage"])
