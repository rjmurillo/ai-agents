"""Tests for the two registered splits in the report: task tag and correction type."""

from __future__ import annotations

import copy
import itertools
import json
from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import wv_report, wv_report_gate, wv_score, wv_splits
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    import pytest

    from evals.workflow_value.wv_types import Doc

EVAL_DIR = Path(__file__).resolve().parents[2] / "evals" / "workflow_value"
SPLITS: Doc = json.loads((EVAL_DIR / "splits.json").read_text(encoding="utf-8"))
CFG: Doc = {
    "title": "Report",
    "arm_commit": "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
    "reps": 1,
    "max_attempts": 3,
    "max_infra_attempts": 10,
    "band": {"lo": 0.8, "hi": 1.25, "min_accepted": 1, "count_alpha": 0.001},
    "harnesses": {
        "claude": {"model": "m1", "arms": ["base", "toolkit", "aa"]},
        "codex": {"model": "m2", "arms": ["base", "toolkit", "aa"]},
    },
}
# The tracks that hold rows on both harnesses: the registered tracks of this test.
TRACKS = ["babysit-pr", "review-pr"]
TASKS: Doc = {
    "scored_fixtures": ["csvmerge", "ratelimit"],
    "tracks": {track: {} for track in TRACKS},
}
# Tokens per run: (harness, arm, track). review-pr and triage-pr-comments carry the
# judgment tag. babysit-pr carries the procedure tag.
TOKENS = {
    ("claude", "base", "review-pr"): 400,
    ("claude", "base", "triage-pr-comments"): 400,
    ("claude", "base", "babysit-pr"): 100,
    ("claude", "toolkit", "review-pr"): 100,
    ("claude", "toolkit", "triage-pr-comments"): 100,
    ("claude", "toolkit", "babysit-pr"): 300,
    ("claude", "aa", "review-pr"): 400,
    ("claude", "aa", "triage-pr-comments"): 420,
    ("claude", "aa", "babysit-pr"): 100,
    ("codex", "base", "review-pr"): 200,
    ("codex", "base", "babysit-pr"): 200,
    ("codex", "toolkit", "review-pr"): 210,
    ("codex", "toolkit", "babysit-pr"): 50,
    ("codex", "aa", "review-pr"): 200,
    ("codex", "aa", "babysit-pr"): 200,
}


def _row(key: tuple[str, str, str], tokens: int) -> Doc:
    harness, arm, track = key
    return {
        "harness": harness,
        "arm": arm,
        "track": track,
        "fixture": "csvmerge",
        "rep": 1,
        "attempt": 1,
        "run_id": "-".join(key),
        "tokens": tokens,
        "accepted": True,
        "void": None,
        "checks": {"deliverable_exists": True},
        "judge": {},
        "rework_items": 0,
        "started_skills": [],
        "elapsed_s": 1.0,
        "cost_usd": None,
    }


def _rows() -> list[Doc]:
    rows = list(itertools.starmap(_row, TOKENS.items()))
    failed = _row(("claude", "base", "review-pr"), 0)
    failed.update(
        fixture="ratelimit",
        accepted=False,
        checks={"deliverable_exists": False},
        judge={"finds_d2": False},
    )
    return [*rows, failed]


def _sections(rows: list[Doc], tasks: Doc) -> list[str]:
    evidence = wv_report_gate.evidence(rows, CFG, tasks, SPLITS)
    return wv_report.split_sections(rows, SPLITS, evidence)


def _full(rows: list[Doc], tasks: Doc) -> list[Doc]:
    """Fill each expected slot with no row by a copy of a row of the same arm and track.

    Returns:
        The rows and the copies.
    """
    have = {(r["harness"], r["arm"], r["fixture"], r["track"], r["rep"]) for r in rows}
    extra = []
    for slot in wv_score.expected_slots(CFG, tasks):
        if slot not in have:
            proto = next(
                r for r in rows if (r["harness"], r["arm"], r["track"]) == (*slot[:2], slot[3])
            )
            extra.append({**proto, "fixture": slot[2], "run_id": f"{proto['run_id']}-{slot[2]}"})
    return [*rows, *extra]


def _section(text: str, heading: str) -> str:
    return text.split(heading, 1)[1].split("\n## ", 1)[0]


