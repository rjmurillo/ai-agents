"""The noisy replay verdict needs both an aggregate win and a quiet control."""

from __future__ import annotations

from typing import Any

import pytest
import replay_aggregate as aggregate
import replay_score
import replay_split

Payload = dict[str, Any]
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
            {"id": name, "split": split, "expected_finding": EXPECTED}
            for split, names in splits.items()
            for name in names
        ],
    }


def _runs(frozen: Payload, *, update: bool = False) -> list[Payload]:
    rows = []
    for case in frozen["cases"]:
        arms = ["baseline", "with_skill"]
        if update:
            arms.append("current_skill")
        held_out = case["split"] == "sel"
        if held_out:
            arms.append("null_control")
        for arm in arms:
            for trial in range(7 if held_out else 1):
                rows.append(
                    {
                        "case_id": case["id"],
                        "condition": arm,
                        "trial": trial,
                        "grade": replay_score.grade(HIT if arm == "with_skill" else MISS, EXPECTED),
                    }
                )
    return rows


def _score(frozen: Payload, rows: list[Payload], *, update: bool = False) -> tuple[int, Payload]:
    result: tuple[int, Payload] = aggregate.score(
        frozen,
        rows,
        reference="current_skill" if update else "baseline",
        mode="workflow",
        require_min_corpus=False,
    )
    return result


def test_complete_win_keeps_per_case_diagnostics() -> None:
    frozen = _record()
    code, report = _score(frozen, _runs(frozen))
    assert (code, report["verdict"]) == (0, "generalized")
    assert report["sel"]["with_skill"]["trials"] == 49
    assert report["train"]["reference"]["trials"] == 14
    assert report["aggregate"]["null_as_candidate"]["verdict"] == "no_transfer"
    assert report["aggregate"]["with_skill"]["floor"] == pytest.approx(1 / 7, abs=1e-4)
    assert report["aggregate"]["file_hit"]["with_skill"]["verdict"] == "accept"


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
    assert (code, report["verdict"]) == (1, "incomplete")


@pytest.mark.parametrize("size", [5, 12, 13])
def test_a_short_corpus_never_passes_aggregate(size: int) -> None:
    frozen = _record(size, 6)
    code, report = _score(frozen, _runs(frozen))
    assert code == 1 and report["verdict"] == "inconclusive"
    assert "below_min_corpus" in report["warnings"]


def test_only_training_improves_when_candidate_finds_file_but_gets_class_wrong() -> None:
    frozen = _record()
    rows = _runs(frozen)
    for row in rows:
        if row["case_id"].startswith("S") and row["condition"] == "with_skill":
            row["grade"] = replay_score.grade(NEAR, EXPECTED)
    code, report = _score(frozen, rows)
    assert (code, report["verdict"]) == (1, "memorized_overfit")
    assert report["aggregate"]["file_hit"]["with_skill"]["delta"] == 1
    assert report["aggregate"]["with_skill"]["delta"] == 0


def test_control_that_would_win_invalidates_a_win() -> None:
    frozen = _record()
    rows = _runs(frozen)
    for row in rows:
        if row["condition"] == "null_control":
            row["grade"] = replay_score.grade(HIT, EXPECTED)
    code, report = _score(frozen, rows)
    assert (code, report["verdict"]) == (1, "inconclusive")
    assert report["aggregate"]["null_as_candidate"]["verdict"] == "accept"


def test_spam_cannot_inflate_catch_rate() -> None:
    frozen = _record()
    rows = _runs(frozen)
    for row in rows:
        if row["condition"] == "with_skill":
            row["grade"] = replay_score.grade("\n".join([HIT] * 6), EXPECTED)
    code, report = _score(frozen, rows)
    assert code == 1 and "spam_warning" in report["warnings"]


