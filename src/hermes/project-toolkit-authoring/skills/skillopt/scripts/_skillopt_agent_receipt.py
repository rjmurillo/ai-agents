"""Agent receipts (ADR-057 Amendment 2026-12-01 item 3, Amendment 2026-12-02).

An agent receipt keeps the fields of a skill receipt. Its `skill` holds the agent name,
`prompt_surface_sha256` hashes the one row `[["<agent>.md", sha256]]`, and `skill_tree_sha256`
hashes the tracked files of the plugin directory without that agent file. The checks here add
the agent provenance and class findings to `check_receipt`.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import _skillopt_taxonomy as tx
from _skillopt_evidence_receipt import (
    check_receipt,
    digest_files,
    prompt_surface_sha256,
    skill_tree_sha256,
    tracked_files,
)
from _skillopt_patching import SkillOptError

JsonDict = dict[str, Any]


def model_findings(receipt: JsonDict, aggregate: JsonDict) -> list[str]:
    """Check attested agent provenance, without claiming host authentication.

    Returns:
        Findings for a missing served model or an unverified one that is not pinned.
    """
    model = receipt["served_model"]
    if not isinstance(model, str) or not model.strip():
        return ["served_model must be a nonempty string for agent evidence"]
    if not receipt["served_model_verified"] and aggregate.get("pinned_model") != model:
        return ["unverified served_model must equal aggregate pinned_model"]
    return []


def class_findings(aggregate: JsonDict) -> list[str]:
    """Every with-arm run of agent evidence records its class (ADR-057 Amendment 2026-12-02).

    A recorded `unknown` is a class: the gate then reports the case as inconclusive.

    Returns:
        One finding when any with-arm run lacks a recorded class, else none.
    """
    recorded = (*tx.CLASSES, tx.UNKNOWN)
    runs = [
        run
        for case in aggregate.get("cases") or []
        if isinstance(case, dict)
        for run in (case.get("arms") or {}).get("with") or []
    ]
    missing = sum(1 for r in runs if not isinstance(r, dict) or r.get(tx.CLASS_KEY) not in recorded)
    if missing:
        return [f"{missing} of {len(runs)} agent runs lack a recorded {tx.CLASS_KEY}"]
    return []


def check_agent_receipt(receipt: Any, aggregate: JsonDict) -> list[str]:
    """`check_receipt` plus the agent provenance and class findings.

    Returns:
        The refusal reasons.
    """
    reasons = check_receipt(receipt, aggregate)
    return reasons + model_findings(receipt, aggregate) + class_findings(aggregate)


def surface_hashes(skill: str, skill_dir: str | None, agent_file: str | None) -> tuple[str, str]:
    """Hash exactly one skill directory or a regular agent file at src/claude/agents/<name>.md.

    Returns:
        The prompt surface and tree hashes.
    Raises:
        SkillOptError: Invalid source selection, agent name, or agent path.
    """
    if bool(skill_dir) == bool(agent_file):
        problem = "pass exactly one of --skill-dir or --agent-file"
        raise SkillOptError(problem)
    if skill_dir:
        directory = Path(skill_dir)
        return prompt_surface_sha256(directory), skill_tree_sha256(directory)
    path = Path(os.path.normpath(Path(str(agent_file)).absolute()))
    if not skill or Path(skill).name != skill:
        problem = f"agent name {skill!r} is not a plain file name"
        raise SkillOptError(problem)
    if path.parts[-4:] != ("src", "claude", "agents", f"{skill}.md"):
        problem = f"--agent-file must be src/claude/agents/{skill}.md, got {agent_file}"
        raise SkillOptError(problem)
    plugin, repo = path.parents[1], path.parents[3]
    files = tracked_files(plugin, tracked_only=True)
    if path not in files or any(
        not p.is_file() or any(q.is_symlink() for q in (p, *p.parents) if q.is_relative_to(repo))
        for p in files
    ):
        problem = "agent receipt needs regular tracked inputs: regular files only"
        raise SkillOptError(problem)
    return digest_files(path.parent, [path]), digest_files(plugin, [p for p in files if p != path])