def _cells(text: str, first: str) -> list[str]:
    line = next(x for x in text.splitlines() if x.startswith(f"| {first} |"))
    return [cell.strip() for cell in line.strip("|").split("|")]


def test_split_sections_hold_the_verdict_per_tag_for_each_harness() -> None:
    text = "\n".join(_sections(_rows(), TASKS))
    verdicts = _section(text, "### toolkit against base, by task tag")
    verify_equal(_cells(verdicts, "Task tag"), ["Task tag", "claude", "codex"])
    verify_equal(
        _cells(verdicts, "judgment"),
        ["judgment", "toolkit wins (ratio 0.250)", "toolkit ties (ratio 1.050)"],
    )
    verify_equal(
        _cells(verdicts, "procedure"),
        ["procedure", "toolkit loses (ratio 3.000)", "toolkit wins (ratio 0.250)"],
    )
    verify("### lean against base" not in text, "no harness runs the lean arm")


def test_split_sections_hold_the_release_gate_line_from_the_judgment_split() -> None:
    lines = _sections(_full(_rows(), TASKS), TASKS)
    gate = [line for line in lines if line.startswith("Release gate:")]
    met = (
        "Release gate: met. The toolkit arm wins on `judgment` tasks on claude. "
        "A `judgment` win is the release-grade evidence."
    )
    verify_equal(len(gate), 1)
    verify(gate[0].startswith(met), gate[0])
    rows = [row for row in _rows() if row["track"] == "babysit-pr"]
    one: Doc = {**TASKS, "tracks": {"babysit-pr": {}}}
    gate = [x for x in _sections(_full(rows, one), one) if x.startswith("Release")]
    verify(gate[0].startswith("Release gate: not met. The only wins"), gate[0])
    verify("(codex)" in gate[0], gate[0])


def test_split_sections_show_cost_and_the_aa_control_per_tag() -> None:
    text = "\n".join(_sections(_rows(), TASKS))
    cost = _section(text, "### claude: cost per accepted outcome, by task tag")
    verify_equal(_cells(cost, "Task tag")[:2], ["Task tag", "Arm"])
    judgment = [x for x in cost.splitlines() if x.startswith("| judgment | toolkit |")]
    verify("200 / 2 = 100" in judgment[0], judgment[0])
    verify(
        "### claude: A/A by task tag (not the registered control): holds" in text,
        text,
    )
    verify(wv_splits.TAG_AA_NOTE in text, text)


def _noisy_control() -> list[Doc]:
    noisy = ("codex", "aa", "babysit-pr")
    return [
        {**row, "tokens": 900} if (row["harness"], row["arm"], row["track"]) == noisy else row
        for row in _rows()
    ]


def test_split_sections_give_no_gate_reading_when_the_track_control_fails() -> None:
    lines = _sections(_full(_noisy_control(), TASKS), TASKS)
    gate = [line for line in lines if line.startswith("Release gate:")]
    verify_equal(len(gate), 1)
    verify(gate[0].startswith("Release gate: no reading. The registered A/A control"), gate[0])
    text = "\n".join(lines)
    verify(
        "### codex: A/A by task tag (not the registered control): does not hold (outside band)"
        in text,
        text,
    )


def test_split_sections_count_corrections_by_type_per_arm() -> None:
    text = "\n".join(_sections(_rows(), TASKS))
    table = _section(text, "## Corrections by type, per arm")
    verify_equal(_cells(table, "Harness"), wv_splits.CORRECTION_HEADER)
    lines = [x for x in table.splitlines() if x.startswith("| claude |")]
    verify_equal(
        [[cell.strip() for cell in line.strip("|").split("|")] for line in lines],
        [
            ["claude", "aa", "3", "3", "0", "0", "0", "NOT MEASURED"],
            ["claude", "base", "4", "3", "1", "1", "0", "NOT MEASURED"],
            ["claude", "toolkit", "3", "3", "0", "0", "0", "NOT MEASURED"],
        ],
    )
    verify("turning the human into an approver is not a win" in table, table)


