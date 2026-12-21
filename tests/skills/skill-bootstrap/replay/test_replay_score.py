"""Tests for replay_score: grammar, grading, every verdict, warnings, skillopt export."""

from __future__ import annotations

import json
from operator import is_
from typing import TYPE_CHECKING

import pytest
import replay_score as score

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from bootstrap_mine import Payload

EXPECTED = {
    "defect_files": ["src/app/loader.py"],
    "defect_class": "error-handling",
    "blame_lines": [{"file": "src/app/loader.py", "lines": [40]}],
}
HIT = "FINDING: src/app/loader.py:42 | error-handling | swallows the error"
MISS = "NO FINDINGS"


# ---------------------------------------------------------------- results file


def _cases(train: int = 4, sel: int = 2, sel_class: str = "error-handling") -> Payload:
    cases = []
    for i in range(train + sel):
        split = "train" if i < train else "sel"
        cases.append(
            {
                "id": f"RP{i:02d}",
                "split": split,
                "introducer": {"sha": f"{i:040d}"},
                "expected_finding": {
                    **EXPECTED,
                    "defect_class": EXPECTED["defect_class"] if split == "train" else sel_class,
                },
            }
        )
    return {
        "corpus_mode": "gated",
        "splits": {
            "train": [c["id"] for c in cases if c["split"] == "train"],
            "sel": [c["id"] for c in cases if c["split"] == "sel"],
        },
        "cases": cases,
        "exposed": [],
    }


def _write(tmp_path: Path, rows: list[Payload]) -> str:
    path = tmp_path / "results.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return str(path)


def _rows(plan: dict[str, dict[str, list[str]]]) -> list[Payload]:
    """Flatten the plan.

    Returns:
        One row per output in plan[condition][case_id].
    """
    return [
        {"case_id": case_id, "condition": condition, "trial": trial, "output": output}
        for condition, per_case in plan.items()
        for case_id, outputs in per_case.items()
        for trial, output in enumerate(outputs)
    ]


def _run(
    tmp_path: Path, frozen: Payload, plan: Payload, **kwargs: str | bool
) -> tuple[int, Payload]:
    cases = {c["id"]: c for c in frozen["cases"]}
    rows = score.load_results(_write(tmp_path, _rows(plan)), cases)
    options: Payload = {
        "reference": "baseline",
        "mode": "workflow",
        "require_min_corpus": False,
    }
    options.update(kwargs)
    result: tuple[int, Payload] = score.score(frozen, rows, **options)
    return result


def _all(frozen: Payload, split: str, output: str, trials: int = 1) -> dict[str, list[str]]:
    return {i: [output] * trials for i in frozen["splits"][split]}


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("nope", "not JSON"),
        ("[]", "an object"),
        ("[" * 200_000 + "]" * 200_000, "not JSON"),
        ('{"case_id": "X", "condition": "baseline"}', "unknown case_id"),
        ('{"case_id": "RP00", "condition": "other"}', "condition"),
        ('{"case_id": "RP00", "condition": "baseline", "trial": -1, "output": ""}', "whole number"),
        ('{"case_id": "RP00", "condition": "baseline"}', "string output"),
    ],
)
def test_load_results_rejects_bad_rows(tmp_path: Path, line: str, message: str) -> None:
    path = tmp_path / "r.jsonl"
    path.write_text(line + "\n", encoding="utf-8")
    with pytest.raises(score.ConfigError, match=message):
        score.load_results(str(path), {c["id"]: c for c in _cases()["cases"]})


def test_load_results_rejects_duplicates_and_unreadable_files(tmp_path: Path) -> None:
    cases = {c["id"]: c for c in _cases()["cases"]}
    row = {"case_id": "RP00", "condition": "baseline", "trial": 0, "output": MISS}
    with pytest.raises(score.ConfigError, match="duplicate"):
        score.load_results(_write(tmp_path, [row, row]), cases)
    with pytest.raises(score.ConfigError, match="cannot read"):
        score.load_results(str(tmp_path / "missing.jsonl"), cases)


def test_an_error_row_is_excluded_from_the_rates(tmp_path: Path) -> None:
    frozen = _cases()
    rows = _rows({"baseline": _all(frozen, "sel", MISS), "with_skill": _all(frozen, "sel", HIT)})
    rows.append({"case_id": "RP04", "condition": "with_skill", "trial": 5, "error": "timeout"})
    cases = {c["id"]: c for c in frozen["cases"]}
    graded = score.load_results(_write(tmp_path, rows), cases)
    _, report = score.score(
        frozen, graded, reference="baseline", mode="workflow", require_min_corpus=False
    )
    verify_equal(report["errors"], 1)
    verify_equal(report["sel"]["with_skill"]["trials"], 2)


# ---------------------------------------------------------------- verdicts


