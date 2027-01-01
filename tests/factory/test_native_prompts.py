"""The prompts and the blueprint keep per-issue state in labels and dependencies."""

from __future__ import annotations

import re

import pytest

from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT
from tests.factory.factory_helpers import check_contains, check_equal, check_flag

PROMPTS = DEFAULT_BLUEPRINT.parent / "prompts"
STAGES = {stage["id"]: stage for stage in load_blueprint(DEFAULT_BLUEPRINT)["stages"]}
BLUEPRINT_TEXT = " ".join(
    re.sub(r"(?m)^\s*#\s?", "", DEFAULT_BLUEPRINT.read_text(encoding="utf-8")).split()
)
MARK_CMD = "improvement_loop.py mark-attempted --issue <number>"
RELATION = (
    "set_issue_relationship.py --issue <finding> --relation blocked-by --target <prerequisite>"
)
PROMPT_NAMES = [path.stem for path in sorted(PROMPTS.glob("*.md"))]


def _prompt(name: str) -> str:
    return " ".join((PROMPTS / f"{name}.md").read_text(encoding="utf-8").split())


def _next(stage: str) -> str:
    return " ".join(STAGES[stage]["next"].split())


@pytest.mark.parametrize("name", ["hypothesize", "candidate", "gate", "ship"])
def test_a_failed_attempt_runs_mark_attempted_and_comments_as_history(name: str) -> None:
    check_contains(
        _prompt(name),
        "Mark attempted: first pass the claim check in `prompts/claim-check.md`. When it fails, "
        "stop and end the run with no record. Then run",
        MARK_CMD,
        "When it exits non-zero, go to record with outcome `error`",
        "After the label is set, post one comment with the numbers or paths (history only)",
        "The `friction:attempted` label is the state. No comment text decides it.",
    )
    text = _prompt(name)
    check_flag(
        text.index(MARK_CMD) < text.index("After the label is set, post one comment"),
        "label before comment",
        expected=True,
    )


@pytest.mark.parametrize("name", ["hypothesize", "baseline", "candidate", "ship"])
def test_a_missing_prerequisite_stage_points_at_the_shared_procedure(name: str) -> None:
    check_contains(
        _prompt(name),
        "Missing prerequisite:",
        "follow `prompts/prerequisite.md`",
        "Never mark the finding attempted",
    )
    check_flag("set_issue_relationship" in _prompt(name), "inline link command", expected=False)


def test_the_shared_procedure_reuses_only_an_open_native_blocker() -> None:
    text = _prompt("prerequisite")
    check_contains(
        text,
        "get_issue_relationships.py --issue <finding>",
        "If the finding already has an open blocked-by issue, reuse it. File nothing",
        "A closed blocked-by issue is not a blocker: do not reuse it",
        "No other source selects a prerequisite. Do not search issue bodies or titles",
        "File the prerequisite as its own friction issue in judge schema v1",
    )
    check_flag(
        text.index("get_issue_relationships.py") < text.index("File the prerequisite"),
        "the relationship read comes before filing",
        expected=True,
    )


def test_the_shared_procedure_does_not_select_by_body_text() -> None:
    text = _prompt("prerequisite")
    check_contains(
        text,
        "as context for a human reader. Nothing reads that line as state",
    )
    for retired in ("Search open and closed issues", "use it as `<prerequisite>`"):
        check_flag(retired in text, retired, expected=False)


def test_the_shared_procedure_lists_blocked_only_after_a_successful_link() -> None:
    text = _prompt("prerequisite")
    check_contains(
        text,
        RELATION,
        "If the read shows the finding still not blocked by this prerequisite, do not list the "
        "finding in "
        "`blocked`",
        "go to record with outcome `error`",
        "That cycle counts toward the abort streak",
        "only when a fresh read at record time shows an open blocked-by on it",
        "A finding without an open blocker returns to normal handling",
        "The abort-streak skip is decided once, when the append verifies an open blocker",
        "Never mark the finding attempted",
        "Do not list it in `worked`",
        "A cycle that only blocked findings is not a worked `no-pr`",
    )


def test_the_record_prompt_names_the_failed_link_as_an_error() -> None:
    check_contains(_prompt("record"), "a failed prerequisite link in `prompts/prerequisite.md`")


