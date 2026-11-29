"""Write converted skill cases (`evals/skills/<skill>/<id>/prompt.md`) into a throwaway tree."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path


def write_skill_cases(root: Path, skill_id: str, scenarios: Sequence[Mapping[str, object]]) -> Path:
    """Write one case dir per scenario. `expected_gate` becomes the `gate:` tag.

    Returns the skill's case directory.
    """
    skill_dir = root / "evals" / "skills" / skill_id
    skill_dir.mkdir(parents=True, exist_ok=True)
    for scenario in scenarios:
        case = skill_dir / str(scenario["id"])
        case.mkdir(parents=True, exist_ok=True)
        gate = scenario.get("expected_gate")
        tags = [f"gate:{gate}"] if gate else []
        name = json.dumps(f"{skill_id}.{scenario['id']}")
        front = f"---\nname: {name}\ntags: {json.dumps(tags)}\n---\n"
        prompt = case / "prompt.md"
        prompt.write_text(front + str(scenario.get("input", "")) + "\n", encoding="utf-8")
    return skill_dir
