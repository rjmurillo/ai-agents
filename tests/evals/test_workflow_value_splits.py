"""Tests for evals/workflow_value/wv_splits.py and the registered splits.json."""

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
EXTRA = wv_splits_gate.GateExtra({}, {}, {})
NO_EVIDENCE = (
    " The `judgment` tracks of the toolkit arm: none."
    " Under the second rater's tags the `judgment` reading is none."
)
# ADR-132 rule 7: a gate line with evidence names the source of the gate and its owner.
SOURCE = (
    " Source of the gate: the brief for the runs. Owner: the owner of the release decision"
    " (ADR-132 rule 7), who decides the release."
)
MINI: Doc = {
    "task_tags": {
        "review/a": {"tag": "judgment", "reason": "r"},
        "triage/a": {"tag": "judgment", "reason": "r"},
        "babysit/a": {"tag": "procedure", "reason": "r"},
    },
    "corrections": {
        "review": {"exists": "procedure-fix", "finds": "technical-or-system-decision"},
        "triage": {"exists": "procedure-fix", "reason": "technical-or-system-decision"},
        "babysit": {"pushed": "procedure-fix", "cause": "technical-or-system-decision"},
    },
}


def _run(arm: str, track: str, tokens: int, **fields: bool | int | str | Doc | None) -> Doc:
    row: Doc = {
        "harness": "claude",
        "arm": arm,
        "fixture": "a",
        "track": track,
        "rep": 1,
        "attempt": 1,
        "tokens": tokens,
        "accepted": True,
        "gated": True,
        "void": None,
        "checks": {},
        "judge": {},
    }
    row.update(fields)
    if "accepted" in fields and "gated" not in fields:
        row["gated"] = fields["accepted"]
    return row


def test_tag_of_reads_the_registered_tag() -> None:
    verify_equal(wv_splits.tag_of(MINI, _run("base", "review", 1)), "judgment")
    verify_equal(wv_splits.tag_of(MINI, _run("base", "babysit", 1)), "procedure")


def test_tag_of_fails_for_a_task_with_no_tag() -> None:
    with pytest.raises(KeyError):
        wv_splits.tag_of(MINI, _run("base", "plan", 1))


def test_by_tag_keeps_two_tasks_of_one_tag_as_two_slots() -> None:
    runs = [_run("base", "review", 100), _run("base", "triage", 300)]
    copies = wv_splits.by_tag(runs, MINI)
    verify_equal([c["track"] for c in copies], ["judgment", "judgment"])
    verify_equal([c["fixture"] for c in copies], ["review/a", "triage/a"])
    verify_equal(runs[0]["track"], "review")
    cost = wv_splits.tag_costs(runs, MINI)["claude", "base", "judgment"]
    verify_equal((cost.runs, cost.accepted, cost.tokens_low), (2, 2, 400))


def test_tag_costs_give_a_verdict_per_tag() -> None:
    runs = [
        _run("base", "review", 400),
        _run("base", "triage", 400),
        _run("base", "babysit", 100),
        _run("toolkit", "review", 100),
        _run("toolkit", "triage", 100),
        _run("toolkit", "babysit", 300),
    ]
    readings = wv_score.read_tracks(
        wv_splits.tag_costs(runs, MINI), "claude", "toolkit", "base", wv_score.Rule(BAND, "gated")
    )
    verify_equal(readings["judgment"].verdict, wv_score.WINS)
    verify_equal(readings["judgment"].ratio, 0.25)
    verify_equal(readings["procedure"].verdict, wv_score.LOSES)


