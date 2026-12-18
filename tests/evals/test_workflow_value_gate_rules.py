"""Tests for the report boundary, the anchor, the stopping rule, and the run health counts."""

from __future__ import annotations

import operator
import re
from pathlib import Path

from evals.workflow_value import (
    wv_freeze,
    wv_report,
    wv_report_cells,
    wv_report_gate,
    wv_report_notes,
    wv_score,
)
from tests.evals.workflow_value_gate_support import (
    DRAFT,
    EVAL_DIR,
    FROZEN,
    NOT_COMPLETE,
    SPLITS,
    STAMP,
    TASKS,
    _complete,
    _line,
    _render,
)
from tests.evals.workflow_value_support import report_row as _run
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal


def _health_row(text: str, harness: str, arm: str) -> list[str]:
    section = text.split("Run health per harness", 1)[1].split("\n## ", 1)[0]
    line = next(x for x in section.splitlines() if x.startswith(f"| {harness} | {arm} |"))
    return [cell.strip() for cell in line.strip("|").split("|")]


# G1: the boundary between the frozen gate module and the unfrozen text module.


def test_gate_line_comes_from_the_gate_module_alone() -> None:
    rows = _complete()
    line = wv_report_gate.release_gate_line(rows, DRAFT, TASKS, SPLITS)
    verify(line.startswith("Release gate: met."), line)
    verify_equal(_line(_render(rows), "Release gate:"), line)


def test_a_failed_aa_control_reaches_the_gate_line_with_no_input_from_the_report() -> None:
    rows = [
        {**r, "tokens": 3000}
        if (r["harness"], r["arm"], r["track"]) == ("claude", "aa", "review-pr")
        else r
        for r in _complete()
    ]
    text = _render(rows)
    verify(
        _line(text, "Release gate:").startswith("Release gate: no reading. The registered A/A"),
        _line(text, "Release gate:"),
    )


def test_a_missing_slot_reaches_the_gate_line_with_no_input_from_the_report() -> None:
    rows = _complete()[1:]
    verify_equal(
        _line(_render(rows), "Release gate:"), "Release gate: no reading: the run is not complete."
    )


def test_the_report_module_computes_no_gate_input() -> None:
    text = (EVAL_DIR / "wv_report.py").read_text(encoding="utf-8")
    for name in (
        "control_holds",
        "release_gate(",
        "missing_slots",
        "expected_slots",
        "aa_controls",
    ):
        verify(name not in text, f"wv_report.py must not hold {name}")


def test_the_gate_module_builds_no_markdown_and_the_notes_module_decides_nothing() -> None:
    gate = "".join(
        (EVAL_DIR / name).read_text(encoding="utf-8")
        for name in ("wv_report_gate.py", "wv_report_cells.py")
    )
    notes = (EVAL_DIR / "wv_report_notes.py").read_text(encoding="utf-8")
    for text in ("wv_report_tables", '"## ', "table(", "dollar_lines", "discard_lines"):
        verify(text not in gate, f"the gate modules must not hold {text}")
    for text in ("release_gate(", "control_holds", "missing_slots", "aa_control("):
        verify(text not in notes, f"wv_report_notes.py must not hold {text}")
    verify(not hasattr(wv_report_gate, "band_of"), "the gate module has no band of its own")


# G2: every count line carries a commit SHA and an ISO date.


# G3: a frozen protocol and an incomplete run give no verdict.


def _verdict_parts(text: str) -> list[str]:
    parts = ("## Verdict per", "Release gate:", "### Cost per accepted", "Tokens / accepted")
    return [part for part in parts if part in text]


def test_frozen_incomplete_run_prints_no_verdict_and_no_cost() -> None:
    text = _render(_complete()[1:], FROZEN)
    verify_equal(_verdict_parts(text), [])
    for part in ("## Validity", "## Coverage", "Protocol frozen", NOT_COMPLETE):
        verify(part in text, part)
    verify("SUMMARY NOTE" not in text, "the hand-written summary may name a winner")
    verify("## Discarded attempts" not in text, "the discard table lists tokens")


