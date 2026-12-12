"""Tests for replay_split: vetted input, clusters, the split, frozen records, and leak checks."""

from __future__ import annotations

import copy
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
import replay_split as rs

SKILLOPT_SCRIPTS = Path(__file__).resolve().parents[3] / ".claude/skills/skillopt/scripts"


def _case(
    case_id: str, klass: str, day: int, intro: str | None = None, path: str = ""
) -> dict[str, Any]:
    return {
        "id": case_id,
        "introducer": {
            "sha": intro or case_id.lower().ljust(40, "0"),
            "subject": f"feat {case_id}",
        },
        "expected_finding": {
            "defect_class": klass,
            "defect_files": [path or f"src/{case_id}.py"],
            "fix_date": (date(2025, 1, 1) + timedelta(days=day)).isoformat(),
            "fix_sha": "f" * 39 + "1",
            "fix_subject": f"fix {case_id}",
            "defect_summary": f"defect in {case_id}",
        },
    }


def _corpus(sizes: dict[str, int]) -> list[dict[str, Any]]:
    cases, n = [], 0
    for klass, count in sizes.items():
        for _ in range(count):
            n += 1
            cases.append(_case(f"RP{n:02d}", klass, day=n * 20))
    return cases


# ---------------------------------------------------------------- ratio and identity


@pytest.mark.parametrize("value, text", [("1/3", "1/3"), ("0.5", "1/2"), (0.25, "1/4")])
def test_canonical_ratio(value: object, text: str) -> None:
    assert rs.canonical_ratio(value) == text


@pytest.mark.parametrize("value", ["0", "1", "x", "1/0", "-0.2"])
def test_canonical_ratio_rejects_out_of_range(value: str) -> None:
    with pytest.raises(rs.ConfigError):
        rs.canonical_ratio(value)


def test_split_fingerprint_matches_skillopt_for_a_decimal_ratio() -> None:
    sys.path.insert(0, str(SKILLOPT_SCRIPTS))
    try:
        import _skillopt_plugin_gate as gate
    finally:
        sys.path.remove(str(SKILLOPT_SCRIPTS))
    ids = ["b", "a", "c"]
    ours = rs.split_fingerprint(ids, seed="s", sel_ratio=rs.canonical_ratio("0.5"))
    assert ours == gate.split_fingerprint(ids, seed="s", sel_ratio="0.5")


@pytest.mark.parametrize(
    "count, mode",
    [
        (5, "not_run"),
        (6, "advisory_insufficient_corpus"),
        (19, "advisory_insufficient_corpus"),
        (20, "gated"),
    ],
)
def test_corpus_mode_boundaries(count: int, mode: str) -> None:
    assert rs.corpus_mode(count) == mode


# ---------------------------------------------------------------- vetted input


def _vetted(**overrides: object) -> dict[str, Any]:
    pair: dict[str, Any] = {
        "introducer": "a" * 40,
        "fix": "b" * 40,
        "defect_class": "logic-error",
        "defect_summary": "wrong",
        "defect_files": ["x.py"],
    }
    pair.update(overrides)
    return {"schema": rs.VETTED_SCHEMA, "selection": {"rule": "r"}, "pairs": [pair]}


def test_validate_vetted_assigns_ids() -> None:
    selection, pairs = rs.validate_vetted(_vetted())
    assert selection == {"rule": "r"} and pairs[0]["id"] == "RP01"


@pytest.mark.parametrize(
    "overrides",
    [
        {"id": "bad"},
        {"fix": "a" * 40},
        {"introducer": "short"},
        {"defect_class": "style"},
        {"defect_summary": " "},
        {"defect_files": []},
        {"defect_files": [""]},
    ],
)
def test_validate_vetted_rejects_bad_pairs(overrides: dict[str, Any]) -> None:
    with pytest.raises(rs.ConfigError):
        rs.validate_vetted(_vetted(**overrides))


@pytest.mark.parametrize(
    "raw",
    [
        [],
        {"schema": "x"},
        {"schema": rs.VETTED_SCHEMA, "selection": {}, "pairs": [{}]},
        {"schema": rs.VETTED_SCHEMA, "selection": {"rule": "r"}, "pairs": []},
        {"schema": rs.VETTED_SCHEMA, "selection": {"rule": "r"}, "pairs": ["x"]},
    ],
)
def test_validate_vetted_rejects_bad_shapes(raw: object) -> None:
    with pytest.raises(rs.ConfigError):
        rs.validate_vetted(raw)


def test_validate_vetted_rejects_duplicate_ids() -> None:
    raw = _vetted(id="RP01")
    raw["pairs"].append(dict(raw["pairs"][0]))
    with pytest.raises(rs.ConfigError, match="duplicate"):
        rs.validate_vetted(raw)


# ---------------------------------------------------------------- clusters and split


def test_cases_sharing_an_introducer_or_a_spot_cluster_together() -> None:
    cases = [
        _case("RP01", "logic-error", 1, intro="1" * 40),
        _case("RP02", "edge-case", 90, intro="1" * 40),
        _case("RP03", "logic-error", 200, path="src/same.py"),
        _case("RP04", "logic-error", 210, path="src/same.py"),
        _case("RP05", "logic-error", 260, path="src/same.py"),
    ]
    groups = [[c["id"] for c in g] for g in rs.clusters(cases)]
    assert groups == [["RP01", "RP02"], ["RP03", "RP04"], ["RP05"]]


