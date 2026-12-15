"""Tests for the registered rules in evals/workflow_value/wv_splits.py and splits.json.

The second-rater grouping, each branch of the release gate line (R-COVERAGE, R-TAGS),
and each problem that `validate` reports on the tagging record.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_score, wv_splits, wv_splits_check, wv_splits_gate
from tests.evals.workflow_value_support import registered
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc

SPLITS: Doc = registered("splits.json")
TASKS: Doc = registered("tasks.json")
BAND = wv_score.Band(0.8, 1.25)
EMPTY = wv_splits_gate.GateExtra({}, {}, {})
TWO_RATERS: Doc = {
    "task_tags": {
        "plan/a": {"tag": "procedure", "first_rating": "procedure", "second_rating": "judgment"},
        "review/a": {"tag": "judgment", "first_rating": "judgment", "second_rating": "judgment"},
    }
}


def _run(arm: str, track: str, tokens: int) -> Doc:
    return {
        "harness": "claude",
        "arm": arm,
        "fixture": "a",
        "track": track,
        "rep": 1,
        "attempt": 1,
        "tokens": tokens,
        "accepted": True,
        "void": None,
    }


def _reading(verdict: str) -> wv_score.Reading:
    return wv_score.Reading(verdict, 1.0, 1.0, flagged=False, note="")


def _gate(
    readings: dict[str, dict[str, wv_score.Reading]],
    *,
    control_holds: bool = True,
    complete: bool = True,
    extra: wv_splits_gate.GateExtra = EMPTY,
) -> str:
    return wv_splits_gate.release_gate(
        readings, "toolkit", control_holds=control_holds, complete=complete, extra=extra
    )


# ------------------------------------------------------------- second rater


def test_by_tag_groups_by_the_second_raters_tag() -> None:
    runs = [_run("base", "plan", 1), _run("base", "review", 2)]
    first = wv_splits.by_tag(runs, TWO_RATERS)
    second = wv_splits.by_tag(runs, TWO_RATERS, rating="second_rating")
    verify_equal([c["track"] for c in first], ["procedure", "judgment"])
    verify_equal([c["track"] for c in second], ["judgment", "judgment"])
    verify_equal([c["fixture"] for c in second], ["plan/a", "review/a"])
    verify_equal(runs[0]["track"], "plan")


def test_tag_of_takes_the_rating() -> None:
    run = _run("base", "plan", 1)
    verify_equal(wv_splits.tag_of(TWO_RATERS, run), "procedure")
    verify_equal(wv_splits.tag_of(TWO_RATERS, run, "second_rating"), "judgment")


def test_tag_costs_passes_the_rating_through() -> None:
    runs = [_run("base", "plan", 100), _run("base", "review", 300)]
    first = wv_splits.tag_costs(runs, TWO_RATERS)
    second = wv_splits.tag_costs(runs, TWO_RATERS, rating="second_rating")
    verify_equal(sorted(first), [("claude", "base", "judgment"), ("claude", "base", "procedure")])
    verify_equal(list(second), [("claude", "base", "judgment")])
    verify_equal(second["claude", "base", "judgment"].tokens_low, 400)


# ------------------------------------------------------------- release gate


def test_gate_reads_no_reading_when_the_run_is_not_complete() -> None:
    readings = {"claude": {"judgment": _reading(wv_score.WINS)}}
    line = _gate(readings, complete=False)
    verify_equal(line, "Release gate: no reading: the run is not complete.")
    verify_equal(_gate(readings, complete=False, control_holds=False), line)


def test_gate_reads_no_reading_when_the_control_does_not_hold() -> None:
    readings = {"claude": {"judgment": _reading(wv_score.WINS)}}
    verify_equal(
        _gate(readings, control_holds=False),
        "Release gate: no reading. The registered A/A control does not hold on every "
        "harness, so the scored runs are invalid.",
    )


def test_gate_lists_the_judgment_tracks_and_the_second_raters_reading() -> None:
    readings = {"claude": {"judgment": _reading(wv_score.WINS)}}
    extra = wv_splits_gate.GateExtra(
        {
            "claude": {"review-pr": _reading(wv_score.WINS), "babysit": _reading(wv_score.TIES)},
            "codex": {"review-pr": _reading(wv_score.NO_READING)},
        },
        {"claude": _reading(wv_score.WINS), "codex": _reading(wv_score.NO_READING)},
        {"claude": {"review-pr": _reading(wv_score.TIES), "babysit": _reading(wv_score.LOSES)}},
    )
    line = _gate(readings, extra=extra)
    verify(line.startswith("Release gate: met. The toolkit arm wins"), line)
    toolkit = "The `judgment` tracks of the toolkit arm on"
    verify(f" {toolkit} claude: babysit ties, review-pr wins." in line, line)
    verify(f" {toolkit} codex: review-pr no reading." in line, line)
    lean = " The `judgment` tracks of the lean arm on claude: babysit loses, review-pr ties."
    verify(lean in line, line)
    verify(line.index(toolkit) < line.index(lean) < line.index("Under the second"), line)
    verify("`judgment` reading is claude wins; codex no reading." in line, line)


def test_gate_names_the_evidence_on_a_gate_that_is_not_met() -> None:
    readings = {"claude": {"judgment": _reading(wv_score.TIES)}}
    extra = wv_splits_gate.GateExtra({"claude": {"x": _reading(wv_score.TIES)}}, {}, {})
    line = _gate(readings, extra=extra)
    verify(line.startswith("Release gate: not met."), line)
    verify("toolkit arm on claude: x ties." in line, line)
    verify("lean arm" not in line, line)


def test_gate_with_no_reading_on_judgment_on_every_harness_is_not_met() -> None:
    readings = {
        "claude": {"judgment": _reading(wv_score.NO_READING)},
        "codex": {"judgment": _reading(wv_score.NO_READING)},
    }
    line = _gate(readings)
    verify(
        line.startswith(
            "Release gate: not met. The `judgment` cells gave no reading on any harness."
        ),
        line,
    )
    verify("weak evidence" not in line, line)


def test_gate_with_no_reading_on_judgment_keeps_the_procedure_wins_sentence() -> None:
    readings = {
        "claude": {
            "judgment": _reading(wv_score.NO_READING),
            "procedure": _reading(wv_score.WINS),
        },
    }
    line = _gate(readings)
    verify("gave no reading on any harness." in line, line)
    verify("`procedure` wins" not in line, line)


def test_gate_with_no_reading_on_one_harness_only_uses_the_old_wording() -> None:
    readings = {
        "claude": {"judgment": _reading(wv_score.NO_READING)},
        "codex": {"judgment": _reading(wv_score.TIES), "procedure": _reading(wv_score.WINS)},
    }
    line = _gate(readings)
    verify(line.startswith("Release gate: not met. The only wins"), line)
    verify("gave no reading" not in line, line)


def test_gate_still_names_a_judgment_loss_next_to_a_no_reading_harness() -> None:
    readings = {
        "claude": {"judgment": _reading(wv_score.NO_READING)},
        "codex": {"judgment": _reading(wv_score.LOSES)},
    }
    line = _gate(readings)
    verify("wins on neither" in line, line)
    verify("It loses on `judgment` tasks on codex." in line, line)


def test_gate_with_judgment_missing_on_every_harness_is_not_met_without_a_no_reading_claim() -> (
    None
):
    line = _gate({"claude": {}, "codex": {}})
    verify(line.startswith("Release gate: not met. The toolkit arm wins on neither"), line)


# ------------------------------------------------------------- splits.json


def test_every_reason_names_the_toolkit_skill_for_its_track() -> None:
    expected = {
        "review-pr": "Toolkit skill `review`:",
        "respond-review-comments": "Toolkit skill `pr`:",
        "triage-pr-comments": "Toolkit skill `pr`:",
        "babysit-pr": "Toolkit skill `pr`:",
        "plan-feature": "Toolkit skill `plan`:",
    }
    reasons: dict[str, set[str]] = {track: set() for track in expected}
    for key, entry in SPLITS["task_tags"].items():
        track = key.split("/")[0]
        verify(entry["reason"].startswith(expected[track]), entry["reason"])
        reasons[track].add(entry["reason"])
    verify_equal([len(texts) for texts in reasons.values()], [1] * len(expected))


def test_the_tagging_record_holds_the_limits_and_the_reword_note() -> None:
    limits = SPLITS["tagging"]["limits"]
    verify_equal(len(limits), 4)
    verify(limits[1].startswith("The two raters agree on 4 of 5 tracks (22 of 25 tasks)."))
    verify("2026-12-15" in SPLITS["tagging"]["reasons_reworded"])
    verify("descriptive: no verdict comes from them." in SPLITS["correction_rule"])
    verify("run is not complete" in SPLITS["release_gate_rule"])


def test_the_registered_agreement_counts_tracks_the_same_way() -> None:
    items = SPLITS["task_tags"].items()
    tracks = {key.split("/")[0] for key, _ in items}
    agree = [
        all(e["first_rating"] == e["second_rating"] for k, e in items if k.startswith(f"{t}/"))
        for t in sorted(tracks)
    ]
    verify_equal(sum(agree), 4)
    verify_equal(len(agree), 5)


# ------------------------------------------------------------- validate


def _broken(change: str) -> Doc:
    splits = copy.deepcopy(SPLITS)
    entry = splits["task_tags"]["review-pr/csvmerge"]
    if change == "agreement same":
        splits["tagging"]["agreement"]["same"] = 21
    elif change == "agreement tasks":
        splits["tagging"]["agreement"]["tasks"] = 26
    elif change == "no agreement":
        del splits["tagging"]["agreement"]
    elif change == "tag matches neither rating":
        entry["tag"] = "procedure"
    elif change == "no limits":
        del splits["tagging"]["limits"]
    elif change == "empty limits":
        splits["tagging"]["limits"] = []
    elif change == "limits not a list":
        splits["tagging"]["limits"] = "one sentence"
    return splits


@pytest.mark.parametrize(
    ("change", "text"),
    [
        ("agreement same", "tagging.agreement is"),
        ("agreement tasks", "tagging.agreement is"),
        ("no agreement", "tagging.agreement is"),
        ("tag matches neither rating", "review-pr/csvmerge: tag must equal first_rating or"),
        ("no limits", "tagging.limits must be a non-empty list"),
        ("empty limits", "tagging.limits must be a non-empty list"),
        ("limits not a list", "tagging.limits must be a non-empty list"),
    ],
)
def test_validate_reports_each_tagging_problem(change: str, text: str) -> None:
    problems = wv_splits_check.validate(_broken(change), TASKS)
    verify_equal(len(problems), 1)
    verify(problems[0].startswith(text), problems[0])


def test_validate_takes_a_tag_that_equals_the_second_rating() -> None:
    splits = copy.deepcopy(SPLITS)
    entry = splits["task_tags"]["plan-feature/semverx"]
    entry["tag"] = entry["second_rating"]
    verify_equal(wv_splits_check.validate(splits, TASKS), [])


def test_validate_accepts_the_registered_splits() -> None:
    verify_equal(wv_splits_check.validate(SPLITS, TASKS), [])
