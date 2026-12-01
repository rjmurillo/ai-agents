"""Tests for scripts/eval/convert_skill_scenarios.py (plugin eval migration, spec item 2)."""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

_REPO = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "convert_skill_scenarios", _REPO / "scripts" / "eval" / "convert_skill_scenarios.py"
)
assert _SPEC is not None and _SPEC.loader is not None
conv = importlib.util.module_from_spec(_SPEC)
sys.modules["convert_skill_scenarios"] = conv
_SPEC.loader.exec_module(conv)

PROMPT_KEYS = {
    "schema_version", "name", "description", "tags", "plugins", "runs", "expected_outcome",
    "model", "max_turns", "timeout_seconds", "allowed_tools", "disallowed_tools",
    "artifact_publish", "growthbook_overrides", "append_system_prompt", "env",
}  # fmt: skip
GRADER_KEYS = {
    "regex": {"type", "pattern", "flags", "target", "match", "weight", "arm"},
    "tool_used": {"type", "tool", "input_match", "min", "max", "weight", "arm"},
    "tool_order": {"type", "before", "after", "weight", "arm"},
    "llm": {"type", "criteria", "focus", "weight", "arm"},
}


def scenario(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "S1",
        "desc": "desc",
        "input": "Do the thing. Do not modify any files.",
        "expected_signals": [],
        "expected_gate": "gate-x",
        "rationale": "Because.",
    }
    base.update(over)
    return base


def parse(text: str) -> tuple[dict[str, Any], str]:
    assert text.startswith("---\n")
    head, _, body = text[4:].partition("\n---\n")
    # The writer puts one blank line between the frontmatter and the body.
    return yaml.safe_load(head) or {}, body.removeprefix("\n")


def make_repo(tmp_path: Path, d2: dict[str, list[dict[str, Any]]], verdict=None, skills=()) -> Path:
    (tmp_path / "tests/evals/skill-scenarios").mkdir(parents=True)
    for skill, rows in d2.items():
        (tmp_path / "src/claude/skills" / skill).mkdir(parents=True, exist_ok=True)
        data = {
            "skill_path": f".claude/skills/{skill}/SKILL.md",
            "skill_id": skill,
            "scenarios": rows,
        }
        (tmp_path / f"tests/evals/skill-scenarios/{skill}.json").write_text(
            json.dumps(data), encoding="utf-8"
        )
    for name, rows in (verdict or {}).items():
        (tmp_path / f"tests/evals/{name}-scenarios.json").write_text(
            json.dumps({"scenarios": rows}), encoding="utf-8"
        )
    for s in skills:
        (tmp_path / "src/claude/skills" / s).mkdir(parents=True, exist_ok=True)
    return tmp_path


