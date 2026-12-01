"""Unit tests for scripts/eval/eval-prompt-change.py rubric and validation.

Targets the controlled-vocabulary verdict matching introduced for issue #1755:
- check_scenario_pass: exact match on canonical verdict + reason substring
- _verdict_options: defaults to [expected, OTHER]; honors explicit verdict_options
- load_scenarios: validates verdict_options shape and consistency
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from tests.agent_cases import list_agents, load_agent_cases

REPO_ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO_ROOT / "scripts" / "eval"
# Issue #1755: a case offers at least this many verdict labels.
MIN_AGENT_VERDICT_OPTIONS = 2

# eval-prompt-change.py imports sibling modules (_anthropic_api, _eval_common)
# via plain `from X import Y` statements, so EVAL_DIR must be on sys.path
# while the module is loaded. Scope the mutation to the load itself and
# remove it afterward so the test file does not change import resolution
# for any other test module in the run.
_path_added = str(EVAL_DIR) not in sys.path
if _path_added:
    sys.path.insert(0, str(EVAL_DIR))
try:
    _spec = importlib.util.spec_from_file_location(
        "eval_prompt_change", EVAL_DIR / "eval-prompt-change.py"
    )
    assert _spec and _spec.loader
    eval_mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(eval_mod)

    _suite_spec = importlib.util.spec_from_file_location("eval_suite", EVAL_DIR / "eval-suite.py")
    assert _suite_spec and _suite_spec.loader
    eval_suite_mod = importlib.util.module_from_spec(_suite_spec)
    _suite_spec.loader.exec_module(eval_suite_mod)
finally:
    if _path_added and str(EVAL_DIR) in sys.path:
        sys.path.remove(str(EVAL_DIR))


def _capturing_subprocess_calls(path: Path) -> list[ast.Call]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls: list[ast.Call] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (
            isinstance(func, ast.Attribute)
            and func.attr == "run"
            and isinstance(func.value, ast.Name)
            and func.value.id == "subprocess"
        ):
            continue
        keywords = {kw.arg: kw.value for kw in node.keywords if kw.arg is not None}
        capture_output = keywords.get("capture_output")
        if isinstance(capture_output, ast.Constant) and capture_output.value is True:
            calls.append(node)
    return calls


def test_eval_subprocess_readers_pin_utf8_decoding():
    for filename in (
        "eval-prompt-change.py",
        "eval-reviewer-asymmetry.py",
        "eval-suite.py",
    ):
        calls = _capturing_subprocess_calls(EVAL_DIR / filename)
        assert calls, f"{filename} has no captured subprocess readers"
        for call in calls:
            keywords = {kw.arg: kw.value for kw in call.keywords if kw.arg is not None}
            encoding = keywords.get("encoding")
            errors = keywords.get("errors")
            assert isinstance(encoding, ast.Constant)
            assert encoding.value == "utf-8"
            assert isinstance(errors, ast.Constant)
            assert errors.value == "replace"


# ---------------------------------------------------------------------------
# check_scenario_pass
# ---------------------------------------------------------------------------


class TestCheckScenarioPass:
    def test_exact_verdict_match_passes(self):
        result = {"verdict": "ROUTE", "reason": "delegate to analyst"}
        scenario = {"expected_verdict": "ROUTE"}
        assert eval_mod.check_scenario_pass(result, scenario) is True

    def test_case_insensitive_verdict_match(self):
        result = {"verdict": "route", "reason": "x"}
        scenario = {"expected_verdict": "ROUTE"}
        assert eval_mod.check_scenario_pass(result, scenario) is True

    def test_mismatched_verdict_fails(self):
        result = {"verdict": "EXECUTE", "reason": "x"}
        scenario = {"expected_verdict": "ROUTE"}
        assert eval_mod.check_scenario_pass(result, scenario) is False

    def test_reason_contains_present_passes(self):
        result = {"verdict": "ROUTE", "reason": "delegate to analyst"}
        scenario = {
            "expected_verdict": "ROUTE",
            "expected_reason_contains": "analyst",
        }
        assert eval_mod.check_scenario_pass(result, scenario) is True

    def test_reason_contains_missing_does_not_fail_the_verdict(self):
        # Issue #5601: reason wording is a signal, never a gate.
        result = {"verdict": "ROUTE", "reason": "fix it now"}
        scenario = {
            "expected_verdict": "ROUTE",
            "expected_reason_contains": "analyst",
        }
        assert eval_mod.check_scenario_pass(result, scenario) is True

    def test_reason_contains_case_insensitive(self):
        result = {"verdict": "IDENTIFY", "reason": "Detected CWE-22 issue"}
        scenario = {
            "expected_verdict": "IDENTIFY",
            "expected_reason_contains": "cwe-22",
        }
        assert eval_mod.check_scenario_pass(result, scenario) is True

    def test_empty_reason_contains_field_ignored(self):
        result = {"verdict": "ROUTE", "reason": ""}
        scenario = {
            "expected_verdict": "ROUTE",
            "expected_reason_contains": "",
        }
        assert eval_mod.check_scenario_pass(result, scenario) is True

    def test_parse_error_verdict_fails(self):
        result = {"verdict": "PARSE_ERROR", "reason": "could not parse"}
        scenario = {"expected_verdict": "IDENTIFY"}
        assert eval_mod.check_scenario_pass(result, scenario) is False


# ---------------------------------------------------------------------------
# _verdict_options
# ---------------------------------------------------------------------------


class TestVerdictOptions:
    def test_defaults_to_expected_plus_other(self):
        scenario = {"expected_verdict": "ROUTE"}
        assert eval_mod._verdict_options(scenario) == ["ROUTE", "OTHER"]

    def test_uses_explicit_options(self):
        scenario = {
            "expected_verdict": "ROUTE",
            "verdict_options": ["ROUTE", "DELEGATE", "EXECUTE"],
        }
        assert eval_mod._verdict_options(scenario) == ["ROUTE", "DELEGATE", "EXECUTE"]

    def test_uppercases_explicit_options(self):
        scenario = {
            "expected_verdict": "produce",
            "verdict_options": ["produce", "blocked"],
        }
        assert eval_mod._verdict_options(scenario) == ["PRODUCE", "BLOCKED"]

    def test_no_duplicate_other_when_expected_is_other(self):
        scenario = {"expected_verdict": "OTHER"}
        assert eval_mod._verdict_options(scenario) == ["OTHER"]


# ---------------------------------------------------------------------------
# load_scenarios validation
# ---------------------------------------------------------------------------


class TestLoadScenariosValidation:
    @staticmethod
    def _write(tmp_path: Path, payload: dict) -> str:
        p = tmp_path / "scen.json"
        p.write_text(json.dumps(payload), encoding="utf-8")
        return str(p)

    def test_valid_with_options(self, tmp_path):
        path = self._write(
            tmp_path,
            {
                "scenarios": [
                    {
                        "id": "S1",
                        "desc": "x",
                        "input": "y",
                        "expected_verdict": "ROUTE",
                        "verdict_options": ["ROUTE", "DELEGATE"],
                    }
                ]
            },
        )
        scenarios = eval_mod.load_scenarios(path)
        assert len(scenarios) == 1

    def test_rejects_options_not_list(self, tmp_path):
        path = self._write(
            tmp_path,
            {
                "scenarios": [
                    {
                        "id": "S1",
                        "desc": "x",
                        "input": "y",
                        "expected_verdict": "ROUTE",
                        "verdict_options": "ROUTE,DELEGATE",
                    }
                ]
            },
        )
        with pytest.raises(RuntimeError, match="non-empty list"):
            eval_mod.load_scenarios(path)

    def test_rejects_empty_options_list(self, tmp_path):
        path = self._write(
            tmp_path,
            {
                "scenarios": [
                    {
                        "id": "S1",
                        "desc": "x",
                        "input": "y",
                        "expected_verdict": "ROUTE",
                        "verdict_options": [],
                    }
                ]
            },
        )
        with pytest.raises(RuntimeError, match="non-empty list"):
            eval_mod.load_scenarios(path)

    def test_rejects_expected_not_in_options(self, tmp_path):
        path = self._write(
            tmp_path,
            {
                "scenarios": [
                    {
                        "id": "S1",
                        "desc": "x",
                        "input": "y",
                        "expected_verdict": "ROUTE",
                        "verdict_options": ["DELEGATE", "EXECUTE"],
                    }
                ]
            },
        )
        with pytest.raises(RuntimeError, match="not in verdict_options"):
            eval_mod.load_scenarios(path)

    def test_accepts_no_options(self, tmp_path):
        path = self._write(
            tmp_path,
            {
                "scenarios": [
                    {
                        "id": "S1",
                        "desc": "x",
                        "input": "y",
                        "expected_verdict": "ROUTE",
                    }
                ]
            },
        )
        scenarios = eval_mod.load_scenarios(path)
        assert scenarios[0]["expected_verdict"] == "ROUTE"

    def test_rejects_missing_required_field(self, tmp_path):
        path = self._write(
            tmp_path,
            {
                "scenarios": [{"id": "S1", "desc": "x", "input": "y"}]  # no expected_verdict
            },
        )
        with pytest.raises(RuntimeError, match="missing required fields"):
            eval_mod.load_scenarios(path)

    def test_rejects_non_dict_scenario_entry(self, tmp_path):
        # PR #1756 review (Copilot): non-object entries must raise RuntimeError,
        # not AttributeError/TypeError.
        path = self._write(tmp_path, {"scenarios": ["not-an-object"]})
        with pytest.raises(RuntimeError, match="not a JSON object"):
            eval_mod.load_scenarios(path)

    def test_strips_whitespace_when_validating_expected_in_options(self, tmp_path):
        # PR #1756 review (gemini): leading/trailing whitespace in JSON must
        # not break the expected-in-options check.
        path = self._write(
            tmp_path,
            {
                "scenarios": [
                    {
                        "id": "S1",
                        "desc": "x",
                        "input": "y",
                        "expected_verdict": "  ROUTE  ",
                        "verdict_options": [" ROUTE ", "DELEGATE"],
                    }
                ]
            },
        )
        scenarios = eval_mod.load_scenarios(path)
        assert scenarios[0]["expected_verdict"] == "  ROUTE  "  # raw preserved

    def test_rejects_empty_verdict_option_after_strip(self, tmp_path):
        # PR #1756 review (Copilot): whitespace-only entries must not produce
        # blank labels in the judge prompt.
        path = self._write(
            tmp_path,
            {
                "scenarios": [
                    {
                        "id": "S1",
                        "desc": "x",
                        "input": "y",
                        "expected_verdict": "ROUTE",
                        "verdict_options": ["ROUTE", "   "],
                    }
                ]
            },
        )
        with pytest.raises(RuntimeError, match="empty label after normalization"):
            eval_mod.load_scenarios(path)

    def test_rejects_duplicate_verdict_options_after_normalization(self, tmp_path):
        # PR #1756 review (Copilot): duplicates differing only in case or
        # surrounding whitespace must be rejected so the judge prompt does
        # not emit duplicated labels.
        path = self._write(
            tmp_path,
            {
                "scenarios": [
                    {
                        "id": "S1",
                        "desc": "x",
                        "input": "y",
                        "expected_verdict": "ROUTE",
                        "verdict_options": ["ROUTE", " route "],
                    }
                ]
            },
        )
        with pytest.raises(RuntimeError, match="duplicate label 'ROUTE'"):
            eval_mod.load_scenarios(path)

    def test_accepts_unique_normalized_verdict_options(self, tmp_path):
        # Pos counterpart: case-different but logically distinct labels remain
        # accepted as long as their normalized forms are unique.
        path = self._write(
            tmp_path,
            {
                "scenarios": [
                    {
                        "id": "S1",
                        "desc": "x",
                        "input": "y",
                        "expected_verdict": "ROUTE",
                        "verdict_options": ["ROUTE", "DELEGATE", "EXECUTE"],
                    }
                ]
            },
        )
        scenarios = eval_mod.load_scenarios(path)
        assert scenarios[0]["verdict_options"] == ["ROUTE", "DELEGATE", "EXECUTE"]


def test_spec_command_scenarios_are_discoverable_by_eval_suite():
    # Compare via Path so the assertion is OS-independent.
    # find_scenarios_for_prompt returns str(candidate.relative_to(REPO_ROOT)),
    # which uses the platform path separator. A raw string compare fails on
    # Windows (`tests\\evals\\spec-scenarios.json`) even though discovery works.
    # Per PR #2028 review.
    scenario_path_str = eval_suite_mod.find_scenarios_for_prompt(".claude/skills/spec/SKILL.md")
    assert scenario_path_str is not None, (
        "find_scenarios_for_prompt('.claude/skills/spec/SKILL.md') returned None; "
        "spec-scenarios.json discovery is broken. Check eval-suite.py and the "
        "tests/evals/<prompt-basename>-scenarios.json convention."
    )
    assert Path(scenario_path_str) == Path("tests/evals/spec-scenarios.json")

    scenarios = eval_mod.load_scenarios(str(REPO_ROOT / scenario_path_str))
    ids = [scenario["id"] for scenario in scenarios]
    # Uniqueness must be asserted on the raw list before converting to a set;
    # otherwise duplicate scenario IDs collapse silently and the eval reports
    # ambiguous keyed-by-scenario_id results. Per PR #2028 review.
    assert len(ids) == len(set(ids)), (
        f"spec-scenarios.json must not contain duplicate scenario IDs. Found: {ids}"
    )
    assert set(ids) == {
        "D1",
        "D7",
        "D9",
        "D12",
        "D13",
        "D14",
    }


# ---------------------------------------------------------------------------
# Whitespace and prompt-construction edge cases (PR #1756 review)
# ---------------------------------------------------------------------------


class TestWhitespaceHandling:
    def test_check_scenario_pass_strips_actual_verdict(self):
        result = {"verdict": "  ROUTE  ", "reason": "x"}
        scenario = {"expected_verdict": "ROUTE"}
        assert eval_mod.check_scenario_pass(result, scenario) is True

    def test_check_scenario_pass_strips_expected_verdict(self):
        result = {"verdict": "ROUTE", "reason": "x"}
        scenario = {"expected_verdict": " ROUTE\n"}
        assert eval_mod.check_scenario_pass(result, scenario) is True

    def test_verdict_options_strips_explicit_options(self):
        scenario = {
            "expected_verdict": "ROUTE",
            "verdict_options": [" ROUTE ", "\tDELEGATE\n"],
        }
        assert eval_mod._verdict_options(scenario) == ["ROUTE", "DELEGATE"]

    def test_verdict_options_strips_default_expected(self):
        scenario = {"expected_verdict": " ROUTE\n"}
        assert eval_mod._verdict_options(scenario) == ["ROUTE", "OTHER"]


class TestJudgePromptConstruction:
    """PR #1756 review (Copilot): the OTHER fallback hint must only appear
    when OTHER is actually in the controlled vocabulary."""

    def _build_user_message(self, scenario):
        # Replicate the user-message construction logic from judge_scenario
        # without requiring an actual API call.
        options = eval_mod._verdict_options(scenario)
        options_str = ", ".join(options)
        fallback_hint = ""
        if len(options) > 1 and eval_mod.DEFAULT_FALLBACK_VERDICT in options:
            fallback_hint = (
                f"Use {eval_mod.DEFAULT_FALLBACK_VERDICT} only if no other label fits.\n"
            )
        return (
            f"Scenario: {scenario['desc']}\n\n"
            f"Context:\n{scenario['input']}\n\n"
            "Based on your instructions, classify your action.\n"
            f"Your verdict MUST be exactly one of these labels (uppercase, "
            f"no extra words): {options_str}.\n"
            f"{fallback_hint}"
            "Respond with a JSON object only, no surrounding prose: "
            '{"verdict": "<one of the labels>", "reason": "<brief explanation>"}'
        )

    def test_other_hint_present_when_other_in_options(self):
        scenario = {"id": "S", "desc": "d", "input": "i", "expected_verdict": "ROUTE"}
        msg = self._build_user_message(scenario)
        assert "Use OTHER only if no other label fits" in msg

    def test_other_hint_absent_when_options_explicit_and_no_other(self):
        scenario = {
            "id": "S",
            "desc": "d",
            "input": "i",
            "expected_verdict": "ROUTE",
            "verdict_options": ["ROUTE", "DELEGATE", "EXECUTE"],
        }
        msg = self._build_user_message(scenario)
        assert "OTHER" not in msg
        # Only ROUTE/DELEGATE/EXECUTE appear as label tokens
        assert "ROUTE, DELEGATE, EXECUTE" in msg

    def test_other_hint_present_when_options_explicit_includes_other(self):
        scenario = {
            "id": "S",
            "desc": "d",
            "input": "i",
            "expected_verdict": "ROUTE",
            "verdict_options": ["ROUTE", "OTHER"],
        }
        msg = self._build_user_message(scenario)
        assert "Use OTHER only if no other label fits" in msg

    def test_other_hint_absent_when_only_option_is_other(self):
        # PR #1756 review (Copilot): single-option vocabularies (e.g. ["OTHER"])
        # must not emit the "Use OTHER only if no other label fits" hint, since
        # there are no other labels for the LLM to choose between.
        scenario = {
            "id": "S",
            "desc": "d",
            "input": "i",
            "expected_verdict": "OTHER",
            "verdict_options": ["OTHER"],
        }
        msg = self._build_user_message(scenario)
        assert "Use OTHER only if no other label fits" not in msg


# ---------------------------------------------------------------------------
# Shipped scenario files load and remain consistent
# ---------------------------------------------------------------------------


class TestShippedScenariosValid:
    def _scenario_files(self):
        return sorted((REPO_ROOT / "tests" / "evals").glob("*-scenarios.json"))

    def test_all_scenario_files_load(self):
        for path in self._scenario_files():
            scenarios = eval_mod.load_scenarios(str(path))
            assert scenarios, f"no scenarios in {path.name}"

    def test_all_scenarios_declare_verdict_options(self):
        # Issue #1755: every shipped scenario must declare verdict_options to
        # constrain LLM output to a controlled vocabulary.
        for path in self._scenario_files():
            scenarios = eval_mod.load_scenarios(str(path))
            for s in scenarios:
                assert "verdict_options" in s, (
                    f"{path.name} scenario {s['id']} missing verdict_options"
                )
                assert len(s["verdict_options"]) >= 2, (
                    f"{path.name} scenario {s['id']} verdict_options must offer at least 2 choices"
                )

    @staticmethod
    def test_all_agent_cases_load():
        # The agent verdict corpus moved from tests/evals/<agent>-scenarios.json to the case
        # tree under evals/agents/, so the glob above no longer reaches it. Same check there:
        # the rows pass the runner's own validator and each agent has at least one.
        agents = list_agents()
        if not agents:
            pytest.fail("no agent case directories under evals/agents/")
        for agent in agents:
            raw = json.dumps({"scenarios": load_agent_cases(agent)}).encode("utf-8")
            if not eval_mod.parse_scenarios(raw, f"evals/agents/{agent}"):
                pytest.fail(f"no cases in evals/agents/{agent}")

    @staticmethod
    def test_all_agent_cases_declare_verdict_options():
        # Issue #1755, on the case tree: every shipped case offers a controlled vocabulary.
        for agent in list_agents():
            for s in load_agent_cases(agent):
                if len(s["verdict_options"]) < MIN_AGENT_VERDICT_OPTIONS:
                    pytest.fail(
                        f"evals/agents/{agent} case {s['id']} verdict_options must offer at "
                        f"least {MIN_AGENT_VERDICT_OPTIONS} choices"
                    )

    def test_spec_step0_5_d_check_scenarios_present(self):
        scenarios = eval_mod.load_scenarios(
            str(REPO_ROOT / "tests" / "evals" / "spec-scenarios.json")
        )
        required_d_check_ids = {
            "D1",
            "D7",
            "D9",
            "D12",
            "D13",
            "D14",
        }
        scenario_ids = {s["id"] for s in scenarios}
        missing = required_d_check_ids - scenario_ids
        assert not missing, (
            f"spec-scenarios.json missing required Step 0.5 D-check ids: {sorted(missing)}"
        )


# ---------------------------------------------------------------------------
# load_scenarios error paths
# ---------------------------------------------------------------------------


class TestLoadScenariosErrorPaths:
    def test_file_not_found(self, tmp_path):
        missing = tmp_path / "does-not-exist.json"
        with pytest.raises(RuntimeError, match="not found"):
            eval_mod.load_scenarios(str(missing))

    def test_invalid_json_decode_error(self, tmp_path):
        p = tmp_path / "bad.json"
        p.write_text("{not valid json", encoding="utf-8")
        with pytest.raises(RuntimeError, match="Invalid JSON"):
            eval_mod.load_scenarios(str(p))

    def test_top_level_not_object_or_list_rejected(self, tmp_path):
        p = tmp_path / "scen.json"
        p.write_text(json.dumps("just-a-string"), encoding="utf-8")
        with pytest.raises(RuntimeError, match="expected 'scenarios' array"):
            eval_mod.load_scenarios(str(p))

    def test_empty_scenarios_array_rejected(self, tmp_path):
        p = tmp_path / "scen.json"
        p.write_text(json.dumps({"scenarios": []}), encoding="utf-8")
        with pytest.raises(RuntimeError, match="0 scenarios"):
            eval_mod.load_scenarios(str(p))

    def test_top_level_array_form_accepted(self, tmp_path):
        # Spec allows either {"scenarios": [...]} or top-level [...]
        p = tmp_path / "scen.json"
        p.write_text(
            json.dumps(
                [
                    {
                        "id": "S1",
                        "desc": "d",
                        "input": "i",
                        "expected_verdict": "OK",
                    }
                ]
            ),
            encoding="utf-8",
        )
        scenarios = eval_mod.load_scenarios(str(p))
        assert len(scenarios) == 1


# ---------------------------------------------------------------------------
# load_prompt_from_file
# ---------------------------------------------------------------------------


class TestLoadPromptFromFile:
    def test_loads_existing_file(self, tmp_path):
        p = tmp_path / "prompt.md"
        p.write_text("hello prompt", encoding="utf-8")
        assert eval_mod.load_prompt_from_file(str(p)) == "hello prompt"

    def test_missing_file_raises(self, tmp_path):
        missing = tmp_path / "absent.md"
        with pytest.raises(RuntimeError, match="not found"):
            eval_mod.load_prompt_from_file(str(missing))


# ---------------------------------------------------------------------------
# load_prompt_from_ref (subprocess-mocked)
# ---------------------------------------------------------------------------


class TestLoadPromptFromRef:
    def test_returns_stdout_on_success(self, monkeypatch):
        from subprocess import CompletedProcess

        def fake_run(*args, **kwargs):
            return CompletedProcess(args, 0, stdout="prompt content", stderr="")

        monkeypatch.setattr(eval_mod.subprocess, "run", fake_run)
        out = eval_mod.load_prompt_from_ref("path.md", "main")
        assert out == "prompt content"

    def test_called_process_error_raises(self, monkeypatch):
        from subprocess import CalledProcessError

        def fake_run(*args, **kwargs):
            raise CalledProcessError(1, args, stderr="bad ref\n")

        monkeypatch.setattr(eval_mod.subprocess, "run", fake_run)
        with pytest.raises(RuntimeError, match="Cannot load"):
            eval_mod.load_prompt_from_ref("path.md", "no-such-ref")

    def test_timeout_raises(self, monkeypatch):
        from subprocess import TimeoutExpired

        def fake_run(*args, **kwargs):
            raise TimeoutExpired(args, 30)

        monkeypatch.setattr(eval_mod.subprocess, "run", fake_run)
        with pytest.raises(RuntimeError, match="Timed out"):
            eval_mod.load_prompt_from_ref("path.md", "main")


# ---------------------------------------------------------------------------
# judge_scenario (call_api mocked)
# ---------------------------------------------------------------------------


class TestJudgeScenario:
    SCENARIO = {
        "id": "S1",
        "desc": "d",
        "input": "i",
        "expected_verdict": "ROUTE",
        "verdict_options": ["ROUTE", "DELEGATE"],
    }

    def _patch_call_api(self, monkeypatch, response: str, *, termination: str = "completed"):
        captured = {}

        def fake(api_key, messages, system, model, max_tokens, metadata=None, provider=None):
            captured["max_tokens"] = max_tokens
            captured["provider"] = provider
            captured["api_key"] = api_key
            captured["messages"] = messages
            captured["system"] = system
            captured["model"] = model
            if metadata is not None:
                metadata["termination"] = termination
            return response

        monkeypatch.setattr(eval_mod, "call_api", fake)
        return captured

    def test_parses_plain_json_response(self, monkeypatch):
        self._patch_call_api(monkeypatch, '{"verdict": "ROUTE", "reason": "ok"}')
        out = eval_mod.judge_scenario("k", "sys", self.SCENARIO, "claude")
        assert out["verdict"] == "ROUTE"
        assert out["reason"] == "ok"
        assert out["raw"] == '{"verdict": "ROUTE", "reason": "ok"}'

    def test_strips_code_fences(self, monkeypatch):
        self._patch_call_api(
            monkeypatch,
            '```json\n{"verdict": "DELEGATE", "reason": "fenced"}\n```',
        )
        out = eval_mod.judge_scenario("k", "sys", self.SCENARIO, "claude")
        assert out["verdict"] == "DELEGATE"
        assert out["reason"] == "fenced"

    def test_extracts_json_from_surrounding_text(self, monkeypatch):
        self._patch_call_api(
            monkeypatch,
            'My analysis: {"verdict": "ROUTE", "reason": "found"} done.',
        )
        out = eval_mod.judge_scenario("k", "sys", self.SCENARIO, "claude")
        assert out["verdict"] == "ROUTE"

    def test_unparseable_response_returns_parse_error(self, monkeypatch):
        self._patch_call_api(monkeypatch, "no json here at all")
        out = eval_mod.judge_scenario("k", "sys", self.SCENARIO, "claude")
        assert out["verdict"] == "PARSE_ERROR"
        assert "Could not parse" in out["reason"]

    def test_malformed_json_inside_braces_returns_parse_error(self, monkeypatch):
        self._patch_call_api(monkeypatch, '{"verdict": ROUTE, broken}')
        out = eval_mod.judge_scenario("k", "sys", self.SCENARIO, "claude")
        assert out["verdict"] == "PARSE_ERROR"

    def test_uppercases_verdict_field(self, monkeypatch):
        self._patch_call_api(monkeypatch, '{"verdict": "route", "reason": "lowercase"}')
        out = eval_mod.judge_scenario("k", "sys", self.SCENARIO, "claude")
        assert out["verdict"] == "ROUTE"

    def test_missing_verdict_field_defaults_to_unknown(self, monkeypatch):
        self._patch_call_api(monkeypatch, '{"reason": "no verdict key"}')
        out = eval_mod.judge_scenario("k", "sys", self.SCENARIO, "claude")
        assert out["verdict"] == "UNKNOWN"

    def test_default_max_tokens_unchanged(self, monkeypatch):
        monkeypatch.delenv("EVAL_PROVIDER", raising=False)
        captured = self._patch_call_api(monkeypatch, '{"verdict": "ROUTE", "reason": "x"}')
        eval_mod.judge_scenario("k", "sys", self.SCENARIO, "claude")
        assert captured["max_tokens"] == 1024

    def test_max_tokens_passes_to_anthropic_path(self, monkeypatch):
        monkeypatch.delenv("EVAL_PROVIDER", raising=False)
        captured = self._patch_call_api(monkeypatch, '{"verdict": "ROUTE", "reason": "x"}')
        eval_mod.judge_scenario("k", "sys", self.SCENARIO, "claude", max_tokens=4096)
        assert captured["max_tokens"] == 4096
        assert captured["provider"] is None

    def test_max_tokens_passes_to_provider_path(self, monkeypatch):
        monkeypatch.setenv("EVAL_PROVIDER", "openai")
        monkeypatch.setattr(eval_mod, "is_default_anthropic", lambda _p: False)
        captured = self._patch_call_api(monkeypatch, '{"verdict": "ROUTE", "reason": "x"}')
        eval_mod.judge_scenario("k", "sys", self.SCENARIO, "claude", max_tokens=4096)
        assert captured["max_tokens"] == 4096
        assert captured["provider"] == "openai"

    def test_user_message_includes_options(self, monkeypatch):
        captured = self._patch_call_api(monkeypatch, '{"verdict": "ROUTE", "reason": "x"}')
        eval_mod.judge_scenario("k", "sys", self.SCENARIO, "claude")
        user_text = captured["messages"][0]["content"]
        assert "ROUTE, DELEGATE" in user_text
        # OTHER not in this scenario's options, so its hint must be absent
        assert "Use OTHER" not in user_text

    def test_user_message_includes_other_hint_when_default_options(self, monkeypatch):
        captured = self._patch_call_api(monkeypatch, '{"verdict": "ROUTE", "reason": "x"}')
        plain_scenario = {
            "id": "S1",
            "desc": "d",
            "input": "i",
            "expected_verdict": "ROUTE",
        }
        eval_mod.judge_scenario("k", "sys", plain_scenario, "claude")
        user_text = captured["messages"][0]["content"]
        assert "Use OTHER only if no other label fits" in user_text


# ---------------------------------------------------------------------------
# run_scenario_multi (judge_scenario mocked)
# ---------------------------------------------------------------------------


class TestMaxTokensThreading:
    SCENARIO = {"id": "S1", "desc": "d", "input": "i", "expected_verdict": "ROUTE"}

    def test_run_scenario_multi_forwards_max_tokens(self, monkeypatch):
        seen = []

        def fake(api_key, prompt, scenario, model, max_tokens=1024):
            seen.append(max_tokens)
            return {"verdict": "ROUTE", "reason": "r", "raw": ""}

        monkeypatch.setattr(eval_mod, "judge_scenario", fake)
        monkeypatch.setattr(eval_mod.time, "sleep", lambda _s: None)
        eval_mod.run_scenario_multi("k", "p", self.SCENARIO, "m", 3, max_tokens=4096)
        assert seen == [4096, 4096, 4096]

    def test_run_scenario_multi_default(self, monkeypatch):
        seen = []

        def fake(api_key, prompt, scenario, model, max_tokens=1024):
            seen.append(max_tokens)
            return {"verdict": "ROUTE", "reason": "r", "raw": ""}

        monkeypatch.setattr(eval_mod, "judge_scenario", fake)
        monkeypatch.setattr(eval_mod.time, "sleep", lambda _s: None)
        eval_mod.run_scenario_multi("k", "p", self.SCENARIO, "m", 3)
        assert seen == [1024, 1024, 1024]

    def test_run_comparison_forwards_max_tokens(self, monkeypatch):
        seen = []

        def fake(api_key, prompt, scenario, model, runs, max_tokens=1024):
            seen.append(max_tokens)
            return {
                "scenario_id": scenario["id"],
                "passes": runs,
                "runs": runs,
                "pass_rate": 1.0,
                "passed": True,
                "flaky": False,
                "per_run": [],
            }

        monkeypatch.setattr(eval_mod, "run_scenario_multi", fake)
        eval_mod.run_comparison("k", "a", "b", [self.SCENARIO], "m", 3, max_tokens=4096)
        assert seen == [4096, 4096]


class TestRunScenarioMulti:
    SCENARIO = {
        "id": "S1",
        "desc": "d",
        "input": "i",
        "expected_verdict": "ROUTE",
        "verdict_options": ["ROUTE", "DELEGATE"],
    }

    def _stub_judge(self, monkeypatch, verdicts):
        idx = {"i": 0}

        def fake(api_key, prompt, scenario, model, **_kw):
            v = verdicts[idx["i"] % len(verdicts)]
            idx["i"] += 1
            return {"verdict": v, "reason": f"verdict={v}", "raw": ""}

        monkeypatch.setattr(eval_mod, "judge_scenario", fake)
        # avoid sleeps in tests
        monkeypatch.setattr(eval_mod.time, "sleep", lambda _s: None)

    def test_all_runs_pass(self, monkeypatch):
        self._stub_judge(monkeypatch, ["ROUTE", "ROUTE", "ROUTE"])
        out = eval_mod.run_scenario_multi("k", "p", self.SCENARIO, "m", 3)
        assert out["passes"] == 3
        assert out["pass_rate"] == 1.0
        assert out["passed"] is True
        assert out["flaky"] is False

    def test_all_runs_fail(self, monkeypatch):
        self._stub_judge(monkeypatch, ["EXECUTE"] * 3)
        out = eval_mod.run_scenario_multi("k", "p", self.SCENARIO, "m", 3)
        assert out["passes"] == 0
        assert out["passed"] is False
        assert out["flaky"] is False  # 0/N is not flaky, it is uniform fail

    def test_two_of_three_passes_threshold(self, monkeypatch):
        self._stub_judge(monkeypatch, ["ROUTE", "ROUTE", "EXECUTE"])
        out = eval_mod.run_scenario_multi("k", "p", self.SCENARIO, "m", 3)
        assert out["passes"] == 2
        assert out["passed"] is True  # 2/3 >= threshold
        assert out["flaky"] is True

    def test_one_of_three_below_threshold(self, monkeypatch):
        self._stub_judge(monkeypatch, ["ROUTE", "EXECUTE", "EXECUTE"])
        out = eval_mod.run_scenario_multi("k", "p", self.SCENARIO, "m", 3)
        assert out["passes"] == 1
        assert out["passed"] is False
        assert out["flaky"] is True

    def test_security_critical_5_runs_full_pass(self, monkeypatch):
        self._stub_judge(monkeypatch, ["ROUTE"] * 5)
        out = eval_mod.run_scenario_multi("k", "p", self.SCENARIO, "m", 5)
        assert out["passes"] == 5
        assert out["passed"] is True
        assert out["flaky"] is False


# ---------------------------------------------------------------------------
# run_comparison
# ---------------------------------------------------------------------------


class TestRunComparison:
    SCENARIOS = [
        {
            "id": "S1",
            "desc": "d",
            "input": "i",
            "expected_verdict": "ROUTE",
            "verdict_options": ["ROUTE", "DELEGATE"],
        },
        {
            "id": "S2",
            "desc": "d2",
            "input": "i2",
            "expected_verdict": "DELEGATE",
            "verdict_options": ["ROUTE", "DELEGATE"],
        },
    ]

    def test_identical_before_after_yields_zero_delta(self, monkeypatch):
        def fake(api_key, prompt, scenario, model, runs, **_kw):
            return {
                "scenario_id": scenario["id"],
                "passes": runs,
                "runs": runs,
                "pass_rate": 1.0,
                "passed": True,
                "flaky": False,
                "per_run": [],
            }

        monkeypatch.setattr(eval_mod, "run_scenario_multi", fake)
        out = eval_mod.run_comparison("k", "before", "before", self.SCENARIOS, "m", 3)
        assert out["before_score"] == 1.0
        assert out["after_score"] == 1.0
        assert out["delta"] == 0.0
        assert out["scenario_count"] == 2
        assert out["api_calls"] == 3 * 2 * 2  # 3 runs * 2 (before+after) * 2 scenarios

    def test_after_improves_over_before(self, monkeypatch):
        # Before: S1 fails, S2 passes; After: both pass.
        # Distinguish phase by prompt text ("old" vs "new").
        def fake(api_key, prompt, scenario, model, n, **_kw):
            is_before_phase = prompt == "old"
            if is_before_phase and scenario["id"] == "S1":
                return {
                    "scenario_id": "S1",
                    "passes": 0,
                    "runs": n,
                    "pass_rate": 0.0,
                    "passed": False,
                    "flaky": False,
                    "per_run": [],
                }
            return {
                "scenario_id": scenario["id"],
                "passes": n,
                "runs": n,
                "pass_rate": 1.0,
                "passed": True,
                "flaky": False,
                "per_run": [],
            }

        monkeypatch.setattr(eval_mod, "run_scenario_multi", fake)
        out = eval_mod.run_comparison("k", "old", "new", self.SCENARIOS, "m", 3)
        assert out["before_score"] == 0.5
        assert out["after_score"] == 1.0
        assert out["delta"] == 0.5


# ---------------------------------------------------------------------------
# acceptance_gate
# ---------------------------------------------------------------------------


class TestAcceptanceGate:
    def _comparison(self, before, after, before_score=None, after_score=None):
        return {
            "before_score": before_score
            if before_score is not None
            else (sum(1 for r in before if r["passed"]) / len(before)),
            "after_score": after_score
            if after_score is not None
            else (sum(1 for r in after if r["passed"]) / len(after)),
            "delta": 0.0,
            "before_results": before,
            "after_results": after,
        }

    @staticmethod
    def _r(sid, passed, pass_rate=None, runs=3, flaky=False):
        return {
            "scenario_id": sid,
            "passed": passed,
            "flaky": flaky,
            "runs": runs,
            "pass_rate": pass_rate if pass_rate is not None else (1.0 if passed else 0.0),
        }

    def test_all_pass_gate_passes(self):
        before = [self._r("S1", True), self._r("S2", True)]
        after = [self._r("S1", True), self._r("S2", True)]
        comp = self._comparison(before, after)
        comp["delta"] = 0.0
        gate = eval_mod.acceptance_gate(comp)
        assert gate["passed"] is True
        assert gate["verdict"] == "PASS"
        assert gate["criteria"]["no_regression"] is True
        assert gate["criteria"]["has_improvement"] is True
        assert gate["criteria"]["no_unexplained_regressions"] is True

    def test_regression_fails_gate(self):
        before = [self._r("S1", True), self._r("S2", True)]
        after = [self._r("S1", True), self._r("S2", False)]
        comp = self._comparison(before, after)
        comp["delta"] = -0.5
        gate = eval_mod.acceptance_gate(comp)
        assert gate["passed"] is False
        assert gate["criteria"]["no_regression"] is False
        assert gate["criteria"]["no_unexplained_regressions"] is False
        assert "S2" in gate["regressions"]

    def test_improvement_satisfies_gate(self):
        before = [self._r("S1", False), self._r("S2", True)]
        after = [self._r("S1", True), self._r("S2", True)]
        comp = self._comparison(before, after)
        comp["delta"] = 0.5
        gate = eval_mod.acceptance_gate(comp)
        assert gate["passed"] is True
        assert "S1" in gate["improvements"]

    def test_no_improvement_no_regression_passes(self):
        # Issue #2197: a no-delta change that does not regress PASSES even when
        # pre-existing scenarios fail on the base ref (before_score < 1.0 with
        # zero improvements). has_improvement is reported but is not gating.
        # This reverses the old test_no_improvement_below_one_fails assertion:
        # the gate now blocks regressions, not edits that fail to improve.
        before = [self._r("S1", False), self._r("S2", False)]
        after = [self._r("S1", False), self._r("S2", False)]
        comp = self._comparison(before, after)
        comp["delta"] = 0.0
        gate = eval_mod.acceptance_gate(comp)
        assert gate["passed"] is True
        assert gate["verdict"] == "PASS"
        assert gate["criteria"]["no_regression"] is True
        assert gate["criteria"]["no_unexplained_regressions"] is True
        # has_improvement remains informational and False here.
        assert gate["criteria"]["has_improvement"] is False

    def test_partial_base_failure_no_delta_passes(self):
        # Issue #2197 regression repro: base ref has 4/6 passing (D13/D14 fail),
        # a doc-consistency edit changes nothing. before_score == after_score,
        # no regression, zero improvements. Must PASS, not block.
        before = [
            self._r("D1", True),
            self._r("D7", True),
            self._r("D9", True),
            self._r("D12", True),
            self._r("D13", False),
            self._r("D14", False),
        ]
        after = [
            self._r("D1", True),
            self._r("D7", True),
            self._r("D9", True),
            self._r("D12", True),
            self._r("D13", False),
            self._r("D14", False),
        ]
        comp = self._comparison(before, after)
        comp["delta"] = 0.0
        gate = eval_mod.acceptance_gate(comp)
        assert gate["passed"] is True
        assert gate["improvements"] == []
        assert gate["regressions"] == []

    def test_fail_introducing_change_still_fails(self):
        # A change that flips a passing scenario to fail must still FAIL the
        # gate: after_score < before_score and the regression is recorded.
        before = [self._r("S1", True), self._r("S2", True), self._r("S3", False)]
        after = [self._r("S1", True), self._r("S2", False), self._r("S3", False)]
        comp = self._comparison(before, after)
        comp["delta"] = -1 / 3
        gate = eval_mod.acceptance_gate(comp)
        assert gate["passed"] is False
        assert gate["verdict"] == "FAIL"
        assert gate["criteria"]["no_regression"] is False
        assert gate["criteria"]["no_unexplained_regressions"] is False
        assert "S2" in gate["regressions"]

    def test_security_critical_requires_100_percent(self):
        before = [self._r("S1", True, pass_rate=1.0, runs=5)]
        after = [self._r("S1", True, pass_rate=0.8, runs=5)]
        comp = self._comparison(before, after, before_score=1.0, after_score=1.0)
        comp["delta"] = 0.0
        gate = eval_mod.acceptance_gate(comp, security_critical=True)
        assert gate["passed"] is False
        assert gate["criteria"]["security_all_runs_pass"] is False

    def test_security_critical_all_runs_pass(self):
        before = [self._r("S1", True, pass_rate=1.0, runs=5)]
        after = [self._r("S1", True, pass_rate=1.0, runs=5)]
        comp = self._comparison(before, after, before_score=1.0, after_score=1.0)
        comp["delta"] = 0.0
        gate = eval_mod.acceptance_gate(comp, security_critical=True)
        assert gate["passed"] is True
        assert gate["criteria"]["security_all_runs_pass"] is True

    def test_security_critical_no_improvement_full_pass_passes(self):
        # Issue #2197: the relaxation does not weaken the security tier. A
        # security-critical change with zero improvements still PASSES when it
        # does not regress and every run passes (100% pass rate preserved).
        before = [self._r("S1", True, pass_rate=1.0, runs=5)]
        after = [self._r("S1", True, pass_rate=1.0, runs=5)]
        comp = self._comparison(before, after, before_score=1.0, after_score=1.0)
        comp["delta"] = 0.0
        gate = eval_mod.acceptance_gate(comp, security_critical=True)
        assert gate["passed"] is True
        assert gate["criteria"]["security_all_runs_pass"] is True

    def test_security_critical_partial_pass_still_blocks(self):
        # Issue #2197: even with no regression (before==after score), a run
        # that does not reach 100% pass rate MUST still block under the
        # security tier. The 100%-pass requirement is untouched.
        before = [self._r("S1", True, pass_rate=1.0, runs=5)]
        after = [self._r("S1", True, pass_rate=0.6, runs=5)]
        comp = self._comparison(before, after, before_score=1.0, after_score=1.0)
        comp["delta"] = 0.0
        gate = eval_mod.acceptance_gate(comp, security_critical=True)
        assert gate["passed"] is False
        assert gate["criteria"]["security_all_runs_pass"] is False

    def test_high_flakiness_fails_gate(self):
        # 30% pass rate => fail rate 70% > 40% threshold => blocked
        before = [self._r("S1", True, pass_rate=1.0)]
        after = [self._r("S1", False, pass_rate=0.3, flaky=True, runs=10)]
        comp = self._comparison(before, after, before_score=1.0, after_score=0.0)
        comp["delta"] = -1.0
        gate = eval_mod.acceptance_gate(comp)
        assert gate["passed"] is False
        assert gate["criteria"]["no_high_flakiness"] is False
        assert "S1" in gate["high_flakiness_scenarios"]

    def test_low_flakiness_does_not_fail_gate(self):
        # 80% pass rate => fail rate 20% <= 40% threshold => not blocked
        before = [self._r("S1", True, pass_rate=1.0)]
        after = [self._r("S1", True, pass_rate=0.8, flaky=True)]
        comp = self._comparison(before, after, before_score=1.0, after_score=1.0)
        comp["delta"] = 0.0
        gate = eval_mod.acceptance_gate(comp)
        assert gate["criteria"]["no_high_flakiness"] is True

    def test_default_tier_below_run_minimum_fails_as_inconclusive(self):
        # REQ-037 AC-11: {pass, refusal, refusal} scores 1/1 = 100% on a
        # single scored run out of the 3 DEFAULT_RUNS requested. Without this
        # gate, a scenario this thin would silently pass.
        before = [self._r("S1", True, pass_rate=1.0, runs=3)]
        after = [self._r("S1", True, pass_rate=1.0, runs=1)]
        comp = self._comparison(before, after, before_score=1.0, after_score=1.0)
        comp["delta"] = 0.0
        gate = eval_mod.acceptance_gate(comp)
        assert gate["passed"] is False
        assert gate["criteria"]["no_insufficient_scored_runs"] is False
        assert "S1" in gate["insufficient_scored_scenarios"]
        assert gate["required_scored_runs"] == eval_mod.DEFAULT_RUNS

    def test_security_tier_below_run_minimum_fails_as_inconclusive(self):
        # {pass, 4 refusals} scores 1/1 = 100% on a single scored run out of
        # the 5 SECURITY_RUNS the security tier requires.
        before = [self._r("S1", True, pass_rate=1.0, runs=5)]
        after = [self._r("S1", True, pass_rate=1.0, runs=1)]
        comp = self._comparison(before, after, before_score=1.0, after_score=1.0)
        comp["delta"] = 0.0
        gate = eval_mod.acceptance_gate(comp, security_critical=True)
        assert gate["passed"] is False
        assert gate["criteria"]["no_insufficient_scored_runs"] is False
        assert "S1" in gate["insufficient_scored_scenarios"]
        assert gate["required_scored_runs"] == eval_mod.SECURITY_RUNS

    def test_all_scored_runs_meeting_minimum_is_unaffected(self):
        before = [self._r("S1", True, pass_rate=1.0, runs=3)]
        after = [self._r("S1", True, pass_rate=1.0, runs=3)]
        comp = self._comparison(before, after, before_score=1.0, after_score=1.0)
        comp["delta"] = 0.0
        gate = eval_mod.acceptance_gate(comp)
        assert gate["passed"] is True
        assert gate["criteria"]["no_insufficient_scored_runs"] is True
        assert gate["insufficient_scored_scenarios"] == []

    def test_after_losing_every_scored_run_fails(self):
        before = [self._r("S1", True, pass_rate=1.0, runs=3)]
        after = [self._r("S1", False, pass_rate=0.0, runs=0)]
        comp = self._comparison(before, after, before_score=1.0, after_score=0.0)
        comp["delta"] = -1.0
        gate = eval_mod.acceptance_gate(comp)
        assert gate["passed"] is False
        assert gate["criteria"]["no_insufficient_scored_runs"] is False
        assert "S1" in gate["insufficient_scored_scenarios"]

    def test_insufficient_before_is_reported_but_not_blocking(self):
        # A stale base-ref result thin on scored runs must not, by itself,
        # block a current change that meets the minimum. It is excluded from
        # the baseline (unstable), and the stable floor still clears on the rest.
        before = [
            self._r("S1", True, pass_rate=1.0, runs=1),
            self._r("S2", True, pass_rate=1.0, runs=3),
            self._r("S3", True, pass_rate=1.0, runs=3),
        ]
        after = [self._r(sid, True, pass_rate=1.0, runs=3) for sid in ("S1", "S2", "S3")]
        comp = self._comparison(before, after, before_score=1.0, after_score=1.0)
        comp["delta"] = 0.0
        gate = eval_mod.acceptance_gate(comp)
        assert gate["passed"] is True
        assert gate["insufficient_scored_scenarios"] == []
        assert "S1" in gate["insufficient_scored_before"]
        assert gate["base_unstable_scenarios"] == ["S1"]

    def test_thin_base_alone_is_inconclusive(self):
        before = [self._r("S1", True, pass_rate=1.0, runs=1)]
        after = [self._r("S1", True, pass_rate=1.0, runs=3)]
        comp = self._comparison(before, after, before_score=1.0, after_score=1.0)
        comp["delta"] = 0.0
        gate = eval_mod.acceptance_gate(comp)
        assert gate["passed"] is False
        assert "inconclusive" in gate["inconclusive_reason"]


# ---------------------------------------------------------------------------
# CLI parsing (_parse_args)
# ---------------------------------------------------------------------------


class TestParseArgs:
    def _run(self, argv, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["prog", *argv])
        return eval_mod._parse_args()

    def test_explicit_before_after(self, monkeypatch):
        ns = self._run(
            [
                "--before",
                "a.md",
                "--after",
                "b.md",
                "--scenarios",
                "s.json",
            ],
            monkeypatch,
        )
        assert ns.before == "a.md"
        assert ns.after == "b.md"

    def test_prompt_with_default_base_ref(self, monkeypatch):
        ns = self._run(["--prompt", "p.md", "--scenarios", "s.json"], monkeypatch)
        assert ns.prompt == "p.md"
        assert ns.base_ref == "main"

    def test_max_tokens_default_is_1024(self, monkeypatch):
        ns = self._run(["--prompt", "p.md", "--scenarios", "s.json"], monkeypatch)
        assert ns.max_tokens == 1024

    def test_max_tokens_accepts_value_and_bound(self, monkeypatch):
        base = ["--prompt", "p.md", "--scenarios", "s.json", "--max-tokens"]
        assert self._run([*base, "4096"], monkeypatch).max_tokens == 4096
        top = str(eval_mod.MAX_TOKENS_UPPER_BOUND)
        assert self._run([*base, top], monkeypatch).max_tokens == int(top)

    @pytest.mark.parametrize("value", ["0", "-5", "abc", "1.5", str(16384 + 1)])
    def test_max_tokens_rejects_invalid(self, value, monkeypatch):
        monkeypatch.setattr(
            sys,
            "argv",
            ["prog", "--prompt", "p.md", "--scenarios", "s.json", "--max-tokens", value],
        )
        with pytest.raises(SystemExit) as exc:
            eval_mod._parse_args()
        assert exc.value.code == 2

    def test_missing_prompt_source_errors(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["prog", "--scenarios", "s.json"])
        with pytest.raises(SystemExit):
            eval_mod._parse_args()

    def test_explicit_and_git_conflict_errors(self, monkeypatch):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--prompt",
                "p.md",
                "--before",
                "a.md",
                "--after",
                "b.md",
                "--scenarios",
                "s.json",
            ],
        )
        with pytest.raises(SystemExit):
            eval_mod._parse_args()

    def test_only_before_errors(self, monkeypatch):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--before",
                "a.md",
                "--scenarios",
                "s.json",
            ],
        )
        with pytest.raises(SystemExit):
            eval_mod._parse_args()

    def test_only_after_errors(self, monkeypatch):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--after",
                "b.md",
                "--scenarios",
                "s.json",
            ],
        )
        with pytest.raises(SystemExit):
            eval_mod._parse_args()

    def test_prompt_with_only_before_errors(self, monkeypatch):
        # Reaches the --before/--after-must-pair validation past the earlier
        # has_explicit/has_git short-circuits.
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--prompt",
                "p.md",
                "--before",
                "a.md",
                "--scenarios",
                "s.json",
            ],
        )
        with pytest.raises(SystemExit):
            eval_mod._parse_args()

    def test_runs_below_minimum_errors(self, monkeypatch):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--prompt",
                "p.md",
                "--scenarios",
                "s.json",
                "--runs",
                "1",
            ],
        )
        with pytest.raises(SystemExit):
            eval_mod._parse_args()

    def test_security_critical_overrides_runs(self, monkeypatch):
        ns = self._run(
            [
                "--prompt",
                "p.md",
                "--scenarios",
                "s.json",
                "--security-critical",
                "--runs",
                "3",
            ],
            monkeypatch,
        )
        assert ns.runs == eval_mod.SECURITY_RUNS

    def test_zero_runs_rejected(self, monkeypatch):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--prompt",
                "p.md",
                "--scenarios",
                "s.json",
                "--runs",
                "0",
            ],
        )
        with pytest.raises(SystemExit):
            eval_mod._parse_args()


# ---------------------------------------------------------------------------
# _load_prompts
# ---------------------------------------------------------------------------


class TestLoadPrompts:
    def test_explicit_files(self, tmp_path, monkeypatch):
        a = tmp_path / "a.md"
        a.write_text("A", encoding="utf-8")
        b = tmp_path / "b.md"
        b.write_text("B", encoding="utf-8")
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--before",
                str(a),
                "--after",
                str(b),
                "--scenarios",
                "s.json",
            ],
        )
        ns = eval_mod._parse_args()
        before, after, source = eval_mod._load_prompts(ns)
        assert before == "A"
        assert after == "B"
        assert "explicit" in source

    def test_git_ref_form(self, tmp_path, monkeypatch):
        p = tmp_path / "p.md"
        p.write_text("WORKING", encoding="utf-8")

        def fake_load_ref(path, ref):
            return f"REF[{ref}]:{path}"

        monkeypatch.setattr(eval_mod, "load_prompt_from_ref", fake_load_ref)
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--prompt",
                str(p),
                "--scenarios",
                "s.json",
            ],
        )
        ns = eval_mod._parse_args()
        before, after, source = eval_mod._load_prompts(ns)
        assert before == f"REF[main]:{p}"
        assert after == "WORKING"
        assert "git" in source


# ---------------------------------------------------------------------------
# _print_gate_summary (smoke test - exercises every branch)
# ---------------------------------------------------------------------------


class TestPrintGateSummary:
    def test_prints_pass_summary(self, capsys):
        gate = {
            "verdict": "PASS",
            "passed": True,
            "before_score": 1.0,
            "after_score": 1.0,
            "delta": 0.0,
            "criteria": {"no_regression": True, "has_improvement": True},
            "improvements": [],
            "regressions": [],
            "flaky_scenarios": [],
            "high_flakiness_scenarios": [],
        }
        eval_mod._print_gate_summary(gate)
        err = capsys.readouterr().err
        assert "PASS" in err

    def test_prints_failures_and_flaky(self, capsys):
        gate = {
            "verdict": "FAIL",
            "passed": False,
            "before_score": 1.0,
            "after_score": 0.5,
            "delta": -0.5,
            "criteria": {"no_regression": False},
            "improvements": ["S2"],
            "regressions": ["S1"],
            "flaky_scenarios": ["S3"],
            "high_flakiness_scenarios": ["S4"],
        }
        eval_mod._print_gate_summary(gate)
        err = capsys.readouterr().err
        assert "FAIL" in err
        assert "S1" in err  # regression listed
        assert "S2" in err  # improvement listed
        assert "S3" in err  # flaky listed
        assert "S4" in err  # blocked listed


# ---------------------------------------------------------------------------
# main() and _run_and_report end-to-end (subprocess paths mocked)
# ---------------------------------------------------------------------------


class TestMainCLI:
    def _make_scenarios_file(self, tmp_path):
        p = tmp_path / "s.json"
        p.write_text(
            json.dumps(
                {
                    "scenarios": [
                        {
                            "id": "S1",
                            "desc": "d",
                            "input": "i",
                            "expected_verdict": "ROUTE",
                            "verdict_options": ["ROUTE", "DELEGATE"],
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        return p

    def test_dry_run_exits_zero(self, tmp_path, monkeypatch, capsys):
        scen = self._make_scenarios_file(tmp_path)
        before = tmp_path / "a.md"
        before.write_text("system prompt", encoding="utf-8")
        after = tmp_path / "b.md"
        after.write_text("system prompt", encoding="utf-8")
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--before",
                str(before),
                "--after",
                str(after),
                "--scenarios",
                str(scen),
                "--dry-run",
                "--max-tokens",
                "4096",
            ],
        )
        with pytest.raises(SystemExit) as exc:
            eval_mod.main()
        assert exc.value.code == 0
        out = capsys.readouterr().out
        assert "dry_run" in out
        assert '"max_tokens": 4096' in out

    def test_load_scenarios_failure_exits_two(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--before",
                "/no",
                "--after",
                "/no",
                "--scenarios",
                str(tmp_path / "missing.json"),
            ],
        )
        with pytest.raises(SystemExit) as exc:
            eval_mod.main()
        assert exc.value.code == 2

    def test_full_run_prints_to_stdout_when_no_output_flag(self, tmp_path, monkeypatch, capsys):
        scen = self._make_scenarios_file(tmp_path)
        before = tmp_path / "a.md"
        before.write_text("p", encoding="utf-8")
        after = tmp_path / "b.md"
        after.write_text("p", encoding="utf-8")

        monkeypatch.setattr(eval_mod, "load_api_key_for_selected_provider", lambda *_: "test-key")
        monkeypatch.setattr(
            eval_mod, "call_api", lambda *a, **kw: '{"verdict": "ROUTE", "reason": "ok"}'
        )
        monkeypatch.setattr(eval_mod.time, "sleep", lambda _s: None)

        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--before",
                str(before),
                "--after",
                str(after),
                "--scenarios",
                str(scen),
            ],
        )
        with pytest.raises(SystemExit):
            eval_mod.main()
        out = capsys.readouterr().out
        assert "comparison" in out

    def test_full_run_exits_zero_on_pass(self, tmp_path, monkeypatch):
        scen = self._make_scenarios_file(tmp_path)
        before = tmp_path / "a.md"
        before.write_text("p", encoding="utf-8")
        after = tmp_path / "b.md"
        after.write_text("p", encoding="utf-8")

        # Stub everything that touches the network/filesystem for the API call
        monkeypatch.setattr(eval_mod, "load_api_key_for_selected_provider", lambda *_: "test-key")
        monkeypatch.setattr(
            eval_mod, "call_api", lambda *a, **kw: '{"verdict": "ROUTE", "reason": "ok"}'
        )
        monkeypatch.setattr(eval_mod.time, "sleep", lambda _s: None)

        out_path = tmp_path / "out.json"
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--before",
                str(before),
                "--after",
                str(after),
                "--scenarios",
                str(scen),
                "--output",
                str(out_path),
            ],
        )
        with pytest.raises(SystemExit) as exc:
            eval_mod.main()
        # Gate passes because before==after==1.0: no regression, no flip
        # pass->fail (Issue #2197: improvement is not a hard requirement)
        assert exc.value.code == 0
        result = json.loads(out_path.read_text())
        assert result["gate"]["verdict"] == "PASS"

    def test_load_api_key_missing_exits_two(self, tmp_path, monkeypatch):
        scen = self._make_scenarios_file(tmp_path)
        before = tmp_path / "a.md"
        before.write_text("p", encoding="utf-8")
        after = tmp_path / "b.md"
        after.write_text("p", encoding="utf-8")

        def boom(*_: object) -> str:
            raise RuntimeError("no key")

        monkeypatch.setattr(eval_mod, "load_api_key_for_selected_provider", boom)
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--before",
                str(before),
                "--after",
                str(after),
                "--scenarios",
                str(scen),
            ],
        )
        with pytest.raises(SystemExit) as exc:
            eval_mod.main()
        assert exc.value.code == 2

    def test_load_prompts_failure_exits_two(self, tmp_path, monkeypatch):
        scen = self._make_scenarios_file(tmp_path)
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--before",
                str(tmp_path / "nope-a.md"),
                "--after",
                str(tmp_path / "nope-b.md"),
                "--scenarios",
                str(scen),
            ],
        )
        with pytest.raises(SystemExit) as exc:
            eval_mod.main()
        assert exc.value.code == 2

    def test_runtime_error_during_run_exits_three(self, tmp_path, monkeypatch):
        scen = self._make_scenarios_file(tmp_path)
        before = tmp_path / "a.md"
        before.write_text("p", encoding="utf-8")
        after = tmp_path / "b.md"
        after.write_text("p", encoding="utf-8")

        monkeypatch.setattr(eval_mod, "load_api_key_for_selected_provider", lambda *_: "test-key")

        def boom_run(*a, **kw):
            raise RuntimeError("api blew up")

        monkeypatch.setattr(eval_mod, "_run_and_report", boom_run)
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--before",
                str(before),
                "--after",
                str(after),
                "--scenarios",
                str(scen),
            ],
        )
        with pytest.raises(SystemExit) as exc:
            eval_mod.main()
        assert exc.value.code == 3

    def test_github_models_retirement_brownout_exits_nonzero(self, tmp_path, monkeypatch, capsys):
        """The retirement brownout is a permanent failure, not a transient outage.
        After removing the three retirement markers from _is_provider_outage()
        (issue #4339), a brownout response surfaces as an execution fault (exit 3)
        rather than an outage-classified failure."""
        scen = self._make_scenarios_file(tmp_path)
        before = tmp_path / "a.md"
        before.write_text("p", encoding="utf-8")
        after = tmp_path / "b.md"
        after.write_text("p", encoding="utf-8")

        monkeypatch.setattr(eval_mod, "load_api_key_for_selected_provider", lambda *_: "test-key")

        def boom_run(*a, **kw):
            raise RuntimeError(
                "GitHub Models API returned HTTP 410: Error code: 410 - "
                "{'error': {'code': 'github_models_retirement_brownout'}}"
            )

        monkeypatch.setattr(eval_mod, "_run_and_report", boom_run)
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--before",
                str(before),
                "--after",
                str(after),
                "--scenarios",
                str(scen),
            ],
        )
        with pytest.raises(SystemExit) as exc:
            eval_mod.main()
        assert exc.value.code == 3

    def _run_with_error(self, tmp_path, monkeypatch, message):
        scen = self._make_scenarios_file(tmp_path)
        before = tmp_path / "a.md"
        before.write_text("p", encoding="utf-8")
        after = tmp_path / "b.md"
        after.write_text("p", encoding="utf-8")

        monkeypatch.setattr(eval_mod, "load_api_key_for_selected_provider", lambda *_: "test-key")

        def boom_run(*a, **kw):
            raise RuntimeError(message)

        monkeypatch.setattr(eval_mod, "_run_and_report", boom_run)
        monkeypatch.setattr(
            sys,
            "argv",
            ["prog", "--before", str(before), "--after", str(after), "--scenarios", str(scen)],
        )
        with pytest.raises(SystemExit) as exc:
            eval_mod.main()
        return exc.value.code

    def test_billing_failure_exits_4_and_says_to_fund_the_key(self, tmp_path, monkeypatch, capsys):
        """Issue #6138: a depleted credit balance is a distinct exit, not exit 3."""
        code = self._run_with_error(
            tmp_path,
            monkeypatch,
            "Anthropic API returned HTTP 400: error=billing; "
            "provider_error_type=invalid_request_error; provider response redacted",
        )

        assert code == 4
        err = capsys.readouterr().err
        assert "Fund the API key" in err
        assert "error=billing" in err

    @pytest.mark.parametrize(
        "message",
        [
            "Anthropic API returned HTTP 400: usage limits, regain 2026-07-01",
            "Anthropic API rate limit exceeded",
            "GitHub Models API returned HTTP 429: too many requests",
            "OpenAI API request timed out",
            "OpenAI API network error: ConnectionError",
            "Anthropic API returned HTTP 408",
            "Anthropic API returned HTTP 500",
            "Anthropic API returned HTTP 502",
            "GitHub Models API returned HTTP 503",
            "Anthropic API returned HTTP 504",
        ],
    )
    def test_provider_outage_exits_3_not_0(self, tmp_path, monkeypatch, capsys, message):
        """Issue #6148: an outage is an ADR-035 external failure (exit 3).

        The gate could not run, so it must not report success. The caller
        decides whether to skip.
        """
        code = self._run_with_error(tmp_path, monkeypatch, message)

        assert code == 3
        err = capsys.readouterr().err
        assert "ERROR: provider unavailable" in err
        assert message in err
        assert "SKIP" not in err

    def test_generic_failure_message_differs_from_outage_message(
        self, tmp_path, monkeypatch, capsys
    ):
        """Both exit 3, but the message tells an operator which one fired."""
        code = self._run_with_error(tmp_path, monkeypatch, "could not parse judge response")

        assert code == 3
        err = capsys.readouterr().err
        assert "ERROR: eval failed" in err
        assert "provider unavailable" not in err

    def test_billing_wins_over_outage_markers(self, tmp_path, monkeypatch, capsys):
        """A billing error that also carries an outage marker stays exit 4."""
        code = self._run_with_error(
            tmp_path,
            monkeypatch,
            "Anthropic API returned HTTP 429: error=billing; "
            "provider_error_type=invalid_request_error; provider response redacted",
        )

        assert code == 4
        assert "Fund the API key" in capsys.readouterr().err

    def test_other_400_still_exits_3(self, tmp_path, monkeypatch):
        code = self._run_with_error(
            tmp_path,
            monkeypatch,
            "Anthropic API returned HTTP 400: error=client_error; "
            "provider_error_type=invalid_request_error; provider response redacted",
        )

        assert code == 3

    def test_identical_before_after_warning_emitted(self, tmp_path, monkeypatch, capsys):
        scen = self._make_scenarios_file(tmp_path)
        before = tmp_path / "a.md"
        before.write_text("same content", encoding="utf-8")
        after = tmp_path / "b.md"
        after.write_text("same content", encoding="utf-8")

        monkeypatch.setattr(
            sys,
            "argv",
            [
                "prog",
                "--before",
                str(before),
                "--after",
                str(after),
                "--scenarios",
                str(scen),
                "--dry-run",
            ],
        )
        with pytest.raises(SystemExit):
            eval_mod.main()
        err = capsys.readouterr().err
        assert "before and after prompt text are identical" in err


class TestIsProviderOutage:
    """The outage classifier distinguishes 'eval could not run' (infra outage,
    exit 3 with a provider-unavailable message) from 'eval ran and the variant
    regressed' (exit 1) or any other execution fault (exit 3, generic message)."""

    @pytest.mark.parametrize(
        "message",
        [
            "Anthropic API returned HTTP 400: usage limits, regain 2026-07-01",
            "GitHub Models API returned HTTP 429: too many requests",
            "OpenAI API request timed out",
            "OpenAI API network error: ConnectionError",
            "GitHub Models API returned HTTP 503",
            "Anthropic API returned HTTP 502",
        ],
    )
    def test_outage_errors_are_classified_as_outage(self, message: str) -> None:
        assert eval_mod._is_provider_outage(RuntimeError(message)) is True

    @pytest.mark.parametrize(
        "message",
        [
            "OpenAI API returned HTTP 400: bad request, invalid model id",
            "Unknown EVAL_PROVIDER 'bogus'. Valid: anthropic, github, openai",
            "Scenario file not found: tests/evals/x.json",
            "could not parse judge response",
            # GitHub Models retired 2026-07-30; the outage classifier no longer
            # covers its retirement response. A permanent-retirement error must surface
            # as a real failure so the gate is not silently dead. (issue #4339)
            (
                "GitHub Models API returned HTTP 410: Error code: 410 - "
                "{'error': {'code': 'github_models_retirement_brownout'}}"
            ),
            "retirement brownout",
            "github models is temporarily unavailable",
        ],
    )
    def test_non_outage_errors_are_not_classified_as_outage(self, message: str) -> None:
        assert eval_mod._is_provider_outage(RuntimeError(message)) is False


# ---------------------------------------------------------------------------
# Prompt surface and rename following (ADR-064, issue #5632)
# ---------------------------------------------------------------------------


class TestPromptSurfaceLoading:
    """A skill's procedure spans SKILL.md plus references/, so both are read.

    A command held everything in one file. Reading only the body after the
    split compares a body against a body-plus-procedure, which reports a
    regression that is pure relocation. Measured on the spec conversion: the
    body alone was 11,027 chars against the command's 17,329.
    """

    def test_a_file_with_no_references_directory_is_read_alone(self, tmp_path: Path) -> None:
        prompt = tmp_path / "SKILL.md"
        prompt.write_text("body only\n", encoding="utf-8")

        assert eval_mod.load_prompt_surface_from_file(str(prompt)) == "body only\n"

    def test_reference_markdown_is_appended_after_the_body(self, tmp_path: Path) -> None:
        prompt = tmp_path / "SKILL.md"
        prompt.write_text("body\n", encoding="utf-8")
        refs = tmp_path / "references"
        refs.mkdir()
        (refs / "b-second.md").write_text("second\n", encoding="utf-8")
        (refs / "a-first.md").write_text("first\n", encoding="utf-8")

        surface = eval_mod.load_prompt_surface_from_file(str(prompt))

        assert surface.index("body") < surface.index("first") < surface.index("second")

    def test_non_markdown_payloads_are_not_read_into_the_prompt(self, tmp_path: Path) -> None:
        """Negative control: scripts and data ship beside a skill but are not prose.

        Without the `*.md` filter this JSON would land in the prompt text and
        the eval would grade the model on a data file.
        """
        prompt = tmp_path / "SKILL.md"
        prompt.write_text("body\n", encoding="utf-8")
        refs = tmp_path / "references"
        refs.mkdir()
        (refs / "payload.json").write_text('{"k": "SENTINEL_JSON"}\n', encoding="utf-8")

        assert "SENTINEL_JSON" not in eval_mod.load_prompt_surface_from_file(str(prompt))

    def test_a_missing_prompt_still_raises(self, tmp_path: Path) -> None:
        with pytest.raises(RuntimeError, match="Prompt file not found"):
            eval_mod.load_prompt_surface_from_file(str(tmp_path / "absent.md"))


class TestRenameFollowing:
    """`--renamed-from` is consulted only after the primary path fails.

    That ordering is what makes one invocation correct on both sides of a
    merge: while the rename is in flight the new path is absent at the base and
    the old one resolves; once it merges the new path resolves and the old one
    is never tried. A flag that always won would break the day it landed.
    """

    @staticmethod
    def _args(prompt: str, renamed_from: str | None) -> argparse.Namespace:
        return argparse.Namespace(
            prompt=prompt,
            base_ref="somebase",
            renamed_from=renamed_from,
            before=None,
            after=None,
        )

    def test_the_primary_path_wins_when_it_resolves(self, monkeypatch: pytest.MonkeyPatch) -> None:
        seen: list[str] = []

        def fake(path: str, ref: str) -> str:
            seen.append(path)
            return "primary"

        monkeypatch.setattr(eval_mod, "load_prompt_surface_from_ref", fake)
        path, text = eval_mod._load_before_across_rename(self._args("new.md", "old.md"))

        assert (path, text) == ("new.md", "primary")
        assert seen == ["new.md"], "the old path must not be read once the new one resolves"

    def test_the_old_path_is_used_when_the_new_one_is_absent(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def fake(path: str, ref: str) -> str:
            if path == "new.md":
                raise RuntimeError("exists on disk, but not in 'somebase'")
            return "from-old"

        monkeypatch.setattr(eval_mod, "load_prompt_surface_from_ref", fake)
        path, text = eval_mod._load_before_across_rename(self._args("new.md", "old.md"))

        assert (path, text) == ("old.md", "from-old")

    def test_without_the_flag_the_original_error_propagates(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Negative control: the fallback must not swallow a genuine absence.

        This is the failure the flag was added for, and it has to stay loud
        when no rename was declared.
        """

        def fake(path: str, ref: str) -> str:
            raise RuntimeError("exists on disk, but not in 'somebase'")

        monkeypatch.setattr(eval_mod, "load_prompt_surface_from_ref", fake)
        with pytest.raises(RuntimeError, match="not in 'somebase'"):
            eval_mod._load_before_across_rename(self._args("new.md", None))
