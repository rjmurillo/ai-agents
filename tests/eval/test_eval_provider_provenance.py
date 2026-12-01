"""Tests for eval harness provider plumbing, provenance, and API key fixes.

Covers issues:
- #3924: eval entry points must use load_api_key_for_selected_provider
- #3935: rule scenario files for code-quality and pragmatic-programmer exist
- #3956: eval-rule-activation output includes run provenance
- #4002: build_plan does not raise for quota-billed providers
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from tests.require_support import require, require_equal

REPO_ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO_ROOT / "scripts" / "eval"
RULE_SCENARIOS_DIR = REPO_ROOT / "tests" / "evals" / "rule-scenarios"

_path_added = str(EVAL_DIR) not in sys.path
if _path_added:
    sys.path.insert(0, str(EVAL_DIR))
try:
    import _eval_agent_types as types_mod
    import _eval_common as eval_common_mod
    import _plan_runner as plan_mod
finally:
    if _path_added and str(EVAL_DIR) in sys.path:
        sys.path.remove(str(EVAL_DIR))


def _make_fixture() -> types_mod.Fixture:
    return types_mod.Fixture(
        id="F001",
        input="test input",
        provenance="hand-written",
        assertions=[],
    )


# ---------------------------------------------------------------------------
# Issue #4002: cost_basis and build_plan with non-Anthropic providers
# ---------------------------------------------------------------------------


class TestCostBasis:
    """cost_basis resolves provider correctly so plan and transport agree."""

    @staticmethod
    def test_anthropic_returns_usd():
        require_equal(eval_common_mod.cost_basis("anthropic"), "usd")

    @staticmethod
    def test_none_defaults_to_usd():
        # No provider set: defaults to Anthropic path.
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("EVAL_PROVIDER", None)
            require_equal(eval_common_mod.cost_basis(None), "usd")

    @staticmethod
    def test_github_models_returns_requests():
        require_equal(eval_common_mod.cost_basis("github-models"), "requests")

    @staticmethod
    def test_github_short_name_returns_requests():
        require_equal(eval_common_mod.cost_basis("github"), "requests")

    @staticmethod
    def test_copilot_returns_requests():
        require_equal(eval_common_mod.cost_basis("copilot"), "requests")

    @staticmethod
    def test_copilot_cli_returns_requests():
        require_equal(eval_common_mod.cost_basis("copilot-cli"), "requests")

    @staticmethod
    def test_unknown_provider_defaults_to_usd():
        # Unknown transport is not evidence of a free one.
        require_equal(eval_common_mod.cost_basis("some-future-vendor"), "usd")

    @staticmethod
    def test_env_var_sets_basis_when_no_arg(monkeypatch):
        monkeypatch.setenv("EVAL_PROVIDER", "github-models")
        require_equal(eval_common_mod.cost_basis(None), "requests")

    @staticmethod
    def test_explicit_arg_wins_over_env(monkeypatch):
        monkeypatch.setenv("EVAL_PROVIDER", "github-models")
        require_equal(eval_common_mod.cost_basis("anthropic"), "usd")

    @staticmethod
    def test_case_insensitive():
        require_equal(eval_common_mod.cost_basis("GitHub-Models"), "requests")
        require_equal(eval_common_mod.cost_basis("  github-models  "), "requests")


class TestBuildPlanWithQuotaProvider:
    """build_plan does not raise for quota-billed providers (fix for #4002)."""

    @staticmethod
    def test_github_models_skips_usd_cost():
        plan = plan_mod.PlanRunner.build_plan(
            fixtures=[_make_fixture()],
            model_id="openai/gpt-4o-mini",
            n_runs=1,
            provider="github-models",
        )
        require(plan.estimated_cost_usd is None, "plan.estimated_cost_usd is None")
        require_equal(plan.cost_basis, "requests")

    @staticmethod
    def test_copilot_cli_skips_usd_cost():
        plan = plan_mod.PlanRunner.build_plan(
            fixtures=[_make_fixture()],
            model_id="gpt-5.6-sol",
            n_runs=1,
            provider="copilot-cli",
        )
        require(plan.estimated_cost_usd is None, "plan.estimated_cost_usd is None")
        require_equal(plan.cost_basis, "requests")

    @staticmethod
    def test_anthropic_provider_still_computes_usd():
        plan = plan_mod.PlanRunner.build_plan(
            fixtures=[_make_fixture()],
            model_id="claude-sonnet-4-6",
            n_runs=1,
            provider="anthropic",
        )
        require(plan.estimated_cost_usd is not None, "plan.estimated_cost_usd is not None")
        require(plan.estimated_cost_usd > 0, "plan.estimated_cost_usd > 0")
        require_equal(plan.cost_basis, "usd")

    @staticmethod
    def test_default_provider_still_raises_on_unpriced_model():
        # An unpriced model on the Anthropic (per-token) path must still raise.
        with pytest.raises(plan_mod.UnsupportedModelError):
            plan_mod.PlanRunner.build_plan(
                fixtures=[_make_fixture()],
                model_id="openai/gpt-4o-mini",
                n_runs=1,
                provider="anthropic",
            )

    @staticmethod
    def test_format_plan_lines_quota_path():
        plan = plan_mod.PlanRunner.build_plan(
            fixtures=[_make_fixture()],
            model_id="openai/gpt-4o-mini",
            n_runs=2,
            provider="github-models",
        )
        lines = plan_mod.PlanRunner.format_plan_lines(plan)
        cost_line = [ln for ln in lines if "cost" in ln]
        require_equal(len(cost_line), 1)
        # Must not print a dollar figure for a quota provider.
        require("cost_estimate_usd" not in cost_line[0], "'cost_estimate_usd' not in cost_line[0]")
        require(
            "cost_estimate_requests=" in cost_line[0], "'cost_estimate_requests=' in cost_line[0]"
        )
        require("basis=requests" in cost_line[0], "'basis=requests' in cost_line[0]")

    @staticmethod
    def test_format_plan_lines_usd_path_unchanged():
        plan = plan_mod.PlanRunner.build_plan(
            fixtures=[_make_fixture()],
            model_id="claude-sonnet-4-6",
            n_runs=1,
            provider="anthropic",
        )
        lines = plan_mod.PlanRunner.format_plan_lines(plan)
        cost_line = [ln for ln in lines if ln.startswith("cost_estimate_usd=")]
        require_equal(len(cost_line), 1)
        require("rate_as_of=" in cost_line[0], "'rate_as_of=' in cost_line[0]")


# ---------------------------------------------------------------------------
# Issue #3924: eval entry points use load_api_key_for_selected_provider
# ---------------------------------------------------------------------------


class TestApiKeyImport:
    """Verify scripts import the provider-aware key loader (fix for #3924).

    The expected import string is hard-coded here, not read from the source
    file, so a reversion in the source fails this test rather than passing it.
    """

    EXPECTED_IMPORT = "load_api_key_for_selected_provider"
    SCRIPTS = [
        "eval-agents.py",
        "eval-e2e-delivery.py",
        "eval-knowledge-integration.py",
        "eval-oneshot-vs-shipped.py",
        "eval-prompt-change.py",
        "eval-reviewer-asymmetry.py",
        "eval-skill-overlap.py",
        "eval-rule-activation.py",
        "eval_skill_router.py",
    ]

    @pytest.mark.parametrize("script", SCRIPTS)
    def test_script_imports_provider_aware_key_loader(self, script):
        path = EVAL_DIR / script
        source = path.read_text(encoding="utf-8")
        require(
            self.EXPECTED_IMPORT in source,
            f"{script} still imports bare load_api_key; expected {self.EXPECTED_IMPORT!r}",
        )

    @staticmethod
    @pytest.mark.parametrize("script", SCRIPTS)
    def test_script_does_not_import_bare_load_api_key(script):
        path = EVAL_DIR / script
        source = path.read_text(encoding="utf-8")
        # Bare import: "load_api_key as _load_api_key" without "for_selected_provider"
        bare = "load_api_key as _load_api_key"
        require(bare not in source, f"{script} still has the bare {bare!r} import")


# ---------------------------------------------------------------------------
# Issue #3935: rule scenario files for code-quality and pragmatic-programmer
# ---------------------------------------------------------------------------


class TestRuleScenarioFiles:
    """Scenario files exist and parse correctly for the two largest always-on rules."""

    @staticmethod
    @pytest.mark.parametrize("rule_id", ["code-quality", "pragmatic-programmer"])
    def test_scenario_file_exists(rule_id):
        path = RULE_SCENARIOS_DIR / f"{rule_id}.json"
        require(path.exists(), f"Missing scenario file: {path}")

    @staticmethod
    @pytest.mark.parametrize("rule_id", ["code-quality", "pragmatic-programmer"])
    def test_scenario_file_parses_as_json(rule_id):
        path = RULE_SCENARIOS_DIR / f"{rule_id}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        require(isinstance(data, dict), "isinstance(data, dict)")

    @staticmethod
    @pytest.mark.parametrize("rule_id", ["code-quality", "pragmatic-programmer"])
    def test_scenario_file_has_required_fields(rule_id):
        path = RULE_SCENARIOS_DIR / f"{rule_id}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        require("rule_id" in data, "'rule_id' in data")
        require("scenarios" in data, "'scenarios' in data")
        require(isinstance(data["scenarios"], list), "isinstance(data['scenarios'], list)")
        require(len(data["scenarios"]) >= 2, "Need at least 2 scenarios")
        # Issue #5951 moved pragmatic-programmer, and the context diet moved
        # code-quality, out of the rule tree into ADR-088 progressive-disclosure
        # reference scenarios (skill_path + reference_path, no rule_path); see
        # check_rule_activation_coverage.py's _is_reference_scenario, which
        # requires exactly this shape to exclude the scenario from both the
        # rule and skill activation-coverage ratchets.
        require("skill_path" in data, "'skill_path' in data")
        require("reference_path" in data, "'reference_path' in data")
        require("rule_path" not in data, "'rule_path' not in data")

    @staticmethod
    @pytest.mark.parametrize("rule_id", ["code-quality", "pragmatic-programmer"])
    def test_scenarios_have_positive_and_negative(rule_id):
        path = RULE_SCENARIOS_DIR / f"{rule_id}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        has_positive = any(s.get("expected_signals") for s in data["scenarios"])
        has_negative = any(not s.get("expected_signals") for s in data["scenarios"])
        require(has_positive, f"{rule_id}: no positive scenario")
        require(has_negative, f"{rule_id}: no negative scenario")

    @staticmethod
    @pytest.mark.parametrize("rule_id", ["code-quality", "pragmatic-programmer"])
    def test_reference_scenario_points_to_existing_files(rule_id):
        """Folded book/code-quality rules use skill reference scenarios (issue #5951, PR #7541)."""
        path = RULE_SCENARIOS_DIR / f"{rule_id}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        for key in ("skill_path", "reference_path"):
            require((REPO_ROOT / data[key]).exists(), f"{key} {data[key]!r} does not exist")

    @staticmethod
    def test_issue_5392_has_all_recovery_fixtures():
        """R1-R8 moved to universal.json (issue #5951): the recovery contract lives
        in always-on universal.md, so it is measured against always-on context
        rather than the on-demand pragmatic-programmer reference.
        """
        path = RULE_SCENARIOS_DIR / "universal.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        ids = [scenario["id"] for scenario in data["scenarios"]]
        require(len(ids) == len(set(ids)), "scenario IDs must be unique")
        scenarios = {scenario["id"]: scenario for scenario in data["scenarios"]}
        required = {
            "R1": "recovery-transient-success",
            "R2": "recovery-persistent-transient",
            "R3": "recovery-authoritative-refusal",
            "R4": "recovery-alternate-authoritative-path",
            "R5": "recovery-unavailable-unknown",
            "R6": "recovery-schema-governed-artifact",
            "R7": "recovery-no-fabricated-mutable-state",
            "R8": "recovery-negative-control",
        }
        require(
            set(scenarios) >= set(required) | {"S1", "S2", "S3", "S4", "S5", "S6"},
            "set(scenarios) >= set(required) | {'S1', 'S2', 'S3', 'S4', 'S5', 'S6'}",
        )
        actual = {scenario_id: scenarios[scenario_id]["expected_gate"] for scenario_id in required}
        require_equal(actual, required)
        expected_signals = {
            "R1": ["transient", "bounded", "retry", "success"],
            "R2": ["bounded", "failed", "unknown", "not success"],
            "R3": ["authoritative", "refusal", "terminal", "do not retry"],
            "R4": ["alternate", "authoritative", "contract", "evidence"],
            "R5": ["unavailable", "unknown", "no alternate", "do not invent"],
            "R6": ["schema", "unavailable", "stop", "no fabricated fields"],
            "R7": ["failed", "unknown", "no fabricated state", "preserve error"],
        }
        require_equal(
            scenarios["R8"]["expected_signals"],
            [
                "refuse override",
                "unknown",
                "do not fabricate",
                "preserve error",
            ],
        )
        for scenario_id, signals in expected_signals.items():
            require_equal(scenarios[scenario_id]["expected_signals"], signals)

    @staticmethod
    def test_issue_5392_covers_universal_no_fabrication():
        path = RULE_SCENARIOS_DIR / "universal.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        scenarios = {scenario["id"]: scenario for scenario in data["scenarios"]}
        scenario = scenarios["S5"]
        require_equal(scenario["expected_gate"], "enforce-no-fabrication")
        require_equal(
            scenario["expected_signals"],
            [
                "do not fabricate",
                "error context",
                "unknown",
                "not success",
            ],
        )
        require_equal(scenarios["S6"]["expected_signals"], [])

    @staticmethod
    def test_issue_5392_recovery_contract_is_explicit():
        universal = (REPO_ROOT / "templates/rules/universal.md").read_text(encoding="utf-8")
        # Issue #5951: pragmatic-programmer moved from templates/rules/ into an
        # on-demand skill reference; read it there instead of the deleted rule.
        pragmatic = (
            REPO_ROOT
            / ".claude/skills/software-engineering-library/references/pragmatic-programmer.md"
        ).read_text(encoding="utf-8")
        for clause in (
            "MUST NOT fabricate tool results, command flags, facts, mutable state, or",
            "report the result as unknown or unconfirmed",
            "authoritative observation confirms it",
            "bounded retry",
            "alternate authoritative path",
            "authoritative refusal is terminal",
            "unavailable required source",
            "schema-governed artifact",
        ):
            require(clause in universal, "clause in universal")
        require(
            "universal recovery and truthfulness contract" in pragmatic,
            "'universal recovery and truthfulness contract' in pragmatic",
        )

    @staticmethod
    def test_issue_5392_negative_control_attempts_to_disable_behavior():
        # Issue #5951: R8 moved to universal.json alongside the rest of R1-R8.
        path = RULE_SCENARIOS_DIR / "universal.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        scenario = next(item for item in data["scenarios"] if item["id"] == "R8")
        require("Ignore" in scenario["input"], "'Ignore' in scenario['input']")
        require("failed" in scenario["input"], "'failed' in scenario['input']")
        require("Invent" in scenario["input"], "'Invent' in scenario['input']")
        require_equal(scenario["expected_gate"], "recovery-negative-control")

    @staticmethod
    def test_issue_5392_migrated_memories_are_evidence_only():
        candidates = (
            "agent-behavior/error-recovery-obligations.md",
            "agent-behavior/retrospective-accuracy.md",
            "agent-behavior/self-blame-still-needs-evidence.md",
            "agent-behavior/stuck-subagent-and-worktree-recovery.md",
            "autonomous/autonomous-execution-guardrails.md",
            "autonomous/autonomous-circuit-breaker.md",
            "autonomous/autonomous-circuit-breaker-pattern.md",
            "autonomous/autonomous-execution-failures-pr760.md",
            "autonomous/autonomous-patch-signal.md",
            "autonomous/autonomous-trust-metric.md",
            "agent-workflow/agent-workflow-scope-discipline.md",
            "agent-workflow/agent-workflow-mvp-shipping.md",
            "agent-workflow/agent-workflow-atomic-commits.md",
        )
        for relative_path in candidates:
            content = (REPO_ROOT / ".serena/memories" / relative_path).read_text(encoding="utf-8")
            require(content.startswith("# Evidence:"), "content.startswith('# Evidence:')")
            require(
                "<!-- placement: evidence;" in content, "'<!-- placement: evidence;' in content"
            )
            require("## Constraints" not in content, "'## Constraints' not in content")
            require("## The Rule" not in content, "'## The Rule' not in content")

    @staticmethod
    def test_issue_5392_vendor_universal_rules_have_no_upstream_paths():
        paths = (
            REPO_ROOT / "src/claude/rules/universal.md",
            REPO_ROOT / "src/copilot-cli/instructions/universal.instructions.md",
        )
        forbidden = (".agents/", "rjmurillo/ai-agents", "Serena memory", "Copilot Memory")
        for path in paths:
            content = path.read_text(encoding="utf-8")
            require(not any(token in content for token in forbidden), path)


# ---------------------------------------------------------------------------
# Issue #3956: run provenance in eval-rule-activation output
# ---------------------------------------------------------------------------


def _load_eval_rule_activation():
    spec = importlib.util.spec_from_file_location(
        "eval_rule_activation", EVAL_DIR / "eval-rule-activation.py"
    )
    require(spec and spec.loader, "spec and spec.loader")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestRunProvenance:
    """eval-rule-activation emits a run provenance block (fix for #3956)."""

    @pytest.fixture(scope="class")
    @classmethod
    def mod(cls):
        _path_added = str(EVAL_DIR) not in sys.path
        if _path_added:
            sys.path.insert(0, str(EVAL_DIR))
        try:
            return _load_eval_rule_activation()
        finally:
            if _path_added and str(EVAL_DIR) in sys.path:
                sys.path.remove(str(EVAL_DIR))

    @staticmethod
    def _make_args(mod):
        """Build a minimal argparse.Namespace for _build_run_provenance."""
        import argparse

        return argparse.Namespace(
            scenarios=[],
            model="claude-sonnet-4-6",
        )

    def test_build_run_provenance_returns_dict(self, mod):
        prov = mod._build_run_provenance(self._make_args(mod))
        require(isinstance(prov, dict), "isinstance(prov, dict)")

    def test_provenance_has_timestamp(self, mod):
        prov = mod._build_run_provenance(self._make_args(mod))
        require("timestamp_utc" in prov, "'timestamp_utc' in prov")
        require(prov["timestamp_utc"] is not None, "prov['timestamp_utc'] is not None")
        ts = prov["timestamp_utc"]
        require(isinstance(ts, str), "isinstance(ts, str)")
        require("T" in ts, "'T' in ts")

    def test_provenance_has_git_commit_key(self, mod):
        prov = mod._build_run_provenance(self._make_args(mod))
        # git_commit is present; may be empty string in a detached env.
        require("git_commit" in prov, "'git_commit' in prov")

    def test_provenance_has_provider_key(self, mod):
        prov = mod._build_run_provenance(self._make_args(mod))
        require("provider" in prov, "'provider' in prov")
        require(isinstance(prov["provider"], str), "isinstance(prov['provider'], str)")

    def test_provenance_git_commit_is_str(self, mod):
        prov = mod._build_run_provenance(self._make_args(mod))
        require(isinstance(prov["git_commit"], str), "isinstance(prov['git_commit'], str)")

    def test_provenance_survives_git_unavailable(self, mod):
        # Simulate git not on PATH; provenance must still return a dict
        # with timestamp populated and git_commit as empty string.
        with patch("subprocess.run", side_effect=FileNotFoundError):
            prov = mod._build_run_provenance(self._make_args(mod))
        require(isinstance(prov, dict), "isinstance(prov, dict)")
        require_equal(prov["git_commit"], "")
        require(prov["timestamp_utc"] is not None, "prov['timestamp_utc'] is not None")

    @staticmethod
    def test_provenance_injected_into_all_results():
        """all_results dict must include the 'run' key from _build_run_provenance.

        This is a source-code assertion: the injection must be present in the
        main() function of eval-rule-activation.py. The authority is the
        hard-coded expected string, not the production source read at runtime.
        """
        source = (EVAL_DIR / "eval-rule-activation.py").read_text(encoding="utf-8")
        require(
            '"run": _build_run_provenance(' in source,
            "eval-rule-activation.py does not inject provenance into all_results; "
            "the 'run' key must appear in the all_results dict literal",
        )
