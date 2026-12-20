"""The pinned set of over-limit functions inside the C901 baseline files.

Data only, kept apart from ``tests/strict_baseline_helpers.py`` so that file
stays under the taste-lint size limit. ``tests/test_strict_baselines.py`` checks
the live ruff C901 scan against this table.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

# The over-limit functions inside the files listed in
# [tool.ruff.lint.extend-per-file-ignores], one name per ruff C901 record,
# sorted by path then name. The entry pin counts files, so a new over-limit
# function in an already listed file passes it, and so would a swap (split one
# function, add another, same total). Pinning each name catches both: the live
# scan must equal this table exactly. This pin only shrinks: delete a name when
# you split its function, never add one to make a new function fit. A name
# repeated in a tuple is one function per record, for two same-named
# functions in one file.
C901_BASELINE_FUNCTIONS: Mapping[str, tuple[str, ...]] = {
    ".claude/lib/claude_hook_dispatch.py": ("_run_group",),
    ".claude/lib/hook_dispatch.py": ("run_dispatch",),
    ".codeql/scripts/invoke_codeql_scan.py": ("main",),
    ".codeql/scripts/test_codeql_config.py": ("main",),
    "build/generate_agents.py": ("generate_agents",),
    "build/scripts/build_all.py": ("_build_hooks", "_run_generators"),
    "build/scripts/generate_hooks_body.py": ("_extract_original_body",),
    "build/scripts/generate_hooks_events.py": ("generate_hooks",),
    "build/scripts/generate_rules.py": ("generate_rules",),
    "build/scripts/generate_skills.py": ("generate_skills",),
    "build/scripts/lib_mirror.py": ("_imports_scripts_package",),
    "scripts/ai_review_common/verdict.py": ("adapt_local_axis_verdict",),
    "scripts/eval/_optimizer_adapters.py": ("_rule_run_scores",),
    "scripts/eval/_optimizer_core.py": ("gate",),
    "scripts/eval/eval-agent-vs-baseline.py": ("_run_live",),
    "scripts/eval/eval-agents.py": ("main",),
    "scripts/eval/eval-knowledge-integration.py": ("main",),
    "scripts/eval/eval-model-sweep.py": ("parse_report",),
    "scripts/eval/eval-prompt-change.py": ("acceptance_gate",),
    "scripts/eval/eval-rule-activation.py": ("eval_one_scenario",),
    "scripts/eval/optimize-artifact.py": ("_legacy_numeric_split_groups",),
    "scripts/eval/variance-control.py": ("main",),
    "scripts/github_core/body_file.py": ("_check_opened_body",),
    "scripts/incoherence.py": ("get_step_guidance",),
    "scripts/maintenance/gc_worktrees.py": ("decide",),
    "scripts/redact_secrets.py": ("redact_ci_sink",),
    "scripts/traceability/show_traceability_graph.py": ("format_mermaid_graph",),
    "scripts/validate_pr_review_config.py": ("validate_config",),
    "scripts/validation/check_skill_contract_tests.py": ("main",),
    "scripts/validation/check_skill_md_drift.py": ("_extract_path_sets",),
    "scripts/validation/check_subprocess_encoding.py": (
        "_scope_binding_summary",
        "_statement_may_raise",
        "_visit_try",
        "count_bindings",
        "inspect",
        "visit_Module",
    ),
    "scripts/validation/git_hook_policy.py": ("_shell_words",),
    "scripts/validation/memory_index.py": (
        "_extract_memory_reference_names",
        "_load_base_reference_counts",
        "run_validation",
    ),
    "scripts/validation/run_workflow_local_test.py": ("run_local_test",),
    "scripts/validation/skill_frontmatter.py": ("parse_frontmatter",),
    "src/claude/lib/ai_review_common/verdict.py": ("adapt_local_axis_verdict",),
    "src/claude/lib/github_core/body_file.py": ("_check_opened_body",),
    "src/claude/skills/adr-review/scripts/detect_adr_changes.py": ("main",),
    "src/claude/skills/buy-vs-build-framework/scripts/calculate_tco.py": ("main",),
    "src/claude/skills/context-optimizer/scripts/test_skill_passive_compliance.py": (
        "run_compliance_checks",
    ),
    "src/claude/skills/github/scripts/issue/invoke_copilot_assignment.py": ("main",),
    "src/claude/skills/github/scripts/issue/post_issue_comment.py": ("main",),
    "src/claude/skills/github/scripts/issue/redact_secrets.py": ("redact_ci_sink",),
    "src/claude/skills/github/scripts/issue/set_issue_labels.py": ("main",),
    "src/claude/skills/github/scripts/issue/set_issue_milestone.py": ("main",),
    "src/claude/skills/github/scripts/pr/detect_copilot_followup_pr.py": ("compare_diff_content",),
    "src/claude/skills/github/scripts/pr/get_pr_comments_by_reviewer.py": (
        "get_pr_comments_by_reviewer",
    ),
    "src/claude/skills/github/scripts/pr/get_unaddressed_comments.py": (
        "get_unaddressed_comments",
    ),
    "src/claude/skills/github/scripts/pr/pr_validations.py": ("run_validations",),
    "src/claude/skills/github/scripts/pr/run_completion_gate.py": ("main",),
    "src/claude/skills/github/scripts/test_workflow_locally.py": ("main",),
    "src/claude/skills/github/scripts/utils/extract_github_context.py": ("_extract_context",),
    "src/claude/skills/memory/memory_core/schema_validation.py": ("test_schema_valid",),
    "src/claude/skills/memory/scripts/extract_session_episode.py": ("main",),
    "src/claude/skills/memory/scripts/invoke_memory_cross_reference.py": ("main",),
    "src/claude/skills/merge-resolver/scripts/resolve_pr_conflicts.py": (
        "resolve_conflicts_worktree",
    ),
    "src/claude/skills/observability/scripts/query_logs.py": ("filter_events",),
    "src/claude/skills/orphan-ref-validator/scripts/scan.py": ("main",),
    "src/claude/skills/skillforge/scripts/quick_validate.py": ("validate_skill",),
    "src/claude/skills/skillforge/scripts/triage_skill_request.py": (
        "make_triage_decision",
        "score_skill_detail",
    ),
    "src/claude/skills/spec/scripts/redact_secrets.py": ("redact_ci_sink",),
    "src/claude/skills/test/scripts/check_style.py": ("get_config_for_file", "main"),
    "src/claude/skills/test/scripts/doc_accuracy.py": (
        "_receiver_bindings",
        "_scan_c_family",
        "main",
        "run_assessment",
        "run_claim_extraction",
        "run_compilability_check",
    ),
    "src/codex/lib/ai_review_common/verdict.py": ("adapt_local_axis_verdict",),
    "src/codex/lib/github_core/body_file.py": ("_check_opened_body",),
    "src/copilot-cli/lib/ai_review_common/verdict.py": ("adapt_local_axis_verdict",),
    "src/copilot-cli/lib/claude_hook_dispatch.py": ("_run_group",),
    "src/copilot-cli/lib/github_core/body_file.py": ("_check_opened_body",),
    "src/copilot-cli/lib/hook_dispatch.py": ("run_dispatch",),
    "src/cursor/lib/ai_review_common/verdict.py": ("adapt_local_axis_verdict",),
    "src/cursor/lib/github_core/body_file.py": ("_check_opened_body",),
    "src/muse/lib/ai_review_common/verdict.py": ("adapt_local_axis_verdict",),
    "src/muse/lib/github_core/body_file.py": ("_check_opened_body",),
    "tests/build_scripts/test_github_url_routing_contract.py": ("_validate_routing_table",),
    "tests/ci/test_merge_group_readiness.py": ("test_structural_negative_controls",),
    "tests/ci/test_validation_scripts_are_reachable.py": ("_execution_string_literals",),
    "tests/integration/test_vendored_install.py": (
        "test_no_runtime_dependency_on_agents_or_scripts_in_lib",
    ),
    "tests/test_analyst_skill_resolution.py": ("_is_affirmative_directive",),
}