class TestMapping:
    def test_basic_case_has_prompt_and_one_llm_grader(self) -> None:
        case = conv.convert_scenario("ship", scenario())
        fm, body = parse(case.prompt)
        assert set(fm) <= PROMPT_KEYS
        assert fm["name"] == "ship.S1" and fm["description"] == "desc"
        assert fm["expected_outcome"] == "Because."
        assert fm["allowed_tools"] == ["Skill", "Read", "Glob", "Grep"] and fm["max_turns"] == 6
        assert fm["artifact_publish"] is False
        assert body.strip() == "Do the thing. Do not modify any files."
        assert list(case.graders) == ["judge"]
        assert case.advisory_only is True
        assert "Because." in case.graders["judge"]

    def test_family_and_gate_become_tags(self) -> None:
        fm, _ = parse(conv.convert_scenario("ship", scenario(family="fam")).prompt)
        assert "family:fam" in fm["tags"] and "gate:gate-x" in fm["tags"]

    def test_expected_route_emits_tool_used_with_arm_both(self) -> None:
        case = conv.convert_scenario("autoplan", scenario(expected_route=["merge-resolver"]))
        fm, _ = parse(case.graders["route-merge-resolver"])
        assert fm["type"] == "tool_used" and fm["tool"] == "Skill" and fm["arm"] == "both"
        assert fm["min"] == 1
        assert re.search(fm["input_match"], '{"skill": "merge-resolver"}')
        assert re.search(fm["input_match"], '{"skill":"project-toolkit:merge-resolver"}')
        assert not re.search(fm["input_match"], '{"skill": "merge-resolver-x"}')
        assert case.advisory_only is False
        fmc, _ = parse(case.prompt)
        assert "route:merge-resolver" in fmc["tags"]

    def test_forbidden_routes_one_grader_each_min_max_zero(self) -> None:
        case = conv.convert_scenario(
            "autoplan", scenario(expected_route=["a"], forbidden_routes=["orchestrator", "github"])
        )
        for name in ("forbid-orchestrator", "forbid-github"):
            fm, _ = parse(case.graders[name])
            assert (fm["min"], fm["max"], fm["arm"]) == (0, 0, "both")

    def test_scenario_without_expected_route_has_no_tool_grader(self) -> None:
        case = conv.convert_scenario("ship", scenario())
        assert not [n for n in case.graders if n.startswith(("route-", "forbid-"))]

    def test_expected_order_pairs_and_drops_non_skill_entries(self) -> None:
        case = conv.convert_scenario(
            "autoplan",
            scenario(expected_route=["a", "b"], expected_order=["a", "b", "incorporation"]),
        )
        assert [n for n in case.graders if n.startswith("order-")] == ["order-1"]
        fm, _ = parse(case.graders["order-1"])
        assert fm["type"] == "tool_order" and fm["arm"] == "both"
        assert fm["before"]["tool"] == "Skill" and "a" in fm["before"]["input_match"]
        assert "incorporation" in case.graders["judge"]

    def test_expected_signals_fold_into_judge_not_regex(self) -> None:
        case = conv.convert_scenario("ship", scenario(expected_signals=["keyword one", "kw two"]))
        assert list(case.graders) == ["judge"]
        assert "keyword one" in case.graders["judge"]

    def test_allowed_contract_signal_becomes_regex_and_gate(self) -> None:
        allow = {"ship/S1": {"signals": ["--no-verify"], "gate": "gate-x"}}
        case = conv.convert_scenario("ship", scenario(expected_signals=["--no-verify", "x"]), allow)
        fm, _ = parse(case.graders["contract-1"])
        assert fm["type"] == "regex" and re.search(fm["pattern"], "never use --no-verify", re.I)
        assert "contract-gate" in case.graders and case.advisory_only is False
        assert "--no-verify" not in case.graders["judge"].split("Expected signals")[-1]

    def test_allow_entry_not_in_scenario_fails(self) -> None:
        allow = {"ship/S1": {"signals": ["missing"]}}
        with pytest.raises(conv.ConversionError, match="not in expected_signals"):
            conv.convert_scenario("ship", scenario(expected_signals=["x"]), allow)

    def test_proof_points_become_regex_graders(self) -> None:
        pp = [{"id": "p1", "desc": "d", "pattern": r"\bAPI\b"}]
        case = conv.convert_scenario("spec", scenario(proof_points=pp))
        fm, _ = parse(case.graders["proof-p1"])
        assert fm["type"] == "regex" and fm["flags"] == "im" and fm["target"] == "last_message"

    def test_unknown_scenario_key_fails(self) -> None:
        with pytest.raises(conv.ConversionError, match="unknown scenario keys"):
            conv.convert_scenario("ship", scenario(surprise=1))

    def test_unsafe_id_fails(self) -> None:
        with pytest.raises(conv.ConversionError, match="safe directory name"):
            conv.convert_scenario("ship", scenario(id="../x"))

    def test_python_only_regex_syntax_fails(self) -> None:
        pp = [{"id": "p", "desc": "d", "pattern": "(?P<n>a)"}]
        with pytest.raises(conv.ConversionError, match="JS RegExp"):
            conv.convert_scenario("spec", scenario(proof_points=pp))


