"""Every shipped SKILL.md frontmatter parses under skillforge's stdlib subset parser.

`_conformance_parse.py` reads frontmatter without PyYAML on purpose, so a
consumer's verdict does not depend on what is installed. It supports block
mappings, block sequences, plain and quoted scalars, block scalars, and flow
lists of plain scalars. A flow mapping, or a mapping inside a sequence anywhere but the
top-level `hooks` field, raises
UnsupportedError, and conformance then reports every MUST rule NOT_EVALUATED
and exits 1.

PyYAML-based gates accept those shapes, so nothing else in the repository
notices. ADR-123's first schema used flow collections and broke 16 of 110 skills
at `b8bedf583`; this test is the guard that keeps the defect class from returning.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from tests.lib.expectations import expect
from tests.skills.skillforge.conformance_support import load

_REPO_ROOT = Path(__file__).resolve().parents[3]
subset_parser = load("skillforge_subset_parser_under_test", "_conformance_parse.py")

_TREES = (
    "src/claude/skills",
    "src/copilot-cli/skills",
    "src/codex/skills",
    "src/cursor/skills",
    "src/muse/skills",
)


_ABSOLUTE_FLOOR = 20
_PARSE_LIMIT_SECONDS = 20


def _skill_dirs(tree: str) -> list[Path]:
    root = _REPO_ROOT / tree
    return sorted(p for p in root.iterdir() if (p / "SKILL.md").is_file())


def _minimum_skills(templates_dir: Path) -> int:
    # The fewest skills a healthy walk of a shipped tree can find. The floor
    # only guards against an empty or broken walk. It is not a budget. It is
    # half the skill templates, so a fold that retires a skill moves the floor
    # with the templates and never trips it. _ABSOLUTE_FLOOR keeps a broken
    # templates walk from lowering the floor to zero.
    templates = sum(1 for _ in templates_dir.glob("*.SKILL.md.tmpl"))
    return max(_ABSOLUTE_FLOOR, templates // 2)


def _require_enough_skills(skill_dirs: list[Path], tree: str, templates_dir: Path) -> None:
    floor = _minimum_skills(templates_dir)
    assert len(skill_dirs) > floor, f"examined only {len(skill_dirs)} skills under {tree}"


@pytest.mark.parametrize("tree", _TREES)
def test_every_shipped_frontmatter_parses_under_the_subset(tree: str) -> None:
    skill_dirs = _skill_dirs(tree)

    failures = {
        directory.name: doc.unsupported or doc.parse_error or doc.frontmatter_error
        for directory in skill_dirs
        for doc in [subset_parser.load_skill(directory, _REPO_ROOT)]
        if doc.unsupported or doc.parse_error or doc.frontmatter_error
    }

    _require_enough_skills(skill_dirs, tree, _REPO_ROOT / "templates" / "skills")
    assert failures == {}


def _make_tree(root: Path, count: int) -> list[Path]:
    root.mkdir()
    for index in range(count):
        (root / f"skill-{index}").mkdir()
        (root / f"skill-{index}" / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
    return (
        _skill_dirs(str(root.relative_to(_REPO_ROOT)))
        if root.is_relative_to(_REPO_ROOT)
        else sorted(root.iterdir())
    )


@pytest.mark.parametrize("found", [0, 1, 5])
def test_the_floor_rejects_a_broken_walk(tmp_path: Path, found: int) -> None:
    """Negative control: the production check fails on an empty or near-empty walk."""
    walked = _make_tree(tmp_path / "tree", found)
    with pytest.raises(AssertionError, match="examined only"):
        _require_enough_skills(walked, "tree", _REPO_ROOT / "templates" / "skills")


def test_the_floor_accepts_a_healthy_walk(tmp_path: Path) -> None:
    """Positive control: a walk above the floor passes the same check."""
    templates = tmp_path / "templates"
    templates.mkdir()
    for index in range(60):
        (templates / f"s{index}.SKILL.md.tmpl").write_text("x", encoding="utf-8")
    walked = _make_tree(tmp_path / "tree", 31)
    _require_enough_skills(walked, "tree", templates)


@pytest.mark.parametrize(("templates", "expected"), [(0, 20), (30, 20), (100, 50)])
def test_the_floor_is_half_the_templates_with_an_absolute_minimum(
    tmp_path: Path, templates: int, expected: int
) -> None:
    for index in range(templates):
        (tmp_path / f"s{index}.SKILL.md.tmpl").write_text("x", encoding="utf-8")
    if _minimum_skills(tmp_path) != expected:
        pytest.fail(
            f"{templates} templates gave a floor of {_minimum_skills(tmp_path)}, not {expected}"
        )


@pytest.mark.parametrize(
    ("block", "reason"),
    [
        ("  inputs: [{artifact: x}]\n", "flow mapping"),
        ("  inputs:\n    - artifact: x\n", "mapping inside a sequence"),
        ("  capability: {kind: orchestrator}\n", "flow mapping"),
    ],
    ids=["flow-list-of-mappings", "block-list-of-mappings", "flow-mapping"],
)
def test_shapes_outside_the_subset_are_refused(tmp_path: Path, block: str, reason: str) -> None:
    skill = tmp_path / "demo"
    skill.mkdir()
    (skill / "SKILL.md").write_text(
        f"---\nname: demo\ndescription: Demo.\nmetadata:\n{block}---\n\nBody.\n",
        encoding="utf-8",
    )

    doc = subset_parser.load_skill(skill, tmp_path)

    assert doc.unsupported, f"{reason} should be outside the subset"


def test_parse_time_does_not_grow_with_the_square_of_the_record_count() -> None:
    # A copy of all lines for each record takes about 60 s here. One pass takes about 1 s.
    text = "hooks:\n  Stop:\n" + "    - type: command\n" * 64_000
    start = time.perf_counter()
    subset_parser.parse_frontmatter(text)
    elapsed = time.perf_counter() - start

    expect(elapsed < _PARSE_LIMIT_SECONDS, f"64,000 records took {elapsed:.1f} s")


def test_artifact_keyed_shape_is_inside_the_subset(tmp_path: Path) -> None:
    skill = tmp_path / "demo"
    skill.mkdir()
    (skill / "SKILL.md").write_text(
        "---\nname: demo\ndescription: Demo.\nmetadata:\n"
        "  inputs:\n    requirements-spec:\n      required: false\n    change-request:\n"
        "  outputs:\n    execution-plan:\n      path: plans/active/\n"
        "---\n\nBody.\n",
        encoding="utf-8",
    )

    doc = subset_parser.load_skill(skill, tmp_path)

    assert doc.unsupported is None
    assert doc.fields is not None
    metadata = doc.fields["metadata"]
    assert isinstance(metadata, dict)
    assert set(metadata["inputs"]) == {"requirements-spec", "change-request"}
