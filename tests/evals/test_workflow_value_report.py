"""Tests for evals/workflow_value/wv_report.py: table cells, CSV, render, main."""

from __future__ import annotations

import copy
import csv
import io
import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_report as wr
from evals.workflow_value import wv_score as score
from tests.require_support import require, require_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow_value"


BAND = score.Band(0.8, 1.25)
SONNET = "claude-sonnet-5-5"
SOL = "gpt-6.2-sol"
HARNESSES = {"claude": ["base", "toolkit", "lean", "aa"], "codex": ["base", "toolkit", "aa"]}
PROTOCOL = {
    "title": "T",
    "band": {"lo": 0.8, "hi": 1.25},
    "harnesses": {
        "claude": {"model": SONNET, "arms": ["base", "toolkit", "lean", "aa"]},
        "codex": {"model": SOL, "arms": ["base", "toolkit", "aa"]},
    },
}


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


def tt(rows: list[Doc], arms: list[str], harness: str = "claude") -> list[list[str]]:
    text = wr.track_table(score.track_costs(rows), harness, arms, "base", BAND)
    return body(text)


def test_cpao_cell_shows_total_accepted_and_quotient_with_separators():
    require_equal(wr.cpao_cell(tcost(2, 1_234_566)), "1,234,566 / 2 = 617,283")


def test_cpao_cell_zero_accepted_says_no_quotient_and_divides_nothing():
    cell = wr.cpao_cell(tcost(0, 10_000))
    require_equal(cell, "10,000 tokens, 0 accepted: no quotient")
    require("/" not in cell)
    require("=" not in cell)


def test_dollar_cell_variants():
    require_equal(wr.dollar_cell(tcost(4, 1, dollars=1.5)), "$1.50 / 4 = $0.375")
    require_equal(wr.dollar_cell(tcost(0, 1, dollars=2.0)), "$2.00, 0 accepted: no quotient")
    require_equal(wr.dollar_cell(tcost(1, 1, dollars=None)), "NOT MEASURED")


def test_num_and_table_helpers():
    require_equal(wr.num(None), "n/a")
    require_equal(wr.num(1234567), "1,234,567")
    require_equal(wr.num(2.5, 1), "2.5")
    require_equal(wr.table(["A", "B"], [["1", "2"]]), "| A | B |\n|---|---|\n| 1 | 2 |")


def test_track_table_rows_ratio_and_verdict():
    rows = [row(), row(arm="toolkit", tokens=500, cost_usd=0.4)]
    costs = score.track_costs(rows)
    text = wr.track_table(costs, "claude", ["base", "toolkit", "lean"], "base", BAND)
    data = body(text)
    require_equal(len(data), 2)  # lean has no runs, so no row
    require_equal(data[0], [
        "t1", "base", "1", "1", "1,000 / 1 = 1,000", "1.000", "baseline", "$1.00 / 1 = $1.000",
        "1.000", "0 of 1", "0", "10", "0",
    ])  # fmt: skip
    require_equal(data[1][:9], [
        "t1", "toolkit", "1", "1", "500 / 1 = 500", "0.500", "wins", "$0.40 / 1 = $0.400", "0.400",
    ])  # fmt: skip
    require("Ratio to base" in text.splitlines()[0])


def test_dollar_ratio_needs_a_quotient_on_both_sides():
    require_equal(wr.dollar_ratio(tcost(2, 1, dollars=3.0), tcost(1, 1, dollars=1.0)), "1.500")
    require_equal(wr.dollar_ratio(tcost(2, 1, dollars=3.0), None), "n/a")
    require_equal(wr.dollar_ratio(tcost(0, 1, dollars=3.0), tcost(1, 1, dollars=1.0)), "n/a")
    require_equal(wr.dollar_ratio(tcost(2, 1, dollars=3.0), tcost(0, 1, dollars=1.0)), "n/a")
    require_equal(wr.dollar_ratio(tcost(2, 1, dollars=None), tcost(1, 1, dollars=1.0)), "n/a")
    require_equal(wr.dollar_ratio(tcost(2, 1, dollars=3.0), tcost(1, 1, dollars=0.0)), "n/a")


