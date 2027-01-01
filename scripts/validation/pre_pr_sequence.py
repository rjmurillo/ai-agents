#!/usr/bin/env python3
# taste-lint: ignore file-size
#
# file-size suppression rationale: this module is a registration sequence, not
# logic. It holds one function whose body is ordered ``run_validation`` calls,
# so its line count tracks how many gates the project has, not how hard the
# module is to read. The rule's own remediation (extract helpers) does not
# apply: the docstring below records that this file was itself extracted from
# ``pre_pr.py`` for the same ceiling. The real fix is a table-driven registry
# (issue #4285), which is out of scope for the change that crossed the line.
"""Ordered pre-PR validation sequence (extracted from ``pre_pr.py``, Issue #3073).

Holds ``run_all_validations``: the ordered list of gates that ``pre_pr.main()``
used to inline. Extracted so ``pre_pr.py`` stays under the module size ceiling
while a new governance gate is added.

The sequence is data. ``_SEQUENCE`` is a tuple of ``_Gate`` rows read top to
bottom by one loop, so ordering is visible as a list rather than inferred from
408 lines of call sites (issue #4285). Adding a gate is a one-line edit, and the
module's length now tracks how many gates exist without pretending to measure
complexity.

Validators are imported directly from the ``checks_*`` sibling modules, not from
``pre_pr``: ``pre_pr`` runs as ``__main__`` when invoked as a script, so
``from pre_pr import ...`` would import a second copy of that module.
The caller injects ``run_validation`` and ``ValidationState`` to avoid a cycle.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from active_plan_closeout import validate_active_plan_closeout
from check_adr_exception_markers import validate_adr_exception_markers
from check_adr_lifecycle import validate_adr_lifecycle
from check_adr_links import validate_adr_links
from check_adr_supersession_citations import validate_adr_supersession_citations
from check_agent_delegation import validate_agent_delegation
from check_agent_skill_docs import (
    validate_agent_skill_docs,
    validate_skill_page_freshness,
)
from check_agent_success_criterion import validate_agent_success_criterion
from check_agent_tree_frontmatter import validate_agent_tree_frontmatter
from check_agents_write_targets import validate_agents_write_targets
from check_bypass_allowlist import validate_bypass_allowlist
from check_citation_freshness import validate_citation_freshness
from check_doc_date_drift import validate_doc_date_drift
from check_doc_interpreter_portability import validate_doc_interpreter_portability
from check_duplicate_test_helpers import validate_duplicate_test_helpers
from check_equivalence_predicates import validate_equivalence_predicates
from check_generated_staleness import validate_generated_staleness
from check_git_hook_health import validate_git_hook_health
from check_host_marketplaces import validate_host_marketplaces
from check_in_root_worktrees import validate_in_root_worktrees
from check_index_line_endings import validate_index_line_endings
from check_io_portability import validate_io_portability
from check_md_links import validate_md_links
from check_measurement_anchoring import validate_measurement_anchoring
from check_nested_tests import validate_no_nested_tests
from check_orchestrator_vocabulary import validate_orchestrator_vocabulary
from check_promotion_exceptions import validate_promotion_exceptions
from check_push_lock_paths import validate_push_lock_paths
from check_required_context_conditions import validate_required_context_conditions
from check_rule_adr_citations import validate_rule_adr_citations
from check_serena_memory_worktree_scope import (
    validate_serena_memory_worktree_scope,
)
from check_skill_adr_bindings import validate_skill_adr_bindings
from check_skill_output_envelopes import validate_skill_output_envelopes
from check_skill_raw_gh import (
    # Issue #7865: shipped skills told agents to run raw gh.
    validate_skill_raw_gh,
)
from check_skill_reference_review import validate_skill_reference_review
from check_skill_shell_placeholders import validate_skill_shell_placeholders
from check_skill_tree_layout import validate_skill_tree_layout
from check_skill_trigger_resolution import validate_skill_trigger_resolution
from check_subprocess_encoding import validate_subprocess_encoding
from check_template_repo_refs import validate_template_repo_refs
from check_test_tree_writes import validate_test_tree_writes
from check_tmp_worktrees import validate_tmp_worktrees
from check_unreachable_code import validate_unreachable_code
from check_unused_arguments import validate_unused_arguments
from check_worktree_recipes import validate_worktree_recipes
from checks_agent_budget import validate_agent_description_budget
from checks_ci_parity import (
    validate_adr_uniqueness,
    validate_agent_registry,
    validate_agent_skill_discriminator,
    validate_agent_skill_doc_review,
    validate_closure_manifest,
    validate_correction_cases,
    validate_dependency_drift,
    validate_hook_contracts,
    validate_import_boundaries,
    validate_memory_placement,
    validate_passive_context_budget,
    validate_placeholder_identity,
    validate_plugin_frontmatter_self_containment,
    validate_python3_entrypoints,
    validate_route_scenario_coverage,
    validate_security_suppressions_diff,
    validate_sha_pinning,
    validate_skill_description_budget,
    validate_skill_rewrite_evidence,
    validate_skillbook,
    validate_tracked_conflict_markers,
    validate_unused_dependencies,
)
from checks_coverage import validate_review_marker
from checks_dash import validate_dash_prohibition
from checks_duplicate_code import validate_duplicate_code
from checks_mypy import validate_mypy_changed_files
from checks_plugin import (
    validate_agent_content_parity,
    validate_agent_source_parity,
    validate_colocated_skill_tests,
    validate_copilot_agent_frontmatter,
    validate_hook_anchoring,
    validate_lefthook_installed,
    validate_plugin_version_bump,
    validate_shipped_skill_routes,
    validate_workflow_local_run,
)
from checks_portability import (
    validate_agent_template_drift,
    validate_hook_template_drift,
    validate_host_neutral_dispatch,
    validate_plugin_root_interpreter,
    validate_projection_invariants,
    validate_rule_lossless_fixtures,
    validate_rule_template_drift,
    validate_skill_contract_tests,
    validate_skill_md_exec_portability,
    validate_skill_resolver_anchoring,
    validate_skill_script_portability,
    validate_skill_template_drift,
)
from checks_ratchet import validate_count_ratchets
from checks_spec import (
    validate_agent_catalog,
    validate_build_gates,
    validate_canonical_citations,
    validate_commands_retired,
    validate_doc_accuracy_same_pr,
    validate_model_pins,
    validate_orchestrator_citations,
    validate_retired_ownership_claims,
    validate_rule_activation_coverage,
    validate_skill_md_portability,
    validate_skill_memory_references,
    validate_skill_shells,
    validate_skill_skip_clauses,
    validate_spec_contradiction,
    validate_spec_id_uniqueness,
    validate_sync_registry,
    validate_traceability,
    validate_vendor_portability,
)
from checks_tooling import (
    validate_agent_drift,
    validate_always_on_corpus_claims,
    validate_capability_graph_declarations,
    validate_ci_dependency_pins,
    validate_copilot_version_pin,
    validate_effective_context_ratchet,
    validate_external_contract_records,
    validate_instruction_budget,
    validate_instruction_bytes,
    validate_markdown_lint,
    validate_nl_structural_debt_ratchet,
    validate_path_normalization,
    validate_rule_scope_declarations,
    validate_session_end,
    validate_skill_artifact_flow_declarations,
    validate_skill_routing_roles_declarations,
    validate_workflow_yaml,
    validate_yaml_style,
)
from citation_reverse_pass import validate_citation_reverse_pass
from stale_script_refs import validate_stale_script_refs
from validate_argument_hint import validate_argument_hint
from validate_design_review import validate_design_review_frontmatter
from validate_no_orphaned_build_deferrals import validate_no_orphaned_build_deferrals
from validate_python_syntax import validate_python_syntax

# The typed evidence contract (issue #5635). PACKAGE path, matching ``pre_pr.py``: a flat
# ``import evidence`` and a package ``import scripts.validation.evidence`` yield two distinct
# ``EvidenceState`` enums, so the sequence and the runner must resolve the same one.
from scripts.validation.evidence import (
    REASON_ALREADY_RUN,
    REASON_CI_OWNED,
    REASON_NOT_SELECTED,
    REASON_QUICK_MODE,
    CheckOutcome,
    GateResult,
)
from scripts.validation.skill_frontmatter import validate_skill_frontmatter

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable


class _ValidationStateLike(Protocol):
    """Structural view of ``pre_pr.ValidationState`` the sequence writes to.

    Typed structurally rather than imported from ``pre_pr`` so this module never
    references ``pre_pr``. ``pre_pr`` imports this module; a back-reference would
    make mypy resolve ``pre_pr`` under two module names (Issue #3073).

    ``record`` is the only write. The counters move
    with the recorded state inside it, so a row the sequence short-circuits
    still appears in the summary with its reason code instead of incrementing a
    counter and vanishing (issue #5635). Before that, this Protocol also
    required ``total`` and ``skipped`` because the short-circuit incremented
    them directly; requiring them now would constrain implementers over fields
    this module never reads.

    ``hides`` is the one read the sequence makes beyond ``record`` (issue #6734):
    under ``--compact``, ``pre_pr_state.is_quiet`` decides which rows print.
    """

    def hides(self, outcome: CheckOutcome) -> bool:
        """Return True when the compact mode leaves ``outcome`` unprinted."""
        ...

    def record(self, name: str, outcome: CheckOutcome) -> CheckOutcome:
        """Append one gate's typed outcome and update its state counter."""
        ...


FAST_STAGE_RAN_ENV = "AI_AGENTS_PRE_PR_FAST_STAGE_RAN"

#: The CI job that runs whole-tree gates instead of each developer's push
#: (ADR-135). It calls ``pre_pr.py --ci-owner`` with this value, so the rows
#: below are the one list of what the hook skips and what CI runs.
CI_GATES_JOB = "pytest.yml pre-pr-gates"


@dataclass(frozen=True)
class _Gate:
    """One row of the ordered sequence.

    ``run`` receives the repo root and the parsed CLI namespace and returns the
    validator's pass/fail. Taking both keeps every row the same shape, so the
    three gates that need more than a repo root do not need a second mechanism.

    ``skip_when_quick`` maps to ``run_validation(..., skip=...)``, which records a
    SKIP result. That is the only per-gate skip mechanism. A second one,
    ``skip_flag``, named an ``args`` attribute that bypassed ``run_validation``
    entirely; it existed for ``--skip-tests``, which was removed with the Pester
    stage, and no gate in ``_SEQUENCE`` ever set it. Both are gone. A new gate
    that must be skippable uses ``skip_when_quick`` so the skip is recorded.

    ``already_run_by`` names an unconditional pre-push fast-stage job that runs
    the same whole-tree check. The piped hook cannot start pre-pr-validation
    unless that job passed. Direct and CI callers leave
    :data:`FAST_STAGE_RAN_ENV` unset and run the full sequence.

    ``ci_owned_by`` names the CI workflow job(s) that own this heavy whole-tree
    check. When :data:`FAST_STAGE_RAN_ENV` is ``"1"`` (pre_pr runs inside the
    pre-push hook) the gate is recorded as SKIP with ``REASON_CI_OWNED`` and a
    detail naming the CI job. Direct and CI callers leave the env unset and run
    it. ``--ci-owner JOB`` runs only the gates that name ``JOB``, which is how the
    ``pre-pr-gates`` job runs them. Unlike ``already_run_by``, no local job
    proved the check, so the skip is not quiet under ``--compact``. A gate sets
    at most one of the two fields.
    """

    name: str
    run: Callable[[Path, argparse.Namespace], GateResult]
    skip_when_quick: bool = False
    already_run_by: str = ""
    ci_owned_by: str = ""
    notes: str = field(default="", repr=False)


def _root_only(
    validator: Callable[[Path], GateResult],
) -> Callable[[Path, argparse.Namespace], GateResult]:
    """Adapt a ``validate_x(repo_root)`` validator to the uniform gate signature.

    The validator is resolved by name at call time, not captured at import.
    ``_SEQUENCE`` is built once at module import, so capturing the function
    object would freeze it and a wiring test that rebinds the module attribute
    could never observe the call. Per-consumer wiring tests are required here
    (``rule-testing.md`` SHOULD 6), so the indirection is what keeps them able to
    fail.
    """

    name = validator.__name__

    def _run(repo_root: Path, _args: argparse.Namespace) -> GateResult:
        current = cast("Callable[[Path], GateResult]", globals().get(name, validator))
        return current(repo_root)

    return _run


def _run_orphaned_build_deferrals(repo_root: Path, _args: argparse.Namespace) -> bool:
    """Honor ``GH_REPO`` so the gate can run against a different upstream.

    The validator keeps the canonical default when ``GH_REPO`` is unset, so the
    override is passed positionally only when the environment supplies one.
    """
    deferral_repo = os.environ.get("GH_REPO")
    return bool(
        validate_no_orphaned_build_deferrals(
            repo_root / "build" / "scripts" / "build_all.py",
            *([deferral_repo] if deferral_repo else []),
        )
    )


def _run_copilot_routing_exclusions(repo_root: Path, _args: argparse.Namespace) -> GateResult:
    """Import lazily; ``run_validation`` turns any raise into a recorded failure.

    The previous shape wrapped both the import and the ``run_validation`` call in
    one ``try``, so a raise from the runner would have run the gate a second time
    and double-counted ``state.total``. Importing inside the callback keeps the
    failure path to one record and reports the real import error rather than a
    fixed string.
    """
    from checks_copilot import validate_copilot_routing_exclusions

    outcome: GateResult = validate_copilot_routing_exclusions(repo_root)
    return outcome


_SEQUENCE: tuple[_Gate, ...] = (
    # Blocking parse gate over every tracked .py file (issue #2655). A
    # SyntaxError in a hook module wedges the CLI (the PreToolUse dispatcher
    # fails closed on import), and ruff/pytest never caught PR #2640 because
    # ruff is advisory and nothing imports those modules. Runs first and fast so
    # the cheapest, highest-impact defect is caught before anything slower.
    _Gate(
        "Python Syntax (compile gate)",
        _root_only(validate_python_syntax),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Second so the cheapest push-blocking signal arrives first. See the
    # checks_ratchet module docstring for why these run here (issue #4251).
    _Gate(
        "Count Ratchets",
        _root_only(validate_count_ratchets),
        ci_owned_by=(
            "pytest.yml count-ratchet-guard, pytest.yml test, pr-validation.yml validate-pr"
        ),
    ),
    _Gate(
        "Nested Test Detection",
        _root_only(validate_no_nested_tests),
        ci_owned_by=CI_GATES_JOB,
    ),
    _Gate(
        "Duplicate Test Helper Detection",
        _root_only(validate_duplicate_test_helpers),
        ci_owned_by=CI_GATES_JOB,
    ),
    _Gate("Python Duplicate Code Detection", _root_only(validate_duplicate_code)),
    _Gate(
        "Unused Dependency Detection",
        _root_only(validate_unused_dependencies),
        ci_owned_by=CI_GATES_JOB,
    ),
    _Gate("Dependency Version Drift", _root_only(validate_dependency_drift)),
    _Gate(
        "Unreachable Code Detection",
        _root_only(validate_unreachable_code),
        already_run_by="python-unreachable-statements",
    ),
    _Gate(
        "Unused Argument Detection",
        _root_only(validate_unused_arguments),
        already_run_by="python-unused-arguments",
    ),
    _Gate(
        "Subprocess Encoding Convention",
        _root_only(validate_subprocess_encoding),
        ci_owned_by=CI_GATES_JOB,
    ),
    _Gate(
        "Test Working Tree Writes",
        _root_only(validate_test_tree_writes),
        ci_owned_by=CI_GATES_JOB,
    ),
    _Gate(
        "Push Lock Path Agreement",
        _root_only(validate_push_lock_paths),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Blocks an index blob whose line endings contradict its gitattributes. Two
    # CRLF blobs under `* text=auto eol=lf` reached main and aborted every merge
    # that touched their paths, in worktrees nobody had edited. Both arrived via
    # the GraphQL createCommitOnBranch API, which uploads bytes verbatim and runs
    # neither the clean filter nor any local hook, so the index is the only place
    # the defect is visible and no upstream gate can be relied on instead.
    _Gate(
        "Index Line Endings",
        _root_only(validate_index_line_endings),
        ci_owned_by="pytest.yml line-endings-guard",
    ),
    # Blocks a tracked prescription that tells a reader to create a worktree
    # under /tmp or inside the checkout, against universal.md MUST NOT 6. Issue
    # #5111: the rule, a Serena memory, and a prior incident all already
    # existed, and six violations still accumulated, because nothing read the
    # recipes.
    _Gate(
        "Worktree Recipe Destinations",
        _root_only(validate_worktree_recipes),
        ci_owned_by=CI_GATES_JOB,
    ),
    _Gate(
        "Legacy .agents Write Targets",
        _root_only(validate_agents_write_targets),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Advisory companion to the gate above: the same rule measured against the
    # machine rather than the tree. Reports worktrees sitting under /tmp
    # (including orphans git no longer lists) and a low /tmp free-space floor.
    # Never fails; see the validator's docstring for why machine state does not
    # get to block a push. Issue #5111.
    _Gate("Temp-filesystem Worktrees (advisory)", _root_only(validate_tmp_worktrees)),
    # Advisory sibling of the gate above, same reasoning, other half of the
    # rule: worktrees inside a checkout of this repository, including the
    # nested `.claude/worktrees/` copies the harness creates. Each one
    # multiplies every recursive scan by one full checkout. Never fails; see the
    # validator's docstring. Issue #4702.
    _Gate("In-root Worktrees (advisory)", _root_only(validate_in_root_worktrees)),
    # Advisory sibling of the Temp-filesystem gate, same reasoning, different subject:
    # an untracked .serena/memories/**/*.md file in another linked worktree,
    # the symptom of issue #5061 (Serena's MCP server resolves its project
    # root at activation time, not per call, so a worktree-scoped subagent's
    # write_memory can land in a different checkout entirely). Never fails;
    # see the validator's docstring for why another worktree's uncommitted
    # state does not get to block this push.
    _Gate(
        "Serena Memory Worktree Scope (advisory)",
        _root_only(validate_serena_memory_worktree_scope),
    ),
    _Gate("Session End Validation", _root_only(validate_session_end)),
    # Type-check changed Python files with ratchet semantics (issue #4674).
    # Surfaces regressions at pre-PR time rather than waiting for push CI.
    _Gate("Mypy Changed Files (ratchet)", _root_only(validate_mypy_changed_files)),
    _Gate("Markdown Linting", _root_only(validate_markdown_lint)),
    _Gate("Workflow YAML Validation", _root_only(validate_workflow_yaml)),
    # Advisory lint over the workflows that produce a pinned required context
    # (ADR-101 requirement 1). Reports a step or job `if:` that reads another
    # job's output, the event name or the actor, and a pinned context with no
    # producer or more than one. Never fails: it is P0 code the gated pull
    # request can edit, and the live corpus carries findings this gate does not
    # own. See the module docstring for what it cannot see. Issue #5245.
    _Gate(
        "Required-Context Conditions (advisory)",
        _root_only(validate_required_context_conditions),
    ),
    # Fails when the pinned @github/copilot version is missing, unparseable, or
    # known-bad (0.0.397). Issue #2630.
    _Gate("Copilot CLI Version Pin", _root_only(validate_copilot_version_pin)),
    # Fails when a hand-written pkg==version literal under .github/ contradicts
    # the pyproject constraint for that package (issue #3377). Two pytest pins
    # disagreed and one sat a major below the declared floor; a review then
    # proposed aligning the correct one down.
    _Gate("CI Dependency Pins", _root_only(validate_ci_dependency_pins)),
    # Ratcheted lifecycle gate over .project-toolkit/architecture/ADR-NNN-*.md (issue
    # #5191). Sits beside the DESIGN-REVIEW gate because both read frontmatter
    # in the same directory. Read-only: ADR-073 forbids rewriting prose.
    _Gate(
        "ADR Lifecycle Frontmatter (ratchet)",
        _root_only(validate_adr_lifecycle),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Resolves every markdown link naming an ADR, and checks that a link whose
    # text says ADR-NNN targets that number (issue #5197). Unwired, this gate
    # cannot stop the rot that produced the ADR-033 repairs it protects.
    _Gate(
        "ADR Link Resolution",
        _root_only(validate_adr_links),
        ci_owned_by=CI_GATES_JOB,
    ),
    _Gate(
        "Markdown Link Resolution",
        _root_only(validate_md_links),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Fails when a workflow's `# ADR-NNN Exception:` marker cites an ADR that does
    # not exist or that a later record retired (issue #5199). ADR-055 prescribed a
    # marker nothing read, and the retired spellings outlived their records.
    _Gate("ADR Exception Markers", _root_only(validate_adr_exception_markers)),
    # Resolves a skill's declared `metadata.adr` against that ADR's own status
    # (issue #5665). Sits with the other two ADR gates because it reads the same
    # frontmatter, but its subject is the consumer rather than the record: this
    # is the only one of the three that can fail on a file outside
    # `.project-toolkit/architecture/`. Ratcheted, because 16 skills already declare a
    # retired record and a hard gate would red every push until they are
    # repointed.
    _Gate(
        "Skill ADR Bindings (ratchet)",
        _root_only(validate_skill_adr_bindings),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Resolves an `ADR-NNN` citation in a rule file, any `AGENTS.md` or
    # `CLAUDE.md`, or an agent template or rendered agent, against that ADR's
    # record and status (issue #5200). The skill gate reads `metadata.adr`; this
    # one reads prose. A number with no tracked record fails, as does a citation
    # the classifier places as binding. Baselined by identity, like its siblings.
    _Gate(
        "Rule ADR Citations (ratchet)",
        _root_only(validate_rule_adr_citations),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Resolves an `ADR-NNN` citation inside a live ADR body against the cited
    # record's own status. The skill and rule ADR gates never read ADR bodies,
    # and the rule gate treats a `Related ...` heading as bibliography: that hid
    # ADR-107 naming superseded ADR-080 as the owner of `model:`. Only a mention
    # of a `superseded` record placed as current authority fails. Baselined by
    # identity, like its rule-file sibling.
    _Gate(
        "ADR Supersession Citations (ratchet)",
        _root_only(validate_adr_supersession_citations),
        ci_owned_by=CI_GATES_JOB,
    ),
    _Gate("Design Review Frontmatter", _root_only(validate_design_review_frontmatter)),
    # PR #1887 retrospective, Layer 2.
    _Gate("Build Command Exit Gates", _root_only(validate_build_gates)),
    # Fails when live docs command a removed script (issue #2916), the
    # PowerShell-to-Python migration regression behind issues #2914 and #2915.
    _Gate(
        "Stale Script References",
        _root_only(validate_stale_script_refs),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Every skill and agent needs a docs/ page and a README row, in the sibling
    # section order. PR #7416 and PR #7424 shipped skills with no page.
    _Gate(
        "Agent and Skill Reference Pages (docs/skills, docs/agents)",
        _root_only(validate_agent_skill_docs),
    ),
    # Advisory for changed skill facts without a page edit (agent-skill-docs MUST 2).
    _Gate("Skill Page Freshness (advisory)", _root_only(validate_skill_page_freshness)),
    _Gate("Skill Reference Review Dates (advisory)", _root_only(validate_skill_reference_review)),
    # A changed skill or agent source (SKILL.md, skill template, agent template, or rendered
    # agent) needs its page edited or named in a Docs-Reviewed: trailer (rule agent-skill-docs
    # MUST 2). PR #7572 left docs/skills/ship.md stale, and the fact check above did not flag it.
    _Gate("Agent and Skill Doc Review", _root_only(validate_agent_skill_doc_review)),
    # Fails when a line ADDED since the base ref cites a path-and-line
    # location that HEAD contradicts: file untracked, line out of range, or
    # the named anchor content living elsewhere. Automates the manual
    # git-grep gate canonical-source-mirror.md prescribes; mechanically
    # checkable claims were reaching paid AI review rounds instead (PR #5336
    # existed solely to repair four such citations; issue #5337).
    _Gate("Citation Freshness (added lines)", _root_only(validate_citation_freshness)),
    # Fails when a citation on an UNCHANGED line points into a file this
    # branch modified, renamed, or deleted, and the citation held at the
    # merge base but fails at HEAD. The added-lines gate above cannot see
    # these; a post-PR reviewer caught them by hand (PR #6689, PR #6584).
    _Gate("Citation Freshness (reverse pass)", _root_only(validate_citation_reverse_pass)),
    # Fails when a line ADDED since the base ref states a tree-state count
    # ("109 skills in `.claude/skills/`", "9,765 tracked files") with no commit
    # SHA, ISO date, or version tag on the line. A count is a measurement of
    # one commit; unanchored, a later reader cannot tell "still true" from
    # "was true once" (issue #5771).
    _Gate("Measurement Anchoring (added lines)", _root_only(validate_measurement_anchoring)),
    # Warns when a line ADDED since the base ref leaves a date or version out of
    # step: Last Updated against Next Review, one URL or tool with two years or
    # versions in a skill tree, or an as-of date older than a date added beside
    # it. PR #7428 bumped one citation and left two stale; PR #6925 bumped Last
    # Updated and left Next Review behind. Advisory: it returns a typed outcome.
    _Gate("Doc Date Drift (advisory, added lines)", _root_only(validate_doc_date_drift)),
    # Fails when a Python line ADDED since the base ref decodes text with the
    # platform locale (subprocess text mode or read_text/write_text/open with no
    # encoding) or creates a test symlink with no Windows skip. Cursor Bugbot
    # raised 85 such findings on PRs #6110 to #7380 that no gate here caught
    # (evals/third-party-review-gap/README.md).
    _Gate("IO Portability (added lines)", _root_only(validate_io_portability)),
    # Fails when a live doc tells a contributor to run a script with third-party
    # imports under a bare `python3`, which dies with ModuleNotFoundError on a
    # clean checkout. Issue #3791.
    _Gate(
        "Documented Interpreter Portability",
        _root_only(validate_doc_interpreter_portability),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Fails when a staleness-deferral exemption in build_all.py cites a CLOSED
    # tracking issue, the orphan signature that hid stale mirrors before #2780.
    # Issue #2770.
    _Gate("Orphaned Build Deferrals", _run_orphaned_build_deferrals),
    # The gate above reads deferral comments inside build_all.py's source. This
    # one asks the separate question CI asks: is the generated tree stale
    # against its inputs. Runs build/scripts/build_all.py --check (ADR-109 B5:
    # its lib step now covers the whole scripts/ -> plugin tree -> install
    # tree chain in one command, so there is no second script to run first).
    # Read-only.
    # Issue #5079: without it, a hand-edit to a generated file cleared every
    # local gate and the generator silently reverted it in CI (PR #5059).
    _Gate(
        "Generated Artifact Staleness",
        _root_only(validate_generated_staleness),
        ci_owned_by="validate-generated-agents.yml build-all-staleness",
    ),
    # ADR-108: a template-owned .claude/skills/<name>/SKILL.md that drifted
    # from templates/skills/<name>.SKILL.md.tmpl. Runs generate_skills.py
    # --validate, which never writes.
    _Gate("Skill Template Drift", _root_only(validate_skill_template_drift)),
    _Gate("Agent Template Drift", _root_only(validate_agent_template_drift)),
    _Gate("Rule Template Drift", _root_only(validate_rule_template_drift)),
    # Issue #6440: the hand-copied rule fixtures that test_rule_templates_lossless.py
    # compares against. build_all.py never refreshes them, so a rule edit failed
    # only in CI. On failure the gate prints the cp command per stale fixture.
    _Gate(
        "Rule Lossless Fixtures",
        _root_only(validate_rule_lossless_fixtures),
        ci_owned_by=CI_GATES_JOB,
    ),
    _Gate("Hook Template Drift", _root_only(validate_hook_template_drift)),
    _Gate("Spec ID Uniqueness", _root_only(validate_spec_id_uniqueness)),  # Issue #2068
    _Gate("Traceability", _root_only(validate_traceability)),
    # Issue #5636, decision D17: a SKIP_ toggle or continue-on-error step with no
    # allowlist entry, or an expired one, fails here before it fails in CI.
    _Gate(
        "Bypass Allowlist",
        _root_only(validate_bypass_allowlist),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Issue #5636, ADR-113 decision 8: a malformed promotion exceptions file or
    # a lapsed record fails here, not at the next release.
    _Gate("Promotion Exceptions", _root_only(validate_promotion_exceptions)),
    # The gates below run the validators that pull-request workflows run and
    # this sequence did not (issue #5676): a branch cleared every local gate and
    # then failed `Validate Generated Files` or `Validate PR`, both required.
    # tests/validation/test_pre_pr_covers_workflow_validators.py reads every
    # pull-request workflow and fails when one runs a validator that neither a
    # gate here nor that test's exemption table accounts for.
    _Gate("Agent Registry", _root_only(validate_agent_registry)),
    _Gate(
        "Plugin Frontmatter Self-Containment",
        _root_only(validate_plugin_frontmatter_self_containment),
    ),
    _Gate("Python3 Entrypoints", _root_only(validate_python3_entrypoints)),
    _Gate("GitHub Actions SHA Pinning", _root_only(validate_sha_pinning)),
    _Gate("ADR Number Uniqueness", _root_only(validate_adr_uniqueness)),
    _Gate("Agent-Skill Discriminator", _root_only(validate_agent_skill_discriminator)),
    _Gate("Hook Contracts", _root_only(validate_hook_contracts)),
    _Gate("Passive Context Budget", _root_only(validate_passive_context_budget)),
    _Gate("Skillbook Validation", _root_only(validate_skillbook)),
    # The aggregate skill description budget, which pytest asserts in the
    # pre-push test job. It took seconds to run and cost a rejected push when
    # pre_pr skipped it (issue #6426).
    _Gate("Skill Description Budget", _root_only(validate_skill_description_budget)),
    _Gate("Agent Description Budget", _root_only(validate_agent_description_budget)),
    # Module boundaries in pyproject.toml [tool.importlinter]. The pytest.yml
    # step and the pre-push import-boundaries job run the same command.
    _Gate(
        "Import Boundaries",
        _root_only(validate_import_boundaries),
        already_run_by="import-boundaries",
    ),
    # Advisory: the typed dependency closure of every pinned required context
    # (ADR-101 Phase 1, issue #5245). Prints the summary and any unresolved edge,
    # never fails; the job that binds runs from the default branch.
    _Gate(
        "Closure Manifest (advisory)",
        _root_only(validate_closure_manifest),
        ci_owned_by=CI_GATES_JOB,
    ),
    _Gate("Placeholder Identity", _root_only(validate_placeholder_identity)),
    _Gate(
        "Tracked Conflict Markers",
        _root_only(validate_tracked_conflict_markers),
        ci_owned_by=CI_GATES_JOB,
    ),
    _Gate("Security Suppressions Diff", _root_only(validate_security_suppressions_diff)),
    # ADR-127 decision 9: a gated skill rewrite needs eval results whose
    # identities match HEAD and whose per-run labels recompute to PASS. Blocks
    # only gated changes; every other prompt edit stays advisory (ADR-057).
    _Gate("Skill Rewrite Evidence (ADR-127)", _root_only(validate_skill_rewrite_evidence)),
    _Gate(
        "Correction Eval Cases",
        _root_only(validate_correction_cases),
        ci_owned_by=CI_GATES_JOB,
    ),
    _Gate("Memory Placement", _root_only(validate_memory_placement)),
    # The eight gates below are the eight validators the CI job
    # "Validate Vendor Portability" runs. They are kept together, and
    # tests/validation/test_pre_pr_covers_vendor_portability.py reads that
    # workflow and fails when the job gains a validator this sequence does not
    # run. Four of them were missing until issue #5670: pre_pr reported all 65
    # gates green on a branch whose new skill script failed
    # check_skill_portability, so the required job went red after the push.
    #
    # No new hard-coded upstream-only paths (issue #2050).
    _Gate(
        "Vendor Portability",
        _root_only(validate_vendor_portability),
        ci_owned_by=CI_GATES_JOB,
    ),
    # The same rule per skill script, keyed on skill_portability_baseline.json.
    _Gate(
        "Skill Script Portability",
        _root_only(validate_skill_script_portability),
        ci_owned_by=CI_GATES_JOB,
    ),
    # The same rule over .md path refs (issue #2050).
    _Gate(
        "Skill Markdown Portability",
        _root_only(validate_skill_md_portability),
        ci_owned_by=CI_GATES_JOB,
    ),
    # The subset of those .md refs a reader would execute (issue #2838).
    _Gate(
        "Skill Markdown Exec Portability",
        _root_only(validate_skill_md_exec_portability),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Codex and Muse skills name each host's tool, never a bare Task( (#7226).
    _Gate(
        "Host-Neutral Dispatch",
        _root_only(validate_host_neutral_dispatch),
        ci_owned_by=CI_GATES_JOB,
    ),
    # A SKILL.md resolver must not be able to select an out-of-repo copy.
    _Gate("Skill Resolver Anchoring", _root_only(validate_skill_resolver_anchoring)),
    # A plugin-root skill invocation must be bare `python3` with a
    # stdlib-only target; `uv run python` has no lock file to resolve in a
    # vendored install (issue #5949).
    _Gate(
        "Plugin-Root Interpreter",
        _root_only(validate_plugin_root_interpreter),
        ci_owned_by=CI_GATES_JOB,
    ),
    # ADR-107 invariants 6 (allowed-tools set) and 8 (Exit Codes table) hold
    # between the committed Claude skill and its Copilot CLI projection for the
    # push-pr and security-scan pilots. Issue #5687.
    _Gate("Projection Invariants (ADR-107)", _root_only(validate_projection_invariants)),
    # A documented exit code with no test binding it is prose, and prose
    # does not go red.
    _Gate(
        "Skill Contract Tests",
        _root_only(validate_skill_contract_tests),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Skill dir with tracked content but no SKILL.md (issue #2677). Catches an
    # "invisible" skill the catalog still counts after a prune removed its
    # SKILL.md but left tracked files behind.
    _Gate(
        "Skill Shell Detection",
        _root_only(validate_skill_shells),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Fails when a multi-member leading-token skill family lacks a well-formed
    # route to a real sibling. Issue #3484.
    _Gate("Skill SKIP Clause Routing", _root_only(validate_skill_skip_clauses)),
    # Fails when a skill or agent instruction commands read_memory or
    # edit_memory on a name that resolves to no tracked memory. Issue #4897:
    # pr-comment-responder's BLOCKING Phase 0 named an unscoped memory, so the
    # blocking step failed for any agent that ran the instruction literally.
    _Gate(
        "Skill Memory References",
        _root_only(validate_skill_memory_references),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Fails when a user-invocable command reappears under a plugin root.
    # ADR-064 / issue #5632: the command-to-skill bridge is gone, so such a
    # file ships to Claude Code and to nothing else, and no skill gate scans
    # the directory it sits in. Placed after the skill-validator cluster, not
    # inside it: Skill Memory References pins that it runs immediately after
    # Skill SKIP Clause Routing.
    _Gate("Commands Retired (ADR-064)", _root_only(validate_commands_retired)),
    # Fails when a doc or docstring repeats an ownership claim ADR-109 retired
    # (agent trees called hand-maintained, flat src/claude paths, PowerShell
    # test docs). Issue #5788: no other gate reads prose, so the claims
    # outlived the migration by weeks.
    _Gate(
        "Retired Ownership Claims (ADR-109)",
        _root_only(validate_retired_ownership_claims),
    ),
    # Builds envelopes with the real skill-output producers and asks
    # scripts/validate_skill_output.py to accept each, then proves the validator
    # still rejects a malformed one. Until issue #5299 no gate ran that validator.
    _Gate("Skill Output Envelope", _root_only(validate_skill_output_envelopes)),
    # Block new test files colocated in customer-shipped skill dirs. Issue #4838.
    _Gate("Colocated Skill Tests", _root_only(validate_colocated_skill_tests)),
    # Ratchet (issue #3457). Fails when a rule or skill has no activation
    # scenario and is not baselined, or when a scenario points at a deleted
    # artifact. Fail-closed on any config or structural fault so an unmeasured
    # artifact never reads as clean.
    _Gate("Rule Activation Coverage", _root_only(validate_rule_activation_coverage)),
    # The same workflow's route-change step: a new or changed autoplan route
    # needs an edited scenario in autoplan.json. Issue #6291.
    _Gate("Route Scenario Coverage", _root_only(validate_route_scenario_coverage)),
    # Copilot shipped skills must not route to an excluded skill name
    # (templates/platforms/copilot-cli.yaml).
    _Gate("Copilot Routing Exclusions", _run_copilot_routing_exclusions),
    _Gate("Sync Registry Provenance", _root_only(validate_sync_registry)),  # Issue #1909
    # docs/agent-catalog.md vs templates/agents/ (issue #1904).
    _Gate("Agent Catalog Drift", _root_only(validate_agent_catalog)),
    # Fails when a routing table in a shipped tree points at a skill that tree
    # does not ship. Issue #2026 coordination drift.
    _Gate(
        "Shipped Skill Routes",
        _root_only(validate_shipped_skill_routes),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Heuristic; soft warn unless STRICT_CANONICAL_CHECK=1. PR #1887
    # retrospective, Layer 4.
    _Gate(
        "Canonical Citation Check",
        _root_only(validate_canonical_citations),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Fails when a backtick path citation in .claude/skills/review/resources/pr-quality.md
    # points to a file that no longer exists. Issue #1966.
    _Gate("Orchestrator Citation Check", _root_only(validate_orchestrator_citations)),
    # Branch-wide em/en-dash check (issue #1923, REQ-006-AC7). Deferred to the
    # unconditional `dash-prohibition` fast-stage job (issue #5086) so the
    # repository's most-flagged defect class fails a push in seconds rather
    # than after pytest. Direct and CI callers leave FAST_STAGE_RAN_ENV unset
    # and still run it here.
    _Gate(
        "Em/en-dash Prohibition",
        _root_only(validate_dash_prohibition),
        already_run_by="dash-prohibition",
    ),
    # Advisory (issue #1920). Catches the PR #1897 round-7 loop (linked issue
    # claims one model tier, committed agent frontmatter ships another) locally
    # instead of after each push.
    _Gate("Spec Contradiction Check", _root_only(validate_spec_contradiction)),
    # ADR-080, warn mode (issue #3073). Advisory gate wrapping
    # check_model_pins.py --mode warn. Surfaces unpinned or mismatched model
    # references locally; warn mode never blocks (enforcement stays in CI), but a
    # config error (exit 2) still fails.
    _Gate("Model Pin Governance (warn)", _root_only(validate_model_pins)),
    # Advisory: prose that drifts from code changed in the same diff
    # (doc_accuracy.py --same-pr, phase 1 only). Findings print, never block.
    # Measured 2026-11-19 on this branch vs origin/main (34 changed files): 5.4s wall.
    _Gate("Doc Accuracy Same-PR (advisory)", _root_only(validate_doc_accuracy_same_pr)),
    # Advisory warning when every tracking issue on an active execution plan is
    # closed, so stale plans do not silently refill .project-toolkit/plans/active/.
    # Issue #3426.
    _Gate("Active Plan Closeout Advisory", _root_only(validate_active_plan_closeout)),
    _Gate("YAML Style Validation", _root_only(validate_yaml_style), skip_when_quick=True),
    _Gate(
        "Path Normalization",
        _root_only(validate_path_normalization),
        skip_when_quick=True,
        ci_owned_by=CI_GATES_JOB,
    ),
    _Gate("Agent Drift Detection", _root_only(validate_agent_drift), skip_when_quick=True),
    # Changed-together sibling check; cheap, always on.
    _Gate(
        "Agent Content Parity (.claude/agents vs src/claude)",
        _root_only(validate_agent_content_parity),
    ),
    # Compares the three hand-written agent sources, not the generated trees.
    # ADR-107 M3, issue #5688; contract in GENERATOR-FILES.md.
    _Gate("Agent Source Parity", _root_only(validate_agent_source_parity)),
    # The predicate table in GENERATOR-FILES.md: legal values, gate scripts that
    # exist, none rows with an issue and a live expiry, and the none count
    # ratchet. ADR-107 M1, issue #5686.
    _Gate("Equivalence Predicates", _root_only(validate_equivalence_predicates)),
    # The Claude Code plugin loader registers every .md under .claude/agents/ as
    # a dispatchable subagent, frontmatter or not. Issue #4813 answered the same
    # five files by narrowing our own validator globs, which taught CI to look
    # away and left the loader untouched. This gate fails instead. Issue #5493.
    _Gate(
        "Agent Tree Frontmatter (.claude/agents)",
        _root_only(validate_agent_tree_frontmatter),
    ),
    # A worker's "you CANNOT delegate" prose must match a tool grant that
    # withholds Agent; Claude Code lets subagents spawn subagents otherwise.
    # Issue #5184; contract is MUST 9 in templates/rules/claude-agents.md.
    _Gate("Agent Delegation (src/claude/agents)", _root_only(validate_agent_delegation)),
    # ADR-065: every agent declares the signal a router retries on, and the
    # router agents carry no supervisor vocabulary. Issue #7639; contract is the
    # Success Criterion section of templates/rules/claude-agents.md.
    _Gate(
        "Agent Success Criterion (src/claude/agents)",
        _root_only(validate_agent_success_criterion),
    ),
    _Gate("Router Vocabulary (orchestrator)", _root_only(validate_orchestrator_vocabulary)),
    # A loose file directly under .claude/skills/ registers as a skill named after
    # the file (issue #5503, CLAUDE.md registered as skill "CLAUDE").
    _Gate(
        "Skill Tree Layout (.claude/skills)",
        _root_only(validate_skill_tree_layout),
    ),
    # GP-003 and claude-agents.md MUST 2: every SKILL.md in every shipped tree
    # carries name, description, a top-level SemVer version, and a license.
    # The validator had no caller before this row.
    _Gate("Skill Frontmatter (all skill trees)", _root_only(validate_skill_frontmatter)),
    # Vendored installs cannot resolve this repository's issue or PR numbers, and
    # the numbers can collide with the consumer's own issues.
    _Gate(
        "Template Repo References (templates/skills, templates/agents)",
        _root_only(validate_template_repo_refs),
    ),
    # The skill loader rewrites a bare $<digit> in a shell fence into the
    # invocation arguments, e.g. awk substr($0, 10) (issue #6743).
    _Gate(
        "Skill Shell Placeholders (.claude/skills)",
        _root_only(validate_skill_shell_placeholders),
    ),
    # Each root host marketplace file must name a real plugin tree whose manifest
    # name matches the listing (ADR-115 Decision 11).
    _Gate("Host Marketplaces", _root_only(validate_host_marketplaces)),
    # A source change requires a plugin.json bump (issue #2118).
    _Gate("Plugin Version Bump", _root_only(validate_plugin_version_bump)),
    # Claude and Copilot plugin hooks.json must anchor to the plugin root. Bare
    # paths regressed Copilot CLI in #2205, and the same trap exists on Claude.
    _Gate("Hook Anchoring (Claude + Copilot)", _root_only(validate_hook_anchoring)),
    # Copilot agent frontmatter must parse as YAML (#2491 through #2496): an
    # unquoted description embedding colon-bearing examples makes Copilot fail to
    # load the agent.
    _Gate("Copilot Agent Frontmatter", _root_only(validate_copilot_agent_frontmatter)),
    # Argument-hint frontmatter must be a bracket-safe string scalar: adjacent
    # optional groups (e.g. ``[a] [b]``) make Copilot CLI parse separate flow
    # nodes. Canonical CI source: .github/workflows/validate-generated-agents.yml,
    # step "Validate Copilot agent frontmatter (issues #2491-#2497, #2500)", which
    # runs doc-interpreter-portability: verbatim CI quote; CI installs deps
    # system-wide verbatim: ``python3 scripts/validation/validate_argument_hint.py``.
    # This local check calls validate_argument_hint() over the same default scan
    # surface.
    _Gate(
        "Argument-Hint Frontmatter",
        _root_only(validate_argument_hint),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Deeper than the gate below, and adjacent so neither reads as covering the
    # other. "Lefthook Installed" verifies the configured runtime can start;
    # this asks whether git will read the installed shim at all. A
    # core.hooksPath pointing at a missing directory makes git run no hook and
    # print no warning, which is how the PR #5059 hand-edit reached CI instead
    # of being refused at push time. Issue #5090; the same repair already
    # drifted back once after 2026-07-19.
    _Gate("Git Hook Health (core.hooksPath)", _root_only(validate_git_hook_health)),
    # Local clones must resolve the pinned runtime. Skipped under CI, where
    # workflows invoke validation directly. Do not use `check-install` here:
    # its shared checksum belongs to whichever branch installed last (#4789).
    _Gate("Lefthook Installed", _root_only(validate_lefthook_installed)),
    # actionlint plus gh act dry-run for changed workflows.
    _Gate("Workflow Local Run", _root_only(validate_workflow_local_run)),
    # Advisory by default; /ship blocks (issue #1938). Reports whether HEAD
    # carries a SHA-bound Reviewed-By: /review@... marker.
    _Gate("Review Marker (SHA-bound /review)", _root_only(validate_review_marker)),
    # Always-on non-regression ratchet (issue #3419) on the summed bytes of
    # language-universal .github/instructions/*.instructions.md files, so the
    # always-on corpus cannot grow silently on a new all-language rule.
    _Gate("Instruction Budget (always-on)", _root_only(validate_instruction_budget)),
    # Per-fixture activated-bytes ratchet (issue #5400): the bytes each of six
    # scripted routing scenarios loads, including skill and agent capability
    # dependencies. The gate above sees only always-on bytes per language. The
    # same run also holds each agent file under AGENT_CEILINGS_BYTES (spawn cost).
    _Gate(
        "Instruction Bytes (per-fixture)",
        _root_only(validate_instruction_bytes),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Pins the always-on membership in model-context-doctrine.md to the generated
    # trees. The budget gate above checks a ceiling; this gate checks which rules
    # the doctrine doc lists and rejects byte figures there, so a membership
    # change surfaces locally in under 0.5 seconds instead of 17 minutes later
    # in CI. Issue #4285.
    _Gate(
        "Always-on Corpus Claims",
        _root_only(validate_always_on_corpus_claims),
        ci_owned_by=CI_GATES_JOB,
    ),
    # The two gates above read the generated .github/instructions/ tree, where a
    # rule scoped with a key Claude Code ignores still looks correctly scoped.
    # This one reads .claude/rules/ and refuses applyTo:, globs:, or
    # alwaysApply:, the source-side leak that put 25,527 bytes of code-only rule
    # into every doc-only session. Issue #4871.
    _Gate("Rule Scope Declarations (paths:)", _root_only(validate_rule_scope_declarations)),
    # Refuses a broken capability edge before it reaches review: a dependency
    # that names no owner, two owners for one policy, a cycle, or a consumer
    # that copied the policy it claims to depend on (ADR-110, issue #5396).
    _Gate(
        "Capability Graph (metadata.capability)",
        _root_only(validate_capability_graph_declarations),
    ),
    # Checks the short provenance record a load-bearing external contract
    # carries beside its consumer: closed field list, a real re-check path for
    # empirical evidence, no pasted source text. A file with no record passes
    # (issue #5415).
    _Gate(
        "External Contract Records (external-contract)",
        _root_only(validate_external_contract_records),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Ratchets authored duplicate normative blocks and stale derived counts in
    # natural-language artifacts; generated mirrors are excluded (issue #5397).
    _Gate(
        "NL Structural Debt Ratchet",
        _root_only(validate_nl_structural_debt_ratchet),
        ci_owned_by=CI_GATES_JOB,
    ),
    # Refuses a skill template with no `metadata.routing` block, an invalid
    # role, a role/invoker contradiction, a missing explicit-only rationale,
    # or a deprecated skill with no resolvable retirement key (REQ-038,
    # issue #5384).
    _Gate(
        "Skill Routing Roles (metadata.routing)",
        _root_only(validate_skill_routing_roles_declarations),
    ),
    # Refuses a malformed typed `inputs`/`outputs` declaration, an unresolved
    # or doubly produced artifact, and lifecycle skills whose declared data
    # does not connect in LIFECYCLE_ORDER or disagrees with their Handoff
    # line (ADR-123).
    _Gate(
        "Skill Artifact Flow (metadata.inputs/outputs)",
        _root_only(validate_skill_artifact_flow_declarations),
    ),
    # Ratchet: each trigger phrase a skill description advertises must route
    # through the autoplan resolver to that skill, never to a sibling or to
    # `none`. Born from adr-generator advertising "write an ADR" with no
    # intents, so autoplan never selected it.
    _Gate(
        "Skill Trigger Phrase Resolution (ratchet)",
        _root_only(validate_skill_trigger_resolution),
    ),
    # Non-regression ratchet on path-local effective context (SPEC-4880,
    # issue #4880): the nested AGENTS.md/CLAUDE.md bytes a harness loads for
    # five frozen targets, which the instruction-budget and rule-scope gates
    # above cannot see because they measure the generated .github/
    # instructions/ tree and .claude/rules/, not a directory's own AGENTS.md
    # or CLAUDE.md. `.github/AGENTS.md` regrew from 5,008 to 24,932 bytes with
    # no gate catching it; this is that gate.
    _Gate(
        "Path-Local Effective Context Ratchet",
        _root_only(validate_effective_context_ratchet),
    ),
    # Fails when a shipped SKILL.md tells an agent to run raw gh pr, gh issue,
    # or gh api. Issue #7865: shipped skills did, against the AGENTS.md Never list.
    _Gate("Skill Raw gh Instructions", _root_only(validate_skill_raw_gh)),
)


def run_all_validations(
    repo_root: Path,
    args: argparse.Namespace,
    state: _ValidationStateLike,
    run_validation: Callable[..., bool],
) -> None:
    """Run the ordered pre-PR validation sequence, recording into ``state``.

    ``run_validation`` and ``state`` are owned by ``pre_pr.main()`` and injected
    to avoid importing ``pre_pr`` (which runs as ``__main__``). ``args`` supplies
    the CLI flags the sequence reads, ``quick`` and ``ci_owner``. ``state.hides`` is
    the other input.

    The order is ``_SEQUENCE``. Read that table, not this loop.
    """
    fast_stage_ran = os.environ.get(FAST_STAGE_RAN_ENV) == "1"
    for gate in _SEQUENCE:
        reason = skip_reason(gate, args, fast_stage_ran=fast_stage_ran)
        if reason == REASON_NOT_SELECTED:
            continue
        if reason == REASON_ALREADY_RUN:
            detail = (
                f"covered by the unconditional pre-push job {gate.already_run_by}, "
                "which blocks the push when it fails"
            )
            outcome = CheckOutcome.skipped(gate.name, reason=REASON_ALREADY_RUN, detail=detail)
            if not state.hides(outcome):
                print(f"[SKIP] {gate.name} ({detail})")
            state.record(gate.name, outcome)
            continue

        if reason == REASON_CI_OWNED:
            detail = (
                f"owned by CI job {gate.ci_owned_by}; "
                "not re-run in the pre-push hook (owner ruling 2026-11-27)"
            )
            outcome = CheckOutcome.skipped(gate.name, reason=REASON_CI_OWNED, detail=detail)
            # is_quiet leaves REASON_CI_OWNED out, so hides() is False here: this
            # skip did not prove the check locally and stays visible.
            if not state.hides(outcome):
                print(f"[SKIP] {gate.name} ({detail})")
            state.record(gate.name, outcome)
            continue

        run_validation(
            gate.name,
            state,
            lambda g=gate: g.run(repo_root, args),
            skip=reason == REASON_QUICK_MODE,
        )


# The sequence and the worker planner use the same gate type and live registry.
Gate = _Gate


def ci_owners(gate: _Gate) -> list[str]:
    """Return the ``<workflow>.yml <job>`` entries of ``gate.ci_owned_by``."""
    return [entry.strip() for entry in gate.ci_owned_by.split(",") if entry.strip()]


def skip_reason(gate: _Gate, args: argparse.Namespace, *, fast_stage_ran: bool) -> str:
    """Use one skip policy for scheduling and reporting.

    Returns:
        The reason code of the skip, or an empty string for an active gate.
    """
    if (owner := getattr(args, "ci_owner", "")) and owner not in ci_owners(gate):
        return REASON_NOT_SELECTED
    if fast_stage_ran and gate.already_run_by:
        return REASON_ALREADY_RUN
    if fast_stage_ran and gate.ci_owned_by:
        return REASON_CI_OWNED
    return REASON_QUICK_MODE if gate.skip_when_quick and args.quick else ""
