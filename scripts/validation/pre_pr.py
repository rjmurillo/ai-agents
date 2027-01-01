#!/usr/bin/env python3
"""Unified shift-left validation runner for pre-PR checks.

Runs all local validations before creating a pull request.
Executes validations in optimized order (fast checks first).

The ordered gate list is ``_SEQUENCE`` in ``pre_pr_sequence``. Read it there.
This docstring deliberately keeps no second copy: the 12-row list it used to
carry had drifted to describe a 63-gate sequence, and named a Pester stage and
three "requires PS1" gates that are Python ports run through
``_run_python_validator`` in a repository tracking zero ``.ps1`` files.
``.project-toolkit/devops/SHIFT-LEFT.md`` documents the same rule and the
command that prints the live sequence.

Exit codes follow ADR-035, chosen by the worst state that blocked the gate
(``scripts/validation/evidence.py:exit_code_for``, issue #5635):
    0 - Success (nothing blocked)
    1 - Logic error (a FAIL, or an UNKNOWN whose evidence was unreadable)
    2 - Config error (a bad repository root, or a SKIP the policy refused)
    3 - External (a BLOCKED gate: a dependency or service was unavailable)

Decomposition (issue #2223): the individual validations live in sibling
``checks_*`` modules grouped by area, and this file is the thin runner plus a
facade that re-exports the validators callers and tests import by name. The
runner calls the same validators in the same order with the same exit
semantics; the imports below keep ``from scripts.validation.pre_pr import X``
working for callers and tests.

Every ``validate_*`` name that ``pre_pr_sequence`` imports is also importable
from this module as the identical object. The imports below cover the original
facade; ``pre_pr_reexports`` holds the rest so this file stays under the
500-line ceiling (issue #3073). The registry test in
``tests/validation/test_pre_pr_sequence_registry.py`` walks
``vars(pre_pr_sequence)`` and fails when a gate is added to the sequence
without a matching re-export (issue #5272).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

# Validators re-exported by name (the rest come from pre_pr_reexports).
from active_plan_closeout import validate_active_plan_closeout
from check_adr_lifecycle import validate_adr_lifecycle
from check_adr_links import validate_adr_links
from check_adr_supersession_citations import validate_adr_supersession_citations
from check_citation_freshness import validate_citation_freshness
from check_doc_date_drift import validate_doc_date_drift
from check_doc_interpreter_portability import (
    validate_doc_interpreter_portability,
)
from check_io_portability import validate_io_portability
from check_md_links import validate_md_links, validate_staged_md_links
from check_measurement_anchoring import validate_measurement_anchoring
from check_nested_tests import validate_no_nested_tests
from check_rule_adr_citations import validate_rule_adr_citations
from check_skill_adr_bindings import validate_skill_adr_bindings
from check_skill_output_envelopes import validate_skill_output_envelopes
from check_subprocess_encoding import validate_subprocess_encoding
from check_test_tree_writes import validate_test_tree_writes
from check_unreachable_code import validate_unreachable_code
from checks_ci_parity import (
    validate_adr_uniqueness,
    validate_agent_registry,
    validate_agent_skill_discriminator,
    validate_dependency_drift,
    validate_hook_contracts,
    validate_import_boundaries,
    validate_passive_context_budget,
    validate_placeholder_identity,
    validate_plugin_frontmatter_self_containment,
    validate_python3_entrypoints,
    validate_security_suppressions_diff,
    validate_sha_pinning,
    validate_skill_rewrite_evidence,
    validate_skillbook,
    validate_tracked_conflict_markers,
    validate_unused_dependencies,
)
from checks_common import (
    BaseRefreshTimeoutError,
    MissingScriptSkip,
    _gh_base_ref,
    _reset_gh_base_cache,
    _resolve_branch_base_ref,
    _run_build_script_gate,
    _run_subprocess,
)

# Area check modules. Each ``validate_*`` is re-exported below so existing
# imports of ``scripts.validation.pre_pr`` continue to resolve (issue #2223).
from checks_coverage import (
    validate_review_marker,
)
from checks_dash import (
    _branch_scan_files,
    _find_dash_violations,
    _is_vendored,
    _print_dash_violations,
    validate_dash_prohibition,
)
from checks_duplicate_code import validate_duplicate_code
from checks_plugin import (
    validate_colocated_skill_tests,
    validate_copilot_agent_frontmatter,
    validate_hook_anchoring,
    validate_lefthook_installed,
    validate_plugin_version_bump,
    validate_shipped_skill_routes,
    validate_workflow_local_run,
)
from checks_portability import (
    validate_hook_template_drift,
    validate_host_neutral_dispatch,
    validate_rule_lossless_fixtures,
    validate_rule_template_drift,
    validate_skill_contract_tests,
    validate_skill_md_exec_portability,
    validate_skill_resolver_anchoring,
    validate_skill_script_portability,
    validate_skill_template_drift,
)
from checks_spec import (
    validate_agent_catalog,
    validate_build_gates,
    validate_canonical_citations,
    validate_doc_accuracy_same_pr,
    validate_model_pins,
    validate_orchestrator_citations,
    validate_skill_md_portability,
    validate_skill_shells,
    validate_spec_contradiction,
    validate_spec_id_uniqueness,
    validate_sync_registry,
    validate_vendor_portability,
)
from checks_tooling import (
    _find_latest_session_log,
    _markdown_lint_targets,
    validate_agent_drift,
    validate_ci_dependency_pins,
    validate_copilot_version_pin,
    validate_markdown_lint,
    validate_path_normalization,
    validate_session_end,
    validate_workflow_yaml,
    validate_yaml_style,
)
from citation_reverse_pass import validate_citation_reverse_pass
from pre_pr_ci_owner import add_ci_owner_argument, owner_policy
from pre_pr_console import enable_line_buffering
from pre_pr_held_output import HeldOutput
from pre_pr_jobs import PoolUse, reading_started, recording_pool_timeout, started_gates
from pre_pr_reexports import *  # noqa: F403  (identity re-exports, see module docstring)
from pre_pr_sequence import run_all_validations
from stale_script_refs import validate_stale_script_refs
from validate_argument_hint import validate_argument_hint

# DESIGN-REVIEW validation lives in a sibling module (issue #2223).
# Re-exported here so ``validate_design_review_frontmatter`` stays importable
# from ``pre_pr``.
from validate_design_review import (
    _BLOCKING_STATUSES,
    _REQUIRED_FRONTMATTER_FIELDS,
    _VALID_PRIORITIES,
    _VALID_STATUSES,
    validate_design_review_frontmatter,
)
from validate_no_orphaned_build_deferrals import (
    validate_no_orphaned_build_deferrals,
)
from validate_python_syntax import validate_python_syntax

# The typed evidence contract (issue #5635). Imported by its PACKAGE path, not
# flat like the ``checks_*`` siblings above, because ``EvidenceState`` identity
# has to survive the two ways this directory is imported: a flat ``import
# evidence`` and a package ``import scripts.validation.evidence`` produce two
# distinct enum classes, and every ``is`` comparison across that seam returns
# False. Tests import the package path, so production code must too. Same
# convention as ``scripts.validation.models``.
from scripts.validation.evidence import (
    REASON_ALREADY_RUN,
    REASON_QUICK_MODE,
    REASON_SCRIPT_ABSENT,
    REASON_TIMEOUT,
    REASON_VALIDATOR_RAISED,
    AggregateOutcome,
    CheckOutcome,
    EvidenceState,
    GateResult,
    aggregate,
    coerce_outcome,
    exit_code_for,
    pre_pr_policy,
)
from scripts.validation.pre_pr_headroom import headroom_stage
from scripts.validation.pre_pr_pool_deadline import PoolTimeoutError
from scripts.validation.pre_pr_pooled_gate import TimesItself

# The verdict reporters, extracted for the same size ceiling that produced
# ``pre_pr_sequence`` (issue #3073). Package path, for the ``EvidenceState``
# identity reason stated above. The private aliases keep ``pre_pr``'s existing
# surface: ``main`` looks these up as module globals, so
# ``patch.object(pre_pr, "_write_summary_json")`` in
# tests/validation/test_pre_pr_evidence_states.py still intercepts the call.
from scripts.validation.pre_pr_report import (
    display_line,
    display_state,
    is_advisory,
    print_pass_guidance,
    state_counts,
)
from scripts.validation.pre_pr_report import print_blocking_guidance as _print_blocking_guidance
from scripts.validation.pre_pr_report import print_result_line as _print_result_line
from scripts.validation.pre_pr_report import (
    write_summary_json as _write_summary_json,
)
from scripts.validation.pre_pr_state import ValidationRecord, ValidationState

#: The gate this runner enforces. PASS always passes; SKIP is licensed for every
#: validator (.project-toolkit/devops/SHIFT-LEFT.md documented it as non-blocking
#: before issue #5635); the remaining exceptions are named per validator, state,
#: and reason. UNKNOWN blocks, and so does anything not named.
_POLICY = pre_pr_policy()


def run_validation(
    name: str,
    state: ValidationState,
    callback: Callable[[], GateResult],
    skip: bool = False,
) -> bool:
    """Run one validation, record its typed outcome, and report whether it passed.

    Returns True when the outcome does not block the gate under
    :func:`pre_pr_policy`, so a SKIP still returns True and a BLOCKED or
    UNKNOWN does not. The exit code is decided in :func:`main` from the recorded
    outcomes, not from this return value.

    A ``callback`` that is a ``pre_pr_pooled_gate.TimesItself`` and has a run time
    after the call sets the recorded duration (``pre_pr_pooled_gate.PooledGate``).
    """
    if skip:
        outcome = CheckOutcome.skipped(
            name, reason=REASON_QUICK_MODE, detail="Skipped due to --quick flag"
        )
        print(f"[SKIP] {name} (skipped due to --quick flag)")
        state.record(name, outcome)
        return True

    waiting = False
    held = HeldOutput(state.compact, name)
    with held:
        print()
        print(f"=== {name} ===")
        print("[RUNNING] Starting validation...")

        start = time.monotonic()
        try:
            outcome = coerce_outcome(name, callback())
        except MissingScriptSkip as exc:
            outcome = CheckOutcome.skipped(
                name, reason=REASON_SCRIPT_ABSENT, detail=f"Skipped: {exc}"
            )
        except BaseRefreshTimeoutError as exc:
            # Issue #7863: a slow remote is not a defect in the diff. BLOCKED still
            # stops the push, with exit 3 instead of 1.
            outcome = CheckOutcome.blocked(name, reason=REASON_TIMEOUT, detail=str(exc))
        except Exception as exc:
            waiting = isinstance(exc, PoolTimeoutError)
            # FAIL rather than UNKNOWN: this preserves the pre-#5635 exit behavior
            # for a raising validator. The reason code is what changed, so a reader
            # can tell a crash from a finding, and a pool that ran out of time from both.
            outcome = CheckOutcome.failed(
                name,
                reason=REASON_TIMEOUT if waiting else REASON_VALIDATOR_RAISED,
                detail=f"Validation error: {exc}"
                + (" (duration is caller wait time)" if waiting else ""),
            )

    # A gate that ran in a worker process (--jobs) carries its own run time; the
    # clock here would count the wait for it, which overlaps other gates.
    if isinstance(callback, TimesItself) and callback.measured_seconds is not None:
        elapsed = callback.measured_seconds
    else:
        elapsed = time.monotonic() - start
    outcome = outcome.with_duration(elapsed)
    state.record(name, outcome)

    quiet = state.hides(outcome)
    held.release(quiet=quiet)
    if quiet:
        return _POLICY.accepts(outcome)
    print()
    examined = "" if outcome.examined is None else f" (examined {outcome.examined})"
    label = display_state(outcome, _POLICY)
    timing = "caller wait" if waiting else "completed in"
    print(f"[{label}] {name} {timing} {outcome.duration_seconds:.2f}s{examined}")
    if outcome.state is not EvidenceState.PASS:
        # Only a non-PASS row earns the full evidence line. Printing it for
        # every gate would bury the handful that need reading, and a PASS has
        # already said the one thing a reader wants: it proved its contract.
        print(f"  {display_line(outcome, _POLICY)}")
        kind = "Note"
        if outcome.state is EvidenceState.FAIL:
            kind = "Advisory" if is_advisory(outcome, _POLICY) else "Error"
        print(f"{kind}: {outcome.detail}")

    return _POLICY.accepts(outcome)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with env var defaults."""
    parser = argparse.ArgumentParser(
        description="Unified shift-left validation runner for pre-PR checks.",
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        default=os.environ.get("QUICK_MODE", "").lower() in ("true", "1"),
        help="Skip the slow gates (YAML style, path normalization, drift)",
    )
    parser.add_argument(
        "--markdown-lint-only",
        action="store_true",
        help="Run only markdownlint against positional markdown files",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Print only the gates that did not pass (the pre-push hook uses this)",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=1,
        metavar="N",
        help=(
            "Run the gates in N worker processes, at most one per CPU, and report them "
            "in sequence order (the pre-push hook uses this). Needs SKIP_AUTOFIX=1. Default 1."
        ),
    )
    add_ci_owner_argument(parser)
    parser.add_argument(
        "--summary-json",
        default=os.environ.get("PRE_PR_SUMMARY_JSON", ""),
        metavar="PATH",
        help=(
            "Write the machine-readable run summary (per-gate state, reason code, "
            "scope, counts, and the gate policy) to PATH. Defaults to "
            "$PRE_PR_SUMMARY_JSON."
        ),
    )
    parser.add_argument(
        "markdown_files",
        nargs="*",
        help=argparse.SUPPRESS,
    )
    return parser


