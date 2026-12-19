"""Tests for the report rules: coverage, A/A control, gate evidence, discards, token parts.

Each test builds a complete run from the real `protocol.json`, `tasks.json`, and
`splits.json`, then changes one thing.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path

from evals.workflow_value import (
    wv_freeze,
    wv_report_cells,
    wv_report_cost,
    wv_report_gate,
    wv_score,
)
from tests.evals.workflow_value_report_rules_support import (
    ANCHOR,
    BAND,
    CFG,
    EVAL_DIR,
    EXPECTED,
    TAIL,
    TASKS,
    _complete,
    _line,
    _render,
    _section,
)
from tests.evals.workflow_value_support import report_row as _run
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal


def test_band_has_the_floor_of_the_protocol_and_is_built_in_one_place() -> None:
    verify_equal(BAND, wv_score.Band(0.667, 1.5, 5))
    names = [Path(n).name for n in wv_freeze.UNFROZEN if not n.endswith("wv_probes.py")]
    names.append("wv_report_gate.py")
    sources = [(EVAL_DIR / name).read_text(encoding="utf-8") for name in names]
    verify("wv_report_cost.py" in names, "the cost tables are in the list")
    verify_equal(sum(text.count("Band(") for text in sources), 0)
    verify(not hasattr(wv_report_gate, "band_of"), "the report builds no band of its own")


def test_complete_run_states_coverage_and_the_gate_reads() -> None:
    text = _render(_complete())
    verify(
        f"Coverage: {EXPECTED} of {EXPECTED} expected slots {TAIL}" in text,
        _line(text, "Coverage"),
    )
    verify("Missing slots" not in text, "a complete run lists no missing slot")
    verify("Release gate: met." in text, _line(text, "Release gate"))


def test_incomplete_run_lists_the_missing_slot_and_the_gate_has_no_reading() -> None:
    rows = _complete()
    gone = rows.pop(0)
    text = _render(rows)
    verify(f"Coverage: {EXPECTED - 1} of {EXPECTED} expected slots {TAIL}" in text)
    slot = f"- {gone['harness']} / {gone['arm']} / {gone['fixture']} / {gone['track']} / rep 1"
    verify(slot in text, text[:600])
    verify_equal(_line(text, "Release gate"), "Release gate: no reading: the run is not complete.")


def test_missing_slots_are_capped_at_twenty() -> None:
    rows = _complete()[40:]
    text = _render(rows)
    verify(f"Missing slots, 20 of 40 shown. {ANCHOR}" in text, text[:900])
    verify_equal(sum(1 for line in text.splitlines() if line.startswith("- claude / aa /")), 20)


def test_counts_in_prose_carry_the_arm_commit_or_a_date() -> None:
    rows = _complete()
    rows[0] = _run(wv_score.expected_slots(CFG, TASKS)[0], attempt=1, void="setup failed: x")
    rows.append({**rows[0], "attempt": 2, "void": None})
    text = _render(rows)
    for start in ("Coverage:", "Discarded attempts:", "Attempts by void cause:"):
        verify(ANCHOR in _line(text, start), _line(text, start))
    bare = {key: value for key, value in CFG.items() if key != "arm_commit"}
    dated = _render(rows, bare)
    verify(re.search(r"\d{4}-\d{2}-\d{2}", _line(dated, "Coverage:")) is not None)


def test_aa_control_holds_when_every_registered_track_ties() -> None:
    text = _render(_complete())
    heading = "### A/A control: holds"
    verify_equal(text.count(heading), len(CFG["harnesses"]))
    verify("OUTSIDE" not in text)


def test_aa_control_outside_band_names_the_reason_and_marks_the_track() -> None:
    rows = [
        {**r, "tokens": 3000}
        if (r["harness"], r["arm"], r["track"]) == ("claude", "aa", "review-pr")
        else r
        for r in _complete()
    ]
    text = _render(rows)
    claude = _section(text, "## claude: model").split("## codex:")[0]
    verify("### A/A control: does not hold (outside band)" in claude)
    verify("| review-pr | 50,000 / 50 = 1,000 | 150,000 / 50 = 3,000 | 3.000 | outside |" in claude)
    verify("### A/A control: holds" in _section(text, "## codex: model"))


def test_aa_control_lists_a_track_with_no_a_a_runs_as_not_run() -> None:
    rows = [r for r in _complete() if (r["arm"], r["track"]) != ("aa", "plan-feature")]
    text = _render(rows)
    codex = _section(text, "## codex: model")
    verify("### A/A control: does not hold (not run)" in codex)
    verify("| plan-feature | 50,000 / 50 = 1,000 | not run | n/a | not run |" in codex)
    verify_equal(_line(text, "Release gate").startswith("Release gate: no reading"), expected=True)


def test_aa_table_lists_a_registered_track_with_no_runs_as_not_run() -> None:
    costs = wv_score.track_costs([_run(("claude", "base", "f1", "t1", 1))], "judged")
    cells = wv_report_cells.cells_of(
        costs, {"claude": ["base", "aa"]}, BAND, wv_report_cells.Scope(["t1", "t2"])
    )
    text = wv_report_cost.aa_table(cells, "claude")
    verify_equal(cells.aa["claude"]["missing"], ["t1", "t2"])
    rows = [[c.strip() for c in line.strip("|").split("|")] for line in text.splitlines()[2:]]
    verify_equal(rows[0], ["t1", "1,000 / 1 = 1,000", "not run", "n/a", "not run"])
    verify_equal(rows[1], ["t2", "not run", "not run", "n/a", "not run"])


def test_aa_control_names_the_tracks_with_no_reading() -> None:
    rows = [
        {**r, "accepted": False, "gated": False}
        if r["harness"] == "claude" and r["track"] == "plan-feature" and r["arm"] in {"aa", "base"}
        else r
        for r in _complete()
    ]
    claude = _section(_render(rows), "## claude: model").split("## codex:")[0]
    verify("### A/A control: holds; no reading on plan-feature" in claude)
    verify("| no quotient | no reading: accepted 0 against base 0, floor 5 |" in claude)


def test_gate_line_lists_each_judgment_track_and_the_second_raters_reading() -> None:
    text = _render(_complete())
    gate = _line(text, "Release gate")
    verify("The `judgment` tracks of the toolkit arm on claude:" in gate, gate)
    for track in ("review-pr", "respond-review-comments", "triage-pr-comments"):
        verify(f"{track} wins" in gate, gate)
    verify("(lean)" not in gate, gate)
    verify(
        "Under the second rater's tags the `judgment` reading is claude wins; codex wins." in gate,
        gate,
    )


def test_gate_line_shows_the_lean_arm_where_it_ran() -> None:
    gate = _line(_render(_complete()), "Release gate")
    verify(" The `judgment` tracks of the lean arm on claude: " in gate, gate)
    lean = gate.split("of the lean arm on claude: ", 1)[1].split(".", 1)[0]
    verify("review-pr ties" in lean, gate)
    toolkit = gate.split("of the toolkit arm on claude: ", 1)[1].split(".", 1)[0]
    verify("review-pr wins" in toolkit and "review-pr ties" not in toolkit, gate)
    no_lean = copy.deepcopy(CFG)
    no_lean["harnesses"]["claude"]["arms"].remove("lean")
    no_lean["pairs"]["claude"] = [e for e in no_lean["pairs"]["claude"] if "lean" not in e.values()]
    rows = [r for r in _complete() if r["arm"] != "lean"]
    plain = _line(_render(rows, no_lean), "Release gate")
    verify("Release gate: met." in plain, plain)
    verify("lean arm" not in plain, plain)


def test_gate_line_second_rater_reading_can_differ_from_the_registered_one() -> None:
    rows = [
        {**r, "tokens": 3000}
        if (r["harness"], r["arm"], r["track"]) == ("claude", "toolkit", "plan-feature")
        else r
        for r in _complete()
    ]
    gate = _line(_render(rows), "Release gate")
    verify("The toolkit arm wins on `judgment` tasks on claude, codex." in gate, gate)
    verify("the `judgment` reading is claude ties; codex wins." in gate, gate)