@pytest.mark.parametrize("fault", ["none", "missing", "tie", "flip", "flat"])
def test_update_needs_no_skill_and_incumbent_comparisons(fault: str) -> None:
    frozen = _record()
    rows = _runs(frozen, update=True)
    if fault == "missing":
        rows.pop(0)
    for row in rows:
        if fault == "tie" and row["condition"] == "baseline":
            row["grade"] = replay_score.grade(HIT, EXPECTED)
        if fault == "flip" and row["case_id"] == "S0":
            row["grade"] = replay_score.grade(
                HIT if row["condition"] == "baseline" else MISS, EXPECTED
            )
        if fault == "flat" and row["condition"] in ("current_skill", "null_control"):
            row["grade"] = replay_score.grade(HIT, EXPECTED)
    code, report = _score(frozen, rows, update=True)
    if fault == "none":
        assert code == 0 and report["capability_delta"] == report["update_delta"] == 1
    else:
        assert code == 1 and report["verdict"] != "generalized"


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
    assert aggregate._critical(df) == pytest.approx(expected)


def test_rate_floor_uses_the_sample_standard_deviation_of_paired_differences() -> None:
    base = {f"C{i}": 0.0 for i in range(7)}
    null = {**base, "C1": 1.0}
    result = aggregate.gate(base, null, null)
    assert result["floor"] == pytest.approx(2.4469 / 7, abs=1e-4)
    assert result["verdict"] == "no_transfer"


@pytest.mark.parametrize(("a", "b"), [([1, 1, 2, 3], [7, 7, 0, 0]), ([1, 5, 5, 5], [6, 0, 0, 3])])
def test_floor_ties_are_not_directional(a: list[int], b: list[int]) -> None:
    base = {f"C{i}": value / 7 for i, value in enumerate(a + [0] * 7)}
    cand = {f"C{i}": value / 7 for i, value in enumerate(b + [0] * 7)}
    result = aggregate.gate(base, base, cand)
    assert abs(result["delta"]) == result["floor"]
    assert result["verdict"] == "no_transfer"


def test_flip_blocks_even_a_clear_aggregate_gain() -> None:
    frozen = _record()
    rows = _runs(frozen)
    for row in rows:
        if row["case_id"] == "S0":
            row["grade"] = replay_score.grade(
                MISS if row["condition"] == "with_skill" else HIT, EXPECTED
            )
    code, report = _score(frozen, rows)
    assert (code, report["verdict"]) == (1, "regression")
    assert report["aggregate"]["with_skill"]["flips"] == ["S0"]
    assert report["sel"]["delta"] > 0


def test_spam_warning_blocks_a_candidate_inside_the_top_five() -> None:
    frozen = _record()
    rows = _runs(frozen)
    for row in rows:
        if row["condition"] == "with_skill":
            row["grade"] = replay_score.grade("\n".join([HIT] + [NEAR] * 4), EXPECTED)
        elif row["case_id"] in {"S0", "S1", "S2"}:
            row["grade"] = replay_score.grade(HIT, EXPECTED)
    code, report = _score(frozen, rows)
    assert (code, report["verdict"]) == (1, "precision_regression")
    assert "spam_warning" in report["warnings"]


def test_too_few_stable_cases_is_inconclusive() -> None:
    base = {f"S{i}": 6 / 7 if i < 4 else 0.0 for i in range(7)}
    cand = dict.fromkeys(base, 1.0)
    assert aggregate.gate(base, base, cand)["verdict"] == "inconclusive"


def test_large_drop_without_flips_is_still_a_regression() -> None:
    base = {f"S{i}": 3 / 7 for i in range(7)}
    cand = dict.fromkeys(base, 0.0)
    result = aggregate.gate(base, base, cand)
    assert result["verdict"] == "regression" and not result["flips"]


def test_no_transfer_without_training_gain() -> None:
    frozen = _record()
    rows = _runs(frozen)
    for row in rows:
        row["grade"] = replay_score.grade(MISS, EXPECTED)
    code, report = _score(frozen, rows)
    assert (code, report["verdict"]) == (1, "no_transfer")


def test_custom_ratio_cannot_promote_with_too_few_held_out_cases() -> None:
    frozen = _record(30, 6)
    assert frozen["corpus_mode"] == "gated"
    code, report = _score(frozen, _runs(frozen))
    assert (code, report["verdict"]) == (1, "inconclusive")
    assert "below_min_holdout" in report["warnings"]
