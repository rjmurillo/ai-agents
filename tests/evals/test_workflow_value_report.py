"""Tests for evals/workflow_value/wv_report.py: table cells, CSV, render, main."""

from __future__ import annotations

import copy
import csv
import io
import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_report as wr
from evals.workflow_value import wv_report_gate as wg
from evals.workflow_value import wv_report_tables as wt
from evals.workflow_value import wv_score as score
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json

BAND = score.Band(0.8, 1.25)
SONNET = "claude-sonnet-5-5"
SOL = "gpt-6.2-sol"
HARNESSES = {"claude": ["base", "toolkit", "lean", "aa"], "codex": ["base", "toolkit", "aa"]}
ARM_COMMIT = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
PROTOCOL = {
    "title": "T",
    "arm_commit": ARM_COMMIT,
    "reps": 1,
    "max_attempts": 3,
    "max_infra_attempts": 10,
    "band": {"lo": 0.8, "hi": 1.25, "min_accepted": 1, "count_alpha": 0.001},
    "harnesses": {
        "claude": {"model": SONNET, "arms": ["base", "toolkit", "lean", "aa"]},
        "codex": {"model": SOL, "arms": ["base", "toolkit", "aa"]},
    },
}
TASKS = {"scored_fixtures": ["f1"], "tracks": {"t1": {}}}


def row(**overrides: Json) -> Doc:
    # fmt: off
    base: Doc = {
        "harness": "claude", "arm": "base", "fixture": "f1", "track": "t1", "rep": 1,
        "attempt": 1, "void": None, "timed_out": False, "isolation_hit": False, "tokens": 1000,
        "cost_usd": 1.0, "accepted": True, "rework_items": 0, "started_skills": [],
        "skill_calls": [], "references": [], "elapsed_s": 10.0, "served_models": [SONNET],
        "judge": {"r1": True}, "judge_fault": None, "checks": {"a": True},
        "unsupported_calls": 0, "run_id": "run-1", "requested_model": SONNET, "turns": 3,
    }
    # fmt: on
    base.update(overrides)
    return base


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def body(text: str) -> list[list[str]]:
    return [cells(line) for line in text.splitlines()[2:]]


def section(text: str, heading: str) -> str:
    return text.split(heading, 1)[1].split("\n## ", 1)[0]


def tcost(accepted: int, low: int, dollars: float | None = None) -> Json:
    return score.TrackCost(max(accepted, 1), accepted, low, low, 0, dollars, 0, 0, 0.0)


def gcells(costs: Json, names: tuple[str, ...] = ("t1",)) -> wg.Cells:
    return wg.cells_of(costs, HARNESSES, BAND, list(names))


def tt(rows: list[Doc], arms: list[str], harness: str = "claude") -> list[list[str]]:
    return body(wr.track_table(gcells(score.track_costs(rows)), harness, arms))


def test_cpao_cell_shows_total_accepted_and_quotient_with_separators():
    verify_equal(wr.cpao_cell(tcost(2, 1_234_566)), "1,234,566 / 2 = 617,283")


def test_cpao_cell_zero_accepted_says_no_quotient_and_divides_nothing():
    cell = wr.cpao_cell(tcost(0, 10_000))
    verify_equal(cell, "10,000 tokens, 0 accepted: no quotient")
    verify("/" not in cell)
    verify("=" not in cell)


def test_dollar_cell_variants():
    verify_equal(wr.dollar_cell(tcost(4, 1, dollars=1.5)), "$1.50 / 4 = $0.375")
    verify_equal(wr.dollar_cell(tcost(0, 1, dollars=2.0)), "$2.00, 0 accepted: no quotient")
    verify_equal(wr.dollar_cell(tcost(1, 1, dollars=None)), "NOT MEASURED")


def test_num_and_table_helpers():
    verify_equal(wt.num(None), "n/a")
    verify_equal(wt.num(1234567), "1,234,567")
    verify_equal(wt.num(2.5, 1), "2.5")
    verify_equal(wt.table(["A", "B"], [["1", "2"]]), "| A | B |\n|---|---|\n| 1 | 2 |")