def _print_summary(summary: AggregateOutcome, state: ValidationState) -> None:
    """Print the per-state counts and one line per gate.

    Every non-``PASS`` line carries its reason code and scope, so a reader can
    tell a gate that did not apply from one whose base ref would not resolve
    without opening the log above (issue #5635).
    """
    counts = state_counts(summary)
    print()
    print("=== Validation Summary ===")
    print(f"Duration: {summary.duration_seconds:.2f}s")
    print(f"Total Validations: {state.total}")
    for label in ("PASS", "FAIL", "ADVISORY", "SKIP", "BLOCKED", "UNKNOWN"):
        print(f"{label}: {counts[label]}")
    print()

    print("=== Detailed Results ===")
    print()
    for record in state.results:
        if record.outcome is not None and state.hides(record.outcome):
            continue
        duration_str = f" ({record.duration:.2f}s)" if record.duration > 0 else ""
        if record.outcome is None or record.outcome.state is EvidenceState.PASS:
            print(f"[{record.status}] {record.name}{duration_str}")
            continue
        print(
            f"[{display_state(record.outcome, _POLICY)}] {record.name}{duration_str} "
            f"reason={record.outcome.reason} {record.outcome.detail}".rstrip()
        )
    print()


def main(argv: list[str] | None = None) -> int:
    """Entry point. Returns ADR-035 exit code."""
    # Issue #6725: in the pre-push hook, wait for host headroom first.
    with headroom_stage():
        return _main(argv)