def test_generalized(tmp_path: Path) -> None:
    frozen = _cases()
    code, report = _run(
        tmp_path,
        frozen,
        {
            "baseline": {**_all(frozen, "train", MISS), **_all(frozen, "sel", MISS, 2)},
            "with_skill": {**_all(frozen, "train", HIT), **_all(frozen, "sel", HIT, 2)},
        },
    )
    verify_equal((code, report["verdict"]), (0, "generalized"))
    verify_equal(report["sel"]["delta"], 1.0)
    verify_equal(report["generalization_ratio"], 1.0)
    verify_equal(report["warnings"], [])


def test_memorized_overfit(tmp_path: Path) -> None:
    frozen = _cases()
    code, report = _run(
        tmp_path,
        frozen,
        {
            "baseline": {**_all(frozen, "train", MISS), **_all(frozen, "sel", MISS)},
            "with_skill": {**_all(frozen, "train", HIT), **_all(frozen, "sel", MISS)},
        },
    )
    verify_equal((code, report["verdict"]), (1, "memorized_overfit"))
    verify("overfit_gap_high" in report["warnings"])


def test_regression_blocks_even_below_the_minimum_corpus(tmp_path: Path) -> None:
    frozen = _cases()
    frozen["corpus_mode"] = "advisory_insufficient_corpus"
    code, report = _run(
        tmp_path,
        frozen,
        {
            "baseline": _all(frozen, "sel", HIT),
            "with_skill": _all(frozen, "sel", MISS),
        },
    )
    verify_equal((code, report["verdict"]), (1, "regression"))


def test_a_null_control_flip_is_noise_not_a_gain_or_regression(tmp_path: Path) -> None:
    frozen = _cases()
    sel = frozen["splits"]["sel"]
    code, report = _run(
        tmp_path,
        frozen,
        {
            "baseline": {sel[0]: [HIT], sel[1]: [MISS]},
            "with_skill": {sel[0]: [MISS], sel[1]: [HIT]},
            "null_control": {sel[0]: [MISS], sel[1]: [HIT]},
        },
    )
    verify_equal(report["sel"]["null_flipped"], sel)
    verify_equal(report["sel"]["regressions"], [])
    verify_equal(report["sel"]["gains"], [])
    verify_equal((code, report["verdict"]), (1, "no_transfer"))


def test_null_disagreement_counts_every_case_not_only_changed_ones(tmp_path: Path) -> None:
    frozen = _cases(sel=3)
    sel = frozen["splits"]["sel"]
    _, report = _run(
        tmp_path,
        frozen,
        {
            "baseline": {sel[0]: [HIT, MISS], sel[1]: [HIT, HIT], sel[2]: [MISS, MISS]},
            "with_skill": {sel[0]: [HIT, MISS], sel[1]: [HIT, HIT], sel[2]: [MISS, MISS]},
            "null_control": {sel[0]: [MISS, MISS], sel[1]: [MISS, HIT], sel[2]: [MISS, MISS]},
        },
    )
    noise = report["null_disagreement"]
    verify_equal(report["sel"]["null_flipped"], [])
    verify_equal(noise["rate_cases"], [sel[0], sel[1]])
    verify_equal(noise["by_rate"], 0.6667)
    verify_equal(noise["majority_cases"], [sel[1]])
    verify_equal(noise["by_majority"], 0.3333)


def test_null_disagreement_is_none_without_a_null_control(tmp_path: Path) -> None:
    frozen = _cases()
    _, report = _run(
        tmp_path,
        frozen,
        {"baseline": _all(frozen, "sel", MISS), "with_skill": _all(frozen, "sel", MISS)},
    )
    verify(report["null_disagreement"] is None)


def test_incomplete_when_a_held_out_case_has_no_run(tmp_path: Path) -> None:
    frozen = _cases()
    code, report = _run(
        tmp_path,
        frozen,
        {"baseline": _all(frozen, "sel", MISS), "with_skill": {frozen["splits"]["sel"][0]: [HIT]}},
    )
    verify_equal((code, report["verdict"]), (1, "incomplete"))


@pytest.mark.parametrize(("mode", "code"), [("workflow", 0), ("knowledge", 1)])
def test_ceiling(tmp_path: Path, mode: str, code: int) -> None:
    frozen = _cases()
    got, report = _run(
        tmp_path,
        frozen,
        {"baseline": _all(frozen, "sel", HIT), "with_skill": _all(frozen, "sel", HIT)},
        mode=mode,
    )
    verify_equal((got, report["verdict"]), (code, "ceiling"))


def test_no_transfer_and_train_not_scored(tmp_path: Path) -> None:
    frozen = _cases()
    code, report = _run(
        tmp_path,
        frozen,
        {"baseline": _all(frozen, "sel", MISS), "with_skill": _all(frozen, "sel", MISS)},
    )
    verify_equal((code, report["verdict"]), (1, "no_transfer"))
    verify("train_not_scored" in report["warnings"])


