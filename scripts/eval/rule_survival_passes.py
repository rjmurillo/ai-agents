#!/usr/bin/env python3
"""Read the inputs of `rule_survival.py` from disk (issue #8469): cases, splits, and passes.

Exit codes (AGENTS.md): this module has no entry point; `rule_survival.py` owns them.
"""

from __future__ import annotations

import functools
import importlib
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, cast

import yaml
from difficulty_audit_core import AuditError
from difficulty_audit_run import load_result
from rule_survival_core import BASELINE, WHOLE_SKILL, Tally

if TYPE_CHECKING:
    from collections.abc import Sequence

REPO = Path(__file__).resolve().parents[2]
META = "survival.json"
META_KEYS = frozenset({
    "skill", "split", "item", "commit", "cases", "plugin_sha256", "skill_sha256", "deleted_copies"
})  # fmt: skip

JsonDict = dict[str, Any]


class Scoring(Protocol):
    """The parts of the skillopt `_skillopt_trust.py` this check calls."""

    def probe_subset(self, result: JsonDict, gated: list[str]) -> list[str]:
        """Name the cases with a deterministic grader that is not a route grader."""

    def subset_fractions(self, result: JsonDict, subset: list[str]) -> dict[str, JsonDict]:
        """Count the graded and the passed runs per case."""


@functools.cache
def scoring() -> Scoring:
    """Import the skillopt scoring rules, so this check and the rewrite gate score alike.

    `sys.path` and `sys.modules` get back what they held, so no later import finds a skillopt file.

    Returns:
        The module.
    """
    scripts = str(REPO / "src" / "claude" / "skills" / "skillopt" / "scripts")
    before = set(sys.modules)
    sys.path.insert(0, scripts)
    try:
        return cast("Scoring", importlib.import_module("_skillopt_trust"))
    finally:
        sys.path.remove(scripts)
        for name in set(sys.modules) - before:
            if name.startswith("_skillopt"):
                del sys.modules[name]


def skill_file(root: Path, skill: str) -> Path:
    """Return the `SKILL.md` of a shipped skill.

    Returns:
        The path, which may not exist.

    """
    return root / "src" / "claude" / "skills" / skill / "SKILL.md"


def read_text(path: Path) -> str:
    """Read a UTF-8 file.

    Returns:
        The text.

    Raises:
        AuditError: The file cannot be read.
    """
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        msg = f"cannot read {path}: {exc}"
        raise AuditError(msg) from exc


def _frontmatter(path: Path) -> JsonDict:
    """Read a grader header with a YAML parser: some graders hold nested keys.

    Returns:
        The header fields.

    Raises:
        AuditError: The header is missing or is not a mapping.

    """
    try:
        meta = yaml.safe_load(read_text(path).split("---\n", 2)[1])
    except (IndexError, yaml.YAMLError) as exc:
        msg = f"{path} has no readable frontmatter: {exc}"
        raise AuditError(msg) from exc
    if not isinstance(meta, dict):
        msg = f"{path}: the frontmatter is not a mapping"
        raise AuditError(msg)
    return meta


def split_cases(root: Path, skill: str, split: str) -> list[str]:
    """Name the cases of one split that a deleted rule could fail.

    A case with only route graders or a judge cannot count: the rewrite gate excludes both.

    Returns:
        The case directory names.

    Raises:
        AuditError: The split is missing, or none of its cases can count.

    """
    folder = root / "evals" / "skills" / skill
    try:
        names = json.loads(read_text(folder / "split.json"))["splits"][split]
    except (ValueError, KeyError, TypeError) as exc:
        msg = f"{folder / 'split.json'} has no split {split!r}: {exc!r}"
        raise AuditError(msg) from exc
    trust = scoring()
    kept = []
    for name in names:
        paths = sorted((folder / name / "graders").glob("*.md"))
        graders = [{"name": path.stem, **_frontmatter(path)} for path in paths]
        row = {"cases": [{"name": name, "graders": graders}]}
        kept += trust.probe_subset(row, [name])
    if not kept:
        msg = f"{skill}/{split} has no case with a deterministic grader that is not a route grader"
        raise AuditError(msg)
    return kept


