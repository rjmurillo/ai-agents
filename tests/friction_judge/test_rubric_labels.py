"""The factory rubric keeps skill-doctor's efficiency labels; the config names real rubrics."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.friction_judge.schema import JsonObject

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO / ".project-toolkit" / "operations" / "friction-judge" / "config.json"
CANONICAL = REPO / "src" / "claude" / "skills" / "skill-doctor" / "scorers" / "efficiency.md"

SCORER_KEYS = {
    "name",
    "rubric",
    "passing_score",
    "sampling_rate",
    "max_sessions",
    "model",
    "self_improvement",
}


def _labels(path: Path) -> list[JsonObject]:
    front = path.read_text(encoding="utf-8").split("---", 2)[1]
    return list(yaml.safe_load(front)["labels"])


def test_factory_rubric_label_table_matches_skill_doctor_efficiency() -> None:
    factory = (
        REPO
        / ".project-toolkit"
        / "operations"
        / "friction-judge"
        / "scorers"
        / "factory-efficiency.md"
    )
    expect_equal(_labels(factory), _labels(CANONICAL))


def test_every_configured_scorer_has_its_settings_and_rubric() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    for scorer in config["scorers"]:
        rubric = REPO / scorer["rubric"]
        expect_equal(set(scorer), SCORER_KEYS)
        expect(rubric.is_file(), f"{rubric} is not a file")
        expect(0 < scorer["passing_score"] <= 1, "passing_score is outside (0, 1]")
        expect(0 <= scorer["sampling_rate"] <= 1, "sampling_rate is outside [0, 1]")
        expect_equal(json.dumps(scorer["self_improvement"]), "false")
        expect(
            f'"scorer": "{scorer["name"]}"' in rubric.read_text(encoding="utf-8"),
            f"{rubric} does not name scorer {scorer['name']}",
        )