def test_frozen_run_with_a_judge_fault_prints_no_verdict() -> None:
    rows = _complete()
    rows[0] = {**rows[0], "judge_fault": "not judged: no judge.json"}
    text = _render(rows, FROZEN)
    verify_equal(_verdict_parts(text), [])
    verify(NOT_COMPLETE in text, text[-300:])
    verify(wv_report_gate.withhold_verdict(rows, FROZEN, TASKS), "gate module withholds")


def test_frozen_complete_run_prints_the_verdict() -> None:
    text = _render(_complete(), FROZEN)
    verify("## Verdict per workflow track" in text)
    verify("Release gate: met." in text)
    verify(NOT_COMPLETE not in text, "a complete run needs no stop line")


def test_a_no_deliverable_row_is_a_scored_failure_not_a_judge_fault() -> None:
    rows = _complete()
    rows[0] = {**rows[0], "accepted": False, "gated": False, "judge_fault": "no deliverable"}
    verify(not wv_report_gate.withhold_verdict(rows, FROZEN, TASKS), "no deliverable is scored")
    verify_equal(wv_report_gate.run_state(rows, FROZEN, TASKS).judge_faults, 0)


def test_draft_incomplete_run_renders_everything_as_a_pilot() -> None:
    text = _render(_complete()[1:])
    for part in ("## Verdict per workflow track", "Release gate:", "### Cost per accepted"):
        verify(part in text, part)
    verify("pilot, not a scored run" in text)
    verify(NOT_COMPLETE not in text, "a draft protocol has no stopping rule")


# G4: void at the limit, judge faults, and skipped lines per harness and arm.


def test_health_counts_void_at_the_limit_judge_faults_and_skipped_lines() -> None:
    slots = wv_score.expected_slots(DRAFT, TASKS)
    claude = [s for s in slots if s[:2] == ("claude", "base")]
    rows = [r for r in _complete() if _slot(r) not in claude[:3]]
    limit = int(DRAFT["max_attempts"])
    rows += [_run(claude[0], attempt=n, void="provider error: x") for n in range(1, limit + 1)]
    rows += [_run(claude[1], attempt=1, void="provider error: x")]
    rows += [_run(claude[2], skipped_lines=7, judge_fault="not judged: no judge.json")]
    health = wv_report_gate.run_health(rows, DRAFT)
    verify_equal(health["claude", "base"], wv_report_gate.Health(1, 1, 7))
    verify_equal(health["codex", "base"], wv_report_gate.Health(0, 0, 0))
    row = _health_row(_render(rows), "claude", "base")
    verify_equal(row[-3:], ["1", "1", "7"])


_slot = operator.itemgetter("harness", "arm", "fixture", "track", "rep")


def test_health_lists_every_arm_with_zero_counts_on_a_clean_run() -> None:
    health = wv_report_gate.run_health(_complete(), DRAFT)
    verify_equal(len(health), sum(len(spec["arms"]) for spec in DRAFT["harnesses"].values()))
    verify_equal(set(health.values()), {wv_report_gate.Health(0, 0, 0)})


def test_a_void_slot_with_attempts_left_is_missing_not_void_at_the_limit() -> None:
    slot = wv_score.expected_slots(DRAFT, TASKS)[0]
    rows = [r for r in _complete() if _slot(r) != slot]
    rows.append(_run(slot, attempt=1, void="provider error: x"))
    verify_equal(wv_report_gate.run_health(rows, DRAFT)[slot[0], slot[1]].void_at_limit, 0)
    verify_equal(wv_report_gate.run_state(rows, DRAFT, TASKS).missing, [slot])


# G5: a `no reading` cell of the A/A table names the reason and the floor.


def test_aa_no_reading_cell_names_the_reason_and_the_floor() -> None:
    rows = [
        {**r, "accepted": False, "gated": False}
        if r["harness"] == "claude" and r["track"] == "plan-feature" and r["arm"] in {"aa", "base"}
        else r
        for r in _complete()
    ]
    floor = DRAFT["band"]["min_accepted"]
    claude = _render(rows).split("## claude: model", 1)[1].split("## codex:")[0]
    cell = f"no reading: accepted 0 against base 0, floor {floor}"
    verify(f"| no quotient | {cell} |" in claude, claude[:200])


