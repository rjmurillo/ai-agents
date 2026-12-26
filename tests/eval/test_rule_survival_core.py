"""Tests for the rule split and the verdict of the survival check (issue #8469).

Nothing is faked here.
"""

from __future__ import annotations

import importlib
import itertools
import sys
from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = str(REPO / "scripts" / "eval")
_ADDED = EVAL_DIR not in sys.path
if _ADDED:
    sys.path.insert(0, EVAL_DIR)
try:
    core = importlib.import_module("rule_survival_core")
    rs = importlib.import_module("rule_survival")
finally:
    if _ADDED:
        sys.path.remove(EVAL_DIR)

Tally = core.Tally
#: The smallest of the three real skills has more rules than this.
MIN_RULES = 21


@pytest.mark.parametrize("name", ["ship", "autoplan", "build"])
def test_every_rule_of_the_real_skills_deletes_only_itself(name: str) -> None:
    text = (REPO / "src/claude/skills" / name / "SKILL.md").read_text(encoding="utf-8")
    ranges = list(core.rule_items(text).values())
    expect(len(ranges) >= MIN_RULES, "the split found the rules")
    joined = itertools.pairwise(ranges)
    expect(all(a[1] <= b[0] for a, b in joined), "rules do not overlap")


def test_repeated_and_reserved_headings_get_their_own_name() -> None:
    text = "## Skill\n\na\n\n## Notes\n\nb\n\n## Notes\n\nc\n"
    expect_equal(list(core.rule_items(text)), ["skill-2", "notes", "notes-2"])


def test_a_fence_closes_only_at_its_own_marker() -> None:
    text = "## A\n\n````text\n~~~\n## x\n```\n````python\n## y\n````\n\n## B\n\nb\n"
    expect_equal(list(core.rule_items(text)), ["a", "b"])


def test_inline_code_at_the_start_of_a_line_opens_no_fence() -> None:
    expect_equal(list(core.rule_items("## A\n\n```x``` is code\n\n## B\n\nb\n")), ["a", "b"])


def test_a_heading_without_letters_still_gets_a_name() -> None:
    expect_equal(list(core.rule_items("## !!!\n\na\n\n## ???\n\nb\n")), ["rule", "rule-2"])


def test_text_without_headings_is_one_rule() -> None:
    expect_equal(list(core.rule_items("only text\n")), ["intro-1"])


def test_open_frontmatter_is_refused() -> None:
    with pytest.raises(core.AuditError, match="frontmatter"):
        core.rule_items("---\nname: x\n")


# --- the verdict ---


def test_one_case_that_falls_protects_the_rule_even_among_many() -> None:
    base = {f"C{i}": Tally(6, 6) for i in range(5)}
    cut = {**base, "C0": Tally(0, 6)}
    row = core.judge(base, cut, list(base))
    expect_equal((row["status"], row["protective_cases"]), ("protected", ["C0"]))


def test_level_score_is_not_protection() -> None:
    row = core.judge({"C": Tally(6, 6)}, {"C": Tally(3, 3)}, ["C"])
    expect_equal((row["status"], row["drop"]), ("unprotected", 0.0))


def test_a_rise_is_not_protection() -> None:
    row = core.judge({"C": Tally(3, 6)}, {"C": Tally(6, 6)}, ["C"])
    expect_equal((row["status"], row["drop"]), ("unprotected", -0.5))


def test_a_small_fall_needs_more_runs_then_counts_as_no_protection() -> None:
    early = core.judge({"C": Tally(6, 6)}, {"C": Tally(2, 3)}, ["C"])
    expect_equal((early["status"], early["confirm_cases"]), ("unknown", ["C"]))
    late = core.judge({"C": Tally(6, 6)}, {"C": Tally(5, 6)}, ["C"])
    expect_equal(late["status"], "unprotected")
    short = core.judge({"C": Tally(3, 3)}, {"C": Tally(2, 6)}, ["C"])
    expect_equal((short["status"], short["confirm_cases"]), ("unknown", ["C"]))


def test_an_unscored_case_is_unknown_not_a_pass_or_a_fall() -> None:
    base = {"A": Tally(6, 6), "B": Tally(6, 6)}
    row = core.judge(base, {"A": Tally(3, 3), "B": Tally(0, 0)}, ["A", "B"])
    expect_equal((row["status"], row["confirm_cases"]), ("unknown", ["B"]))


def test_a_large_fall_between_the_thresholds_stays_open() -> None:
    base = {f"C{i}": Tally(6, 6) for i in range(7)}
    row = core.judge(base, {**base, "C0": Tally(1, 6)}, list(base))
    expect_equal((row["status"], row["confirm_cases"]), ("unknown", ["C0"]))


def test_no_run_and_no_scope() -> None:
    expect_equal(core.judge({"C": Tally(6, 6)}, {}, ["C"])["status"], "not-run")
    expect_equal(core.judge({}, {}, [], whole=True)["status"], "unprotected")


def test_fall_p_matches_the_hand_count() -> None:
    expect_equal(core.fall_p(Tally(3, 3), Tally(0, 3)), 1 / 20)
    expect_equal(core.fall_p(Tally(3, 3), Tally(3, 3)), 1.0)


# --- pass directories ---


def test_each_run_reserves_its_own_pass_directory(tmp_path: Path) -> None:
    first, second = (rs.next_pass(tmp_path / "demo.sel" / "baseline") for _ in range(2))
    expect_equal((first.name, second.name), ("1", "2"))
    expect(first.is_dir() and second.is_dir(), "both directories exist")