def test_the_record_prompt_lists_blocked_only_with_an_open_blocker() -> None:
    check_contains(
        _prompt("record"),
        "only when a fresh read now shows an open blocked-by on it",
        "refuses the record when one has no open blocker",
        "decided that once, when it verified an open blocker on each listed finding",
    )


def test_the_baseline_treats_an_eval_that_cannot_be_built_as_a_prerequisite() -> None:
    text = _prompt("baseline")
    check_contains(text, "the eval is a missing prerequisite")
    check_flag("Mark attempted:" in text, "mark-attempted paragraph", expected=False)
    check_contains(_next("baseline"), "link it to this finding with a blocked-by dependency")
    check_contains(_next("baseline"), "do not mark the finding attempted")


def test_a_blocked_last_finding_keeps_the_earlier_worked_findings() -> None:
    text = _next("baseline")
    check_contains(text, "Keep any earlier entries in worked")
    check_flag("empty worked list" in text, "baseline clears worked", expected=False)
    check_contains(_prompt("record"), "A cycle that also worked a finding keeps it in `worked`")


def test_the_record_lists_blocked_findings() -> None:
    check_contains(
        _prompt("record"),
        "Add `blocked` when this cycle linked a finding to a prerequisite",
        "List a finding in `blocked` only when a fresh read now shows an open blocked-by on it, "
        "never in `worked`",
        "A cycle that only blocked findings appends a `no-pr` record with an empty `worked`",
    )


def test_the_intake_next_checks_the_claim_before_intake_sync() -> None:
    text = _next("intake")
    check_contains(text, "Check the ledger for an active claim first", "run no intake-sync")
    check_flag(
        text.index("active claim first") < text.index("Otherwise run intake-sync"),
        "claim check precedes intake-sync",
        expected=True,
    )


def test_the_intake_prompt_runs_intake_sync_only_without_an_active_claim() -> None:
    text = _prompt("intake")
    check_contains(
        text, "record nothing, and run no `intake-sync`", "Only when `claim_active` is false"
    )
    check_flag(
        text.index("`claim_active` is true") < text.index("improvement_loop.py intake-sync"),
        "claim check precedes intake-sync",
        expected=True,
    )


def test_the_blueprint_names_the_stages_that_mark_attempted() -> None:
    check_contains(
        BLUEPRINT_TEXT,
        "from the hypothesize, candidate, gate, or ship stage",
        "An error record marks nothing",
    )
    for name in ("hypothesize", "candidate", "gate", "ship"):
        check_contains(_prompt(name), MARK_CMD)


def test_the_record_stage_takes_blocked_as_an_input() -> None:
    check_contains(" ".join(STAGES["record"]["inputs"]), "blocked")
    check_equal(STAGES["record"]["inputs"]["blocked"], "list[int]", "blocked type")


def test_the_intake_prompt_names_the_gate_paths_and_the_statuses() -> None:
    check_contains(
        _prompt("intake"),
        "by count (`min_failed_runs` failed runs) or by rate (at least `min_rate_runs` runs and",
        "`failed_runs / total_runs` of `min_failure_rate` or more)",
        "`total_runs`, `failure_rate`, and `gate_path`",
        "`untrusted`, `shipped`, `attempted`, `blocked`, `unmeasured`, `needs_format`",
        "The queue reads no issue comments",
        "The item lists `missing_fields`",
    )


def test_the_blueprint_states_the_native_state_rule_and_the_label_map() -> None:
    check_contains(
        BLUEPRINT_TEXT,
        "Blockers and state live in GitHub native facilities, in this order: an issue "
        "dependency (blocked by, blocking) for a prerequisite, a sub-issue for decomposition, "
        "a label for state.",
        "Never an HTML marker comment, and never a state word in a comment body.",
        "friction:attempted the loop worked the issue and no fix cleared the eval gate.",
        "friction:unmeasured set by the friction judge",
        "friction:needs-format set and cleared by `intake-sync`",
        "friction:below-threshold set and cleared by `intake-sync`",
        "blocked: an open issue in the blocked_by dependencies",
        "The ledger issue (cycle and claim records) and the PR-body ship marker stay.",
    )


def test_the_blueprint_gate_text_names_both_paths() -> None:
    check_contains(
        BLUEPRINT_TEXT,
        "a finding also qualifies when it has at least min_rate_runs runs and its failed share",
        "is at least min_failure_rate (failed_runs / total_runs)",
    )


