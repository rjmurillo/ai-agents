"""Tests for scripts/eval/skill_bootstrap_replay_aggregate.py.

Covers each verdict of the pre-registered aggregate gate, the trial window,
the headroom lift, the permutation split, and the CLI exit codes.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for directory in (ROOT / "scripts/eval", ROOT / "src/claude/skills/skill-bootstrap/scripts"):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))

import replay_split  # noqa: E402
import skill_bootstrap_replay_aggregate as agg  # noqa: E402

SEL = [f"C{i}" for i in range(6)]


def _rates(*values: float) -> dict[str, float]:
    return dict(zip(SEL, values, strict=True))


BASE = _rates(1.0, 1.0, 0.0, 0.0, 0.0, 0.0)
NULL = _rates(1.0, 1.0, 0.0, 0.0, 0.2, 0.0)


def test_gate_accepts_a_lift_above_the_floor() -> None:
    cand = _rates(1.0, 1.0, 1.0, 1.0, 1.0, 0.0)
    result = agg.gate(BASE, NULL, cand, SEL)
    assert result["verdict"] == "accept"
    assert result["delta"] > result["floor"]


def test_gate_floor_is_at_least_one_over_m() -> None:
    result = agg.gate(BASE, BASE, BASE, SEL)
    assert result["floor"] == pytest.approx(1 / len(SEL), abs=1e-4)
    assert result["verdict"] == "no_transfer"


def test_gate_blocks_a_mean_drop_above_the_floor() -> None:
    base = _rates(1.0, 1.0, 0.0, 1.0, 1.0, 0.0)
    cand = _rates(0.6, 0.6, 0.0, 0.6, 0.6, 0.0)
    result = agg.gate(base, base, cand, SEL)
    assert result["verdict"] == "regression"
    assert not result["flips"]


def test_gate_blocks_a_stable_case_flip_even_with_a_mean_gain() -> None:
    cand = _rates(0.4, 1.0, 1.0, 1.0, 1.0, 1.0)
    result = agg.gate(BASE, NULL, cand, SEL)
    assert result["verdict"] == "regression"
    assert result["flips"] == ["C0"]


def test_gate_is_inconclusive_when_most_baselines_are_unstable() -> None:
    base = _rates(0.6, 0.7, 0.8, 0.9, 1.0, 0.0)
    result = agg.gate(base, base, base, SEL)
    assert result["verdict"] == "inconclusive"
    assert result["stable_cases"] == 2


def test_gate_is_inconclusive_when_a_case_has_no_rows() -> None:
    cand = dict(BASE)
    del cand["C5"]
    assert agg.gate(BASE, NULL, cand, SEL)["verdict"] == "inconclusive"


def test_rates_reads_only_the_trial_window() -> None:
    graded = {("C0", "baseline"): {0: True, 1: True, 7: False}}
    assert agg.rates(graded, ["C0", "C1"], "baseline", range(7)) == {"C0": 1.0}


def test_lifted_raises_the_mean_by_the_lift() -> None:
    p = {"a": 0.0, "b": 0.5, "c": 1.0}
    out = agg.lifted(p, 0.2)
    assert sum(out.values()) / 3 == pytest.approx(0.5 + 0.2)
    assert out["c"] == 1.0


def test_lifted_refuses_a_lift_above_the_headroom() -> None:
    with pytest.raises(ValueError, match="headroom"):
        agg.lifted({"a": 0.9, "b": 0.9}, 0.5)


def test_permutation_with_identical_trials_never_accepts() -> None:
    pool = {c: [c in ("C0", "C1")] * 14 for c in SEL}
    result = agg.permutation(pool, SEL, 50, random.Random(1))
    assert result == {"no_transfer": 1.0}


def _write(tmp_path: Path) -> tuple[Path, Path]:
    cases = [
        {
            "id": c,
            "introducer": {
                "sha": f"{i + 1:040x}",
                "subject": f"feat {c}",
                "files_reviewed": [f"src/{c}.py"],
                "diff_sha256": "d" * 64,
            },
            "expected_finding": {
                "defect_files": [f"src/{c}.py"],
                "defect_class": "logic-error",
                "defect_summary": f"defect in {c}",
                "fix_subject": f"fix {c}",
                "fix_date": "2025-01-02" if c in SEL else "2025-01-01",
                "fix_sha": f"{i + 100:040x}",
                "blame_lines": [],
            },
        }
        for i, c in enumerate(SEL + [f"T{n}" for n in range(12)])
    ]
    frozen = tmp_path / "frozen.json"
    record = replay_split.frozen_record(
        cases,
        {"rule": "fixture"},
        seed="fixture",
        ratio="1/3",
        strategy="temporal",
        head="a" * 40,
        frozen_at="2026-12-19T00:00:00Z",
    )
    assert record["splits"]["sel"] == SEL
    frozen.write_text(json.dumps(record), encoding="utf-8")
    rows = []
    for c in SEL:
        hit = f"FINDING: src/{c}.py:1 | logic-error | the defect"
        for arm in ("baseline", "null_control", "with_skill"):
            for t in range(7):
                caught = arm == "with_skill" or c in ("C0", "C1")
                rows.append(
                    {
                        "case_id": c,
                        "condition": arm,
                        "trial": t,
                        "output": hit if caught else "NO FINDINGS",
                    }
                )
    rows.append({"case_id": "C0", "condition": "baseline", "trial": 8, "error": "Timeout"})
    results = tmp_path / "rows.jsonl"
    results.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return frozen, results


def test_main_writes_the_report_and_accepts_a_planted_lift(tmp_path: Path) -> None:
    frozen, results = _write(tmp_path)
    out = tmp_path / "report.json"
    code = agg.main(
        [
            "--frozen",
            str(frozen),
            "--results",
            str(results),
            "--out",
            str(out),
            "--iterations",
            "200",
        ]
    )
    assert code == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["with_skill"]["verdict"] == "accept"
    assert report["null_as_candidate"]["verdict"] == "no_transfer"
    assert report["trials_per_arm"] == {"baseline": 42, "null_control": 42, "with_skill": 42}


def test_main_exits_2_on_a_missing_file(tmp_path: Path) -> None:
    code = agg.main(
        [
            "--frozen",
            str(tmp_path / "none.json"),
            "--results",
            str(tmp_path / "none.jsonl"),
            "--out",
            str(tmp_path / "o.json"),
        ]
    )
    assert code == 2


@pytest.mark.parametrize("fault", ["missing", "error", "duplicate", "invalid-trial"])
def test_incomplete_or_ambiguous_arm_cannot_pass(tmp_path: Path, fault: str) -> None:
    frozen, results = _write(tmp_path)
    lines = results.read_text(encoding="utf-8").splitlines()
    if fault == "missing":
        lines.pop(0)
    elif fault == "duplicate":
        lines.append(lines[0])
    else:
        row = json.loads(lines[0])
        if fault == "error":
            row["error"] = "timeout"
        else:
            row["trial"] = False
        lines[0] = json.dumps(row)
    results.write_text("\n".join(lines), encoding="utf-8")
    out = tmp_path / "report.json"
    assert (
        agg.main(
            [
                "--frozen",
                str(frozen),
                "--results",
                str(results),
                "--out",
                str(out),
                "--iterations",
                "50",
            ]
        )
        == 2
    )
    assert not out.exists()


def test_file_match_alone_does_not_increase_strict_catches(tmp_path: Path) -> None:
    frozen, results = _write(tmp_path)
    lines = results.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        row = json.loads(line)
        if row["condition"] == "with_skill" and row["case_id"] not in ("C0", "C1"):
            lines[i] = line.replace("logic-error", "edge-case")
    results.write_text("\n".join(lines), encoding="utf-8")
    out = tmp_path / "report.json"
    assert (
        agg.main(
            [
                "--frozen",
                str(frozen),
                "--results",
                str(results),
                "--out",
                str(out),
                "--iterations",
                "50",
            ]
        )
        == 0
    )
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["with_skill"]["verdict"] == "no_transfer"
    assert report["file_hit"]["with_skill"]["delta"] == pytest.approx(0.6667)
    assert report["file_hit"]["with_skill"]["floor"] == pytest.approx(0.1667)


@pytest.mark.parametrize("fault", ["exposed", "reassigned", "duplicate", "edited"])
def test_rejects_compromised_holdout(tmp_path: Path, fault: str) -> None:
    frozen, results = _write(tmp_path)
    record = json.loads(frozen.read_text(encoding="utf-8"))
    if fault == "exposed":
        record["exposed"] = ["C0"]
    elif fault == "reassigned":
        record["splits"]["train"].append(record["splits"]["sel"].pop())
    elif fault == "duplicate":
        record["splits"]["sel"].append("C0")
    else:
        record["cases"][0]["expected_finding"]["defect_class"] = "edge-case"
    frozen.write_text(json.dumps(record), encoding="utf-8")
    out = tmp_path / "report.json"
    args = ["--frozen", str(frozen), "--results", str(results), "--out", str(out)]
    assert agg.main([*args, "--iterations", "50"]) == 2
    assert not out.exists()


@pytest.mark.parametrize(
    ("before", "after"),
    [([1, 1, 2, 3], [7, 7, 0, 0]), ([1, 5, 5, 5], [6, 0, 0, 3])],
)
def test_exact_one_case_delta_ties_the_floor(before: list[int], after: list[int]) -> None:
    ids = [f"C{i}" for i in range(11)]
    base = {c: hits / 7 for c, hits in zip(ids, before + [0] * 7, strict=True)}
    cand = {c: hits / 7 for c, hits in zip(ids, after + [0] * 7, strict=True)}
    result = agg.gate(base, base, cand, ids)
    assert abs(result["delta"]) == result["floor"]
    assert not result["flips"]
    assert result["verdict"] == "no_transfer"
