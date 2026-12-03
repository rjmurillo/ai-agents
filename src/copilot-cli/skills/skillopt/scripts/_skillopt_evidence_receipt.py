"""Receipt schema 2: the evidence record of one skill rewrite (ADR-057 Amendment 2026-11-28 item 6).

The receipt holds hashes, scores, and trust results. It never holds trace text.
`aggregate_sha256` binds the raw `aggregate-result.json` stored beside it, so the
repository gate can recompute the headline and the flips from the stored files.

`REQUIRED_FIELDS` defines the schema. The skill surface covers SKILL.md and
references/. The tree covers all tracked files, including scripts that run in a
plugin eval session. `cases_sha256` binds the manifest `corpus_sha256`.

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

import _skillopt_taxonomy as taxonomy
from _skillopt_patching import SkillOptError

Json = Any
JsonDict = dict[str, Any]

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
    result: JsonDict, trace_root: Path | None = None, redact: Any = None
) -> JsonDict:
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


def _files(directory: Path, *, tracked_only: bool = False) -> list[Path]:
    try:
        listed = subprocess.run(
            ["git", "ls-files", "-z", "--", "."],
            cwd=directory, capture_output=True, check=True, timeout=30,
        ).stdout.decode("utf-8")  # fmt: skip
        if listed or tracked_only:
            return sorted(directory / n for n in listed.split("\0") if n)
    except (OSError, subprocess.SubprocessError):
        if tracked_only:
            return []  # The caller rejects an agent absent from the tracked list.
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
    root, refs = skill_dir / "SKILL.md", skill_dir / "references"
    files = [p for p in _files(skill_dir) if p == root or p.is_relative_to(refs)]
    return _digest(skill_dir, files)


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
    files = _files(plugin, tracked_only=True)
    if path not in files or any(
        not p.is_file() or any(q.is_symlink() for q in (p, *p.parents) if q.is_relative_to(repo))
        for p in files
    ):
        problem = "agent receipt needs regular tracked inputs: regular files only"
        raise SkillOptError(problem)
    return _digest(path.parent, [path]), _digest(plugin, [p for p in files if p != path])


def build_receipt(fields: JsonDict) -> JsonDict:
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


def _check_receipt_values(receipt: JsonDict) -> None:
    if not isinstance(receipt["served_model_verified"], bool):
        raise SkillOptError("receipt served_model_verified must be a boolean")
    if receipt["pass_kind"] not in ("baseline", "trust", "candidate"):
        raise SkillOptError("receipt pass_kind must be baseline, trust, or candidate")
    if not isinstance(receipt["cost_usd"], (int, float)) or receipt["cost_usd"] < 0:
        raise SkillOptError("receipt cost_usd must be a non-negative number")
    for key in ("gate", "trust"):
        if not isinstance(receipt[key], dict):
            raise SkillOptError(f"receipt {key} must be an object")


def agent_model_findings(receipt: JsonDict, aggregate: JsonDict) -> list[str]:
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


def agent_class_findings(aggregate: JsonDict) -> list[str]:
    """Every with-arm run of agent evidence records its class (ADR-057 Amendment 2026-12-02).

    A recorded `unknown` is a class: the gate then reports the case as inconclusive.

    Returns:
        One finding when any with-arm run lacks a recorded class, else none.
    """
    recorded = (*taxonomy.CLASSES, taxonomy.UNKNOWN)
    runs = [
        run
        for case in aggregate.get("cases") or []
        if isinstance(case, dict)
        for run in (case.get("arms") or {}).get("with") or []
    ]
    missing = sum(
        1 for r in runs if not isinstance(r, dict) or r.get(taxonomy.CLASS_KEY) not in recorded
    )
    if missing:
        return [f"{missing} of {len(runs)} agent runs lack a recorded {taxonomy.CLASS_KEY}"]
    return []


def check_receipt(receipt: Json, aggregate: JsonDict, *, agent: bool = False) -> list[str]:
    """Shape check plus binding to the stored aggregate. Returns refusal reasons."""
    check_receipt_shape(receipt)
    reasons = []
    if canonical_sha256(aggregate) != receipt["aggregate_sha256"]:
        reasons.append("aggregate_sha256 does not match the stored aggregate")
    if aggregate.get("claudeVersion") != receipt["claude_version"]:
        reasons.append("claude_version differs from the aggregate claudeVersion")
    if receipt["served_model_verified"] is False and receipt["trust"].get("served_model_verified"):
        reasons.append("served_model_verified is false but the trust block claims verified")
    if agent:
        reasons += agent_model_findings(receipt, aggregate) + agent_class_findings(aggregate)
    return reasons


def verdict_pass(history: list[JsonDict]) -> JsonDict:
    """Pick the verdict pass for each skill tree from receipt summaries.

    `history` is ordered, oldest first. Each entry carries `skill_tree_sha256`,
    `pass_kind`, `whole_corpus` (bool), and `aggregate_sha256`. Only whole-corpus
    candidate passes count. The first per tree is the verdict; later ones are
    diagnostic. Three distinct trees with first passes means the owner decides.
    """
    first: dict[str, JsonDict] = {}
    diagnostic: list[JsonDict] = []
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