def _main(argv: list[str] | None) -> int:
    # A redirected or piped log must track the run, not lag behind an 8 KiB buffer.
    enable_line_buffering()
    parser = build_parser()
    args = parser.parse_args(argv)

    # Determine repo root (parent of scripts/)
    repo_root = Path(__file__).resolve().parent.parent.parent
    if not repo_root.is_dir():
        print(f"[FAIL] Invalid repository root: {repo_root}", file=sys.stderr)
        return 2

    # Scope the gh PR-base cache to this invocation (item 3, round 2 review):
    # branch/HEAD is a proxy for "did the local checkout change", not for
    # "did the remote PR change", so a stale answer from a prior in-process
    # invocation (a retry, or a test harness calling main() repeatedly) must
    # not leak into this one. Runs before both the fast path below and the
    # full gate sequence so every gh-querying gate in this run is covered.
    _reset_gh_base_cache()

    if args.markdown_lint_only:
        lint_ok = validate_markdown_lint(repo_root, args.markdown_files)
        # The link check runs on the non-autofix pass only (lefthook's
        # markdown-check job sets SKIP_AUTOFIX=1), so the autofix job that
        # stages fixes never fails on a link it cannot repair.
        check_links = bool(args.markdown_files) and os.environ.get("SKIP_AUTOFIX") == "1"
        links_ok = validate_staged_md_links(repo_root, args.markdown_files) if check_links else True
        return 0 if lint_ok and links_ok else 1
    if args.markdown_files:
        parser.error("markdown files can only be passed with --markdown-lint-only")

    quick = args.quick
    mode = "Quick (fast checks only)" if quick else "Full"
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")

    print()
    print("=== Pre-PR Validation Runner ===")
    print(f"Repository: {repo_root}")
    print(f"Mode: {mode}")
    print(f"Started: {now}")
    print()

    state = ValidationState(compact=args.compact)
    start_time = time.monotonic()

    # The ordered validation sequence lives in
    # ``pre_pr_sequence.run_all_validations`` so this module stays under the
    # size ceiling (Issue #3073). ``run_validation`` and ``state`` are passed
    # in because the sequence must not import ``pre_pr`` (it runs as
    # ``__main__``); it imports validators from the ``checks_*`` modules.
    # With ``--jobs`` above 1 the gates start in worker processes first and the
    # loop reads each result at the gate's place in the order (``pre_pr_jobs``).
    use = PoolUse()
    with recording_pool_timeout(state), started_gates(repo_root, args, use=use) as started:
        run_all_validations(repo_root, args, state, reading_started(run_validation, started))
    total_duration = time.monotonic() - start_time

    policy = owner_policy(args.ci_owner, _POLICY)
    summary = aggregate("pre_pr", state.outcomes(), policy, total_duration)
    _print_summary(summary, state)
    _write_summary_json(summary, args.summary_json, use.summary())

    if summary.blocking:
        _print_blocking_guidance(summary)
        return exit_code_for(summary)

    _print_result_line(summary)
    print()
    # When running as a lefthook job (SKIP_AUTOFIX=1), pre_pr.py is one parallel
    # job among several. Printing success guidance is false: this job only
    # validated its own subset and has no visibility into sibling jobs
    # (mypy, e2e smokes) that may still be running or may have failed.
    # Issue #4506.
    print_pass_guidance(summary, os.environ.get("SKIP_AUTOFIX") == "1")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
