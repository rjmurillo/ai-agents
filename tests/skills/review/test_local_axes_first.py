"""Contract: /review runs its local axes before it spends a model call (issue #7879).

A local axis `FAIL` needs a code change, and a code change makes every model
verdict stale. These tests pin the Process order and the short-circuit in the
template and in each rendered copy.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal

REPO_ROOT = Path(__file__).resolve().parents[3]
RENDERED = (
    "src/claude/skills/review/SKILL.md",
    "src/codex/skills/review/SKILL.md",
    "src/copilot-cli/skills/review/SKILL.md",
    "src/cursor/skills/review/SKILL.md",
    "src/hermes/project-toolkit-delivery/skills/review/SKILL.md",
    "src/muse/skills/review/SKILL.md",
)
SKILL_FILES = ("templates/skills/review.SKILL.md.tmpl", *RENDERED)
LOCAL_AXIS_SCRIPTS = ("assess.py", "doc_accuracy.py", "scan_principles.py", "taste_lints.py")
STEP = re.compile(r"^(\d[a-z]?)\. ", re.MULTILINE)
OLD_ORDER = """## Process

1. Read the diff.
2. **Run the Stage-1 spec-compliance gate.**
4. **Run the axes in `canonical_selected`.**
5. **Run the selected chained skill axes**. Run every axis in `local_selected`
   after the canonical ones.

- local axis 1: Invoke `python3 <assess.py>`

## Output
"""


def _process(text: str) -> str:
    return text.split("\n## Process\n", 1)[1].split("\n## ", 1)[0]


def _steps(text: str) -> dict[str, str]:
    parts = STEP.split(_process(text))
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def _step_order(text: str) -> list[str]:
    return STEP.findall(_process(text))


def _expect_text(phrase: str, text: str) -> None:
    expect(phrase in text, f"missing: {phrase}")


def _expect_missing(phrase: str, text: str) -> None:
    expect(phrase not in text, f"still there: {phrase}")


def _local_axis_step(text: str) -> str:
    found = [k for k, v in _steps(text).items() if "Run every axis in `local_selected`" in v]
    expect_equal(len(found), 1)
    return found[0]


def _runs_local_axes_first(text: str) -> bool:
    order = _step_order(text)
    return order.index(_local_axis_step(text)) < order.index("2")


@pytest.mark.parametrize("path", SKILL_FILES)
def test_local_axes_run_before_the_first_model_axis(path: str) -> None:
    text = (REPO_ROOT / path).read_text(encoding="utf-8")
    _expect_text("Run the Stage-1 spec-compliance gate", _steps(text)["2"])
    expect(_runs_local_axes_first(text), f"{path}: a model axis runs first")


def test_the_order_check_rejects_the_old_order() -> None:
    expect(not _runs_local_axes_first("\n" + OLD_ORDER), "the old order passed")


@pytest.mark.parametrize("path", SKILL_FILES)
def test_every_local_axis_command_sits_in_the_local_step(path: str) -> None:
    text = (REPO_ROOT / path).read_text(encoding="utf-8")
    step = _steps(text)[_local_axis_step(text)]
    for script in LOCAL_AXIS_SCRIPTS:
        _expect_text(f"<{script}>", step)
        expect_equal(_process(text).count(f"<{script}>"), 1)


@pytest.mark.parametrize("path", SKILL_FILES)
def test_axis_selection_precedes_the_local_axes(path: str) -> None:
    text = (REPO_ROOT / path).read_text(encoding="utf-8")
    order = _step_order(text)
    selection = [k for k, v in _steps(text).items() if v.startswith("**Select the axes with")]
    expect_equal(len(selection), 1)
    expect(order.index(selection[0]) < order.index(_local_axis_step(text)), f"{path}: {order}")


@pytest.mark.parametrize("path", SKILL_FILES)
def test_a_local_fail_skips_every_model_axis(path: str) -> None:
    text = (REPO_ROOT / path).read_text(encoding="utf-8")
    step = _steps(text)[_local_axis_step(text)]
    fail = step.split("**Any `FAIL`** (after round 1, only a counted one)", 1)[1].split(
        "**`PASS`, `WARN`, or `UNKNOWN`**", 1
    )[0]
    _expect_text("short-circuit", fail)
    _expect_text("finish the local axes", fail)
    _expect_text("as on a Stage-1 `CRITICAL_FAIL`", fail)
    _expect_text("every model axis `SKIPPED`", fail)
    _expect_text("`spec-compliance` and `correctness` included", fail)
    _expect_text("report the local findings", fail)


@pytest.mark.parametrize("path", SKILL_FILES)
def test_other_local_verdicts_go_on_to_the_merge(path: str) -> None:
    text = (REPO_ROOT / path).read_text(encoding="utf-8")
    step = _steps(text)[_local_axis_step(text)]
    rest = step.split("**`PASS`, `WARN`, or `UNKNOWN`**", 1)[1]
    expect(rest.startswith(": go on; step 7 merges it."), rest[:80])
    _expect_text(
        "When any step short-circuits, skip this merge: the FINAL VERDICT is `CRITICAL_FAIL`.",
        _steps(text)["7"],
    )


@pytest.mark.parametrize("path", SKILL_FILES)
def test_no_sentence_keeps_the_old_order(path: str) -> None:
    text = (REPO_ROOT / path).read_text(encoding="utf-8")
    _expect_missing("after the canonical ones", text)
    _expect_missing("Only a Stage-1 `CRITICAL_FAIL` short-circuits", text)


def test_the_no_subagent_paths_keep_the_order() -> None:
    text = (REPO_ROOT / "src/claude/skills/review/resources/marker-and-no-task.md").read_text(
        encoding="utf-8"
    )
    _expect_text("Run the step 1c local axes first", text)
    _expect_text("When none returns a counted `FAIL`", text)
    _expect_missing("The step 5 local axes", text)
    _expect_text("the step 1b selection as step 4 does", text)


def test_a_later_round_counts_local_findings_before_it_stops() -> None:
    path = REPO_ROOT / "src/claude/skills/review/resources/frozen-finding-contract.md"
    text = path.read_text(encoding="utf-8")
    _expect_text("set a `FAIL` or `WARN` again from the counted findings alone", text)
    _expect_text("`UNKNOWN` stays `UNKNOWN`", text)
    _expect_text("one that fails the axis by itself keeps `FAIL`", text)
    _expect_text("only warnings make it `WARN`, and none makes it `PASS`", text)