def test_track_table_rows_ratio_and_verdict():
    rows = [row(), row(arm="toolkit", tokens=500, cost_usd=0.4)]
    costs = score.track_costs(rows)
    text = wr.track_table(gcells(costs), "claude", ["base", "toolkit", "lean"])
    data = body(text)
    verify_equal(len(data), 2)  # lean has no runs, so no row
    verify_equal(data[0], [
        "t1", "base", "1", "1", "1,000 / 1 = 1,000", "1.000", "baseline", "$1.00 / 1 = $1.000",
        "1.000", "0 of 1", "0", "10", "0",
    ])  # fmt: skip
    verify_equal(data[1][:9], [
        "t1", "toolkit", "1", "1", "500 / 1 = 500", "0.500", "wins", "$0.40 / 1 = $0.400", "0.400",
    ])  # fmt: skip
    verify("Ratio to base" in text.splitlines()[0])


def test_dollar_ratio_needs_a_quotient_on_both_sides():
    verify_equal(wr.dollar_ratio(tcost(2, 1, dollars=3.0), tcost(1, 1, dollars=1.0)), "1.500")
    verify_equal(wr.dollar_ratio(tcost(2, 1, dollars=3.0), None), "n/a")
    verify_equal(wr.dollar_ratio(tcost(0, 1, dollars=3.0), tcost(1, 1, dollars=1.0)), "n/a")
    verify_equal(wr.dollar_ratio(tcost(2, 1, dollars=3.0), tcost(0, 1, dollars=1.0)), "n/a")
    verify_equal(wr.dollar_ratio(tcost(2, 1, dollars=None), tcost(1, 1, dollars=1.0)), "n/a")
    verify_equal(wr.dollar_ratio(tcost(2, 1, dollars=3.0), tcost(1, 1, dollars=0.0)), "n/a")


def test_track_table_zero_accepted_arm_has_no_ratio():
    rows = [row(), row(arm="toolkit", tokens=50, cost_usd=0.4, accepted=False)]
    data = tt(rows, ["base", "toolkit"])
    verify_equal(
        data[1][4:8],
        [
            "50 tokens, 0 accepted: no quotient",
            "n/a",
            "no reading",
            "$0.40, 0 accepted: no quotient",
        ],
    )


def test_track_table_flags_reading_that_depends_on_missing_usage():
    rows = [
        row(),
        row(arm="toolkit", rep=1, tokens=700),
        row(arm="toolkit", rep=2, tokens=None, accepted=False),
    ]
    data = tt(rows, ["base", "toolkit"])
    verify_equal(data[1][5:7], ["0.700", "loses (flagged)"])
    verify_equal(data[1][-1], "1")


def test_track_table_only_lists_the_named_harness():
    rows = [row(), row(harness="codex", tokens=5)]
    data = tt(rows, ["base"], "codex")
    verify_equal([r[4] for r in data], ["5 / 1 = 5"])


def _two_harness_costs() -> Json:
    rows = [
        row(),
        row(arm="toolkit", tokens=500),
        row(arm="lean", tokens=2000, accepted=False),
        row(track="t2"),
        row(track="t2", arm="toolkit", tokens=1000),
        row(harness="codex"),
        row(harness="codex", arm="toolkit", tokens=1500),
    ]
    return score.track_costs(rows)


def test_verdict_table_one_column_per_harness_with_not_run():
    text = wr.verdict_table(gcells(_two_harness_costs(), ("t1", "t2")), HARNESSES, "toolkit")
    lines = text.splitlines()
    verify_equal(cells(lines[0]), ["Track", "claude", "codex"])
    verify_equal(cells(lines[2]), [
        "t1", "toolkit wins (ratio 0.500)", "toolkit loses (ratio 1.500)",
    ])  # fmt: skip
    verify_equal(cells(lines[3]), ["t2", "toolkit ties (ratio 1.000)", "not run"])


def test_verdict_table_harness_without_arm_is_not_a_column():
    text = wr.verdict_table(gcells(_two_harness_costs(), ("t1", "t2")), HARNESSES, "lean")
    verify_equal(cells(text.splitlines()[0]), ["Track", "claude"])
    verify("codex" not in text)
    verify_equal(
        cells(text.splitlines()[2])[1],
        "lean no reading (no quotient) no reading: accepted 0 against base 1, floor 1",
    )


def test_aa_table_inside_band_holds():
    rows = [row(), row(arm="aa", tokens=1100)]
    cell = gcells(score.track_costs(rows))
    text = wr.aa_table(cell, "claude")
    verify_equal(cell.aa["claude"]["holds"], expected=True)
    verify_equal(body(text), [["t1", "1,000 / 1 = 1,000", "1,100 / 1 = 1,100", "1.100", "inside"]])
    verify("band 0.8, 1.25" in text.splitlines()[0])


