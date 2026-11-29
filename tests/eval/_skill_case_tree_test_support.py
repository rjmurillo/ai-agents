"""Test support: read `evals/skills/<skill>/` as scenario dicts in the legacy shape.

`eval-rule-activation.py` still takes a scenarios JSON file, and several contract tests assert on
fields such as `input`, `expected_gate`, and `decision`. The case tree is the source of truth;
this helper only reshapes it so those assertions keep reading real data.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "skill_cases", REPO_ROOT / "scripts" / "eval" / "skill_cases.py"
)
assert _SPEC is not None and _SPEC.loader is not None
sc = importlib.util.module_from_spec(_SPEC)
sys.modules["skill_cases"] = sc
_SPEC.loader.exec_module(sc)


def legacy_scenario(case: Any) -> dict[str, Any]:
    """One case as the old scenario dict. Optional keys appear only when the case carries them."""
    out: dict[str, Any] = {
        "id": case.case_id,
        "desc": case.description,
        "input": case.body,
        "rationale": case.expected_outcome,
    }
    optional = {
        "family": case.family,
        "expected_gate": case.gate,
        "expected_signals": case.signals,
        "expected_route": case.routes,
        "forbidden_routes": case.forbidden_routes,
        "expected_order": case.order,
        "decision": case.decision,
        "proof_points": case.proof_points,
    }
    out.update({k: v for k, v in optional.items() if v})
    return out


def legacy_scenarios(skill: str) -> list[dict[str, Any]]:
    """The D2 cases of *skill* in the old shape, in directory order."""
    return [legacy_scenario(c) for c in sc.load_cases(skill, verdict=False)]


def legacy_file(skill: str) -> dict[str, Any]:
    return {
        "skill_path": f".claude/skills/{skill}/SKILL.md",
        "skill_id": skill,
        "scenarios": legacy_scenarios(skill),
    }


def write_legacy_file(skill: str, target: Path) -> Path:
    """Write the legacy-shape file for *skill* so a runner that takes `--scenarios` can read it."""
    target.write_text(json.dumps(legacy_file(skill)), encoding="utf-8")
    return target


_MATERIALIZED = tempfile.TemporaryDirectory(prefix="skill-case-tree-")


def scenario_file(skill: str) -> Path:
    """A legacy-shape `<skill>.json` in a process-lifetime temp directory, for `--scenarios`."""
    return write_legacy_file(skill, Path(_MATERIALIZED.name) / f"{skill}.json")
