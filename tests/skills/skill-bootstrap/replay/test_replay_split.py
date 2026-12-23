"""Tests for replay_split: vetted input, clusters, the split, frozen records, and leak checks."""

from __future__ import annotations

import copy
import hashlib
import json
import sys
from datetime import date, timedelta
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import replay_split as rs

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

from .replay_helpers import commit, git, new_repo, planted_history

if TYPE_CHECKING:
    from bootstrap_mine import Payload

SKILLOPT_SCRIPTS = Path(__file__).resolve().parents[4] / ".claude/skills/skillopt/scripts"


def _case(case_id: str, klass: str, day: int, intro: str | None = None, path: str = "") -> Payload:
    return {
        "id": case_id,
        "introducer": {
            "sha": intro or hashlib.sha256(case_id.encode()).hexdigest()[:40],
            "subject": f"feat {case_id}",
            "files_reviewed": [path or f"src/{case_id}.py"],
            "diff_sha256": "d" * 64,
        },
        "expected_finding": {
            "defect_class": klass,
            "defect_files": [path or f"src/{case_id}.py"],
            "fix_date": (date(2025, 1, 1) + timedelta(days=day)).isoformat(),
            "fix_sha": hashlib.sha256(f"fix-{case_id}".encode()).hexdigest()[:40],
            "fix_subject": f"fix {case_id}",
            "defect_summary": f"defect in {case_id}",
        },
    }


def _corpus(sizes: dict[str, int], *, cluster_size: int = 0) -> list[Payload]:
    cases, n = [], 0
    for klass, count in sizes.items():
        for _ in range(count):
            n += 1
            intro = "7" * 40 if n <= cluster_size else None
            cases.append(_case(f"RP{n:02d}", klass, day=n * 20, intro=intro))
    return cases


# ---------------------------------------------------------------- ratio and identity


@pytest.mark.parametrize(("value", "text"), [("1/3", "1/3"), ("0.5", "1/2"), (0.25, "1/4")])
def test_canonical_ratio(value: str | float, text: str) -> None:
    verify_equal(rs.canonical_ratio(value), text)


@pytest.mark.parametrize("value", ["0", "1", "x", "1/0", "-0.2"])
def test_canonical_ratio_rejects_out_of_range(value: str) -> None:
    with pytest.raises(rs.ConfigError):
        rs.canonical_ratio(value)


def test_split_fingerprint_matches_skillopt_for_a_decimal_ratio() -> None:
    sys.path.insert(0, str(SKILLOPT_SCRIPTS))
    try:
        gate = import_module("_skillopt_plugin_gate")
    finally:
        sys.path.remove(str(SKILLOPT_SCRIPTS))
    ids = ["b", "a", "c"]
    ours = rs.split_fingerprint(ids, seed="s", sel_ratio=rs.canonical_ratio("0.5"))
    verify_equal(ours, gate.split_fingerprint(ids, seed="s", sel_ratio="0.5"))


@pytest.mark.parametrize(
    ("count", "mode"),
    [
        (5, "not_run"),
        (6, "advisory_insufficient_corpus"),
        (19, "advisory_insufficient_corpus"),
        (20, "gated"),
    ],
)
def test_corpus_mode_boundaries(count: int, mode: str) -> None:
    verify_equal(rs.corpus_mode(count), mode)


# ---------------------------------------------------------------- vetted input


def _vetted(**overrides: str | list[str]) -> Payload:
    pair: Payload = {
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
    verify_equal(selection, {"rule": "r"})
    verify_equal(pairs[0]["id"], "RP01")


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
        {"defect_files": ["../path.py"]},
        {"defect_files": ["C:/ignored.py"]},
        {"defect_files": ["/outside"]},
        {"defect_files": ["some\x00path"]},
        {"defect_files": ["path\ninside.py"]},
    ],
)
def test_validate_vetted_rejects_bad_pairs(overrides: Payload) -> None:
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
def test_validate_vetted_rejects_bad_shapes(raw: Payload | list[Payload]) -> None:
    with pytest.raises(rs.ConfigError):
        rs.validate_vetted(raw)


def test_validate_vetted_rejects_duplicate_ids() -> None:
    raw = _vetted(id="RP01")
    raw["pairs"].append(dict(raw["pairs"][0]))
    with pytest.raises(rs.ConfigError, match="duplicate"):
        rs.validate_vetted(raw)


