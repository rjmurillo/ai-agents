"""Tests for replay_score: grammar, grading, every verdict, warnings, skillopt export."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import replay_score as score

EXPECTED = {
    "defect_files": ["src/app/loader.py"],
    "defect_class": "error-handling",
    "blame_lines": [{"file": "src/app/loader.py", "lines": [40]}],
}
HIT = "FINDING: src/app/loader.py:42 | error-handling | swallows the error"
NEAR = "FINDING: loader.py:42 | logic-error | wrong branch"
MISS = "NO FINDINGS"


# ---------------------------------------------------------------- one review


def test_parse_findings_reads_paths_lines_and_classes() -> None:
    found = score.parse_findings(
        "- **FINDING**: `./a/b.py:12` | Edge Case | x\nprose\nFINDING: c.py:? | security | y"
    )
    assert found == [
        {"path": "a/b.py", "line": 12, "klass": "edge-case"},
        {"path": "c.py", "line": None, "klass": "security"},
    ]


@pytest.mark.parametrize(
    "a, b, same",
    [
        ("x/y.py", "x/y.py", True),
        ("y.py", "x/y.py", True),
        ("ab", "x/ab", False),
        ("y.py", "xy.py", False),
        ("", "x", False),
    ],
)
def test_same_file(a: str, b: str, same: bool) -> None:
    assert score.same_file(a, b) is same


def test_grade_caught_near_miss_and_miss() -> None:
    caught = score.grade(HIT, EXPECTED)
    assert caught["caught"] and caught["line_hit"] and caught["file_hit"]
    near = score.grade(NEAR, EXPECTED)
    assert near["near_miss"] and near["file_hit"] and not near["caught"]
    assert not score.grade(MISS, EXPECTED)["file_hit"]


def test_grade_ignores_findings_past_the_top_five() -> None:
    noise = "\n".join(f"FINDING: other{i}.py:1 | logic-error | x" for i in range(5))
    graded = score.grade(noise + "\n" + HIT, EXPECTED)
    assert not graded["caught"] and graded["extra_findings"] == 1


def test_a_far_line_is_caught_but_not_a_line_hit() -> None:
    graded = score.grade(HIT.replace(":42", ":400"), EXPECTED)
    assert graded["caught"] and not graded["line_hit"]


def test_wilson_interval() -> None:
    assert score.wilson(0, 0) is None
    interval = score.wilson(5, 7)
    assert interval is not None
    low, high = interval
    assert 0.35 < low < 0.37 and 0.91 < high < 0.93


# ---------------------------------------------------------------- results file


def _cases(train: int = 4, sel: int = 2, sel_class: str = "error-handling") -> dict[str, Any]:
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


def _write(tmp_path: Path, rows: list[dict[str, Any]]) -> str:
    path = tmp_path / "results.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return str(path)


def _rows(frozen: dict[str, Any], plan: dict[str, dict[str, list[str]]]) -> list[dict[str, Any]]:
    """plan[condition][case_id] = outputs per trial."""
    return [
        {"case_id": case_id, "condition": condition, "trial": trial, "output": output}
        for condition, per_case in plan.items()
        for case_id, outputs in per_case.items()
        for trial, output in enumerate(outputs)
    ]


def _run(
    tmp_path: Path, frozen: dict[str, Any], plan: dict[str, Any], **kwargs: object
) -> tuple[int, dict[str, Any]]:
    cases = {c["id"]: c for c in frozen["cases"]}
    rows = score.load_results(_write(tmp_path, _rows(frozen, plan)), cases)
    options: dict[str, Any] = {
        "reference": "baseline",
        "mode": "workflow",
        "require_min_corpus": False,
    }
    options.update(kwargs)
    result: tuple[int, dict[str, Any]] = score.score(frozen, rows, **options)
    return result


def _all(frozen: dict[str, Any], split: str, output: str, trials: int = 1) -> dict[str, list[str]]:
    return {i: [output] * trials for i in frozen["splits"][split]}


@pytest.mark.parametrize(
    "line, message",
    [
        ("nope", "not JSON"),
        ("[]", "an object"),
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
    rows = _rows(
        frozen, {"baseline": _all(frozen, "sel", MISS), "with_skill": _all(frozen, "sel", HIT)}
    )
    rows.append({"case_id": "RP04", "condition": "with_skill", "trial": 5, "error": "timeout"})
    cases = {c["id"]: c for c in frozen["cases"]}
    graded = score.load_results(_write(tmp_path, rows), cases)
    _, report = score.score(
        frozen, graded, reference="baseline", mode="workflow", require_min_corpus=False
    )
    assert report["sel"]["with_skill"]["trials"] == 2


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
    assert (code, report["verdict"]) == (0, "generalized")
    assert report["sel"]["delta"] == 1.0 and report["generalization_ratio"] == 1.0
    assert report["warnings"] == []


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
    assert (code, report["verdict"]) == (1, "memorized_overfit")
    assert "overfit_gap_high" in report["warnings"]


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
    assert (code, report["verdict"]) == (1, "regression")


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
    assert report["sel"]["null_flipped"] == sel
    assert report["sel"]["regressions"] == [] and report["sel"]["gains"] == []
    assert (code, report["verdict"]) == (1, "no_transfer")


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
    assert report["sel"]["null_flipped"] == []
    assert noise["rate_cases"] == [sel[0], sel[1]] and noise["by_rate"] == 0.6667
    assert noise["majority_cases"] == [sel[1]] and noise["by_majority"] == 0.3333


def test_null_disagreement_is_none_without_a_null_control(tmp_path: Path) -> None:
    frozen = _cases()
    _, report = _run(
        tmp_path,
        frozen,
        {"baseline": _all(frozen, "sel", MISS), "with_skill": _all(frozen, "sel", MISS)},
    )
    assert report["null_disagreement"] is None


def test_incomplete_when_a_held_out_case_has_no_run(tmp_path: Path) -> None:
    frozen = _cases()
    code, report = _run(
        tmp_path,
        frozen,
        {"baseline": _all(frozen, "sel", MISS), "with_skill": {frozen["splits"]["sel"][0]: [HIT]}},
    )
    assert (code, report["verdict"]) == (1, "incomplete")


@pytest.mark.parametrize("mode, code", [("workflow", 0), ("knowledge", 1)])
def test_ceiling(tmp_path: Path, mode: str, code: int) -> None:
    frozen = _cases()
    got, report = _run(
        tmp_path,
        frozen,
        {"baseline": _all(frozen, "sel", HIT), "with_skill": _all(frozen, "sel", HIT)},
        mode=mode,
    )
    assert (got, report["verdict"]) == (code, "ceiling")


def test_no_transfer_and_train_not_scored(tmp_path: Path) -> None:
    frozen = _cases()
    code, report = _run(
        tmp_path,
        frozen,
        {"baseline": _all(frozen, "sel", MISS), "with_skill": _all(frozen, "sel", MISS)},
    )
    assert (code, report["verdict"]) == (1, "no_transfer")
    assert "train_not_scored" in report["warnings"]


def test_advisory_corpus_exits_zero_unless_the_minimum_is_required(tmp_path: Path) -> None:
    frozen = _cases()
    frozen["corpus_mode"] = "advisory_insufficient_corpus"
    plan = {"baseline": _all(frozen, "sel", MISS), "with_skill": _all(frozen, "sel", MISS)}
    assert _run(tmp_path, frozen, plan)[0] == 0
    code, report = _run(tmp_path, frozen, plan, require_min_corpus=True)
    assert code == 1 and "below_min_corpus" in report["warnings"]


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
    assert report["capability_delta"] == 1.0 and report["update_delta"] == 0.5
    assert (code, report["verdict"]) == (0, "generalized")


@pytest.mark.parametrize("baseline", [{}, {"RP04": [MISS]}])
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
    assert (code, report["verdict"]) == (1, "incomplete")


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
    assert (code, report["verdict"]) == (1, "regression")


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
    assert "spam_warning" in report["warnings"]


def test_class_transfer_separates_unseen_classes(tmp_path: Path) -> None:
    frozen = _cases(sel_class="security")
    _, report = _run(
        tmp_path,
        frozen,
        {"baseline": _all(frozen, "sel", MISS), "with_skill": _all(frozen, "sel", MISS)},
    )
    assert report["class_transfer"]["unseen_class_cases"] == 2


# ---------------------------------------------------------------- skillopt bridge


def test_skillopt_files_use_majority_votes_and_mark_missing_unverified() -> None:
    frozen = _cases(train=1, sel=2)
    cases = {c["id"]: c for c in frozen["cases"]}
    sel = frozen["splits"]["sel"]
    rows = [
        {
            "case_id": sel[0],
            "condition": "baseline",
            "trial": 0,
            "grade": score.grade(MISS, EXPECTED),
        },
        {
            "case_id": sel[0],
            "condition": "with_skill",
            "trial": 0,
            "grade": score.grade(HIT, EXPECTED),
        },
        {
            "case_id": sel[0],
            "condition": "with_skill",
            "trial": 1,
            "grade": score.grade(HIT, EXPECTED),
        },
        {
            "case_id": sel[0],
            "condition": "null_control",
            "trial": 0,
            "grade": score.grade(MISS, EXPECTED),
        },
    ]
    assert cases
    files = score.skillopt_files(frozen, rows, reference="baseline", skill="acme-review")
    assert files["eval.json"]["splits"] == frozen["splits"]
    assert files["eval.json"]["scorer"] == "nondeterministic"
    assert files["candidate_results.json"][sel[0]] is True
    assert files["incumbent_results.json"][sel[0]] is False
    assert files["candidate_results.json"][sel[1]] == "UNVERIFIED"
    assert "null_results.json" in files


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
    assert graded["served_model"] == "reviewer-1"
    assert graded["model"] == "reviewer"
    assert graded["prompt_sha256"] == "a" * 64
    assert "output" not in graded


@pytest.mark.parametrize("field", ["prompt_sha256", "model", "served_model"])
def test_load_results_rejects_invalid_provenance(tmp_path: Path, field: str) -> None:
    bad = {"case_id": "RP00", "condition": "baseline", "trial": 0, "output": MISS, field: []}
    cases = {c["id"]: c for c in _cases()["cases"]}
    with pytest.raises(score.ConfigError, match=field):
        score.load_results(_write(tmp_path, [bad]), cases)


def test_update_needs_successful_baseline_reviews(tmp_path: Path) -> None:
    frozen = _cases()
    rows = _rows(
        frozen, {"current_skill": _all(frozen, "sel", MISS), "with_skill": _all(frozen, "sel", HIT)}
    )
    rows.extend(
        {"case_id": i, "condition": "baseline", "trial": 0, "error": "timeout"}
        for i in frozen["splits"]["sel"]
    )
    graded = score.load_results(_write(tmp_path, rows), {c["id"]: c for c in frozen["cases"]})
    code, report = score.score(
        frozen, graded, reference="current_skill", mode="workflow", require_min_corpus=False
    )
    assert (code, report["verdict"]) == (1, "incomplete")


@pytest.mark.parametrize("answer", [HIT, MISS, NEAR, "\n".join([NEAR] * 5 + [HIT])])
def test_scoring_matches_the_catch_rate_harness(
    answer: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "scripts/eval"))
    from scripts.eval._adr_catch_rate_stats import wilson_interval
    from scripts.eval._code_review_catch_rate_score import score_response

    original = score_response(answer, ("src/app/loader.py",), "error-handling")
    grade = score.grade(answer, EXPECTED)
    assert (grade["caught"], grade["near_miss"], grade["extra_findings"]) == (
        original.caught,
        original.near_miss,
        original.extra,
    )
    assert score.wilson(5, 7) == pytest.approx(wilson_interval(5, 7), abs=0.0001)