def test_aa_outside_cell_by_the_count_rule_shows_the_counts_and_the_floor() -> None:
    rows = [
        {**r, "accepted": False, "gated": False}
        if r["harness"] == "claude" and r["track"] == "plan-feature" and r["arm"] == "aa"
        else r
        for r in _complete()
    ]
    claude = _render(rows).split("## claude: model", 1)[1].split("## codex:")[0]
    floor = DRAFT["band"]["min_accepted"]
    note = f"count rule: accepted 0 against base 50, floor {floor}, no quotient"
    verify(f"| no quotient | outside ({note}) |" in claude, claude[:200])


def test_aa_inside_cell_stays_short() -> None:
    claude = _render(_complete()).split("## claude: model", 1)[1].split("## codex:")[0]
    verify("| 1.000 | inside |" in claude, claude[:200])


# G6: the unfrozen text modules print values. They compute none of them.

# `wv_probes.py` is left out: it runs the arms, so it names them and is no text module.
UNFROZEN_MODULES = tuple(
    Path(name).name for name in wv_freeze.UNFROZEN if not name.endswith("wv_probes.py")
)
COMPUTING = (
    "read_pair|read_tracks|aa_control|aa_passes|band_of|track_costs|tag_costs|missing_slots"
    "|scored_runs|expected_slots|release_gate|discarded|cost_of|attempts_by_slot|slot_of"
    "|score_run|fisher_exact"
)


def test_the_unfrozen_modules_call_no_function_that_computes_a_value() -> None:
    call = re.compile(rf"\b({COMPUTING})\(")
    for name in UNFROZEN_MODULES:
        found = call.search((EVAL_DIR / name).read_text(encoding="utf-8"))
        verify(found is None, f"{name} calls {found and found.group(0)}")


def test_the_unfrozen_modules_type_no_arm_name() -> None:
    literal = re.compile(r"[\"'](base|aa|toolkit|lean)[\"']")
    for name in UNFROZEN_MODULES:
        found = literal.search((EVAL_DIR / name).read_text(encoding="utf-8"))
        verify(found is None, f"{name} holds the literal {found and found.group(0)}")


def test_the_boundary_pattern_sees_a_call_and_skips_a_longer_name() -> None:
    call = re.compile(rf"\b({COMPUTING})\(")
    verify(call.search("wv_score.scored_runs(rows)") is not None)
    verify(call.search("wv_report_gate.release_gate_line(rows)") is None)
    verify(call.search("wv_report_gate.aa_controls(costs)") is None)


def test_evidence_without_splits_has_no_tag_part() -> None:
    rows = _complete()
    verify(wv_report_cells.evidence(rows, DRAFT, TASKS, None).tags is None)
    verify(wv_report_cells.evidence(rows, DRAFT, TASKS, SPLITS).tags is not None)
    plain = wv_report.render(rows, wv_report_notes.with_stamp(DRAFT, STAMP), TASKS, {}, None)
    verify("## Verdict per task tag" not in plain)
    verify("Release gate:" not in plain)


# G7: the coverage line counts the filled slots that are void at the attempt limit.


def test_coverage_counts_a_slot_void_at_the_limit_as_filled_and_not_accepted() -> None:
    slot = wv_score.expected_slots(DRAFT, TASKS)[0]
    rows = [r for r in _complete() if _slot(r) != slot]
    limit = int(DRAFT["max_attempts"])
    rows += [_run(slot, attempt=n, void="provider error: x") for n in range(1, limit + 1)]
    state = wv_report_gate.run_state(rows, DRAFT, TASKS)
    verify_equal((len(state.missing), state.void_filled), (0, 1))
    start = f"Coverage: {state.expected} of {state.expected} expected slots are filled; "
    tail = "1 of them are void at the attempt limit and count as not accepted."
    verify(_line(_render(rows), "Coverage:").startswith(start + tail), _line(_render(rows), "Cov"))