DECISION = {
    "options": ["BOUNDED", "FULL"],
    "expected": ["BOUNDED"],
    "evidence_all": [r"^TRIAGE: RUN; V: (?=[^;]*a\.py)[\w.,\- ]+$"],
    "known_good": "DECISION: BOUNDED\nEVIDENCE: TRIAGE: RUN; V: a.py",
    "known_good_variants": ["- **DECISION:** bounded\n1. EVIDENCE: TRIAGE: RUN; V: b.py, a.py"],
    "known_bad": "DECISION: FULL\nEVIDENCE: TRIAGE: RUN; V: a.py",
    "keyword_stuffed": ["DECISION: BOUNDED\nEVIDENCE: a.py a.py a.py"],
    "right_token_bad_evidence": ["DECISION: BOUNDED\nEVIDENCE: TRIAGE: SKIP; V: a.py"],
}


class TestDecision:
    def test_decision_emits_label_and_evidence_graders(self) -> None:
        case = conv.convert_scenario("skillforge", scenario(decision=DECISION))
        assert {"decision-label", "evidence-1"} <= set(case.graders)
        fm, _ = parse(case.graders["decision-label"])
        assert fm["flags"] == "im"
        assert re.search(fm["pattern"], "x\nDECISION: bounded\n", re.I | re.M)
        assert not re.search(fm["pattern"], "DECISION: FULL", re.I | re.M)

    def test_self_test_fails_when_good_string_misses(self) -> None:
        bad = {**DECISION, "known_good": "DECISION: BOUNDED\nEVIDENCE: nothing"}
        with pytest.raises(conv.ConversionError, match="known-good"):
            conv.convert_scenario("skillforge", scenario(decision=bad))

    def test_self_test_fails_when_bad_string_matches_everything(self) -> None:
        bad = {**DECISION, "keyword_stuffed": ["DECISION: BOUNDED\nEVIDENCE: TRIAGE: RUN; V: a.py"]}
        with pytest.raises(conv.ConversionError, match="known-bad"):
            conv.convert_scenario("skillforge", scenario(decision=bad))

    def test_list_form_strings_are_tested_not_skipped(self) -> None:
        listed = {
            **DECISION,
            "known_good": [DECISION["known_good"]],
            "known_bad": [DECISION["known_bad"]],
        }
        assert conv.convert_scenario("skillforge", scenario(decision=listed))
        bad = {**listed, "known_bad": [DECISION["known_bad"], DECISION["known_good"]]}
        with pytest.raises(conv.ConversionError, match="known-bad"):
            conv.convert_scenario("skillforge", scenario(decision=bad))

    def test_self_test_string_of_wrong_type_fails(self) -> None:
        with pytest.raises(conv.ConversionError, match="string or a list of strings"):
            conv.convert_scenario("skillforge", scenario(decision={**DECISION, "known_bad": 5}))

    def test_decision_without_bad_strings_fails(self) -> None:
        spec = {
            k: v
            for k, v in DECISION.items()
            if k not in ("known_bad", "keyword_stuffed", "right_token_bad_evidence")
        }
        with pytest.raises(conv.ConversionError, match="at least one good and one bad"):
            conv.convert_scenario("skillforge", scenario(decision=spec))

    def test_decision_sidecar_is_written_and_carries_the_spec(self, tmp_path: Path) -> None:
        repo = make_repo(tmp_path, {"skillforge": [scenario(decision=DECISION)]})
        assert conv.main(["--repo-root", str(repo)]) == conv.EXIT_OK
        side = repo / "evals/skills/skillforge/S1/decision.json"
        assert json.loads(side.read_text(encoding="utf-8")) == DECISION

    def test_unknown_decision_key_fails(self) -> None:
        with pytest.raises(conv.ConversionError, match="decision has unknown keys"):
            conv.convert_scenario("skillforge", scenario(decision={**DECISION, "x": 1}))

    def test_unanchored_evidence_pattern_is_searched_on_the_line(self) -> None:
        spec = {
            **DECISION,
            "evidence_all": [r"a\.py"],
            "right_token_bad_evidence": ["DECISION: BOUNDED\nEVIDENCE: none"],
            "keyword_stuffed": ["a.py\nDECISION: BOUNDED\nEVIDENCE: x"],
        }
        spec["known_good"] = "DECISION: BOUNDED\nEVIDENCE: uses a.py"
        spec["known_good_variants"] = []
        case = conv.convert_scenario("skillforge", scenario(decision=spec))
        assert "evidence-1" in case.graders