def test_stratified_split_hits_the_target_and_keeps_train_in_each_class() -> None:
    cases = _corpus(
        {
            "logic-error": 9,
            "edge-case": 8,
            "test-defect": 5,
            "error-handling": 4,
            "security": 2,
            "concurrency": 2,
            "resource-handling": 1,
            "config-wiring": 1,
        }
    )
    sel = rs.split(cases, seed="s", ratio="1/3", strategy="stratified")
    assert len(sel) == 11
    for klass in ("logic-error", "edge-case", "test-defect", "error-handling"):
        members = {c["id"] for c in cases if c["expected_finding"]["defect_class"] == klass}
        assert members - sel, klass
    assert sel == rs.split(cases, seed="s", ratio="1/3", strategy="stratified")
    assert sel != rs.split(cases, seed="other", ratio="1/3", strategy="stratified")


def test_a_singleton_class_stays_in_train_unless_the_target_needs_it() -> None:
    cases = _corpus({"logic-error": 6, "resource-handling": 1})
    sel = rs.split(cases, seed="s", ratio="1/3", strategy="stratified")
    singleton = next(
        c["id"] for c in cases if c["expected_finding"]["defect_class"] != "logic-error"
    )
    assert singleton not in sel and len(sel) == 2


def test_a_cluster_never_straddles_the_split() -> None:
    cases = _corpus({"logic-error": 20})
    for c in cases[:4]:
        c["introducer"]["sha"] = "9" * 40
    sel = rs.split(cases, seed="s", ratio="1/3", strategy="stratified")
    group = {c["id"] for c in cases[:4]}
    assert group <= sel or not (group & sel)


def test_temporal_split_holds_out_the_newest_fixes() -> None:
    cases = _corpus({"logic-error": 9})
    sel = rs.split(cases, seed="s", ratio="1/3", strategy="temporal")
    assert sel == {"RP07", "RP08", "RP09"}


def test_split_rejects_an_unknown_strategy() -> None:
    with pytest.raises(rs.ConfigError):
        rs.split(_corpus({"logic-error": 3}), seed="s", ratio="1/3", strategy="random")


# ---------------------------------------------------------------- frozen records


def _record(count: int = 21) -> dict[str, Any]:
    record: dict[str, Any] = rs.frozen_record(
        _corpus({"logic-error": count}),
        {"rule": "r"},
        seed="s",
        ratio="1/3",
        strategy="stratified",
        head="h" * 40,
        frozen_at="2026-12-12T00:00:00Z",
    )
    return record


def test_train_view_strips_every_held_out_body() -> None:
    record = _record()
    view = rs.train_view(record)
    assert {c["id"] for c in view["cases"]} == set(record["splits"]["train"])
    assert view["splits"]["sel"] == record["splits"]["sel"]
    assert all(c["split"] == "train" for c in view["cases"])


def test_load_frozen_accepts_an_untouched_record() -> None:
    record = _record()
    assert rs.load_frozen(record, "f")["corpus_mode"] == "gated"


@pytest.mark.parametrize("tamper", ["case", "split", "seed", "exposed", "exposed_type", "schema"])
def test_load_frozen_refuses_edits_and_exposed_held_out_cases(tamper: str) -> None:
    record = copy.deepcopy(_record())
    sel_id = record["splits"]["sel"][0]
    if tamper == "case":
        record["cases"][0]["expected_finding"]["defect_class"] = "security"
    elif tamper == "split":
        record["splits"]["train"].append(sel_id)
    elif tamper == "seed":
        record["split_seed"] = "other"
    elif tamper == "exposed":
        record["exposed"] = [sel_id]
    elif tamper == "exposed_type":
        record["exposed"] = sel_id
    else:
        record["schema"] = "other/1"
    with pytest.raises(rs.ConfigError):
        rs.load_frozen(record, "f")


def test_an_exposed_train_case_is_allowed() -> None:
    record = _record()
    record["exposed"] = [record["splits"]["train"][0]]
    assert rs.load_frozen(record, "f")


# ---------------------------------------------------------------- prompts and leaks


def test_build_prompt_adds_the_skill_only_when_given() -> None:
    plain = rs.build_prompt({"subject": "feat x"}, "+a\n", "", "SYS")
    skilled = rs.build_prompt({"subject": "feat x"}, "+a\n", "RULE", "SYS")
    assert plain["system"] == "SYS" and "RULE" in skilled["system"]
    assert "FINDING: <path>:<line>" in plain["user"] and "feat x" in plain["user"]


def test_leak_reasons_cover_each_vector() -> None:
    case = _case("RP01", "logic-error", 1)
    case["expected_finding"]["fix_sha"] = "abcdef1234" + "0" * 30
    fix_patch = "+++ b/x.py\n+" + "return compute_the_right_value(argument, other_argument)\n"
    clean = rs.leak_reasons("nothing here", case, fix_patch, "")
    assert clean == []
    prompt = (
        "abcdef1 fix RP01 defect in RP01 return compute_the_right_value(argument, other_argument)"
    )
    reasons = rs.leak_reasons(prompt, case, fix_patch, "")
    assert {r.split(" ")[0] + " " + r.split(" ")[1] for r in reasons} == {
        "fix sha",
        "fix subject",
        "defect summary",
        "fix line",
    }


def test_a_fix_line_already_in_the_introducer_diff_is_not_a_leak() -> None:
    case = _case("RP01", "logic-error", 1)
    line = "value = something_long_enough_to_count_as_a_line_of_code()"
    assert rs.leak_reasons(line, case, f"+{line}\n", f"-{line}\n") == []