@pytest.mark.parametrize("name", PROMPT_NAMES)
def test_no_prompt_uses_the_retired_attempt_marker(name: str) -> None:
    text = _prompt(name)
    check_flag("attempt_marker" in text, "attempt_marker", expected=False)
    check_flag("factory-loop:attempt" in text, "attempt marker text", expected=False)


def test_no_stage_text_uses_the_retired_attempt_marker() -> None:
    joined = " ".join(_next(stage) for stage in STAGES)
    check_flag("attempt marker" in joined, "attempt marker", expected=False)
    check_flag("unparsed" in joined, "unparsed", expected=False)


def test_the_intake_rules_allow_only_the_intake_sync_labels_on_another_authors_issue() -> None:
    check_contains(
        _prompt("intake"),
        "Do not label or edit another author's issue body. One exception: `intake-sync` may "
        "add or remove only `friction:needs-format`, `friction:below-threshold`, and "
        "`friction:outside-cause`, post its one comment, and remove a state label that "
        "a bot set, on trusted findings from other authors. Body edits and every other label "
        "change stay forbidden.",
    )


def test_a_failed_link_retries_once_then_closes_the_new_prerequisite() -> None:
    check_contains(
        _prompt("prerequisite"),
        "run the link command once more with the same target",
        "Close the prerequisite you just filed as not planned, with a one-line comment that "
        "names the failed link",
        "go to record with outcome `error`",
        "If the close also fails, still record `error`. Name the open prerequisite number in "
        "your final cycle report so a person can close it",
    )


def test_the_claim_check_uses_the_ledger_read_and_names_no_invented_command() -> None:
    text = _prompt("claim-check")
    check_contains(
        text,
        "The loop has no command that checks ownership. Use the `ledger` read.",
        "improvement_loop.py ledger`",
        "`claim_active` is true",
        "`claimed_at` is the same instant as the `started_at` that this run's `claim` printed",
        "`last_cycle` equals the `last_cycle` of the fresh `ledger` read",
        "do not file, link, comment, or mark. End the run with no record",
        "treat ownership as unknown: stop and write nothing",
    )


def test_the_prerequisite_checks_ownership_before_filing_and_before_the_link() -> None:
    text = _prompt("prerequisite")
    check_contains(
        text,
        "Pass the claim check in `prompts/claim-check.md` before you file anything, and again "
        "right before the link command in step 4.",
        "When the first check fails, stop without filing, and end the run with no record: "
        "the successor owns the cycle",
    )
    check_flag(
        text.index("Pass the claim check")
        < text.index("File the prerequisite")
        < text.index("Link it with"),
        "ownership check precedes filing and linking",
        expected=True,
    )


@pytest.mark.parametrize("name", ["hypothesize", "candidate", "gate", "ship"])
def test_every_mark_attempted_stage_passes_the_claim_check_first(name: str) -> None:
    text = _prompt(name)
    check_flag(
        text.index("prompts/claim-check.md") < text.index(MARK_CMD),
        "claim check precedes mark-attempted",
        expected=True,
    )


def test_a_history_comment_waits_for_the_claim_check() -> None:
    check_contains(_prompt("gate"), "posted only after the claim check passes")
    check_contains(_prompt("hypothesize"), "posted only after the claim check passes")
    check_contains(_next("gate"), "If it fails for any other reason, pass the claim check")
    check_contains(_next("hypothesize"), "pass the claim check, comment the reason")


def test_a_lost_claim_after_filing_closes_the_unlinked_prerequisite() -> None:
    check_contains(
        _prompt("prerequisite"),
        "When the second check fails, do not link",
        "Close the prerequisite you just",
        "so no unlinked prerequisite stays open",
    )


def test_a_failed_link_reads_the_relationships_before_the_retry_and_the_close() -> None:
    text = _prompt("prerequisite")
    check_contains(
        text,
        "A link can land even when the command reports failure",
        "the link succeeded, so go to step 5",
        "Otherwise pass the claim check again, then run the link command once more",
        "If the read shows the finding still not blocked by this prerequisite",
        "When the finding is now blocked by this prerequisite, the retry succeeded, so go to "
        "step 5",
    )
    check_contains(
        text,
        "and read the relationships again the same way",
        "When a relationship read itself fails, the link state is unknown: do not close the "
        "prerequisite",
    )
    first_read = text.index("read the finding's relationships with the step 1 command")
    retry = text.index("run the link command once more with the same target")
    second_read = text.index("read the relationships again the same way")
    close = text.rindex("Close the prerequisite you just filed")
    check_flag(
        first_read < retry < second_read < close,
        "first read, retry, second read, close",
        expected=True,
    )