def test_tag_costs_use_the_last_attempt_of_a_slot() -> None:
    runs = [
        _run("base", "review", 900, accepted=False, void="model changed"),
        _run("base", "review", 100, attempt=2),
    ]
    cost = wv_splits.tag_costs(runs, MINI)["claude", "base", "judgment"]
    verify_equal((cost.runs, cost.accepted, cost.tokens_low), (1, 1, 100))


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({}, ["approval-only"]),
        ({"accepted": False, "void": "model changed"}, ["unclassified"]),
        ({"accepted": True, "void": "model changed"}, ["unclassified"]),
        ({"accepted": False, "checks": {"exists": True}, "judge": None}, ["unclassified"]),
        ({"accepted": False, "checks": {"exists": False}, "judge": None}, ["procedure-fix"]),
        (
            {"accepted": False, "checks": {"exists": True}, "judge": {"finds": False}},
            ["technical-or-system-decision"],
        ),
        (
            {"accepted": False, "checks": {"exists": False}, "judge": {"finds": False}},
            ["procedure-fix", "technical-or-system-decision"],
        ),
    ],
)
def test_run_corrections(fields: Doc, expected: list[str]) -> None:
    verify_equal(wv_splits.run_corrections(_run("base", "review", 1, **fields), MINI), expected)


def test_run_corrections_fail_for_an_item_outside_the_mapping() -> None:
    run = _run("base", "review", 1, accepted=False, checks={"new_check": False})
    with pytest.raises(KeyError):
        wv_splits.run_corrections(run, MINI)


def test_correction_counts_are_per_harness_and_arm_over_scored_runs() -> None:
    failed: Doc = {"accepted": False, "checks": {"exists": False}, "judge": {"finds": False}}
    runs = [
        _run("base", "review", 1, **failed),
        _run("base", "triage", 1, accepted=False, checks={"exists": False}),
        _run("base", "babysit", 1),
        _run("toolkit", "review", 1, accepted=False, void="timeout"),
        _run("toolkit", "review", 1, attempt=2),
        _run("toolkit", "triage", 1, accepted=False, judge={"reason": False}),
    ]
    counts = wv_splits.correction_counts(runs, MINI)
    verify_equal(
        dict(counts["claude", "base"]),
        {"runs": 3, "procedure-fix": 2, "technical-or-system-decision": 1, "approval-only": 1},
    )
    verify_equal(
        dict(counts["claude", "toolkit"]),
        {"runs": 2, "approval-only": 1, "technical-or-system-decision": 1},
    )


def _reading(verdict: str) -> wv_score.Reading:
    return wv_score.Reading(verdict, 1.0, 1.0, flagged=False, note="")


def test_release_gate_is_met_by_a_judgment_win() -> None:
    readings = {
        "claude": {"judgment": _reading(wv_score.WINS), "procedure": _reading(wv_score.TIES)},
        "codex": {"judgment": _reading(wv_score.TIES), "procedure": _reading(wv_score.WINS)},
    }
    line = wv_splits_gate.release_gate(
        readings, "toolkit", control_holds=True, complete=True, extra=EXTRA
    )
    verify_equal(
        line,
        "Release gate: met. The toolkit arm wins on `judgment` tasks on claude. "
        "A `judgment` win is the release-grade evidence." + NO_EVIDENCE + SOURCE,
    )


def test_release_gate_names_a_judgment_loss_on_the_other_harness() -> None:
    readings = {
        "claude": {"judgment": _reading(wv_score.WINS)},
        "codex": {"judgment": _reading(wv_score.LOSES)},
    }
    line = wv_splits_gate.release_gate(
        readings, "toolkit", control_holds=True, complete=True, extra=EXTRA
    )
    verify(line.startswith("Release gate: met."), line)
    verify(
        "wins on `judgment` tasks on claude. It loses on `judgment` tasks on codex." in line, line
    )


def test_release_gate_has_no_reading_when_the_control_fails() -> None:
    readings = {"claude": {"judgment": _reading(wv_score.WINS)}}
    line = wv_splits_gate.release_gate(
        readings, "toolkit", control_holds=False, complete=True, extra=EXTRA
    )
    verify_equal(
        line,
        "Release gate: no reading. The registered A/A control does not hold on every "
        "harness, so the scored runs are invalid.",
    )