# --------------------------------------------------------------------------- #
# Passes on disk
# --------------------------------------------------------------------------- #
def complete_result(folder: Path) -> JsonDict | None:
    """Read the host result of one pass.

    Returns:
        The result, or None when it is missing, unreadable, partial, or holds no usable case.
    """
    try:
        result = cast("JsonDict", load_result(folder / "result.json"))
    except AuditError:
        return None
    cases = result.get("cases")
    if result.get("partial") or not cases or not isinstance(cases, list):
        return None
    return (
        result
        if all(isinstance(c, dict) and isinstance(c.get("arms"), dict) for c in cases)
        else None
    )


def load_passes(outs: Sequence[Path]) -> list[JsonDict]:
    """Load each finished pass: its `survival.json` with the host result under `result`.

    A pass with no complete result is named on stderr and left out, so a new pass can replace it.

    Returns:
        The passes, in path order.

    Raises:
        AuditError: A directory is missing or given twice, or a pass has no usable record.

    """
    if len({o.expanduser().resolve() for o in outs}) != len(outs):
        msg = "a run directory is given twice; its runs would count twice"
        raise AuditError(msg)
    if absent := [str(o) for o in outs if not o.expanduser().is_dir()]:
        msg = f"no such run directory: {', '.join(absent)}"
        raise AuditError(msg)
    passes = []
    for out in outs:
        for path in sorted(out.expanduser().glob(f"*/*/*/*{META}")):
            result = complete_result(path.parent) if path.name == META else None
            if result is None:
                print(f"left out, no complete result: {path.parent}", file=sys.stderr)
                continue
            meta = cast("JsonDict", load_result(path))
            if missing := sorted(META_KEYS - meta.keys()):
                msg = f"{path} has no {', '.join(missing)}"
                raise AuditError(msg)
            passes.append({**meta, "result": result})
    return passes


def tallies(passes: Sequence[JsonDict]) -> dict[str, Tally]:
    """Add up the graded runs per case. A selected case with no graded run is 0 of 0, not absent.

    Returns:
        Case name to its runs.

    """
    trust = scoring()
    total: dict[str, Tally] = {}
    for one in passes:
        prefix = f"{one['skill']}."
        names = [prefix + case for case in one["cases"]]
        for case in one["cases"]:
            total.setdefault(case, Tally(0, 0))
        for name, stats in trust.subset_fractions(one["result"], names).items():
            old = total[name.removeprefix(prefix)]
            new = Tally(old.passes + stats["passes"], old.scored + stats["scored"])
            total[name.removeprefix(prefix)] = new
    return total


def passes_of(passes: Sequence[JsonDict], skill: str, split: str, item: str) -> list[JsonDict]:
    wanted = (skill, split, item)
    return [p for p in passes if (p["skill"], p["split"], p["item"]) == wanted]


def scope_for(passes: Sequence[JsonDict], skill: str, split: str, item: str) -> list[str]:
    """Name the cases that could fall for `item`: the ones that pass, then the ones that need it.

    Returns:
        The case names.

    Raises:
        AuditError: The baseline or whole-skill pass is missing.
    """
    base = tallies(passes_of(passes, skill, split, BASELINE))
    if not base:
        msg = f"run --item {BASELINE} for {skill}/{split} first"
        raise AuditError(msg)
    # A case with no graded run stays in scope, so the verdict is unknown and not unprotected.
    passing = [c for c, t in base.items() if t.passes or not t.scored]
    if item == WHOLE_SKILL or not passing:
        return passing
    whole = tallies(passes_of(passes, skill, split, WHOLE_SKILL))
    if not whole:
        msg = f"run --item {WHOLE_SKILL} for {skill}/{split} first"
        raise AuditError(msg)
    both = [c for c, t in whole.items() if t.scored and base[c].scored]
    level = {c for c in both if _rate(whole[c]) >= _rate(base[c])}
    return [c for c in passing if c not in level]


def _rate(tally: Tally) -> float:
    return tally.passes / tally.scored if tally.scored else 0.0
