"""Tests for the two registered splits in the report: task tag and correction type."""

from __future__ import annotations

from typing import TYPE_CHECKING

from evals.workflow_value import (
    wv_report,
    wv_report_cells,
    wv_report_sections,
    wv_score,
    wv_splits,
)
from tests.evals.workflow_value_report_splits_support import (
    CFG,
    SPLITS,
    _rows,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc

ADVISORY = wv_report_cells.ADVISORY_LABEL
# The tracks that hold rows on both harnesses: the registered tracks of this test.
TRACKS = ["babysit-pr", "review-pr"]
TASKS: Doc = {
    "scored_fixtures": ["csvmerge", "ratelimit"],
    "tracks": {track: {} for track in TRACKS},
}


def _sections(rows: list[Doc], tasks: Doc) -> list[str]:
    evidence = wv_report_cells.evidence(rows, CFG, tasks, SPLITS)
    return wv_report_sections.split_sections(rows, SPLITS, evidence)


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
        [
            "judgment",
            f"toolkit wins (ratio 0.250). {ADVISORY}: judged accepted 2: wins (0.250)",
            f"toolkit ties (ratio 1.050). {ADVISORY}: judged accepted 1: ties (1.050)",
        ],
    )
    verify_equal(
        _cells(verdicts, "procedure"),
        [
            "procedure",
            f"toolkit loses (ratio 3.000). {ADVISORY}: judged accepted 1: loses (3.000)",
            f"toolkit wins (ratio 0.250). {ADVISORY}: judged accepted 1: wins (0.250)",
        ],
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
        {**row, "tokens": 900, "provider_tokens": 900}
        if (row["harness"], row["arm"], row["track"]) == noisy
        else row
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
