"""Parser tests for evals/skill-description-routing/observe_listing.py."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "skill-description-routing"


def _load() -> ModuleType:
    before = list(sys.path)
    sys.path.insert(0, str(REPO / "scripts" / "eval"))
    try:
        spec = importlib.util.spec_from_file_location(
            "skill_description_routing_observe_listing", EVAL_DIR / "observe_listing.py"
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path[:] = before


observe = _load()


def test_parse_listing_content_marks_descriptions_and_bare_entries() -> None:
    content = "\n".join(
        [
            "- alpha: Alpha description.",
            "continuation that belongs to alpha",
            "- beta",
            "- gamma-one: Gamma description.",
        ]
    )

    assert observe.parse_listing_content(content) == {
        "alpha": True,
        "beta": False,
        "gamma-one": True,
    }


def test_parse_listing_content_ignores_non_entry_lines() -> None:
    content = "header\n- alpha: Alpha.\nnot-an-entry\n- beta   \n"

    assert observe.parse_listing_content(content) == {"alpha": True, "beta": False}


def test_listing_attachment_reads_the_skill_listing_row(tmp_path: Path) -> None:
    project = tmp_path / "projects" / "repo"
    project.mkdir(parents=True)
    rows = [
        {"type": "attachment", "attachment": {"type": "other"}},
        {"type": "attachment", "attachment": {"type": "skill_listing", "content": "- alpha: A.\n"}},
    ]
    (project / "session.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )

    assert observe.listing_attachment(tmp_path)["content"] == "- alpha: A.\n"


def test_listing_attachment_fails_when_the_transcript_has_no_listing(tmp_path: Path) -> None:
    project = tmp_path / "projects" / "repo"
    project.mkdir(parents=True)
    (project / "session.jsonl").write_text("{}\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="skill_listing"):
        observe.listing_attachment(tmp_path)
