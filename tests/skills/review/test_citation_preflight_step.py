"""Contract tests for step 1a of /review, the citation preflight (issue #7880).

These read the skill text. ``test_citation_preflight.py`` runs the script.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal

ROOT = Path(__file__).resolve().parents[3]
REVIEW = ROOT / "src" / "claude" / "skills" / "review"
TEMPLATE = (ROOT / "templates" / "skills" / "review.SKILL.md.tmpl").read_text(encoding="utf-8")
STEP = TEMPLATE[TEMPLATE.index("\n1a. ") : TEMPLATE.index("\n2. **Run the Stage-1")]


def test_the_step_runs_before_the_first_delegation():
    places = [TEMPLATE.index(t) for t in ("\n## Process", "<citation_preflight.py>", "\n2. **Run")]
    expect_equal(places, sorted(places))


@pytest.mark.parametrize(
    ("code", "effect"),
    [
        ("1", "`SKIPPED`"),
        ("1", "`CRITICAL_FAIL`"),
        ("2", "`UNKNOWN`"),
        ("2", "once more"),
        ("0", "go on"),
    ],
)
def test_each_exit_code_has_its_effect(code, effect):
    clause = STEP.split(f"**Exit {code}**")[1].split("**Exit")[0]
    expect(effect in clause, clause)


def test_the_report_always_prints_the_result_line():
    every_exit = STEP.split("**Exit 1**")[0]
    expect("Print its result line under the table." in every_exit, every_exit)


def test_hermes_drops_the_step_and_every_mention_of_it():
    # The Hermes build drops a line that names an excluded file, so a mention of the
    # step on any other line would name a step that copy does not define.
    pack = ROOT / "src" / "hermes" / "project-toolkit-delivery" / "skills" / "review"
    expect("1a" not in (pack / "SKILL.md").read_text(encoding="utf-8"), "step 1a is mentioned")
    pages = sorted(pack.rglob("*.md"))
    expect(len(pages) > 1, "the pack holds no pages")
    dangling = [p.name for p in pages if "citation-preflight.md" in p.read_text(encoding="utf-8")]
    expect_equal(dangling, [])


def test_the_page_documents_every_state_and_exit_code():
    page = (REVIEW / "resources" / "citation-preflight.md").read_text(encoding="utf-8")
    for row in ("| 0 | `CLEAN`, `NOT APPLICABLE` |", "| 1 | `STALE` |", "| 2 | `NOT RUN ("):
        expect(row in page, f"the page lacks {row}")


def test_a_check_that_did_not_run_leaves_no_marker():
    # An acknowledged WARN outranks UNKNOWN in the merge, so UNKNOWN alone is not enough.
    clause = STEP.split("**Exit 2**")[1].split("**Exit")[0]
    expect("write no marker" in clause, clause)


def test_the_rendered_skill_and_the_marker_checklist_carry_it():
    expect(STEP in (REVIEW / "SKILL.md").read_text(encoding="utf-8"), "SKILL.md lacks step 1a")
    checklist = (REVIEW / "resources" / "marker-and-no-task.md").read_text(encoding="utf-8")
    section = checklist.split("## Verification before the marker")[1].split("\n## ")[0]
    expect("`citation_preflight.py` exited `0`" in section, section)
    # Only a copy without the step may skip the check. A lost script may not.
    expect("a missing script is an exit `2` and never passes this item" in section, section)