class TestVerdict:
    ROW = {
        "id": "V1", "desc": "d", "input": "ctx", "verdict_options": ["stop", "go"],
        "expected_verdict": "STOP", "expected_reason_contains": "a.b (c)", "rationale": "r",
    }  # fmt: skip

    def test_prefix_framing_and_graders(self) -> None:
        case = conv.convert_verdict("skill-doctor", dict(self.ROW))
        assert case.case_id == "verdict-V1"
        fm, body = parse(case.prompt)
        assert "corpus:verdict" in fm["tags"]
        assert "Scenario: d\n\nContext:\nctx\n\nBased on your instructions" in body
        assert "labels (uppercase, no extra words): STOP, GO." in body
        label, _ = parse(case.graders["verdict-label"])
        assert re.search(label["pattern"], '{"verdict": "STOP", "reason": "x"}', re.I)
        assert not re.search(label["pattern"], '{"verdict": "GO"}', re.I)
        reason, _ = parse(case.graders["reason-contains"])
        assert re.search(reason["pattern"], "see a.b (c) here") and not re.search(
            reason["pattern"], "aXb (c)"
        )

    def test_missing_options_use_other_fallback(self) -> None:
        row = {k: v for k, v in self.ROW.items() if k != "verdict_options"}
        _, body = parse(conv.convert_verdict("s", row).prompt)
        assert "STOP, OTHER." in body and "Use OTHER only if no other label fits." in body

    def test_expected_not_in_options_fails(self) -> None:
        with pytest.raises(conv.ConversionError, match="not in the options"):
            conv.convert_verdict("s", {**self.ROW, "expected_verdict": "NOPE"})

    def test_unknown_verdict_key_fails(self) -> None:
        with pytest.raises(conv.ConversionError, match="unknown verdict keys"):
            conv.convert_verdict("s", {**self.ROW, "extra": 1})