def test_track_table_zero_accepted_arm_has_no_ratio():
    rows = [row(), row(arm="toolkit", tokens=50, cost_usd=0.4, accepted=False)]
    data = tt(rows, ["base", "toolkit"])
    require_equal(
        data[1][4:8],
        [
            "50 tokens, 0 accepted: no quotient",
            "n/a",
            "loses",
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
    require_equal(data[1][5:7], ["0.700", "loses (flagged)"])
    require_equal(data[1][-1], "1")


def test_track_table_only_lists_the_named_harness():
    rows = [row(), row(harness="codex", tokens=5)]
    data = tt(rows, ["base"], "codex")
    require_equal([r[4] for r in data], ["5 / 1 = 5"])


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
    text = wr.verdict_table(_two_harness_costs(), HARNESSES, "toolkit", "base", BAND)
    lines = text.splitlines()
    require_equal(cells(lines[0]), ["Track", "claude", "codex"])
    require_equal(cells(lines[2]), [
        "t1", "toolkit wins (ratio 0.500)", "toolkit loses (ratio 1.500)",
    ])  # fmt: skip
    require_equal(cells(lines[3]), ["t2", "toolkit ties (ratio 1.000)", "not run"])


def test_verdict_table_harness_without_arm_is_not_a_column():
    text = wr.verdict_table(_two_harness_costs(), HARNESSES, "lean", "base", BAND)
    require_equal(cells(text.splitlines()[0]), ["Track", "claude"])
    require("codex" not in text)
    require_equal(
        cells(text.splitlines()[2])[1],
        "lean loses (no quotient) no quotient: accepted 0 against base 1",
    )


def test_aa_table_inside_band_holds():
    rows = [row(), row(arm="aa", tokens=1100)]
    text, holds = wr.aa_table(score.track_costs(rows), "claude", "aa", "base", BAND)
    require_equal(holds, expected=True)
    require_equal(body(text), [["t1", "1,000 / 1 = 1,000", "1,100 / 1 = 1,100", "1.100", "inside"]])
    require("Band (0.8, 1.25)" in text.splitlines()[0])


def test_aa_table_outside_band_does_not_hold():
    rows = [row(), row(arm="aa", tokens=2000), row(track="t2"), row(track="t2", arm="aa")]
    text, holds = wr.aa_table(score.track_costs(rows), "claude", "aa", "base", BAND)
    require_equal(holds, expected=False)
    require_equal(
        [(r[0], r[3], r[4]) for r in body(text)],
        [
            ("t1", "2.000", "OUTSIDE"),
            ("t2", "1.000", "inside"),
        ],
    )


def test_aa_table_without_shared_track_has_no_rows_and_does_not_hold():
    text, holds = wr.aa_table(score.track_costs([row()]), "claude", "aa", "base", BAND)
    require_equal(body(text), [])
    require_equal(holds, expected=False)


def test_aa_table_zero_accepted_reads_no_quotient():
    rows = [row(accepted=False), row(arm="aa", accepted=False)]
    text, _ = wr.aa_table(score.track_costs(rows), "claude", "aa", "base", BAND)
    require_equal(body(text)[0][3:], ["no quotient", "inside"])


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
    text = wr.task_table(_task_rows(), "claude", ["base", "toolkit"])
    data = body(text)
    require_equal(
        data[0], ["t1", "f1", "base", "none x2", "1 of 2", "200", "15", "3", "NOT MEASURED"]
    )
    require_equal(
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
    require_equal(len(data), 2)  # aa arm and codex rows stay out
    require("Human correction minutes" in text.splitlines()[0])


def test_task_table_skips_arm_without_runs_and_empty_input():
    data = body(wr.task_table(_task_rows(), "claude", ["lean", "base"]))
    require_equal([r[2] for r in data], ["base"])
    require_equal(body(wr.task_table([], "claude", ["base"])), [])


def test_task_table_scores_last_attempt_only():
    rows = [
        row(attempt=1, void="foreign model", accepted=False, tokens=999),
        row(attempt=2, tokens=40),
    ]
    data = body(wr.task_table(rows, "claude", ["base"]))
    require_equal(data[0][4:6], ["1 of 1", "40"])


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
    data = body(wr.routing_table(rows, "babysit-pr"))
    require_equal(
        data,
        [
            ["claude", "base", "1", "0", "none", "none", "0", "1"],
            ["claude", "toolkit", "3", "2", "babysit-pr x2", "ref.md x3, other.md x1", "1", "2"],
        ],
    )


def test_routing_table_no_rows_for_track():
    require_equal(body(wr.routing_table([row()], "babysit-pr")), [])


def test_validity_table_counts_attempts_voids_and_faults():
    rows = [
        row(attempt=1, void="foreign model", served_models=[SOL]),
        row(attempt=2, served_models=[SONNET], judge_fault="bad json", unsupported_calls=2),
        row(rep=2, timed_out=True, judge_fault="no deliverable"),
        row(rep=3, isolation_hit=True, void="setup failed", served_models=[]),
        row(arm="toolkit"),
    ]
    data = body(wr.validity_table(rows))
    # base: 4 attempts, 2 void; 3 scored (rep 1, 2, 3); rep 3 is still void
    require_equal(data[0], [
        "claude", "base", "4", "2", "3", "1", "1", "1", SONNET, "1", "2", "no provider count", "0",
    ])  # fmt: skip
    require_equal(
        data[1][:11], ["claude", "toolkit", "1", "0", "1", "0", "0", "0", SONNET, "0", "0"]
    )


def test_validity_table_no_served_models_recorded():
    data = body(wr.validity_table([row(served_models=[])]))
    require_equal(data[0][8], "none recorded")


def test_csv_one_line_per_attempt_including_void_with_header():
    rows = [
        row(attempt=2, run_id="b2", void=None),
        row(attempt=1, run_id="b1", void="foreign model", accepted=False, judge=None,
            checks={"a": False, "b": True, "c": False}),
        row(arm="toolkit", run_id="t1", started_skills=["s1", "s2"], references=["r.md"],
            judge={"r1": True, "r2": False}, served_models=["m1", "m2"]),
    ]  # fmt: skip
    text = wr.csv_text(rows)
    require_equal(text.splitlines()[0], ",".join(wr.CSV_FIELDS))
    parsed = list(csv.DictReader(io.StringIO(text)))
    require_equal(len(parsed), 3)
    require_equal(
        [p["run_id"] for p in parsed],
        [
            "b1",
            "b2",
            "t1",
        ],
    )  # base before toolkit; attempt 1 first
    void, clean, toolkit = parsed
    require_equal((void["void"], void["accepted"]), ("foreign model", "False"))
    require_equal((void["failed_checks"], void["failed_rubric_items"]), ("a c", ""))
    require_equal(clean["void"], "")
    require_equal(
        (toolkit["skill_started"], toolkit["skills"], toolkit["references"]),
        (
            "yes",
            "s1 s2",
            "r.md",
        ),
    )
    require_equal((toolkit["failed_rubric_items"], toolkit["served_models"]), ("r2", "m1 m2"))
    require_equal(clean["skill_started"], "no")
    require(all(p["human_correction_minutes"] == "NOT MEASURED" for p in parsed))


def test_csv_empty_rows_is_header_only():
    require_equal(wr.csv_text([]), ",".join(wr.CSV_FIELDS) + "\n")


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
    text = wr.render(_render_rows(), PROTOCOL, notes)
    require(text.startswith("# T\n"))
    require(text.endswith("\n"))
    require(not text.endswith("\n\n"))
    require(f"## claude: model `{SONNET}`" in text)
    require(f"## codex: model `{SOL}`" in text)
    require(text.index("## claude:") < text.index("## codex:"))
    for needle in ("SUMMARY TEXT", "METHOD TEXT", "LIMITS TEXT", "## Verdict per workflow track"):
        require(needle in text)
    for needle in ("## PR babysitting track: routing", "## Validity", "### Per-task table"):
        require(needle in text)
    require(text.index("## Validity") < text.index("LIMITS TEXT"))


def test_render_lean_verdict_column_omits_harness_without_lean_arm():
    text = wr.render(_render_rows(), PROTOCOL, {})
    lean = section(text, "### lean against base").split("\n### ", 1)[0]
    toolkit = section(text, "### toolkit against base").split("\n### ", 1)[0]
    require_equal(cells(lean.strip().splitlines()[0]), ["Track", "claude"])
    require_equal(cells(toolkit.strip().splitlines()[0]), ["Track", "claude", "codex"])


def test_render_omits_lean_heading_when_no_harness_has_it():
    cfg = copy.deepcopy(PROTOCOL)
    cfg["harnesses"]["claude"]["arms"] = ["base", "toolkit", "aa"]
    text = wr.render(_render_rows(), cfg, {})
    require("### lean against base" not in text)
    require("### toolkit against base" in text)


def test_render_aa_heading_inside_when_every_track_ties():
    text = wr.render(_render_rows(), PROTOCOL, {})
    require_equal(text.count("### A/A control: inside the band on every track"), 2)
    require("OUTSIDE" not in text)


def test_render_aa_heading_says_outside_for_the_harness_whose_track_is_outside():
    rows = [
        {**r, "tokens": 3000} if r["harness"] == "claude" and r["arm"] == "aa" else r
        for r in _render_rows()
    ]
    text = wr.render(rows, PROTOCOL, {})
    require(
        "### A/A control: OUTSIDE the band" in section(text, "## claude:").split("## codex:")[0]
    )
    require("inside the band on every track" in section(text, "## codex:"))
    require("OUTSIDE" in section(text, "## claude:"))


def test_render_without_notes_still_renders():
    text = wr.render([], PROTOCOL, {})
    require(text.startswith("# T\n"))
    require(f"model `{SONNET}`" in text)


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
    require_equal(wr.main(argv), 0)
    report = out.read_text(encoding="utf-8")
    require(report.startswith("# T\n"))
    require("MAIN SUMMARY" in report)
    require("NOT A NOTE" not in report)
    parsed = list(csv.DictReader(io.StringIO(csv_path.read_text(encoding="utf-8"))))
    require_equal(len(parsed), len(_render_rows()))
    require_equal(capsys.readouterr().out, f"wrote {out} from {len(_render_rows())} rows\n")


def test_main_without_csv_or_notes_writes_only_report(tmp_path):
    rows_path, protocol, _ = _write_inputs(tmp_path)
    out = tmp_path / "report.md"
    argv = ["--rows", str(rows_path), "--protocol", str(protocol), "--out", str(out)]
    require_equal(wr.main([*argv, "--no-splits"]), 0)
    require(out.is_file())
    require("MAIN SUMMARY" not in out.read_text(encoding="utf-8"))
    require(not (tmp_path / "per-task.csv").exists())


def test_main_missing_rows_argument_exits_with_usage_error(tmp_path):
    with pytest.raises(SystemExit) as exc:
        wr.main(["--out", str(tmp_path / "r.md")])
    require_equal(exc.value.code, 2)


def test_provider_cell_counts_runs_that_agree_with_the_provider_log():
    scored = [
        row(tokens=100, provider_tokens=100),
        row(tokens=100, provider_tokens=140),
        row(tokens=100),
        row(tokens=None, provider_tokens=0),
    ]
    require_equal(wr.provider_cell(scored), "1 of 3")
    require_equal(wr.provider_cell([row(), row(provider_tokens=None)]), "no provider count")
    require_equal(wr.provider_cell([]), "no provider count")


def test_validity_table_counts_runs_with_subagent_threads():
    rows = [row(threads=3, provider_tokens=1000), row(rep=2, threads=1), row(rep=3)]
    data = body(wr.validity_table(rows))
    require_equal(data[0][-2:], ["1 of 1", "1"])