def test_advisory_corpus_exits_zero_unless_the_minimum_is_required(tmp_path: Path) -> None:
    frozen = _cases()
    frozen["corpus_mode"] = "advisory_insufficient_corpus"
    plan = {"baseline": _all(frozen, "sel", MISS), "with_skill": _all(frozen, "sel", MISS)}
    verify_equal(_run(tmp_path, frozen, plan)[0], 0)
    code, report = _run(tmp_path, frozen, plan, require_min_corpus=True)
    verify_equal(code, 1)
    verify("below_min_corpus" in report["warnings"])


def test_update_run_reports_capability_and_update_deltas(tmp_path: Path) -> None:
    frozen = _cases()
    sel = frozen["splits"]["sel"]
    code, report = _run(
        tmp_path,
        frozen,
        {
            "baseline": _all(frozen, "sel", MISS),
            "current_skill": {sel[0]: [HIT], sel[1]: [MISS]},
            "with_skill": _all(frozen, "sel", HIT),
        },
        reference="current_skill",
    )
    verify_equal(report["capability_delta"], 1.0)
    verify_equal(report["update_delta"], 0.5)
    verify_equal((code, report["verdict"]), (0, "generalized"))


@pytest.mark.parametrize("baseline", [{}, {"RP04": [MISS]}, {"RP04": [""], "RP05": ["no review"]}])
def test_update_needs_full_baseline(tmp_path: Path, baseline: dict[str, list[str]]) -> None:
    frozen = _cases()
    code, report = _run(
        tmp_path,
        frozen,
        {
            "baseline": baseline,
            "current_skill": _all(frozen, "sel", MISS),
            "with_skill": _all(frozen, "sel", HIT),
        },
        reference="current_skill",
    )
    verify_equal((code, report["verdict"]), (1, "incomplete"))


def test_update_below_baseline_is_a_regression(tmp_path: Path) -> None:
    frozen = _cases(sel=1)
    sel = frozen["splits"]["sel"]
    code, report = _run(
        tmp_path,
        frozen,
        {
            "baseline": {sel[0]: [HIT, HIT]},
            "current_skill": {sel[0]: [MISS, MISS]},
            "with_skill": {sel[0]: [HIT, MISS]},
        },
        reference="current_skill",
    )
    verify_equal((code, report["verdict"]), (1, "regression"))


def test_unknown_reference_is_a_config_error() -> None:
    with pytest.raises(score.ConfigError):
        score.score(
            _cases(), [], reference="null_control", mode="workflow", require_min_corpus=False
        )


def test_spam_warning_when_volume_doubles_without_a_lift(tmp_path: Path) -> None:
    frozen = _cases()
    spam = "\n".join(f"FINDING: other{i}.py:1 | logic-error | x" for i in range(5))
    _, report = _run(
        tmp_path,
        frozen,
        {
            "baseline": _all(frozen, "sel", "FINDING: z.py:1 | logic-error | x"),
            "with_skill": _all(frozen, "sel", spam),
        },
    )
    verify("spam_warning" in report["warnings"])


def test_class_transfer_separates_unseen_classes(tmp_path: Path) -> None:
    frozen = _cases(sel_class="security")
    _, report = _run(
        tmp_path,
        frozen,
        {"baseline": _all(frozen, "sel", MISS), "with_skill": _all(frozen, "sel", MISS)},
    )
    verify_equal(report["class_transfer"]["unseen_class_cases"], 2)


# ---------------------------------------------------------------- skillopt bridge


def test_skillopt_files_use_majority_votes_and_mark_missing_unverified() -> None:
    frozen = _cases(train=1, sel=2)
    sel = frozen["splits"]["sel"]
    rows = [
        {
            "case_id": sel[0],
            "condition": arm,
            "trial": trial,
            "grade": score.grade(output, EXPECTED),
        }
        for arm in ("baseline", "with_skill", "null_control")
        for trial, output in enumerate([HIT, HIT, MISS] if arm == "with_skill" else [MISS] * 3)
    ]
    files = score.skillopt_files(frozen, rows, reference="baseline", skill="acme-review")
    verify_equal(files["eval.json"]["splits"], frozen["splits"])
    verify_equal(files["eval.json"]["scorer"], "nondeterministic")
    verify(is_(files["candidate_results.json"][sel[0]], True))
    verify(is_(files["incumbent_results.json"][sel[0]], False))
    verify_equal(files["candidate_results.json"][sel[1]], "UNVERIFIED")
    verify("null_results.json" in files)