def test_aa_table_outside_band_does_not_hold():
    rows = [row(), row(arm="aa", tokens=2000), row(track="t2"), row(track="t2", arm="aa")]
    cell = gcells(score.track_costs(rows), ("t1", "t2"))
    text = wr.aa_table(cell, "claude")
    verify_equal(cell.aa["claude"]["holds"], expected=False)
    verify_equal(
        [(r[0], r[3], r[4]) for r in body(text)],
        [("t1", "2.000", "outside"), ("t2", "1.000", "inside")],
    )


def test_aa_table_zero_accepted_reads_no_reading():
    rows = [row(accepted=False), row(arm="aa", accepted=False)]
    cell = gcells(score.track_costs(rows))
    text = wr.aa_table(cell, "claude")
    verify_equal(
        body(text)[0][3:], ["no quotient", "no reading: accepted 0 against base 0, floor 1"]
    )
    verify_equal(cell.aa["claude"]["no_reading"], ["t1"])


def _task_rows() -> list[Doc]:
    return [
        row(rep=1, tokens=100, elapsed_s=10.0, rework_items=1, accepted=True),
        row(rep=2, tokens=300, elapsed_s=20.0, rework_items=2, accepted=False),
        row(arm="toolkit", rep=1, started_skills=["s1", "s2"], tokens=None, elapsed_s=None),
        row(arm="toolkit", rep=2, started_skills=["s1", "s2"], tokens=None, elapsed_s=None),
        row(arm="aa", tokens=9),
        row(harness="codex", tokens=7),
    ]


def test_task_table_aggregates_repetitions_by_hand():
    text = wt.task_table(wg.scored_rows(_task_rows()), "claude", ["base", "toolkit"])
    data = body(text)
    verify_equal(
        data[0], ["t1", "f1", "base", "none x2", "1 of 2", "200", "15", "3", "NOT MEASURED"]
    )
    verify_equal(
        data[1],
        [
            "t1",
            "f1",
            "toolkit",
            "s1+s2 x2",
            "2 of 2",
            "n/a",
            "n/a",
            "0",
            "NOT MEASURED",
        ],
    )
    verify_equal(len(data), 2)  # aa arm and codex rows stay out
    verify("Human correction minutes" in text.splitlines()[0])


def test_task_table_skips_arm_without_runs_and_empty_input():
    data = body(wt.task_table(wg.scored_rows(_task_rows()), "claude", ["lean", "base"]))
    verify_equal([r[2] for r in data], ["base"])
    verify_equal(body(wt.task_table([], "claude", ["base"])), [])


def test_task_table_scores_last_attempt_only():
    rows = [
        row(attempt=1, void="foreign model", accepted=False, tokens=999),
        row(attempt=2, tokens=40),
    ]
    data = body(wt.task_table(wg.scored_rows(rows), "claude", ["base"]))
    verify_equal(data[0][4:6], ["1 of 1", "40"])


def test_routing_table_counts_skills_references_and_refused_calls():
    rows = [
        row(
            arm="toolkit", rep=1, started_skills=["babysit-pr"], track="babysit-pr",
            references=["ref.md", "ref.md", "other.md"],
            skill_calls=[{"skill": "babysit-pr", "ok": True}, {"skill": "x", "ok": False}],
        ),
        row(arm="toolkit", rep=2, started_skills=["babysit-pr"], track="babysit-pr",
            references=["ref.md"]),
        row(arm="toolkit", rep=3, track="babysit-pr", accepted=False),
        row(arm="base", track="babysit-pr"),
        row(arm="toolkit", track="other", started_skills=["zzz"]),
    ]  # fmt: skip
    data = body(wt.routing_table(wg.scored_rows(rows), "babysit-pr"))
    verify_equal(
        data,
        [
            ["claude", "base", "1", "0", "none", "none", "0", "1"],
            ["claude", "toolkit", "3", "2", "babysit-pr x2", "ref.md x3, other.md x1", "1", "2"],
        ],
    )


def test_routing_table_no_rows_for_track():
    verify_equal(body(wt.routing_table(wg.scored_rows([row()]), "babysit-pr")), [])