def test_tag_intro_lists_definitions_task_counts_and_agreement() -> None:
    text = "\n".join(wv_splits.tag_intro(SPLITS))
    for tag in wv_splits.TAGS:
        verify(f"- `{tag}`: {SPLITS['tag_definitions'][tag]}" in text, text)
    verify("babysit-pr (5), plan-feature (5)." in text, text)
    agreement = SPLITS["tagging"]["agreement"]
    verify(f"the same tag to {agreement['same']} tasks out of {agreement['tasks']}." in text, text)
    verify("release-grade evidence" in text, text)


def test_render_adds_the_splits_only_when_given() -> None:
    notes = {"method": "METHOD NOTE"}
    plain = wv_report.render(_rows(), CFG, TASKS, notes)
    verify("## Verdict per task tag" not in plain, "the plain report has no split")
    verify("## Corrections by type" not in plain, "the plain report has no split")
    full = wv_report.render(_rows(), CFG, TASKS, notes, SPLITS)
    order = [
        full.index("## Verdict per workflow track"),
        full.index("## Verdict per task tag"),
        full.index("## Corrections by type, per arm"),
        full.index("METHOD NOTE"),
    ]
    verify_equal(order, sorted(order))
    verify_equal(
        full.replace(
            "\n".join(_sections(_rows(), TASKS)) + "\n",
            "",
        ),
        plain,
    )


def _write_inputs(folder: Path, splits: Doc) -> list[str]:
    rows = folder / "runs.jsonl"
    rows.write_text("".join(json.dumps(row) + "\n" for row in _rows()), encoding="utf-8")
    (folder / "protocol.json").write_text(json.dumps(CFG), encoding="utf-8")
    (folder / "splits.json").write_text(json.dumps(splits), encoding="utf-8")
    names = ("rows", "protocol", "splits", "out")
    files = ("runs.jsonl", "protocol.json", "splits.json", "report.md")
    return [
        part
        for name, file in zip(names, files, strict=True)
        for part in (f"--{name}", str(folder / file))
    ]


def test_main_writes_the_report_with_both_splits(tmp_path: Path) -> None:
    verify_equal(wv_report.main(_write_inputs(tmp_path, SPLITS)), 0)
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    verify("## Verdict per task tag" in text, text)
    verify("## Corrections by type, per arm" in text, text)


def test_main_refuses_splits_that_do_not_fit_the_task_set(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    splits = copy.deepcopy(SPLITS)
    del splits["task_tags"]["review-pr/csvmerge"]
    refused = 2
    verify_equal(wv_report.main(_write_inputs(tmp_path, splits)), refused)
    verify(not (tmp_path / "report.md").exists(), "no report for unfit splits")
    err = capsys.readouterr().err
    verify("splits.json does not fit:" in err, err)
    verify("task tags differ from the scored tasks: ['review-pr/csvmerge']" in err, err)
    verify("review-pr/csvmerge: the rows hold this task, and it has no tag" in err, err)


def test_main_refuses_rows_of_a_task_with_no_tag_unless_splits_are_off(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _write_inputs(tmp_path, SPLITS)
    rows = [{**row, "fixture": "duration"} for row in _rows()]
    (tmp_path / "runs.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )
    refused = 2
    verify_equal(wv_report.main(argv), refused)
    verify("babysit-pr/duration: the rows hold this task" in capsys.readouterr().err, "no reason")
    verify_equal(wv_report.main([*argv, "--no-splits"]), 0)
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    verify("## Verdict per task tag" not in text, text)


def test_track_table_labels_a_non_base_arm_without_a_base_cell_no_base() -> None:
    costs = {
        ("claude", "toolkit", "t1"): wv_score.TrackCost(1, 1, 500, 500, 0, 0.4, 0, 0, 0.0),
        ("claude", "base", "t2"): wv_score.TrackCost(1, 1, 1000, 1000, 0, 1.0, 0, 0, 0.0),
    }
    harnesses = {"claude": ["base", "toolkit"]}
    cells = wv_report_gate.cells_of(costs, harnesses, wv_score.Band(0.8, 1.25), ["t1", "t2"])
    lines = wv_report.track_table(cells, "claude", ["base", "toolkit"]).splitlines()[2:]
    data = [[c.strip() for c in line.strip().strip("|").split("|")] for line in lines]
    verify_equal([row[:2] for row in data], [["t1", "toolkit"], ["t2", "base"]])
    verify_equal(data[0][5:7], ["n/a", "no base"])
    verify_equal(data[1][5:7], ["1.000", "baseline"])
