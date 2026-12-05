"""Per-agent spawn bytes for the instruction_bytes report.

Every subagent spawn loads its agent file before it does any work. The fixture
ceilings see an agent only when a fixture routes to it, so the other agent files
could grow with no signal. This module measures each shipped agent file under
``src/claude/agents`` and pairs it with its ceiling in ``AGENT_CEILINGS_BYTES``.

``spawn_bytes`` adds the always-on Claude Code context to the agent file. It is
reported only: ``instruction_budget`` and the fixture ceilings already gate the
always-on files, and gating them here too would fail every agent on one rule edit.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ["AGENTS_DIR", "AgentEntry", "agent_breaches", "measure_agents"]

AGENTS_DIR = "src/claude/agents"


class AgentEntry(TypedDict):
    """One agent's measurement. ``ceiling_bytes`` is ``None`` when no ceiling names it."""

    bytes: int
    ceiling_bytes: int | None
    spawn_bytes: int


def measure_agents(
    repo_root: Path, ceilings: dict[str, int], always_on_bytes: int
) -> dict[str, AgentEntry]:
    """Measure each agent file under ``AGENTS_DIR``.

    A tree with no agent directory returns an empty mapping. The caller records
    that as a finding, so a downstream install or a synthetic test tree still runs.

    Returns:
        A mapping from agent name to its file bytes, ceiling, and spawn bytes.
    """
    directory = repo_root / AGENTS_DIR
    if not directory.is_dir():
        return {}
    agents: dict[str, AgentEntry] = {}
    for path in sorted(directory.glob("*.md")):
        size = len(path.read_bytes())
        agents[path.stem] = AgentEntry(
            bytes=size,
            ceiling_bytes=ceilings.get(path.stem),
            spawn_bytes=size + always_on_bytes,
        )
    return agents


def _over_ceiling(name: str, entry: AgentEntry) -> str | None:
    ceiling = entry["ceiling_bytes"]
    if ceiling is None:
        return f"{name}: no ceiling in AGENT_CEILINGS_BYTES"
    over = entry["bytes"] - ceiling
    if over <= 0:
        return None
    return f"{name}: {entry['bytes']} bytes exceeds ceiling {ceiling} by {over} bytes"


def agent_breaches(agents: dict[str, AgentEntry], ceilings: dict[str, int]) -> list[str]:
    """Name each agent over its ceiling, each agent with no ceiling, and each stale ceiling.

    A stale ceiling names an agent with no file. It counts only when the agent
    directory was measured, so an empty ``agents`` mapping names nothing.

    Returns:
        One line per breach, sorted by agent name within each kind.
    """
    breaches = [
        line
        for name, entry in sorted(agents.items())
        if (line := _over_ceiling(name, entry)) is not None
    ]
    if agents:
        breaches.extend(
            f"{name}: ceiling names no file in {AGENTS_DIR}"
            for name in sorted(set(ceilings) - set(agents))
        )
    return breaches