def test_validity_table_counts_attempts_voids_and_faults():
    rows = [
        row(attempt=1, void="foreign model", served_models=[SOL]),
        row(attempt=2, served_models=[SONNET], judge_fault="bad json", unsupported_calls=2),
        row(rep=2, timed_out=True, judge_fault="no deliverable"),
        row(rep=3, isolation_hit=True, void="setup failed", served_models=[]),
        row(arm="toolkit"),
    ]
    data = body(wt.validity_table(rows, wg.scored_rows(rows)))
    # base: 4 attempts, 2 void; 3 scored (rep 1, 2, 3); rep 3 is still void
    verify_equal(data[0], [
        "claude", "base", "4", "2", "3", "1", "1", "1", SONNET, "1", "2", "no provider count", "0",
    ])  # fmt: skip
    verify_equal(
        data[1][:11], ["claude", "toolkit", "1", "0", "1", "0", "0", "0", SONNET, "0", "0"]
    )


def test_validity_table_no_served_models_recorded():
    data = body(wt.validity_table([row(served_models=[])], wg.scored_rows([row(served_models=[])])))
    verify_equal(data[0][8], "none recorded")


def test_csv_one_line_per_attempt_including_void_with_header():
    rows = [
        row(attempt=2, run_id="b2", void=None),
        row(attempt=1, run_id="b1", void="foreign model", accepted=False, judge=None,
            checks={"a": False, "b": True, "c": False}),
        row(arm="toolkit", run_id="t1", started_skills=["s1", "s2"], references=["r.md"],
            judge={"r1": True, "r2": False}, served_models=["m1", "m2"]),
    ]  # fmt: skip
    text = wt.csv_text(rows)
    verify_equal(text.splitlines()[0], ",".join(wt.CSV_FIELDS))
    parsed = list(csv.DictReader(io.StringIO(text)))
    verify_equal(len(parsed), 3)
    verify_equal(
        [p["run_id"] for p in parsed],
        [
            "b1",
            "b2",
            "t1",
        ],
    )  # base before toolkit; attempt 1 first
    void, clean, toolkit = parsed
    verify_equal((void["void"], void["accepted"]), ("foreign model", "False"))
    verify_equal((void["failed_checks"], void["failed_rubric_items"]), ("a c", ""))
    verify_equal(clean["void"], "")
    verify_equal(
        (toolkit["skill_started"], toolkit["skills"], toolkit["references"]),
        (
            "yes",
            "s1 s2",
            "r.md",
        ),
    )
    verify_equal((toolkit["failed_rubric_items"], toolkit["served_models"]), ("r2", "m1 m2"))
    verify_equal(clean["skill_started"], "no")
    verify(all(p["human_correction_minutes"] == "NOT MEASURED" for p in parsed))


def test_csv_empty_rows_is_header_only():
    verify_equal(wt.csv_text([]), ",".join(wt.CSV_FIELDS) + "\n")


def _render_rows(aa_tokens: int = 1000) -> list[Doc]:
    rows = []
    for harness, model in (("claude", SONNET), ("codex", SOL)):
        rows += [
            row(harness=harness, served_models=[model], requested_model=model),
            row(harness=harness, arm="toolkit", tokens=500, served_models=[model]),
            row(harness=harness, arm="aa", tokens=aa_tokens, served_models=[model]),
        ]
    rows.extend(
        [
            row(arm="lean", tokens=900),
            row(track="babysit-pr", arm="toolkit", started_skills=["babysit-pr"]),
        ]
    )
    return rows


def test_render_has_section_per_harness_with_model_and_notes():
    notes = {"summary": " SUMMARY TEXT ", "method": "METHOD TEXT", "limits": "LIMITS TEXT"}
    text = wr.render(_render_rows(), PROTOCOL, TASKS, notes)
    verify(text.startswith("# T\n"))
    verify(text.endswith("\n"))
    verify(not text.endswith("\n\n"))
    verify(f"## claude: model `{SONNET}`" in text)
    verify(f"## codex: model `{SOL}`" in text)
    verify(text.index("## claude:") < text.index("## codex:"))
    for needle in ("SUMMARY TEXT", "METHOD TEXT", "LIMITS TEXT", "## Verdict per workflow track"):
        verify(needle in text)
    for needle in ("## PR babysitting track: routing", "## Validity", "### Per-task table"):
        verify(needle in text)
    verify(text.index("## Validity") < text.index("LIMITS TEXT"))


def test_render_lean_verdict_column_omits_harness_without_lean_arm():
    text = wr.render(_render_rows(), PROTOCOL, TASKS, {})
    lean = section(text, "### lean against base").split("\n### ", 1)[0]
    toolkit = section(text, "### toolkit against base").split("\n### ", 1)[0]
    verify_equal(cells(lean.strip().splitlines()[0]), ["Track", "claude"])
    verify_equal(cells(toolkit.strip().splitlines()[0]), ["Track", "claude", "codex"])