def test_release_gate_names_procedure_only_wins_as_weak() -> None:
    readings = {
        "claude": {"judgment": _reading(wv_score.TIES), "procedure": _reading(wv_score.WINS)},
        "codex": {"judgment": _reading(wv_score.LOSES), "procedure": _reading(wv_score.WINS)},
    }
    line = wv_splits_gate.release_gate(
        readings, "toolkit", control_holds=True, complete=True, extra=EXTRA
    )
    verify(line.startswith("Release gate: not met. The only wins"), line)
    verify("(claude, codex). It loses on `judgment` tasks on codex." in line, line)
    verify("weak evidence" in line, line)


def test_release_gate_with_no_win_and_with_no_reading() -> None:
    none = {"claude": {"judgment": _reading(wv_score.TIES), "procedure": _reading(wv_score.LOSES)}}
    cases: list[dict[str, dict[str, wv_score.Reading]]] = [none, {}, {"codex": {}}]
    for readings in cases:
        line = wv_splits_gate.release_gate(
            readings, "lean", control_holds=True, complete=True, extra=EXTRA
        )
        verify_equal(
            line,
            "Release gate: not met. The lean arm wins on neither `judgment` nor `procedure` tasks."
            + NO_EVIDENCE
            + SOURCE,
        )


def test_registered_splits_cover_the_task_set() -> None:
    verify_equal(wv_splits_check.validate(SPLITS, TASKS), [])
    tags = [entry["tag"] for entry in SPLITS["task_tags"].values()]
    verify_equal(len(tags), len(TASKS["tracks"]) * len(TASKS["scored_fixtures"]))
    verify_equal(set(tags), set(wv_splits.TAGS))
    verify_equal(SPLITS["correction_minutes"], "NOT MEASURED")
    verify_equal(set(SPLITS["tag_definitions"]), set(wv_splits.TAGS))
    verify_equal(set(SPLITS["correction_types"]), set(wv_splits.CORRECTION_TYPES))


def test_registered_agreement_matches_the_two_ratings() -> None:
    entries = SPLITS["task_tags"].values()
    same = sum(1 for entry in entries if entry["first_rating"] == entry["second_rating"])
    verify_equal(SPLITS["tagging"]["agreement"], {"same": same, "tasks": len(entries)})


def _broken(change: str) -> Doc:
    splits = copy.deepcopy(SPLITS)
    tags, corrections = splits["task_tags"], splits["corrections"]
    if change == "missing task":
        del tags["review-pr/csvmerge"]
    elif change == "bad tag":
        tags["review-pr/csvmerge"]["tag"] = "other"
    elif change == "no reason":
        tags["review-pr/csvmerge"]["reason"] = " "
    elif change == "no resolution":
        tags["review-pr/csvmerge"]["second_rating"] = "procedure"
    elif change == "missing item":
        del corrections["babysit-pr"]["root_cause"]
    elif change == "bad type":
        corrections["babysit-pr"]["root_cause"] = "approval-only"
    return splits


@pytest.mark.parametrize(
    ("change", "text", "count"),
    [
        ("missing task", "task tags differ from the scored tasks: ['review-pr/csvmerge']", 2),
        ("bad tag", "review-pr/csvmerge: tag must be one of", 2),
        ("no reason", "review-pr/csvmerge: the tag has no reason", 1),
        ("no resolution", "review-pr/csvmerge: the two ratings differ and no resolution", 2),
        ("missing item", "babysit-pr: mapping differs from the items: ['root_cause']", 1),
        ("bad type", "babysit-pr/root_cause: type must be one of", 1),
    ],
)
def test_validate_reports_each_problem(change: str, text: str, count: int) -> None:
    # The first three changes also break the agreement count or the tag source.
    problems = wv_splits_check.validate(_broken(change), TASKS)
    verify_equal(len(problems), count)
    verify(any(problem.startswith(text) for problem in problems), "\n".join(problems))
