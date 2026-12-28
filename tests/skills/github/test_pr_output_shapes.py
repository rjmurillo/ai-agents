"""Pin the JSON shape of each github `pr/` script to its documented row (issue #7860).

The scripts print different shapes, so callers read the table in
`references/output-shapes.md` before they parse. These tests fail when
a script and its row disagree.

Each entry in `SHAPE_NODES` maps the first cell of a row, a script and an optional
run mode, to one existing test. That test drives the script to a successful result
with `gh` mocked and the payload builder real. One child pytest run replays those
tests with `pr_output_shape_recorder` loaded, which records the JSON each script
prints. If you rename a test listed here, change its entry.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.run_tool_support import run_tool
from tests.skills.github.pr_output_shape_recorder import OUTPUT_DIR_VARIABLE

if TYPE_CHECKING:
    from collections.abc import Collection

    from tests.skills.github.pr_output_shape_recorder import JsonObject

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL = REPO_ROOT / "src" / "claude" / "skills" / "github"
SCRIPTS = SKILL / "scripts" / "pr"
REFERENCE = SKILL / "references" / "output-shapes.md"
ENVELOPE_KEYS = ["Success", "Data", "Error", "Metadata"]
TABLE_ROW = re.compile(
    r"\| (?P<label>`\w+\.py`[^|]*) \| (?P<payload>[^|]*) \| (?P<case>[^|]*)"
    r" \| (?P<keys>[^|]*) \| (?P<items>[^|]*) \|"
)

SHAPE_NODES = {
    "add_pr_review_thread_reply.py": (
        "tests/test_add_pr_review_thread_reply_partial_failure.py"
        "::TestSuccessReportsBothFields::test_reply_without_resolve"
    ),
    "audit_closing_claims.py": (
        "tests/test_github_pr_diagnostics.py"
        "::TestAuditClosingClaimsExitCodes::test_audited_fleet_exits_0_and_lists_each_claim"
    ),
    "check_pr_live_state.py": (
        "tests/test_check_pr_live_state.py::TestMain::test_open_pr_not_superseded_exits_0"
    ),
    "check_pr_round_cap.py": (
        "tests/skills/pr/babysit/test_check_pr_round_cap.py"
        "::TestMain::test_first_round_acts_and_exits_zero"
    ),
    "check_review_thread_resolution_shas.py": (
        "tests/test_check_review_thread_resolution_shas_report.py"
        "::test_main_warns_on_nesting_fallback"
    ),
    "check_suppressed_review_findings.py": (
        "tests/test_check_suppressed_review_findings.py::test_main_exits_zero_and_emits_raw_json"
    ),
    "close_pr.py": (
        "tests/test_close_pr_dry_run.py::TestDryRun::test_default_run_has_no_dry_run_key"
    ),
    "detect_copilot_followup_pr.py": (
        "tests/test_detect_copilot_followup_pr.py::TestMain::test_no_followups_found"
    ),
    "detect_copilot_followup_pr.py with a follow-up found": (
        "tests/test_detect_copilot_followup_pr.py::test_followup_found_reports_one_analysis_per_pr"
    ),
    "detect_stale_bot_review.py": (
        "tests/test_detect_stale_bot_review_ci_state.py"
        "::TestCiVerdictThroughMain::test_stranded_required_check_reports_not_passing"
    ),
    "detect_stale_pr_comments.py": (
        "tests/test_detect_stale_pr_comments.py::TestMainSuccess::test_success_outputs_json"
    ),
    "dismiss_code_scanning_alert.py": (
        "tests/skills/github/test_dismiss_code_scanning_alert.py"
        "::TestDismissCodeScanningAlert::test_retry_with_identical_audit_record_is_a_noop"
    ),
    "dismiss_pr_review.py": (
        "tests/skills/github/test_dismiss_pr_review.py"
        "::TestDismissPrReview::test_happy_path_dismisses"
    ),
    "edit_pr_body.py": (
        "tests/skills/github/test_edit_pr_body_preflight.py::test_edit_body_preflight[valid]"
    ),
    "edit_pr_title.py": (
        "tests/skills/github/test_edit_pr_title.py::TestMain::test_happy_path_updates"
    ),
    "get_pr_check_logs.py": (
        "tests/test_get_pr_check_logs_run_mode.py"
        "::test_every_gh_view_reads_the_attempt_the_job_belongs_to[checks]"
    ),
    "get_pr_check_logs.py with --run-id": (
        "tests/test_get_pr_check_logs_run_mode.py"
        "::test_every_gh_view_reads_the_attempt_the_job_belongs_to[run]"
    ),
    "get_pr_checks.py": (
        "tests/test_get_pr_checks.py"
        "::TestSupersededCheckRuns::test_failed_required_check_required_only_includes_failed_list"
    ),
    "get_pr_code_scanning_alerts.py": (
        "tests/skills/github/test_get_pr_code_scanning_alerts_cli.py"
        "::TestCli::test_current_outcome_is_json_on_stdout_with_exit_zero"
    ),
    "get_pr_code_scanning_alerts.py with a stale analysis": (
        "tests/skills/github/test_get_pr_code_scanning_alerts_cli.py"
        "::TestCli::test_tree_state_defaults_to_dirty_so_the_default_is_never_current"
    ),
    "get_pr_code_scanning_alerts.py with no analysis": (
        "tests/skills/github/test_get_pr_code_scanning_alerts_cli.py"
        "::TestCli::test_not_analyzed_exits_zero"
    ),
    "get_pr_comments_by_reviewer.py": (
        "tests/test_get_pr_comments_by_reviewer.py::TestMain::test_groups_by_reviewer"
    ),
    "get_pr_context.py": ("tests/test_get_pr_context.py::TestMainSuccess::test_basic_output"),
    "get_pr_review_comments.py": (
        "tests/test_get_pr_review_comments.py::test_human_comment_is_listed_and_counted"
    ),
    "get_pr_review_comments.py with --group-by-domain": (
        "tests/test_get_pr_review_comments.py"
        "::TestGroupByDomainRegression::test_domain_alone_keeps_flat_domain_structure"
    ),
    "get_pr_review_comments.py with --group-by-reviewer-priority": (
        "tests/test_get_pr_review_comments.py"
        "::TestGroupByReviewerPriority::test_flat_lists_without_domain"
    ),
    "get_pr_review_threads.py": (
        "tests/test_get_pr_review_threads.py"
        "::TestMain::test_pagination_cap_emits_warning_and_marks_truncated"
    ),
    "get_pr_reviewers.py": (
        "tests/test_get_pr_reviewers.py::TestMain::test_live_cli_shaped_actors_keep_database_ids"
    ),
    "get_pr_reviews.py": ("tests/test_get_pr_reviews.py::TestMain::test_returns_reviews_envelope"),
    "get_pull_requests.py": ("tests/test_get_pull_requests.py::TestMain::test_success_open_prs"),
    "get_thread_by_id.py": ("tests/test_get_thread_by_id.py::TestMain::test_success"),
    "get_thread_conversation_history.py": (
        "tests/test_get_thread_conversation_history.py::TestMain::test_successful_thread_fetch"
    ),
    "get_unaddressed_comments.py": (
        "tests/test_get_unaddressed_comments.py::TestMain::test_bot_comment_new_state"
    ),
    "get_unresolved_review_threads.py": (
        "tests/skills/github/test_wait_for_unresolved_zero_conformance.py"
        "::test_wrapper_reads_underlying_output_conformance[nodes1-True-expected1]"
    ),
    "merge_pr.py": (
        "tests/test_merge_pr.py"
        "::TestExpectedHeadSha::test_match_is_case_insensitive_and_pins_expected_sha"
    ),
    "merge_pr.py on a merged PR": (
        "tests/test_merge_pr.py::TestRetryDuplication::test_already_merged_makes_no_merge_call"
    ),
    "new_pr_review_comment.py": (
        "tests/test_new_pr_review_comment_idempotency.py"
        "::TestIdempotentPost::test_non_duplicate_is_posted"
    ),
    "post_pr_comment_reply.py": (
        "tests/test_post_pr_comment_reply.py::TestMain::test_review_comment_reply_success"
    ),
    "pr_evidence_rules.py": (
        "tests/test_pr_evidence_rules.py::test_cli_prints_json_and_defaults_to_origin"
    ),
    "reopen_pr.py": ("tests/test_reopen_pr.py::TestReopen::test_closed_pr_is_reopened"),
    "rerun_failed_jobs.py": (
        "tests/test_rerun_failed_jobs.py"
        "::TestPullRequestRerun::test_mixed_failed_and_in_progress_reports_skipped"
    ),
    "rerun_failed_jobs.py with --run-id": (
        "tests/test_rerun_failed_jobs.py::TestRunId::test_reruns_completed_failed_run"
    ),
    "resolve_pr_review_thread.py": (
        "tests/test_resolve_pr_review_thread.py::TestMain::test_all_threads_resolved_successfully"
    ),
    "resolve_pr_review_thread.py with --thread-id": (
        "tests/test_resolve_pr_review_thread.py::TestMain::test_single_thread_success"
    ),
    "run_completion_gate.py": (
        "tests/skills/github/test_run_completion_gate.py"
        "::TestImportResolutionOrderAndShadows::test_verified_shadow_appears_in_the_trust_report"
    ),
    "run_completion_gate.py with --verify-config-only": (
        "tests/skills/github/test_run_completion_gate.py"
        "::TestVerifyConfigOnly::test_a_trusted_config_verifies_and_runs_nothing"
    ),
    "set_pr_auto_merge.py": ("tests/test_set_pr_auto_merge.py::TestMain::test_enable_success"),
    "set_pr_auto_merge.py with --disable": (
        "tests/test_set_pr_auto_merge.py::TestDisableAutoMerge::test_disable_success"
    ),
    "set_pr_ready.py": ("tests/test_set_pr_ready.py::TestExitCodeContract::test_exit_0_on_success"),
    "test_pr_merge_ready.py": ("tests/test_test_pr_merge_ready.py::TestMain::test_ready_returns_0"),
    "test_pr_merged.py": ("tests/test_test_pr_merged.py::TestMain::test_pr_not_merged_returns_0"),
    "triage_red_check.py": (
        "tests/skills/github/test_triage_red_check.py"
        "::TestUnknown::test_incomplete_pagination_is_unknown_even_with_green_row_visible"
    ),
    "unresolve_pr_review_thread.py": (
        "tests/test_unresolve_pr_review_thread.py"
        "::TestStreams::test_bulk_progress_goes_to_stderr_and_stdout_is_json_only"
    ),
    "unresolve_pr_review_thread.py with --thread-id": (
        "tests/test_unresolve_pr_review_thread.py::TestMain::test_single_thread_success"
    ),
    "update_pr_branch.py": (
        "tests/test_update_pr_branch.py"
        "::TestUpdateRequested::test_update_without_wait_returns_old_head_and_message"
    ),
    "validate_pr_description.py": (
        "tests/test_pr_description.py::test_main_prints_one_json_object"
    ),
    "wait_for_unresolved_zero.py": (
        "tests/skills/github/test_wait_for_unresolved_zero.py"
        "::CoverageCompleterTests::test_main_returns_zero_when_settled"
    ),
    "why_pr_blocked.py": (
        "tests/skills/github/test_why_pr_blocked.py::TestReviewDecisionMain"
        "::test_a_stale_bot_review_is_named_in_the_data"
    ),
}

# Lists that hold GitHub's own records. The script does not choose their keys.
RAW_LISTS = {
    "detect_copilot_followup_pr.py with a follow-up found": {"followUpPRs"},
    "get_pr_context.py": {"status_checks", "reviews"},
}

TEXT_ONLY = {"invoke_pr_comment_processing.py", "new_pr.py", "prepare_pr_body.py"}

# Scripts that predate the rule "envelope, snake_case". Never add a name here.
LEGACY_SHAPES = {
    "audit_closing_claims.py",
    "check_review_thread_resolution_shas.py",
    "check_suppressed_review_findings.py",
    "close_pr.py",
    "detect_copilot_followup_pr.py",
    "detect_stale_pr_comments.py",
    "dismiss_pr_review.py",
    "edit_pr_body.py",
    "edit_pr_title.py",
    "get_pr_check_logs.py",
    "get_pr_checks.py",
    "get_pr_comments_by_reviewer.py",
    "get_pr_review_comments.py",
    "get_pr_review_threads.py",
    "get_pr_reviewers.py",
    "get_pr_reviews.py",
    "get_pull_requests.py",
    "get_thread_by_id.py",
    "get_thread_conversation_history.py",
    "get_unaddressed_comments.py",
    "get_unresolved_review_threads.py",
    "post_pr_comment_reply.py",
    "pr_evidence_rules.py",
    "run_completion_gate.py",
    "set_pr_auto_merge.py",
    "test_pr_merge_ready.py",
    "test_pr_merged.py",
    "triage_red_check.py",
    "unresolve_pr_review_thread.py",
    "validate_pr_description.py",
    "wait_for_unresolved_zero.py",
    "why_pr_blocked.py",
}


class Shape(NamedTuple):
    """Where the payload sits, its keys, and the keys of each list entry."""

    payload: str
    keys: list[str]
    items: dict[str, list[str]]


def _code_spans(cell: str) -> list[str]:
    return re.findall(r"`([^`]+)`", cell)


# Reads each "`list[]`: `key`, ..." part. Other parts are notes for people.
def _parse_items(cell: str) -> dict[str, list[str]]:
    parts = (re.match(r"\s*`(\w+)\[\]`:(.*)", part) for part in cell.split(";"))
    return {part[1]: _code_spans(part[2]) for part in parts if part}


# Maps the first cell of each row to its shape and its key-case label.
def _table_rows(text: str) -> dict[str, tuple[Shape, str]]:
    matches = [row for line in text.splitlines() if (row := TABLE_ROW.fullmatch(line.strip()))]
    rows = {
        row["label"].replace("`", ""): (
            Shape(
                _code_spans(row["payload"])[0], _code_spans(row["keys"]), _parse_items(row["items"])
            ),
            row["case"],
        )
        for row in matches
    }
    expect(len(rows) == len(matches), "a script or run mode has two rows")
    return rows


def _shape_of(document: JsonObject, raw_lists: Collection[str] = ()) -> Shape:
    payload, body = ".", document
    data = document.get("Data")
    if list(document) == ENVELOPE_KEYS and isinstance(data, dict):
        payload, body = ".Data", data
    items = {
        key: list(entry)
        for key, value in body.items()
        if key not in raw_lists and isinstance(value, list)
        for entry in value[:1]
        if isinstance(entry, dict)
    }
    return Shape(payload, list(body), items)


def _key_case(key: str) -> str:
    if re.fullmatch(r"[a-z0-9_]+", key):
        return "snake_case"
    if re.fullmatch(r"[A-Z][A-Za-z0-9]*", key):
        return "PascalCase"
    return "camelCase"


# The most common case. A single lowercase word fits snake_case and camelCase, so it
# counts only when the row has no other key.
def _main_key_case(keys: list[str]) -> str:
    telling = [key for key in keys if not re.fullmatch(r"[a-z0-9]+", key)]
    cases = [_key_case(key) for key in telling or keys]
    return max(sorted(set(cases)), key=cases.count)


@pytest.fixture(scope="module")
def documented() -> dict[str, tuple[Shape, str]]:
    return _table_rows(REFERENCE.read_text(encoding="utf-8"))


# Replays the listed tests once and gives the shape each script printed.
@pytest.fixture(scope="module")
def printed(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Shape]:
    output = tmp_path_factory.mktemp("pr-output-shapes")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "COV_"))}
    env[OUTPUT_DIR_VARIABLE] = str(output)
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:xdist"]
    # Parallel workers must not share the default temp root (issue #7288).
    command += ["-p", "tests.skills.github.pr_output_shape_recorder"]
    command.append(f"--basetemp={output / 'child'}")
    result = run_tool(*command, *sorted(set(SHAPE_NODES.values())), cwd=REPO_ROOT, env=env)
    expect(result.returncode == 0, f"{result.stdout[-3000:]}\n{result.stderr[-3000:]}")

    rows = {(node, row.split()[0]): row for row, node in SHAPE_NODES.items()}
    lines = [
        line for path in output.glob("*.jsonl") for line in path.read_text("utf-8").splitlines()
    ]
    return {
        row: _shape_of(record["document"], RAW_LISTS.get(row, ()))
        for record in map(json.loads, lines)
        if (row := rows.get((record["node"], record["script"])))
    }


def test_every_cli_script_is_classified(documented: dict[str, tuple[Shape, str]]) -> None:
    """A new `pr/` script needs a row and a test node, or a TEXT_ONLY entry."""
    scripts = {
        path.name
        for path in SCRIPTS.glob("*.py")
        if 'if __name__ == "__main__":' in path.read_text(encoding="utf-8")
    }
    expect_equal({row.split()[0] for row in documented}, scripts - TEXT_ONLY)
    expect_equal(set(SHAPE_NODES), set(documented))
    text = REFERENCE.read_text(encoding="utf-8")
    expect_equal({name for name in TEXT_ONLY if f"`{name}`" not in text}, set())


@pytest.mark.parametrize("row", sorted(SHAPE_NODES))
def test_printed_shape_matches_the_documented_row(
    row: str, documented: dict[str, tuple[Shape, str]], printed: dict[str, Shape]
) -> None:
    expect(row in printed, f"{SHAPE_NODES[row]} printed no JSON for {row}")
    expect_equal(printed[row], documented[row][0])


@pytest.mark.parametrize("row", sorted(SHAPE_NODES))
def test_documented_key_case_is_the_most_common_one(
    row: str, documented: dict[str, tuple[Shape, str]]
) -> None:
    shape, label = documented[row]
    expect_equal(label, _main_key_case(shape.keys))


def test_only_legacy_scripts_leave_the_envelope_or_snake_case(
    documented: dict[str, tuple[Shape, str]],
) -> None:
    nonstandard = set()
    for row, (shape, _) in documented.items():
        keys = [*shape.keys, *(key for entry in shape.items.values() for key in entry)]
        if shape.payload != ".Data" or any(_key_case(key) != "snake_case" for key in keys):
            nonstandard.add(row.split()[0])
    expect_equal(nonstandard - LEGACY_SHAPES, set())


def test_shape_comparison_sees_a_renamed_key_and_a_dropped_envelope() -> None:
    """Negative control: the comparison must notice the two drifts callers hit."""
    data: JsonObject = {"count": 1, "threads": [{"thread_id": "T1"}]}
    envelope: JsonObject = {"Success": True, "Data": data, "Error": None, "Metadata": {}}
    expected = Shape(".Data", ["count", "threads"], {"threads": ["thread_id"]})

    expect_equal(_shape_of(envelope), expected)
    expect(_shape_of(data) != expected, "a dropped envelope went unseen")
    renamed: JsonObject = {**envelope, "Data": {"count": 1, "threads": [{"id": "T1"}]}}
    expect(_shape_of(renamed) != expected, "a renamed key went unseen")


def test_table_parser_reads_a_mode_row_without_list_items() -> None:
    row = "| `a.py` with `--x` | `.` | snake_case | `success`, `number` | none |"
    shape = Shape(".", ["success", "number"], {})

    expect_equal(_table_rows(row), {"a.py with --x": (shape, "snake_case")})


def test_item_parser_skips_notes_for_people() -> None:
    cell = "`rows[]`: `id`, `path`; `--all` adds `state`; raw records in `logs[]`"

    expect_equal(_parse_items(cell), {"rows": ["id", "path"]})


@pytest.mark.parametrize(
    ("keys", "case"),
    [
        (["found", "analysis", "message", "followUpPRs"], "camelCase"),
        (["found", "analysis", "thread_id"], "snake_case"),
        (["success", "number"], "snake_case"),
        (["Success", "Number"], "PascalCase"),
    ],
)
def test_single_lowercase_words_do_not_decide_the_key_case(keys: list[str], case: str) -> None:
    expect_equal(_main_key_case(keys), case)