def test_a_gate_command_runs_as_a_job_that_outlives_the_harness_limit() -> None:
    check_contains(_prompt("gate"), "run as a job (`prompts/long-job.md`)")
    check_contains(_prompt("ship"), "Run every `git push` as a job (`prompts/long-job.md`)")
    check_contains(
        _prompt("long-job"),
        "improvement_loop.py job-start --name <name> -- <command>",
        "improvement_loop.py job-wait --name <name>",
        "`t3_background_wait` before you end the turn",
        "never mark a finding attempted for a busy host",
    )


def test_the_gate_installs_the_locked_tools_that_its_checks_need() -> None:
    check_contains(
        _prompt("gate"),
        "First install the locked tools of these checks",
        "`npm ci --ignore-scripts`",
        "`npm ci --prefix scripts/ci/anti_slop_ts --ignore-scripts`",
    )


def test_a_failed_tool_installation_takes_the_host_exit_and_marks_nothing() -> None:
    check_contains(
        _prompt("gate"),
        "When it fails again, take the host exit of `prompts/long-job.md` and do not run the "
        "checks: a dead network or registry says nothing about the fix",
    )
    check_contains(
        _prompt("long-job"),
        "A failed `npm ci` takes it too",
        "to record with outcome `error` and mark nothing",
    )
    check_contains(
        _next("gate"),
        "names the host exit (a failed npm ci, a missing tool, a remote out of reach), go to "
        "record with outcome error and mark nothing. If it fails for any other reason, pass",
    )


def test_a_check_that_stops_at_its_time_limit_ships_only_behind_its_required_check() -> None:
    check_contains(
        _prompt("long-job"),
        "Run the job again, once",
        "put `env PYTHON_CPU_COUNT=1` directly before `git push`",
        "Only `Count Ratchets` in `pre_pr.py` can go on, and only when gate conditions 1 to 3 "
        'hold and both `job-wait` reports say `"only_ratchets_at_limit": true`',
        "`Check whole-tree count ratchets (blocking)`, `Run Python Tests` and `Validate PR`",
        "With `false`, never go on",
        "or `count ratchet(s) failed` in the log, is a result about the fix",
        "After a correction that changes behavior or a file that the eval reads, rerun the "
        "same eval on the new commit. Then apply all four conditions of `prompts/gate.md` to "
        "that commit",
        "When each blocking check only stopped at a time limit, missed a tool, or could not "
        "reach a remote, take the host exit",
    )
    check_contains(
        _prompt("ship"),
        "the PR body names it as `NOT RUN`",
        "Merge only after each of the three required checks that `prompts/long-job.md` names "
        "passed at the merged head",
        "to the new numbers. On a fail, take the gate exit below and open no PR",
    )
    check_contains(_prompt("gate"), "It never replaces conditions 1 to 3")
    check_contains(
        _next("gate"),
        "If gate conditions 1 to 3 hold and a repository check stopped twice only at its time "
        "limit, go to ship when prompts/long-job.md lets the run go on",
        "else go to record with outcome error and mark nothing",
    )


def test_the_next_cycle_takes_over_an_open_loop_pr_and_starts_no_finding() -> None:
    check_contains(
        _prompt("ship"),
        "the line `Loop claim: <started_at>`",
        "A run that took a PR over goes to record at each exit",
        "close an open PR with a comment that names the prerequisite",
    )
    check_contains(
        _prompt("intake"),
        "this run finishes that PR and starts no finding",
        "`claimed_at` equals the `Loop claim:` line in the PR body: this run owns the claim",
        "`claim_active` is false: run `claim` as in step 7",
        "`claim_active` is true with another time: another run holds the cycle",
        "After each ship exit, go to record: take no next finding",
    )
    check_contains(
        _next("intake"),
        "take over the claim that the PR names",
        "never to another finding",
        "When another run holds the claim, end the cycle",
    )


def test_a_busy_host_closes_the_open_pr_and_marks_nothing() -> None:
    check_contains(
        _prompt("long-job"),
        "Host exit: when this run has an open PR, close it with a comment that names the cause",
        "End the name with the short commit SHA",
    )
