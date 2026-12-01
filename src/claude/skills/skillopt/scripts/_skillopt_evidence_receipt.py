"""Receipt schema 2: the evidence record of one skill rewrite (ADR-057 Amendment 2026-11-28 item 6).

The receipt holds hashes, scores, and trust results. It never holds trace text.
`aggregate_sha256` binds the raw `aggregate-result.json` stored beside it, so the
repository gate can recompute the headline and the flips from the stored files.

Fields (all required): `schema` (2), `skill`, `prompt_surface_sha256` (SKILL.md and
references/), `skill_tree_sha256` (every tracked file in the skill directory, scripts
included: a plugin eval session runs them), `cases_sha256` (the manifest
`corpus_sha256`), `split_fingerprint`, `base_commit`, `claude_version`,
`served_model`, `served_model_verified`, `ablation`, `runs`, `aggregate_sha256`,
`gate`, `trust`, `cost_usd`, `judge_model`, `pass_kind`.

An agent receipt (ADR-057 Amendment 2026-12-01 item 3) keeps these fields. Its `skill` holds the
agent name, `prompt_surface_sha256` hashes the one row `[["<agent>.md", sha256]]`, and
`skill_tree_sha256` hashes the tracked files of the plugin directory without that agent file.

First-pass rule (ADR-127 decision 9, carried over): the first whole-corpus candidate
pass after the frozen baseline for one skill tree sets the verdict. A later pass of
the same tree is diagnostic. A skill edit starts a new first pass with every
aggregate kept. After three first passes the owner decides.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from _skillopt_patching import SkillOptError

RECEIPT_SCHEMA = 2
MAX_FIRST_PASSES = 3
REQUIRED_FIELDS = (
    "schema", "skill", "prompt_surface_sha256", "skill_tree_sha256", "cases_sha256",
    "split_fingerprint", "base_commit", "claude_version", "served_model",
    "served_model_verified", "ablation", "runs", "aggregate_sha256", "gate", "trust",
    "cost_usd", "judge_model", "pass_kind",
)  # fmt: skip
_HEX64 = frozenset("0123456789abcdef")


def canonical_sha256(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_aggregate(
    result: dict[str, Any], trace_root: Path | None = None, redact: Any = None
) -> dict[str, Any]:
    """Copy a host result with repository-relative `tracePath`s and redacted free text.

    `redact` is a callable str -> str that the repository passes (its secret
    redactor). skillopt carries no redaction policy. Hash the returned value.
    """
    out = json.loads(json.dumps(result))
    for case in out.get("cases") or []:
        for arm in (case.get("arms") or {}).values():
            for run in arm or []:
                path = run.get("tracePath")
                if path and trace_root is not None:
                    try:
                        run["tracePath"] = (
                            Path(path).resolve().relative_to(trace_root.resolve()).as_posix()
                        )
                    except ValueError:
                        run["tracePath"] = Path(path).name
                if redact is not None:
                    if isinstance(run.get("error"), str):
                        run["error"] = redact(run["error"])
                    for grader in run.get("graders") or []:
                        for key in ("explanation", "evidence"):
                            if isinstance(grader.get(key), str):
                                grader[key] = redact(grader[key])
    return out


def _files(directory: Path) -> list[Path]:
    try:
        listed = subprocess.run(
            ["git", "ls-files", "-z", "--", "."],
            cwd=directory, capture_output=True, check=True, timeout=30,
        ).stdout.decode("utf-8")  # fmt: skip
        names = [n for n in listed.split("\0") if n]
        if names:
            return sorted(directory / n for n in names)
    except (OSError, subprocess.SubprocessError):
        pass
    return sorted(p for p in directory.rglob("*") if p.is_file() and "__pycache__" not in p.parts)


def _digest(directory: Path, files: list[Path]) -> str:
    pairs = [
        [p.relative_to(directory).as_posix(), hashlib.sha256(p.read_bytes()).hexdigest()]
        for p in files
        if p.is_file() and not p.is_symlink()
    ]
    return canonical_sha256(sorted(pairs))


def skill_tree_sha256(skill_dir: Path) -> str:
    """Hash every tracked file of the skill directory, scripts included."""
    return _digest(skill_dir, _files(skill_dir))


def prompt_surface_sha256(skill_dir: Path) -> str:
    """Hash SKILL.md and references/ only: the prose a model reads."""
    files = []
    for path in _files(skill_dir):
        parts = path.relative_to(skill_dir).parts
        if parts == ("SKILL.md",) or parts[0] == "references":
            files.append(path)
    return _digest(skill_dir, files)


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


def build_receipt(fields: dict[str, Any]) -> dict[str, Any]:
    """Validate and return a receipt. Missing or mistyped fields raise SkillOptError."""
    check_receipt_shape(fields)
    return {key: fields[key] for key in REQUIRED_FIELDS}


def check_receipt_shape(receipt: Any) -> None:
    if not isinstance(receipt, dict):
        raise SkillOptError("receipt must be a JSON object")
    missing = [k for k in REQUIRED_FIELDS if k not in receipt]
    if missing:
        raise SkillOptError(f"receipt is missing: {', '.join(missing)}")
    if receipt["schema"] != RECEIPT_SCHEMA:
        raise SkillOptError(f"receipt schema must be {RECEIPT_SCHEMA}, got {receipt['schema']!r}")
    for key in (
        "prompt_surface_sha256", "skill_tree_sha256", "cases_sha256",
        "split_fingerprint", "aggregate_sha256",
    ):  # fmt: skip
        value = receipt[key]
        if not (isinstance(value, str) and len(value) == 64 and set(value) <= _HEX64):
            raise SkillOptError(f"receipt {key} must be 64 lowercase hex characters")
    for key in ("skill", "base_commit", "claude_version", "judge_model", "ablation"):
        if not isinstance(receipt[key], str) or not receipt[key].strip():
            raise SkillOptError(f"receipt {key} must be a nonempty string")
    _check_receipt_values(receipt)


def _check_receipt_values(receipt: dict[str, Any]) -> None:
    if not isinstance(receipt["served_model_verified"], bool):
        raise SkillOptError("receipt served_model_verified must be a boolean")
    if receipt["pass_kind"] not in ("baseline", "trust", "candidate"):
        raise SkillOptError("receipt pass_kind must be baseline, trust, or candidate")
    if not isinstance(receipt["cost_usd"], (int, float)) or receipt["cost_usd"] < 0:
        raise SkillOptError("receipt cost_usd must be a non-negative number")
    for key in ("gate", "trust"):
        if not isinstance(receipt[key], dict):
            raise SkillOptError(f"receipt {key} must be an object")


def check_receipt(receipt: Any, aggregate: dict[str, Any]) -> list[str]:
    """Shape check plus binding to the stored aggregate. Returns refusal reasons."""
    check_receipt_shape(receipt)
    reasons = []
    if canonical_sha256(aggregate) != receipt["aggregate_sha256"]:
        reasons.append("aggregate_sha256 does not match the stored aggregate")
    if aggregate.get("claudeVersion") != receipt["claude_version"]:
        reasons.append("claude_version differs from the aggregate claudeVersion")
    if receipt["served_model_verified"] is False and receipt["trust"].get("served_model_verified"):
        reasons.append("served_model_verified is false but the trust block claims verified")
    return reasons


def verdict_pass(history: list[dict[str, Any]]) -> dict[str, Any]:
    """Pick the verdict pass for each skill tree from receipt summaries.

    `history` is ordered, oldest first. Each entry carries `skill_tree_sha256`,
    `pass_kind`, `whole_corpus` (bool), and `aggregate_sha256`. Only whole-corpus
    candidate passes count. The first per tree is the verdict; later ones are
    diagnostic. Three distinct trees with first passes means the owner decides.
    """
    first: dict[str, dict[str, Any]] = {}
    diagnostic: list[dict[str, Any]] = []
    for entry in history:
        if entry.get("pass_kind") != "candidate" or not entry.get("whole_corpus"):
            continue
        tree = entry["skill_tree_sha256"]
        if tree in first:
            diagnostic.append(entry)
        else:
            first[tree] = entry
    return {
        "verdicts": list(first.values()),
        "diagnostic": diagnostic,
        "owner_decides": len(first) >= MAX_FIRST_PASSES,
        "latest": list(first.values())[-1] if first else None,
    }