def test_render_omits_lean_heading_when_no_harness_has_it():
    cfg = copy.deepcopy(PROTOCOL)
    cfg["harnesses"]["claude"]["arms"] = ["base", "toolkit", "aa"]
    text = wr.render(_render_rows(), cfg, TASKS, {})
    verify("### lean against base" not in text)
    verify("### toolkit against base" in text)


def test_render_aa_heading_inside_when_every_track_ties():
    text = wr.render(_render_rows(), PROTOCOL, TASKS, {})
    verify_equal(text.count("### A/A control: holds"), 2)
    verify("OUTSIDE" not in text)


def test_render_aa_heading_says_outside_for_the_harness_whose_track_is_outside():
    rows = [
        {**r, "tokens": 3000} if r["harness"] == "claude" and r["arm"] == "aa" else r
        for r in _render_rows()
    ]
    text = wr.render(rows, PROTOCOL, TASKS, {})
    claude = section(text, "## claude:").split("## codex:")[0]
    verify("### A/A control: does not hold (outside band)" in claude)
    verify("### A/A control: holds" in section(text, "## codex:"))
    verify("OUTSIDE" not in text)


def test_render_without_notes_still_renders():
    text = wr.render([], PROTOCOL, TASKS, {})
    verify(text.startswith("# T\n"))
    verify(f"model `{SONNET}`" in text)


def _write_inputs(tmp_path: Path) -> tuple[Path, Path, Path]:
    rows_path = tmp_path / "runs.jsonl"
    lines = [json.dumps(r) for r in _render_rows()]
    rows_path.write_text("\n\n".join(lines) + "\n", encoding="utf-8")
    protocol = tmp_path / "protocol.json"
    protocol.write_text(json.dumps(PROTOCOL), encoding="utf-8")
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "summary.md").write_text("MAIN SUMMARY", encoding="utf-8")
    (notes / "ignored.txt").write_text("NOT A NOTE", encoding="utf-8")
    return rows_path, protocol, notes


def test_main_writes_report_and_csv(tmp_path, capsys):
    rows_path, protocol, notes = _write_inputs(tmp_path)
    out, csv_path = tmp_path / "report.md", tmp_path / "per-task.csv"
    argv = ["--rows", str(rows_path), "--protocol", str(protocol), "--notes", str(notes),
            "--out", str(out), "--csv", str(csv_path), "--no-splits"]  # fmt: skip
    verify_equal(wr.main(argv), 0)
    report = out.read_text(encoding="utf-8")
    verify(report.startswith("# T\n"))
    verify("MAIN SUMMARY" in report)
    verify("NOT A NOTE" not in report)
    parsed = list(csv.DictReader(io.StringIO(csv_path.read_text(encoding="utf-8"))))
    verify_equal(len(parsed), len(_render_rows()))
    verify_equal(capsys.readouterr().out, f"wrote {out} from {len(_render_rows())} rows\n")


def test_main_without_csv_or_notes_writes_only_report(tmp_path):
    rows_path, protocol, _ = _write_inputs(tmp_path)
    out = tmp_path / "report.md"
    argv = ["--rows", str(rows_path), "--protocol", str(protocol), "--out", str(out)]
    verify_equal(wr.main([*argv, "--no-splits"]), 0)
    verify(out.is_file())
    verify("MAIN SUMMARY" not in out.read_text(encoding="utf-8"))
    verify(not (tmp_path / "per-task.csv").exists())


def test_main_missing_rows_argument_exits_with_usage_error(tmp_path):
    with pytest.raises(SystemExit) as exc:
        wr.main(["--out", str(tmp_path / "r.md")])
    verify_equal(exc.value.code, 2)


def test_provider_cell_counts_runs_that_agree_with_the_provider_log():
    scored = [
        row(tokens=100, provider_tokens=100),
        row(tokens=100, provider_tokens=140),
        row(tokens=100),
        row(tokens=None, provider_tokens=0),
    ]
    verify_equal(wt.provider_cell(scored), "1 of 3")
    verify_equal(wt.provider_cell([row(), row(provider_tokens=None)]), "no provider count")
    verify_equal(wt.provider_cell([]), "no provider count")


def test_validity_table_counts_runs_with_subagent_threads():
    rows = [row(threads=3, provider_tokens=1000), row(rep=2, threads=1), row(rep=3)]
    data = body(wt.validity_table(rows, wg.scored_rows(rows)))
    verify_equal(data[0][-2:], ["1 of 1", "1"])