def test_cases_sharing_an_introducer_or_a_spot_cluster_together() -> None:
    cases = [
        _case("RP01", "logic-error", 1, intro="1" * 40),
        _case("RP02", "edge-case", 90, intro="1" * 40),
        _case("RP03", "logic-error", 200, path="src/same.py"),
        _case("RP04", "logic-error", 210, path="src/same.py"),
        _case("RP05", "logic-error", 260, path="src/same.py"),
    ]
    cases[2]["expected_finding"]["defect_files"].append("src/z.py")
    cases[3]["expected_finding"]["defect_files"].insert(0, "src/z.py")
    groups = [[c["id"] for c in g] for g in rs.clusters(cases)]
    verify_equal(groups, [["RP01", "RP02"], ["RP03", "RP04"], ["RP05"]])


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
    verify_equal(len(sel), 11)
    for klass in ("logic-error", "edge-case", "test-defect", "error-handling"):
        members = {c["id"] for c in cases if c["expected_finding"]["defect_class"] == klass}
        verify(members - sel, str(klass))
    verify_equal(sel, rs.split(cases, seed="s", ratio="1/3", strategy="stratified"))
    verify(sel != rs.split(cases, seed="other", ratio="1/3", strategy="stratified"))


def test_a_singleton_class_stays_in_train_unless_the_target_needs_it() -> None:
    cases = _corpus({"logic-error": 6, "resource-handling": 1})
    sel = rs.split(cases, seed="s", ratio="1/3", strategy="stratified")
    singleton = next(
        c["id"] for c in cases if c["expected_finding"]["defect_class"] != "logic-error"
    )
    verify(singleton not in sel)
    verify_equal(len(sel), 2)


def test_a_cluster_never_straddles_the_split() -> None:
    cases = _corpus({"logic-error": 20}, cluster_size=4)
    sel = rs.split(cases, seed="s", ratio="1/3", strategy="stratified")
    group = {c["id"] for c in cases[:4]}
    verify(group <= sel or not (group & sel))


def test_temporal_split_holds_out_the_newest_fixes() -> None:
    cases = _corpus({"logic-error": 9})
    sel = rs.split(cases, seed="s", ratio="1/3", strategy="temporal")
    verify_equal(sel, {"RP07", "RP08", "RP09"})


def test_split_rejects_an_unknown_strategy() -> None:
    with pytest.raises(rs.ConfigError):
        rs.split(_corpus({"logic-error": 3}), seed="s", ratio="1/3", strategy="random")


# ---------------------------------------------------------------- frozen records