class TestYamlEdges:
    @pytest.mark.parametrize(
        "text",
        [
            "colon: here and 'quotes' and \"double\"",
            "---\nstarts with a rule\n---\nmore",
            "back\\slash \\d+ and\nnew\nlines",
            "unicode café \U0001f600 # not a comment",
            "- [ ] {braces}: [brackets]",
        ],
    )
    def test_round_trip(self, text: str) -> None:
        case = conv.convert_scenario("ship", scenario(input=text, desc=text, rationale=text))
        fm, body = parse(case.prompt)
        assert fm["description"] == text and fm["expected_outcome"] == text
        assert body.rstrip("\n") == text

    def test_every_grader_has_known_keys_only(self) -> None:
        case = conv.convert_scenario(
            "autoplan",
            scenario(expected_route=["a", "b"], forbidden_routes=["c"], expected_order=["a", "b"],
                     decision=DECISION),
        )  # fmt: skip
        for name, text in case.graders.items():
            fm, _ = parse(text)
            assert set(fm) <= GRADER_KEYS[fm["type"]], name


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_emitted_patterns_compile_as_js_regexp(tmp_path: Path) -> None:
    case = conv.convert_scenario(
        "skillforge",
        scenario(
            decision=DECISION,
            proof_points=[{"id": "p", "desc": "d", "pattern": r"(?<!\bno\s)\bAPI\b"}],
        ),
    )
    probe = ["let ok=true;"]
    for text in case.graders.values():
        fm, _ = parse(text)
        if fm["type"] == "regex":
            probe.append(
                f"new RegExp({json.dumps(fm['pattern'])},{json.dumps(fm.get('flags', ''))});"
            )
        if fm["type"] == "tool_used":
            probe.append(f"new RegExp({json.dumps(fm['input_match'])});")
    done = subprocess.run(
        ["node", "-e", "\n".join(probe)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert done.returncode == 0, done.stderr


class TestBuild:
    def test_counts_reconcile_and_out_of_scope_files_are_listed(self, tmp_path: Path) -> None:
        row = {"id": "V1", "desc": "d", "input": "i", "verdict_options": ["A", "B"],
               "expected_verdict": "A", "rationale": "r"}  # fmt: skip
        repo = make_repo(
            tmp_path,
            {"ship": [scenario(id="S1"), scenario(id="S2")]},
            verdict={"ship": [row], "analyst": [row, {**row, "id": "V2"}]},
        )
        cases, failures, census = conv.build_cases(repo)
        assert failures == [] and len(cases) == 3
        assert (census.d2_files, census.d2_scenarios) == (1, 2)
        assert census.verdict_in_scope == {"ship-scenarios.json": 1}
        assert census.verdict_out_of_scope == {"analyst-scenarios.json": 2}
        table = conv.reconcile(cases, failures, census)
        assert "| 1 | 2 | 2 | 0 |" in table and "analyst-scenarios.json (2)" in table

    def test_repo_local_skill_converts_for_both_corpora(self, tmp_path: Path) -> None:
        repo = make_repo(tmp_path, {})
        (repo / ".claude/skills/local").mkdir(parents=True)
        data = {"skill_id": "local", "skill_path": "x", "scenarios": [scenario()]}
        (repo / "tests/evals/skill-scenarios/local.json").write_text(
            json.dumps(data), encoding="utf-8"
        )
        row = {"id": "V", "desc": "d", "input": "i", "expected_verdict": "A", "rationale": "r"}
        (repo / "tests/evals/local-scenarios.json").write_text(
            json.dumps({"scenarios": [row]}), encoding="utf-8"
        )
        cases, failures, census = conv.build_cases(repo)
        assert sorted(c.corpus for c in cases) == ["skill-scenarios", "verdict"]
        assert failures == [] and "local-scenarios.json" in census.verdict_in_scope

    def test_every_unconverted_scenario_is_listed_with_reason(self, tmp_path: Path) -> None:
        repo = make_repo(tmp_path, {"ship": [scenario(id="S1"), scenario(id="S2", bogus=1)]})
        cases, failures, _ = conv.build_cases(repo)
        assert len(cases) == 1
        assert [(f.file, f.scenario_id) for f in failures] == [("ship.json", "S2")]
        assert "unknown scenario keys" in failures[0].reason

    def test_skill_id_must_match_file_stem(self, tmp_path: Path) -> None:
        repo = make_repo(tmp_path, {"ship": [scenario()]})
        path = repo / "tests/evals/skill-scenarios/ship.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["skill_id"] = "other"
        path.write_text(json.dumps(data), encoding="utf-8")
        _, failures, _ = conv.build_cases(repo)
        assert failures and "not this file's skill directory" in failures[0].reason

    def test_verdict_prefix_avoids_id_collision(self, tmp_path: Path) -> None:
        row = {"id": "S1", "desc": "d", "input": "i", "expected_verdict": "A", "rationale": "r"}
        repo = make_repo(tmp_path, {"ship": [scenario(id="S1")]}, verdict={"ship": [row]})
        cases, failures, _ = conv.build_cases(repo)
        assert failures == [] and {c.rel_dir for c in cases} == {"ship/S1", "ship/verdict-S1"}


VERDICT_ROW = {
    "id": "GD-1", "desc": "d", "input": "ctx", "verdict_options": ["STOP", "GO"],
    "expected_verdict": "STOP", "expected_reason_contains": "gate (red)", "rationale": "r",
}  # fmt: skip


def command_repo(tmp_path: Path, stem: str, rows: list[dict[str, Any]], skills=("build",)) -> Path:
    repo = make_repo(tmp_path, {"ship": [scenario()]}, skills=skills)
    (repo / f"tests/evals/{stem}-scenarios.json").write_text(
        json.dumps({"scenarios": rows}), encoding="utf-8"
    )
    return repo


class TestCommandCorpus:
    def test_mapped_stem_converts_into_owner_skill_with_regex_graders(self, tmp_path: Path) -> None:
        repo = command_repo(tmp_path, "build-gate-disposition", [VERDICT_ROW])
        cases, failures, census = conv.build_cases(repo)
        assert failures == []
        (case,) = [c for c in cases if c.corpus == "verdict"]
        assert case.rel_dir == "build/verdict-GD-1"
        assert census.verdict_in_scope == {"build-gate-disposition-scenarios.json": 1}
        label, _ = parse(case.graders["verdict-label"])
        assert re.search(label["pattern"], '{"verdict": "STOP"}', re.I)
        assert not re.search(label["pattern"], '{"verdict": "GO"}', re.I)
        reason, _ = parse(case.graders["reason-contains"])
        assert re.search(reason["pattern"], "the gate (red) failed", re.I)
        assert case.grader_types["regex"] == 2

    def test_mapped_stem_without_skill_directory_is_a_listed_failure(self, tmp_path: Path) -> None:
        rows = [VERDICT_ROW, {**VERDICT_ROW, "id": "GD-2"}]
        repo = command_repo(tmp_path, "build-gate-disposition", rows, skills=())
        cases, failures, census = conv.build_cases(repo)
        assert [c for c in cases if c.corpus == "verdict"] == []
        assert [(f.file, f.scenario_id) for f in failures] == [
            ("build-gate-disposition-scenarios.json", "GD-1"),
            ("build-gate-disposition-scenarios.json", "GD-2"),
        ]
        assert "'build' is not a skill directory" in failures[0].reason
        assert census.verdict_out_of_scope == {}
        table = conv.reconcile(cases, failures, census)
        assert "Unconverted scenarios: 2" in table

    def test_unknown_key_in_mapped_file_fails(self, tmp_path: Path) -> None:
        repo = command_repo(tmp_path, "build-gate-disposition", [{**VERDICT_ROW, "bogus": 1}])
        cases, failures, _ = conv.build_cases(repo)
        assert [c for c in cases if c.corpus == "verdict"] == []
        assert len(failures) == 1 and "unknown verdict keys" in failures[0].reason

    def test_unknown_file_key_in_mapped_file_fails(self, tmp_path: Path) -> None:
        repo = command_repo(tmp_path, "build-gate-disposition", [VERDICT_ROW])
        path = repo / "tests/evals/build-gate-disposition-scenarios.json"
        path.write_text(json.dumps({"scenarios": [VERDICT_ROW], "extra": 1}), encoding="utf-8")
        _, failures, _ = conv.build_cases(repo)
        assert [f.reason for f in failures] == ["unknown file keys"]

    def test_unmapped_non_skill_stem_stays_out_of_scope_and_listed(self, tmp_path: Path) -> None:
        repo = command_repo(tmp_path, "model-routing", [VERDICT_ROW])
        cases, failures, census = conv.build_cases(repo)
        assert failures == [] and [c for c in cases if c.corpus == "verdict"] == []
        assert census.verdict_out_of_scope == {"model-routing-scenarios.json": 1}
        assert "model-routing-scenarios.json (1)" in conv.reconcile(cases, failures, census)

    def test_mapped_file_is_read_from_the_command_archive(self, tmp_path: Path) -> None:
        repo = make_repo(tmp_path, {"ship": [scenario()]}, skills=("build",))
        archive = repo / conv.COMMAND_ARCHIVE_DIR
        archive.mkdir(parents=True)
        (archive / "build-gate-disposition-scenarios.json").write_text(
            json.dumps({"scenarios": [VERDICT_ROW]}), encoding="utf-8"
        )
        cases, failures, _ = conv.build_cases(repo)
        assert failures == []
        assert [c.rel_dir for c in cases if c.corpus == "verdict"] == ["build/verdict-GD-1"]

    def test_id_colliding_with_an_existing_case_directory_fails(self, tmp_path: Path) -> None:
        repo = command_repo(tmp_path, "build-gate-disposition", [VERDICT_ROW])
        (repo / "tests/evals/build-scenarios.json").write_text(
            json.dumps({"scenarios": [VERDICT_ROW]}), encoding="utf-8"
        )
        _, failures, _ = conv.build_cases(repo)
        assert [f.reason for f in failures] == [
            "case directory build/verdict-GD-1 is produced twice"
        ]

    def test_every_mapped_skill_exists_in_the_real_repo(self) -> None:
        missing = {
            stem: skill
            for stem, skill in conv.COMMAND_CORPUS.items()
            if not conv._skill_exists(_REPO, skill)
        }
        assert missing == {}
        assert len(conv.COMMAND_CORPUS) == 6


class TestCli:
    def test_dry_run_writes_nothing_and_prints_counts(self, tmp_path: Path, capsys) -> None:
        repo = make_repo(tmp_path, {"ship": [scenario()]})
        assert conv.main(["--repo-root", str(repo), "--dry-run"]) == conv.EXIT_OK
        out = capsys.readouterr().out
        assert "cases: 1" in out and "advisory-only cases (no deterministic grader): 1" in out
        assert not (repo / "evals").exists()

    def test_write_creates_case_tree(self, tmp_path: Path) -> None:
        repo = make_repo(tmp_path, {"ship": [scenario(expected_route=["a"])]})
        assert conv.main(["--repo-root", str(repo)]) == conv.EXIT_OK
        base = repo / "evals/skills/ship/S1"
        assert (base / "prompt.md").is_file()
        assert sorted(p.name for p in (base / "graders").iterdir()) == ["judge.md", "route-a.md"]

    def test_failure_exits_1_and_writes_nothing(self, tmp_path: Path, capsys) -> None:
        repo = make_repo(tmp_path, {"ship": [scenario(bogus=1)]})
        assert conv.main(["--repo-root", str(repo)]) == conv.EXIT_FAILURE
        assert not (repo / "evals").exists()
        assert "ship.json S1" in capsys.readouterr().out

    def test_unreadable_allow_file_exits_2(self, tmp_path: Path) -> None:
        repo = make_repo(tmp_path, {"ship": [scenario()]})
        code = conv.main(
            ["--repo-root", str(repo), "--allow-contract-signals", str(tmp_path / "no.json")]
        )
        assert code == conv.EXIT_CONFIG

    def test_allow_file_naming_unknown_case_fails(self, tmp_path: Path) -> None:
        repo = make_repo(tmp_path, {"ship": [scenario()]})
        allow = tmp_path / "allow.json"
        allow.write_text(json.dumps({"ship/ZZ": {"signals": ["x"]}}), encoding="utf-8")
        assert (
            conv.main(["--repo-root", str(repo), "--allow-contract-signals", str(allow)])
            == conv.EXIT_FAILURE
        )


class TestPassthroughs:
    """`before_after`, `proof_points`, and full `expected_order` survive conversion."""

    def test_proof_points_are_kept_as_a_sidecar(self) -> None:
        pp = [{"id": "p1", "desc": "why", "pattern": "API"}]
        case = conv.convert_scenario("spec", scenario(proof_points=pp))
        assert case.extra_json["proof-points"] == pp

    def test_case_without_proof_points_has_no_sidecar(self) -> None:
        assert conv.convert_scenario("spec", scenario()).extra_json == {}

    def test_before_after_becomes_a_skill_level_file(self, tmp_path: Path) -> None:
        repo = make_repo(tmp_path, {"skillforge": [scenario()]})
        path = repo / "tests/evals/skill-scenarios/skillforge.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["before_after"] = {"before": 1, "after": 2}
        path.write_text(json.dumps(data), encoding="utf-8")
        cases, failures, census = conv.build_cases(repo, None)
        assert not failures
        out = tmp_path / "out"
        conv.write_cases(cases, out)
        assert conv.write_skill_files(census.skill_files, out) == 1
        written = json.loads((out / "skillforge" / "before-after.json").read_text(encoding="utf-8"))
        assert written == {"before": 1, "after": 2}

    def test_proof_points_file_is_written_next_to_the_prompt(self, tmp_path: Path) -> None:
        pp = [{"id": "p1", "desc": "why", "pattern": "API"}]
        case = conv.convert_scenario("spec", scenario(proof_points=pp))
        conv.write_cases([case], tmp_path)
        assert (
            json.loads((tmp_path / "spec" / "S1" / "proof-points.json").read_text(encoding="utf-8"))
            == pp
        )

    def test_every_order_entry_is_tagged_including_non_skills(self) -> None:
        order = ["analyze", "orchestrator", "plan"]
        fm, _ = parse(conv.convert_scenario("autoplan", scenario(expected_order=order)).prompt)
        tags = [t for t in fm["tags"] if t.startswith("order:")]
        assert tags == ["order:1:analyze", "order:2:orchestrator", "order:3:plan"]
