"""The noisy replay verdict needs both an aggregate win and a quiet control."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import replay_aggregate as aggregate
import replay_score
import replay_split

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from bootstrap_mine import Payload

HIT = "FINDING: src/x.py:3 | edge-case | misses empty input"
MISS = "NO FINDINGS"
NEAR = "FINDING: src/x.py:2 | test-defect | missing coverage"
EXPECTED = {"defect_class": "edge-case", "defect_files": ["src/x.py"]}


def _record(n_train: int = 14, n_sel: int = 7) -> Payload:
    splits = {"train": [f"T{i}" for i in range(n_train)], "sel": [f"S{i}" for i in range(n_sel)]}
    return {
        "corpus_mode": replay_split.corpus_mode(n_train + n_sel),
        "splits": splits,
        "cases": [
            {
                "id": name,
                "split": split,
                "expected_finding": EXPECTED,
                "introducer": {"sha": "a" * 40},
            }
            for split, names in splits.items()
            for name in names
        ],
    }


def _runs(frozen: Payload, *, update: bool = False) -> list[Payload]:
    rows: list[Payload] = []
    for case in frozen["cases"]:
        arms = ["baseline", "with_skill"]
        if update:
            arms.append("current_skill")
        held_out = case["split"] == "sel"
        if held_out:
            arms.append("null_control")
        for arm in arms:
            rows.extend(
                {
                    "case_id": case["id"],
                    "condition": arm,
                    "trial": trial,
                    "grade": replay_score.grade(HIT if arm == "with_skill" else MISS, EXPECTED),
                }
                for trial in range(7 if held_out else 1)
            )
    return rows


def _grade(row: Payload, output: str) -> None:
    row["grade"] = replay_score.grade(output, EXPECTED)


def _score(frozen: Payload, rows: list[Payload], *, update: bool = False) -> tuple[int, Payload]:
    result: tuple[int, Payload] = aggregate.score(
        frozen,
        rows,
        reference="current_skill" if update else "baseline",
        mode="workflow",
        require_min_corpus=False,
    )
    return result


def _model_grid(frozen: Payload, fault: str, *, update: bool) -> list[Payload]:
    fields = {"six": {"served_model": "reviewer"}, "first": {"prompt_sha256": "a" * 64}}
    provenance = fields.get(fault, {"model": "reviewer"})
    rows = [{**row, **provenance} for row in _runs(frozen, update=update)]
    for row in rows:
        if row["case_id"] not in frozen["splits"]["sel"]:
            continue
        if fault == "shift":
            row["trial"] += 1
        if fault == "implicit" and row["trial"] == 0:
            row["implicit_trial"] = True
    match fault:
        case "no_control":
            return [r for r in rows if r["condition"] != "null_control"]
        case "first" | "six":
            last = 0 if fault == "first" else 5
            return [r for r in rows if r["trial"] <= last]
        case _:
            return rows


@pytest.mark.parametrize("fault", ["first", "six", "shift", "implicit", "no_control", "complete"])
@pytest.mark.parametrize("update", [False, True])
def test_model_grid_for_plain_score_and_export(fault: str, *, update: bool) -> None:
    frozen = _record()
    rows = _model_grid(frozen, fault, update=update)
    reference = "current_skill" if update else "baseline"
    code, report = replay_score.score(
        frozen, rows, reference=reference, mode="workflow", require_min_corpus=False
    )
    complete = fault == "complete"
    verify_equal((code, report["verdict"]), (0, "generalized") if complete else (1, "incomplete"))
    files = replay_score.skillopt_files(frozen, rows, reference=reference, skill="review")
    arms = (
        ["candidate", "incumbent"] if fault == "no_control" else ["candidate", "incumbent", "null"]
    )
    for arm in arms:
        results = files[f"{arm}_results.json"]
        expected = (arm == "candidate") if complete else "UNVERIFIED"
        for case_id in frozen["splits"]["sel"]:
            verify_equal(results[case_id], expected)
    verify_equal(files["candidate_results.json"]["T0"], expected=True)


def test_complete_win_keeps_per_case_diagnostics() -> None:
    frozen = _record()
    code, report = _score(frozen, _runs(frozen))
    verify_equal((code, report["verdict"]), (0, "generalized"))
    verify_equal(report["sel"]["with_skill"]["trials"], 49)
    verify_equal(report["train"]["reference"]["trials"], 14)
    verify_equal(report["aggregate"]["null_as_candidate"]["verdict"], "no_transfer")
    verify_equal(report["aggregate"]["with_skill"]["floor"], pytest.approx(1 / 7, abs=1e-4))
    file_hit = report["aggregate"]["file_hit"]
    verify_equal(file_hit["with_skill"]["verdict"], "accept")


@pytest.mark.parametrize(
    "fault", ["train", "sel", "null", "error", "extra", "repeat", "bool", "junk"]
)
def test_incomplete_or_bad_trials_cannot_pass(fault: str) -> None:
    frozen = _record()
    rows = _runs(frozen)
    if fault == "train":
        rows.pop(0)
    elif fault == "sel":
        rows.pop(-8)
    elif fault == "null":
        rows.pop()
    elif fault == "error":
        rows[0]["grade"] = None
    elif fault == "extra":
        rows.append({**rows[-1], "trial": 7})
    elif fault == "repeat":
        rows.append(rows[-1])
    elif fault == "bool":
        rows[0]["trial"] = False
    else:
        rows[0]["grade"] = replay_score.grade("not a review", EXPECTED)
    code, report = _score(frozen, rows)
    verify_equal((code, report["verdict"]), (1, "incomplete"))


@pytest.mark.parametrize("size", [5, 12, 13])
def test_a_short_corpus_never_passes_aggregate(size: int) -> None:
    frozen = _record(size, 6)
    code, report = _score(frozen, _runs(frozen))
    verify_equal(code, 1)
    verify_equal(report["verdict"], "inconclusive")
    verify("below_min_corpus" in report["warnings"])


def test_only_training_improves_when_candidate_finds_file_but_gets_class_wrong() -> None:
    frozen = _record()
    rows = _runs(frozen)
    for row in rows:
        if row["case_id"].startswith("S") and row["condition"] == "with_skill":
            _grade(row, NEAR)
    code, report = _score(frozen, rows)
    verify_equal((code, report["verdict"]), (1, "memorized_overfit"))
    file_hit = report["aggregate"]["file_hit"]
    verify_equal(file_hit["with_skill"]["delta"], 1)
    verify_equal(report["aggregate"]["with_skill"]["delta"], 0)


def test_control_that_would_win_invalidates_a_win() -> None:
    frozen = _record()
    rows = _runs(frozen)
    for row in rows:
        if row["condition"] == "null_control":
            _grade(row, HIT)
    code, report = _score(frozen, rows)
    verify_equal((code, report["verdict"]), (1, "inconclusive"))
    verify_equal(report["aggregate"]["null_as_candidate"]["verdict"], "accept")


def test_spam_cannot_inflate_catch_rate() -> None:
    frozen = _record()
    rows = _runs(frozen)
    for row in rows:
        if row["condition"] == "with_skill":
            _grade(row, "\n".join([HIT] * 6))
    code, report = _score(frozen, rows)
    verify_equal(code, 1)
    verify("spam_warning" in report["warnings"])


@pytest.mark.parametrize("fault", ["none", "missing", "tie", "flip", "flat"])
def test_update_needs_no_skill_and_incumbent_comparisons(fault: str) -> None:
    frozen = _record()
    rows = _runs(frozen, update=True)
    if fault == "missing":
        rows.pop(0)
    for row in rows:
        if fault == "tie" and row["condition"] == "baseline":
            _grade(row, HIT)
        if fault == "flip" and row["case_id"] == "S0":
            _grade(row, HIT if row["condition"] == "baseline" else MISS)
        if fault == "flat" and row["condition"] in {"current_skill", "null_control"}:
            _grade(row, HIT)
    code, report = _score(frozen, rows, update=True)
    if fault == "none":
        verify_equal(code, 0)
        verify(report["capability_delta"] == report["update_delta"] == 1)
    else:
        verify_equal(code, 1)
        verify(report["verdict"] != "generalized")


@pytest.mark.parametrize(
    ("df", "expected"),
    [
        (6, 2.4469),
        (10, 2.2281),
        (30, 2.0423),
        (40, 2.0211),
        (48, 2.0107),
        (120, 1.9799),
        (240, 1.96995),
    ],
)
def test_t_critical_values(df: int, expected: float) -> None:
    verify_equal(aggregate.critical_value(df), pytest.approx(expected))


def test_rate_floor_uses_the_sample_standard_deviation_of_paired_differences() -> None:
    base = {f"C{i}": 0.0 for i in range(7)}
    null = {**base, "C1": 1.0}
    result = aggregate.gate(base, null, null)
    verify_equal(result["floor"], pytest.approx(2.4469 / 7, abs=1e-4))
    verify_equal(result["verdict"], "no_transfer")


@pytest.mark.parametrize(("a", "b"), [([1, 1, 2, 3], [7, 7, 0, 0]), ([1, 5, 5, 5], [6, 0, 0, 3])])
def test_floor_ties_are_not_directional(a: list[int], b: list[int]) -> None:
    base = _rates(a + [0] * 7)
    cand = _rates(b + [0] * 7)
    result = aggregate.gate(base, base, cand)
    verify_equal(abs(result["delta"]), result["floor"])
    verify_equal(result["verdict"], "no_transfer")


def test_flip_blocks_even_a_clear_aggregate_gain() -> None:
    frozen = _record()
    rows = _runs(frozen)
    for row in rows:
        if row["case_id"] == "S0":
            _grade(row, MISS if row["condition"] == "with_skill" else HIT)
    code, report = _score(frozen, rows)
    verify_equal((code, report["verdict"]), (1, "regression"))
    verify_equal(report["aggregate"]["with_skill"]["flips"], ["S0"])
    verify(report["sel"]["delta"] > 0)


def test_spam_warning_blocks_a_candidate_inside_the_top_five() -> None:
    frozen = _record()
    rows = _runs(frozen)
    for row in rows:
        if row["condition"] == "with_skill":
            _grade(row, "\n".join([HIT] + [NEAR] * 4))
        elif row["case_id"] in {"S0", "S1", "S2"}:
            _grade(row, HIT)
    code, report = _score(frozen, rows)
    verify_equal((code, report["verdict"]), (1, "precision_regression"))
    verify("spam_warning" in report["warnings"])


def _rates(hits: list[int]) -> dict[str, float]:
    return {f"S{i}": count / 7 for i, count in enumerate(hits)}


def test_too_few_stable_cases_is_inconclusive() -> None:
    base = _rates([6, 6, 6, 6, 0, 0, 0])
    cand = _rates([7] * 7)
    verify_equal(aggregate.gate(base, base, cand)["verdict"], "inconclusive")


def test_large_drop_without_flips_is_still_a_regression() -> None:
    base = _rates([3] * 7)
    cand = _rates([0] * 7)
    result = aggregate.gate(base, base, cand)
    verify_equal(result["verdict"], "regression")
    verify(not result["flips"])


def test_no_transfer_without_training_gain() -> None:
    frozen = _record()
    rows = _runs(frozen)
    for row in rows:
        _grade(row, MISS)
    code, report = _score(frozen, rows)
    verify_equal((code, report["verdict"]), (1, "no_transfer"))


def test_custom_ratio_cannot_promote_with_too_few_held_out_cases() -> None:
    frozen = _record(30, 6)
    verify_equal(frozen["corpus_mode"], "gated")
    code, report = _score(frozen, _runs(frozen))
    verify_equal((code, report["verdict"]), (1, "inconclusive"))
    verify("below_min_holdout" in report["warnings"])


@pytest.mark.parametrize(
    "suffix",
    ["FINDING: src/bar.py:", MISS, "Also in other copies.", "FINDING: a.py:1 | edge-case |   "],
)
def test_mixed_reply_invalidates_a_matching_held_out_trial(suffix: str) -> None:
    frozen = _record()
    rows = _runs(frozen)
    row = next(r for r in rows if r["case_id"] == "S0" and r["condition"] == "with_skill")
    _grade(row, HIT + "\n" + suffix)
    code, report = _score(frozen, rows)
    verify_equal((code, report["verdict"]), (1, "incomplete"))
    verify(not any(row["grade"][key] for key in ("valid_review", "caught", "file_hit", "line_hit")))


@pytest.mark.parametrize(
    ("case", "arm"),
    [("S0", "baseline"), ("S0", "null_control"), ("S0", "current_skill"), ("T0", "with_skill")],
)
def test_extra_findings_outside_held_out_candidate_do_not_block(case: str, arm: str) -> None:
    frozen = _record()
    rows = _runs(frozen, update=True)
    row = next(r for r in rows if r["case_id"] == case and r["condition"] == arm)
    _grade(row, "\n".join([NEAR] * 6))
    code, report = _score(frozen, rows, update=True)
    verify_equal((code, report["verdict"]), (0, "generalized"))
    verify("spam_warning" not in report["warnings"])
