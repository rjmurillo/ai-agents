"""Tests for the report boundary, the anchor, the stopping rule, and the run health counts."""

from __future__ import annotations

import json
import operator
import re
from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import (
    wv_report,
    wv_report_gate,
    wv_report_notes,
    wv_score,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    import pytest

    from evals.workflow_value.wv_types import Doc, Json

EVAL_DIR = Path(__file__).resolve().parents[2] / "evals" / "workflow_value"
# The tests set the status themselves, so the freeze of the real protocol does not change them.
_LIVE: Doc = json.loads((EVAL_DIR / "protocol.json").read_text(encoding="utf-8"))
DRAFT: Doc = {**{k: v for k, v in _LIVE.items() if k != "frozen"}, "status": "draft"}
FROZEN: Doc = {**DRAFT, "status": "frozen"}
TASKS: Doc = json.loads((EVAL_DIR / "tasks.json").read_text(encoding="utf-8"))
SPLITS: Doc = json.loads((EVAL_DIR / "splits.json").read_text(encoding="utf-8"))
FREEZE = "0123456789abcdef0123456789abcdef01234567"
DATE = "2026-12-15"
STAMP = wv_report_notes.Stamp(FREEZE, DATE)
TOKENS = {"base": 1000, "aa": 1000, "toolkit": 500, "lean": 900}
SHA_AND_DATE = re.compile(r"\(at [0-9a-f]{10}, \d{4}-\d{2}-\d{2}\)")
NOT_COMPLETE = "The run is not complete. The stopping rule gives no verdict before completion."


def _run(slot: wv_score.Slot, **over: Json) -> Doc:
    run: Doc = {
        "harness": slot[0],
        "arm": slot[1],
        "fixture": slot[2],
        "track": slot[3],
        "rep": slot[4],
        "attempt": 1,
        "run_id": "-".join(map(str, slot)),
        "tokens": TOKENS[slot[1]],
        "accepted": True,
        "void": None,
        "checks": {"deliverable_exists": True},
        "judge": {},
        "rework_items": 0,
        "started_skills": [],
        "skill_calls": [],
        "references": [],
        "elapsed_s": 1.0,
        "cost_usd": None,
        "served_models": [],
        "timed_out": False,
        "isolation_hit": False,
        "judge_fault": None,
        "unsupported_calls": 0,
        "threads": 1,
        "skipped_lines": 0,
    }
    run.update(over)
    return run


def _complete() -> list[Doc]:
    return [_run(slot) for slot in wv_score.expected_slots(DRAFT, TASKS)]


def _render(rows: list[Doc], cfg: Doc = DRAFT) -> str:
    stamped = wv_report_notes.with_stamp(cfg, STAMP)
    return wv_report.render(rows, stamped, TASKS, {"summary": "SUMMARY NOTE"}, SPLITS)


def _line(text: str, start: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(start))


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
    gate = (EVAL_DIR / "wv_report_gate.py").read_text(encoding="utf-8")
    notes = (EVAL_DIR / "wv_report_notes.py").read_text(encoding="utf-8")
    for text in ("wv_report_tables", '"## ', "table(", "dollar_lines", "discard_lines"):
        verify(text not in gate, f"wv_report_gate.py must not hold {text}")
    for text in ("release_gate(", "control_holds", "missing_slots", "aa_control("):
        verify(text not in notes, f"wv_report_notes.py must not hold {text}")
    verify(not hasattr(wv_report_gate, "band_of"), "the gate module has no band of its own")


# G2: every count line carries a commit SHA and an ISO date.


def test_anchor_holds_a_sha_and_the_date() -> None:
    verify_equal(wv_report_notes.anchor(FROZEN, STAMP), f"(at {FREEZE[:10]}, {DATE})")
    draft = wv_report_notes.anchor(DRAFT, wv_report_notes.Stamp(None, DATE))
    verify_equal(draft, f"(at {DRAFT['arm_commit'][:10]}, {DATE})")


def test_every_count_line_of_the_report_carries_the_anchor() -> None:
    rows = _complete()[1:]
    slot = wv_score.expected_slots(DRAFT, TASKS)[5]
    rows.extend([_run(slot, attempt=1, void="provider error: x"), _run(slot, attempt=2)])
    text = _render(rows)
    starts = ["Coverage:", "Missing slots", "Discarded attempts:", "Attempts by void cause:"]
    starts.extend(["Counts of attempts", "Run health per harness"])
    for start in starts:
        verify(SHA_AND_DATE.search(_line(text, start)) is not None, _line(text, start))


def test_header_of_a_frozen_protocol_names_both_commits_and_the_date() -> None:
    header = _line(_render(_complete(), FROZEN), "Protocol frozen")
    for part in (FREEZE[:10], DRAFT["arm_commit"][:10], DATE):
        verify(part in header, header)


def test_header_of_a_draft_protocol_says_pilot() -> None:
    text = _render(_complete())
    verify("protocol not frozen" in text, text[:400])
    verify("pilot, not a scored run" in text, text[:400])
    verify("Protocol frozen" not in text, text[:400])


def _argv(folder: Path, protocol: Doc, *extra: str) -> list[str]:
    rows = folder / "runs.jsonl"
    rows.write_text("".join(json.dumps(r) + "\n" for r in _complete()), encoding="utf-8")
    (folder / "protocol.json").write_text(json.dumps(protocol), encoding="utf-8")
    out = folder / "report.md"
    base = ["--rows", str(rows), "--protocol", str(folder / "protocol.json"), "--out", str(out)]
    return [*base, *extra]


def test_main_needs_both_stamp_arguments_for_a_frozen_protocol(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    refused = 2
    for extra in ((), ("--date", DATE), ("--freeze-commit", FREEZE)):
        verify_equal(wv_report.main(_argv(tmp_path, FROZEN, *extra)), refused)
    verify("needs --freeze-commit and --date" in capsys.readouterr().err, "no reason")
    verify(not (tmp_path / "report.md").exists(), "no report without the stamp")
    verify_equal(
        wv_report.main(_argv(tmp_path, FROZEN, "--freeze-commit", FREEZE, "--date", DATE)), 0
    )
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    verify(f"Protocol frozen at commit {FREEZE[:10]}" in text, text[:300])


def test_main_refuses_a_malformed_stamp(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    refused = 2
    for extra in (("--date", "15/12/2026"), ("--date", "2026-13-40"), ("--freeze-commit", "xyz")):
        verify_equal(wv_report.main(_argv(tmp_path, DRAFT, *extra)), refused)
    verify("--date must be YYYY-MM-DD" in capsys.readouterr().err, "no reason")


def test_main_takes_a_draft_protocol_with_no_stamp(tmp_path: Path) -> None:
    verify_equal(wv_report.main(_argv(tmp_path, DRAFT, "--no-splits")), 0)
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    verify(SHA_AND_DATE.search(_line(text, "Coverage:")) is not None, _line(text, "Coverage:"))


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
    rows[0] = {**rows[0], "accepted": False, "judge_fault": "no deliverable"}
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
        {**r, "accepted": False}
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
        {**r, "accepted": False}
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


# G6: the three unfrozen modules print values. They compute none of them.

UNFROZEN_MODULES = ("wv_report.py", "wv_report_tables.py", "wv_report_notes.py")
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
    verify(wv_report_gate.evidence(rows, DRAFT, TASKS, None).tags is None)
    verify(wv_report_gate.evidence(rows, DRAFT, TASKS, SPLITS).tags is not None)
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
