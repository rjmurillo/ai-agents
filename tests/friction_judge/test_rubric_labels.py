"""The factory rubric keeps skill-doctor's efficiency labels; the config names real rubrics."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO / ".project-toolkit" / "operations" / "friction-judge" / "config.json"
CANONICAL = REPO / "src" / "claude" / "skills" / "skill-doctor" / "scorers" / "efficiency.md"


def _labels(path: Path) -> list[dict[str, object]]:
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
    assert _labels(factory) == _labels(CANONICAL)


def test_every_configured_scorer_has_its_settings_and_rubric() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    for scorer in config["scorers"]:
        assert set(scorer) == {
            "name",
            "rubric",
            "passing_score",
            "sampling_rate",
            "max_sessions",
            "model",
            "self_improvement",
        }
        assert (REPO / scorer["rubric"]).is_file()
        assert 0 < scorer["passing_score"] <= 1
        assert 0 <= scorer["sampling_rate"] <= 1
        assert scorer["self_improvement"] is False
        assert f'"scorer": "{scorer["name"]}"' in (REPO / scorer["rubric"]).read_text(
            encoding="utf-8"
        )
