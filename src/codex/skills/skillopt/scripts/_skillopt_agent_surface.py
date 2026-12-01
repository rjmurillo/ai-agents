"""Surface hashes of an agent receipt (ADR-057 Amendment 2026-12-01 item 3).

An agent receipt keeps the fields of `_skillopt_evidence_receipt`. Its `skill` holds the agent
name, `prompt_surface_sha256` hashes the one row `[["<agent>.md", sha256]]`, and
`skill_tree_sha256` hashes the tracked files of the plugin directory without that agent file.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from _skillopt_evidence_receipt import (
    _digest,
    _files,
    canonical_sha256,
    prompt_surface_sha256,
    skill_tree_sha256,
)
from _skillopt_patching import SkillOptError


def _agent_file_problem(agent: str, agent_file: Path, path: Path) -> str | None:
    if not agent or Path(agent).name != agent:
        return f"agent name {agent!r} is not a plain file name"
    if path.parts[-4:] != ("src", "claude", "agents", f"{agent}.md"):
        return f"--agent-file must be src/claude/agents/{agent}.md, got {agent_file}"
    regular = path.is_file() and not path.is_symlink()
    return None if regular else f"--agent-file {agent_file} is not a regular file"


def agent_plugin_dir(agent: str, agent_file: Path) -> Path:
    """Return the plugin directory of *agent_file*, which must be `src/claude/agents/<agent>.md`.

    The path is checked as written, with no symlink followed: `.claude/agents/<agent>.md` links
    to the same text and is refused, as is a symlink at the right path.

    Returns:
        The plugin directory, two levels above *agent_file*.

    Raises:
        SkillOptError: The name is not a plain file name, or the path is wrong or not a file.
    """
    path = Path(os.path.normpath(agent_file.absolute()))
    problem = _agent_file_problem(agent, agent_file, path)
    if problem is not None:
        raise SkillOptError(problem)
    return path.parents[1]


def agent_prompt_surface_sha256(agent_file: Path) -> str:
    """Hash the one agent file as the row `[["<agent>.md", sha256]]`, relative to `agents/`.

    Returns:
        The canonical hash of that one row.
    """
    return canonical_sha256(
        [[agent_file.name, hashlib.sha256(agent_file.read_bytes()).hexdigest()]]
    )


def surface_hashes(skill: str, skill_dir: str | None, agent_file: str | None) -> tuple[str, str]:
    """Hash a skill directory, or the agent file named by *skill*: exactly one is given.

    Returns:
        The prompt surface hash and the tree hash.

    Raises:
        SkillOptError: Both or neither of *skill_dir* and *agent_file* are given.
    """
    if bool(skill_dir) == bool(agent_file):
        msg = "pass exactly one of --skill-dir or --agent-file"
        raise SkillOptError(msg)
    if skill_dir:
        directory = Path(skill_dir)
        return prompt_surface_sha256(directory), skill_tree_sha256(directory)
    agent_path = Path(str(agent_file))
    plugin_dir = agent_plugin_dir(skill, agent_path)
    return agent_prompt_surface_sha256(agent_path), agent_tree_sha256(plugin_dir, agent_path)


def agent_tree_sha256(plugin_dir: Path, agent_file: Path) -> str:
    """Hash every tracked file of the plugin directory except *agent_file*.

    A case session loads the whole plugin tree, so an edit to a sibling agent or a skill moves
    this hash and an edit to *agent_file* does not.

    Returns:
        The canonical hash of the path and content rows.
    """
    skipped = f"agents/{agent_file.name}"
    files = [p for p in _files(plugin_dir) if p.relative_to(plugin_dir).as_posix() != skipped]
    return _digest(plugin_dir, files)