def test_load_results_preserves_model_and_prompt_identity(tmp_path: Path) -> None:
    row = {
        "case_id": "RP00",
        "condition": "baseline",
        "trial": 0,
        "output": MISS,
        "model": "reviewer",
        "served_model": "reviewer-1",
        "prompt_sha256": "a" * 64,
    }
    cases = {c["id"]: c for c in _cases()["cases"]}
    [graded] = score.load_results(_write(tmp_path, [row]), cases)
    verify_equal(graded["served_model"], "reviewer-1")
    verify_equal(graded["model"], "reviewer")
    verify_equal(graded["prompt_sha256"], "a" * 64)
    verify("output" not in graded)


@pytest.mark.parametrize("field", ["prompt_sha256", "model", "served_model"])
def test_load_results_rejects_invalid_provenance(tmp_path: Path, field: str) -> None:
    bad = {"case_id": "RP00", "condition": "baseline", "trial": 0, "output": MISS, field: []}
    cases = {c["id"]: c for c in _cases()["cases"]}
    with pytest.raises(score.ConfigError, match=field):
        score.load_results(_write(tmp_path, [bad]), cases)


def test_update_needs_successful_baseline_reviews(tmp_path: Path) -> None:
    frozen = _cases()
    rows = _rows(
        {"current_skill": _all(frozen, "sel", MISS), "with_skill": _all(frozen, "sel", HIT)}
    )
    rows.extend(
        {"case_id": i, "condition": "baseline", "trial": 0, "error": "timeout"}
        for i in frozen["splits"]["sel"]
    )
    graded = score.load_results(_write(tmp_path, rows), {c["id"]: c for c in frozen["cases"]})
    code, report = score.score(
        frozen, graded, reference="current_skill", mode="workflow", require_min_corpus=False
    )
    verify_equal((code, report["verdict"]), (1, "incomplete"))


@pytest.mark.parametrize("initial", [MISS, HIT])
def test_ratio_is_undefined_without_a_training_gain(tmp_path: Path, initial: str) -> None:
    frozen = _cases()
    _, report = _run(
        tmp_path,
        frozen,
        {
            "baseline": {**_all(frozen, "train", initial), **_all(frozen, "sel", MISS)},
            "with_skill": {**_all(frozen, "train", MISS), **_all(frozen, "sel", HIT)},
        },
    )
    verify(report["generalization_ratio"] is None)


@pytest.mark.parametrize(
    ("arm", "fault"),
    [
        ("with_skill", "timeout"),
        ("with_skill", "malformed"),
        ("with_skill", "short"),
        ("with_skill", "gap"),
        ("all", "short"),
        ("null_control", "short"),
        ("baseline", "timeout"),
        ("current_skill", "malformed"),
    ],
)
def test_incomplete_trials_block_score_and_export(tmp_path: Path, arm: str, fault: str) -> None:
    frozen = _cases()
    first, second = frozen["splits"]["sel"]
    plan = {
        "baseline": _all(frozen, "sel", MISS, 7),
        "current_skill": _all(frozen, "sel", MISS, 7),
        "with_skill": _all(frozen, "sel", HIT, 7),
        "null_control": _all(frozen, "sel", MISS, 7),
    }
    rows = []
    for row in _rows(plan):
        affected = row["case_id"] == first and arm in {"all", row["condition"]}
        change = affected and row["trial"] > 0
        if change and (fault == "short" or (fault == "gap" and row["trial"] == 1)):
            continue
        if change and fault == "timeout":
            row.pop("output")
            row["error"] = "timeout"
        elif change and fault == "malformed":
            row["output"] = "not a review"
        rows.append(row)
    reference = "current_skill" if arm in {"baseline", "current_skill"} else "baseline"
    graded = score.load_results(_write(tmp_path, rows), {c["id"]: c for c in frozen["cases"]})
    code, report = score.score(
        frozen, graded, reference=reference, mode="workflow", require_min_corpus=False
    )
    verify_equal((code, report["verdict"]), (1, "incomplete"))
    files = score.skillopt_files(frozen, graded, reference=reference, skill="review")
    verify_equal(files["candidate_results.json"][first], "UNVERIFIED")
    verify(is_(files["candidate_results.json"][second], True))


def test_all_failed_null_trials_are_unverified(tmp_path: Path) -> None:
    frozen = _cases(train=0)
    sel = frozen["splits"]["sel"]
    rows = _rows({"baseline": _all(frozen, "sel", MISS), "with_skill": _all(frozen, "sel", HIT)})
    rows.extend({"case_id": case, "condition": "null_control", "error": "timeout"} for case in sel)
    graded = score.load_results(_write(tmp_path, rows), {c["id"]: c for c in frozen["cases"]})
    files = score.skillopt_files(frozen, graded, reference="baseline", skill="review")
    verify_equal(set(files["null_results.json"]), set(sel))
    verify_equal(set(files["null_results.json"].values()), {"UNVERIFIED"})