def _record(count: int = 21) -> Payload:
    record: Payload = rs.frozen_record(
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
    verify_equal({c["id"] for c in view["cases"]}, set(record["splits"]["train"]))
    verify_equal(view["splits"]["sel"], record["splits"]["sel"])
    verify(all(c["split"] == "train" for c in view["cases"]))


@pytest.mark.parametrize("prefix", ["", "fixed\n", "fixed\t"])
def test_author_cannot_identify_an_adjacent_held_out_commit(prefix: str) -> None:
    record = _record(6)
    training = next(c for c in record["cases"] if c["split"] == "train")
    hidden = next(c for c in record["cases"] if c["split"] == "sel")
    parent = hidden["introducer"]["sha"]
    training["introducer"]["parent_sha"] = parent
    before = copy.deepcopy(record)
    view = rs.train_view(record)
    verify(parent not in json.dumps(view))
    verify_equal(record, before)
    short_sha = hidden["expected_finding"]["fix_sha"][:9]
    training["expected_finding"]["link_evidence"] = prefix + short_sha
    with pytest.raises(rs.ConfigError, match="held-out"):
        rs.train_view(record)


def test_load_frozen_accepts_an_untouched_record() -> None:
    record = _record()
    verify_equal(rs.load_frozen(record, "f")["corpus_mode"], "gated")


@pytest.mark.parametrize("tamper", ["case", "split", "seed", "exposed", "exposed_type", "schema"])
def test_load_frozen_refuses_edits_and_exposed_held_out_cases(tamper: str) -> None:
    record = copy.deepcopy(_record())
    sel_id = record["splits"]["sel"][0]
    if tamper == "case":
        first = record["cases"][0]
        first["expected_finding"]["defect_class"] = "security"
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
    verify(rs.load_frozen(record, "f"))


# ---------------------------------------------------------------- prompts and leaks


def test_build_prompt_adds_the_skill_only_when_given() -> None:
    plain = rs.build_prompt({"subject": "feat x"}, "+a\n", "", "SYS")
    skilled = rs.build_prompt({"subject": "feat x"}, "+a\n", "RULE", "SYS")
    verify_equal(plain["system"], "SYS")
    verify("RULE" in skilled["system"])
    verify("FINDING: <path>:<line>" in plain["user"])
    verify("feat x" in plain["user"])


def test_leak_reasons_cover_each_vector() -> None:
    case = _case("RP01", "logic-error", 1)
    case["expected_finding"]["fix_sha"] = "abcdef1234" + "0" * 30
    fix_patch = "+++ b/x.py\n+" + "return compute_the_right_value(argument, other_argument)\n"
    clean = rs.leak_reasons("nothing here", case, fix_patch, "")
    verify_equal(clean, [])
    prompt = (
        "abcdef1 fix RP01 defect in RP01 return compute_the_right_value(argument, other_argument)"
    )
    reasons = rs.leak_reasons(prompt, case, fix_patch, "")
    verify_equal(
        {r.split(" ")[0] + " " + r.split(" ")[1] for r in reasons},
        {
            "fix sha",
            "fix subject",
            "defect summary",
            "fix line",
        },
    )


def test_a_fix_line_already_in_the_introducer_diff_is_not_a_leak() -> None:
    case = _case("RP01", "logic-error", 1)
    line = "value = something_long_enough_to_count_as_a_line_of_code()"
    verify_equal(rs.leak_reasons(line, case, f"+{line}\n", f"-{line}\n"), [])
    quoted = rs.leak_reasons(line, case, f"+{line}\n", f"-{line}\n", guidance=line)
    verify_equal(quoted, [f"fix line {line!r}"])


@pytest.mark.parametrize(
    "line",
    [
        "++this.connectionManager.activeConnectionCount;",
        "++ b/denominator_with_a_very_long_valid_identifier;",
    ],
)
def test_fix_line_starting_with_increment_is_not_a_diff_header(line: str) -> None:
    case = _case("RP01", "logic-error", 1)
    header = "+++ b/very/long/path/to/connection/manager/source.ts"
    patch = f"{header}\n@@ -1 +1 @@\n+{line}\n"
    verify_equal(rs.leak_reasons(line, case, patch, ""), [f"fix line {line!r}"])
    verify_equal(rs.leak_reasons(header, case, patch, ""), [])


def test_validate_vetted_rejects_duplicate_pair_under_different_id() -> None:
    raw = _vetted(id="RP01")
    raw["pairs"].append({**raw["pairs"][0], "id": "RP02"})
    with pytest.raises(rs.ConfigError, match="duplicate"):
        rs.validate_vetted(raw)


def test_pairs_sharing_a_fix_or_reusing_one_as_introducer_move_together() -> None:
    cases = _corpus({"logic-error": 3})
    fix = cases[0]["expected_finding"]["fix_sha"]
    cases[1]["expected_finding"]["fix_sha"] = fix
    cases[2]["introducer"]["sha"] = fix
    verify_equal(rs.clusters(cases), [cases])


@pytest.mark.parametrize("field", ["corpus_mode", "split_strategy", "exposed", "splits"])
def test_load_frozen_rejects_invalid_metadata(field: str) -> None:
    record = _record()
    record[field] = [{}]
    with pytest.raises(rs.ConfigError):
        rs.load_frozen(record, "f")


@pytest.mark.parametrize("relabel", [False, True])
def test_load_frozen_refuses_reassignment_even_if_labels_and_digest_match(*, relabel: bool) -> None:
    record = _record()
    train, sel = record["splits"]["train"], record["splits"]["sel"]
    train[0], sel[0] = sel[0], train[0]
    train.sort()
    sel.sort()
    if relabel:
        for case in record["cases"]:
            case.update(split="train" if case["id"] in train else "sel")
        record["cases_sha256"] = rs.cases_digest(record["cases"])
    with pytest.raises(rs.ConfigError):
        rs.load_frozen(record, "f")


@pytest.mark.parametrize("fault", ["option_sha", "malformed", "path", "duplicate", "summary"])
def test_load_frozen_checks_case_structure_even_with_fresh_digest(fault: str) -> None:
    record = _record()
    first = record["cases"][0]
    if fault == "option_sha":
        first["introducer"]["sha"] = "--stat"
    elif fault == "malformed":
        record["cases"][0] = []
    elif fault == "path":
        first["introducer"]["files_reviewed"].append("../other")
    elif fault == "duplicate":
        record["cases"].append(first)
    else:
        first["expected_finding"]["defect_summary"] = []
    record["cases_sha256"] = rs.cases_digest(record["cases"])
    with pytest.raises(rs.ConfigError):
        rs.load_frozen(record, "f")


@pytest.mark.parametrize("size", [6, 20])
def test_one_indivisible_cluster_cannot_create_a_heldout_split(size: int) -> None:
    cases = _corpus({"logic-error": size}, cluster_size=size)
    with pytest.raises(rs.ConfigError):
        rs.frozen_record(
            cases,
            {"rule": "all"},
            seed="seed",
            ratio="1/3",
            strategy="stratified",
            head="9" * 40,
            frozen_at="2026-12-19T00:00:00Z",
        )


def test_freeze_checks_ancestry_for_vetted_pairs(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    pair = planted_history(repo, 1)[0]
    vetted = _vetted(
        id="RP01", introducer=pair["fix"], fix=pair["introducer"], defect_files=[pair["path"]]
    )
    with pytest.raises(rs.ConfigError, match="ancestor"):
        rs.enrich(repo, vetted["pairs"][0], include_docs=False, max_diff_chars=9999)


def test_hex_leaks_include_uppercase_prefixes() -> None:
    case = _case("RP01", "logic-error", 1)
    case["expected_finding"]["fix_sha"] = "abcdef1234" + "0" * 30
    verify(rs.leak_reasons("ABCDEF1", case, "", ""))
    verify(rs.leak_reasons("v1.2-3-gabcdef1234", case, "", ""))
    verify(rs.leak_reasons("g" + case["expected_finding"]["fix_sha"], case, "", ""))
    verify_equal(rs.leak_reasons("gabcdef", case, "", ""), [])


def test_default_holdout_requires_seven_cases_but_custom_ratio_is_supported() -> None:
    cases = _corpus({"logic-error": 20}, cluster_size=14)
    with pytest.raises(rs.ConfigError, match="at least 7"):
        rs.split(cases, seed="seed", ratio="1/3", strategy="temporal")
    verify_equal(len(rs.split(cases, seed="seed", ratio="1/4", strategy="temporal")), 5)


def test_freeze_rejects_an_introducer_merged_by_the_fix(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    git(repo, "checkout", "-q", "-b", "topic")
    intro = commit(repo, {"a.py": "A = 1\n"}, "feat: add")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "topic", "-m", "fix: merge topic")
    fix = git(repo, "rev-parse", "HEAD").strip()
    pair = _vetted(id="RP01", introducer=intro, fix=fix, defect_files=["a.py"])["pairs"][0]
    with pytest.raises(rs.ConfigError, match="first parent"):
        rs.enrich(repo, pair, include_docs=False, max_diff_chars=9999)


@pytest.mark.parametrize("blame", [{}, [{"file": "src/RP01.py", "lines": [True]}]])
def test_load_frozen_rejects_malformed_blame(blame: Payload | list[Payload]) -> None:
    record = _record()
    first = record["cases"][0]
    first["expected_finding"]["blame_lines"] = blame
    record["cases_sha256"] = rs.cases_digest(record["cases"])
    with pytest.raises(rs.ConfigError, match="blame"):
        rs.load_frozen(record, "f")


def test_freeze_respects_mining_globs_and_prefixes(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    intro = commit(repo, {"app.py": "bad", "gen/app.py": "copy", "a.generated.py": "copy"}, "intro")
    fix = commit(repo, {"app.py": "good"}, "fix")
    pair = _vetted(id="RP01", introducer=intro, fix=fix, defect_files=["app.py"])["pairs"][0]
    case = rs.enrich(
        repo, pair, include_docs=False, max_diff_chars=9999, excludes=("gen/", "*.generated.py")
    )
    verify_equal(case["introducer"]["files_reviewed"], ["app.py"])


@pytest.mark.parametrize("strategy", ["stratified", "temporal"])
def test_uneven_clusters_can_reach_seven_without_splitting(strategy: str) -> None:
    sizes = (6, 5, 4, 3, 2)
    groups = (str(i) * 40 for i, size in enumerate(sizes, 1) for _ in range(size))
    cases = [
        _case(f"RP{n:02d}", "logic-error", day=n * 20, intro=sha) for n, sha in enumerate(groups, 1)
    ]
    settings = rs.FreezeSettings(
        seed="replay-v1", ratio="1/3", strategy=strategy, head="a" * 40, frozen_at="2026-12-12"
    )
    frozen = rs.frozen_record(cases, {"rule": "r"}, **settings)
    selected = set(rs.load_frozen(frozen, "record")["splits"]["sel"])
    verify_equal(len(selected), 7)
    for unit in rs.clusters(cases):
        verify_equal(len({case["id"] in selected for case in unit}), 1)
