"""Tests for transcript parsing, correction cues, aggregation, ranking, and tasks."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import _mine_records as mr
import mine_sessions as ms
import pytest
from skillopt_helpers import (
    skill_use,
    user,
    write_jsonl,
)


class TestIsCorrection:
    @pytest.mark.parametrize(
        "text",
        [
            "That's not right",
            "revert that",
            "undo",
            "this is broken",
            "WRONG",
            "that doesn't work",
            "that does not work",
            "It Does Not Work at all",
            "it didn't work",
            "it did not work",
            "try again",
            "still failing",
        ],
    )
    def test_positive(self, text: str) -> None:
        assert ms.is_correction(text) is True

    @pytest.mark.parametrize(
        "text",
        [
            "great, thanks",
            "looks good",
            "ship it",
            "",
            "no problem",
            "don't worry",
            "actually nice",
            "it does work",
        ],
    )
    def test_negative_includes_dropped_noisy_cues(self, text: str) -> None:
        # "no", "don't", "actually" were dropped: they saturated every skill at 1.0
        assert ms.is_correction(text) is False

    def test_regression_typo_cue_is_gone(self) -> None:
        assert not any("ddoes" in cue for cue in ms.CORRECTION_CUES)

    def test_non_string(self) -> None:
        assert ms.is_correction(cast(Any, None)) is False


class TestContentText:
    def test_string(self) -> None:
        assert mr._content_text({"content": "hi"}) == "hi"

    def test_block_list(self) -> None:
        msg = {"content": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]}
        assert mr._content_text(msg) == "a\nb"

    def test_block_list_ignores_non_text(self) -> None:
        msg = {
            "content": [{"type": "tool_use", "name": "X"}, {"type": "text", "text": "t"}, "bare"]
        }
        assert mr._content_text(msg) == "t"

    def test_missing_content(self) -> None:
        assert mr._content_text({}) == ""


class TestExtractSkillInvocations:
    def test_skill_tool_use(self) -> None:
        assert ms.extract_skill_invocations(skill_use("review")) == ["review"]

    def test_skill_tool_use_command_key(self) -> None:
        rec = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"command": "ship"}}]}}  # fmt: skip
        assert ms.extract_skill_invocations(rec) == ["ship"]

    @pytest.mark.parametrize("name", ["", 5, None])
    def test_skill_tool_use_without_usable_name(self, name: object) -> None:
        rec = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"skill": name}}]}}  # fmt: skip
        assert ms.extract_skill_invocations(rec) == []

    def test_non_skill_tool_use_ignored(self) -> None:
        rec = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}]}}  # fmt: skip
        assert ms.extract_skill_invocations(rec) == []

    def test_tool_use_bad_input(self) -> None:
        rec = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": "oops"}]}}  # fmt: skip
        assert ms.extract_skill_invocations(rec) == []

    def test_command_name_tag_in_content(self) -> None:
        rec = {"type": "user", "message": {"content": "<command-name>/qa</command-name> run it"}}
        assert ms.extract_skill_invocations(rec) == ["qa"]

    def test_last_prompt_command(self) -> None:
        rec = {"type": "last-prompt", "prompt": "<command-name>build</command-name>"}
        assert ms.extract_skill_invocations(rec) == ["build"]

    def test_last_prompt_non_string(self) -> None:
        assert ms.extract_skill_invocations({"type": "last-prompt", "prompt": 5}) == []

    def test_non_tooluse_blocks_skipped(self) -> None:
        rec = {"type": "assistant", "message": {"content": [
            {"type": "text", "text": "thinking"}, "bare-string-block"]}}  # fmt: skip
        assert ms.extract_skill_invocations(rec) == []

    def test_no_message(self) -> None:
        assert ms.extract_skill_invocations({"type": "assistant"}) == []


class TestUserText:
    def test_user_record(self) -> None:
        assert ms.user_text(user("hello")) == "hello"

    def test_nonuser(self) -> None:
        assert ms.user_text({"type": "assistant", "message": {"content": "x"}}) is None

    def test_user_bad_message(self) -> None:
        assert ms.user_text({"type": "user", "message": "nope"}) is None


class TestIterRecords:
    def test_parses_and_skips_bad(self, tmp_path: Path) -> None:
        f = tmp_path / "t.jsonl"
        f.write_text('{"type":"user"}\n\nnot json\n["a list"]\n', encoding="utf-8")
        assert list(ms.iter_records([f])) == [{"type": "user"}]

    def test_unreadable_file_skipped(self, tmp_path: Path) -> None:
        assert list(ms.iter_records([tmp_path / "nope.jsonl"])) == []

    def test_boundary_between_files_only(self, tmp_path: Path) -> None:
        a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
        write_jsonl(a, [user("one")])
        write_jsonl(b, [user("two")])
        recs = list(ms.iter_records([a, b]))
        assert [r["type"] for r in recs] == ["user", "session-boundary", "user"]
        assert mr.is_session_boundary(recs[1]) and not mr.is_session_boundary(recs[0])

    def test_boundary_helpers_ignore_the_sentinel(self) -> None:
        boundary = dict(mr.SESSION_BOUNDARY)
        assert ms.extract_skill_invocations(boundary) == []
        assert ms.user_text(boundary) is None

    def test_sentinel_copies_are_independent(self, tmp_path: Path) -> None:
        a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
        write_jsonl(a, [user("one")])
        write_jsonl(b, [user("two")])
        next(r for r in ms.iter_records([a, b]) if mr.is_session_boundary(r))["x"] = 1
        assert mr.SESSION_BOUNDARY == {"type": "session-boundary"}


class TestAggregate:
    def test_counts_invocations(self) -> None:
        stats = ms.aggregate([skill_use("a"), skill_use("a"), skill_use("b")])
        assert stats["a"]["invocations"] == 2
        assert stats["b"]["invocations"] == 1

    def test_attributes_correction_within_window(self) -> None:
        assert ms.aggregate([skill_use("a"), user("no that's wrong")])["a"]["corrections"] == 1

    def test_one_invocation_credited_once_for_repeated_corrections(self) -> None:
        recs = [skill_use("a"), user("that's wrong"), user("still broken")]
        stats = ms.aggregate(recs, window=3)
        assert stats["a"] == {"invocations": 1, "corrections": 1}

    def test_each_invocation_credited_once_when_overlapping(self) -> None:
        recs = [skill_use("a"), user("wrong"), skill_use("a"), user("wrong"), user("wrong")]
        stats = ms.aggregate(recs, window=3)
        assert stats["a"]["invocations"] == 2
        assert stats["a"]["corrections"] <= stats["a"]["invocations"]

    def test_correction_does_not_cross_a_session_boundary(self, tmp_path: Path) -> None:
        a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
        write_jsonl(a, [user("go"), skill_use("a")])
        write_jsonl(b, [user("that's wrong"), user("still broken")])
        stats = ms.aggregate(ms.iter_records([a, b]), window=5)
        assert stats["a"] == {"invocations": 1, "corrections": 0}

    def test_correction_inside_one_session_still_counts(self, tmp_path: Path) -> None:
        a = tmp_path / "a.jsonl"
        write_jsonl(a, [skill_use("a"), user("that's wrong")])
        assert ms.aggregate(ms.iter_records([a]))["a"]["corrections"] == 1

    def test_does_not_work_counts_as_correction(self) -> None:
        assert ms.aggregate([skill_use("a"), user("this does not work")])["a"]["corrections"] == 1

    def test_no_correction_when_praise(self) -> None:
        assert ms.aggregate([skill_use("a"), user("perfect, thanks")])["a"]["corrections"] == 0

    def test_correction_outside_window_not_attributed(self) -> None:
        recs = [skill_use("a"), user("ok"), user("ok"), user("ok"), user("no wrong")]
        assert ms.aggregate(recs, window=1)["a"]["corrections"] == 0


class TestRank:
    def test_scoring_and_sort(self) -> None:
        stats = {"a": {"invocations": 10, "corrections": 5},
                 "b": {"invocations": 2, "corrections": 0}}  # fmt: skip
        rows = ms.rank(stats)
        assert rows[0]["skill"] == "a"
        assert rows[0]["correction_rate"] == 0.5
        assert rows[0]["target_score"] == 7.5  # 10*(0.25+0.5)

    def test_zero_invocations_has_zero_rate(self) -> None:
        rows = ms.rank({"a": {"invocations": 0, "corrections": 0}})
        assert rows[0]["correction_rate"] == 0.0

    def test_in_repo_flag(self) -> None:
        stats = {"a": {"invocations": 1, "corrections": 0}}
        assert ms.rank(stats, known={"a"})[0]["in_repo"] is True
        assert ms.rank(stats, known=set())[0]["in_repo"] is False

    def test_known_none_marks_all_in_repo(self) -> None:
        assert (
            ms.rank({"a": {"invocations": 1, "corrections": 0}}, known=None)[0]["in_repo"] is True
        )

    def test_corrections_rank_but_are_not_labels(self) -> None:
        """Corrections only reorder candidates; no row carries a pass/fail label."""
        rows = ms.rank({"a": {"invocations": 4, "corrections": 4}})
        assert set(rows[0]) == {
            "skill",
            "invocations",
            "corrections",
            "correction_rate",
            "target_score",
            "in_repo",
        }


def _harness(text: str, **extra: Any) -> dict[str, Any]:
    """A user record shaped like a harness-injected turn (synthetic text only)."""
    return {"type": "user", "message": {"content": text}, **extra}


class TestHarnessTurnsAreNotCorrections:
    """Injected user turns must not be scored by the correction cues (issue 7902)."""

    @pytest.mark.parametrize(
        "record",
        [
            _harness("the build is broken, undo it", isMeta=True),
            _harness(
                "This session is being continued from a previous conversation. "
                "The last step was wrong and had to be reverted."
            ),
            _harness("<task-notification><status>failed</status>it broke</task-notification>"),
            _harness(
                "Update on pull request #1 (https://example.invalid/pr/1), "
                "which T3 Code is watching for you:\n- Checks failed: the build is broken"
            ),
            _harness("<system-reminder>the hook is broken, try again</system-reminder>"),
        ],
        ids=["isMeta", "compaction", "task-notification",
             "pr-watch", "system-reminder-only"],
    )  # fmt: skip
    def test_not_credited(self, record: dict[str, Any]) -> None:
        stats = ms.aggregate([skill_use("a"), record])
        assert stats["a"] == {"invocations": 1, "corrections": 0}

    @pytest.mark.parametrize(
        "text",
        [
            "Continue where you left off.",
            "continue from where you left off",
            " Continue where you left off ",
        ],
    )
    def test_resume_prompt_is_skipped_and_does_not_age_the_window(self, text: str) -> None:
        recs = [skill_use("a"), _harness(text), _harness(text), user("no, that's wrong")]
        assert ms.aggregate(recs, window=2)["a"]["corrections"] == 1

    def test_skipped_turns_do_not_age_the_window(self) -> None:
        recs = [skill_use("a"), _harness("x", isMeta=True), _harness("y", isMeta=True),
                user("that's wrong")]  # fmt: skip
        assert ms.aggregate(recs, window=2)["a"]["corrections"] == 1

    def test_real_human_correction_still_counts(self) -> None:
        recs = [skill_use("a"), user("no, that's wrong, revert it")]
        assert ms.aggregate(recs)["a"] == {"invocations": 1, "corrections": 1}

    def test_human_correction_after_harness_turns_counts(self) -> None:
        recs = [
            skill_use("a"),
            _harness("Update on pull request #2 (https://example.invalid/pr/2)"),
            _harness("<task-notification>done</task-notification>"),
            user("no, that's wrong, revert it"),
        ]
        assert ms.aggregate(recs, window=2)["a"]["corrections"] == 1

    def test_tool_result_only_record_is_never_a_correction(self) -> None:
        block = {"type": "tool_result", "tool_use_id": "t1", "content": "broken, that's wrong"}
        result = {"type": "user", "message": {"content": [block]}}
        stats = ms.aggregate([skill_use("a"), result])
        assert stats["a"]["corrections"] == 0

    @pytest.mark.parametrize("results", [1, 2, 25])
    def test_tool_results_do_not_age_the_window(self, results: int) -> None:
        # Issue #8207: two tool results used up the default window, so a skill that
        # called any tool could never earn the correction that followed it.
        block = {"type": "tool_result", "tool_use_id": "t", "content": "ok"}
        tool_result = {"type": "user", "message": {"content": [block]}}
        recs = [skill_use("a"), *[tool_result] * results, user("that's wrong")]
        assert ms.aggregate(recs, window=2)["a"]["corrections"] == 1

    @pytest.mark.parametrize(
        "envelope",
        [
            '[T3 Code: the agent in T3 thread "mcp:launch:26c1" sent this message.]',
            "[T3 Code: this message came through T3 Code's tools, not from the user typing.]",
        ],
    )
    def test_t3_agent_message_is_skipped(self, envelope: str) -> None:
        recs = [skill_use("a"), user(envelope + "\nThe count is wrong"), user("next")]
        assert ms.aggregate(recs)["a"]["corrections"] == 0
        recs = [skill_use("a"), *[user(envelope)] * 3, user("that's wrong")]
        assert ms.aggregate(recs)["a"]["corrections"] == 1

    def test_human_text_about_t3_code_still_counts(self) -> None:
        said = 'the log says [T3 Code: the agent in T3 thread "x" sent this], which is wrong'
        recs = [skill_use("a"), user(said)]
        assert ms.aggregate(recs)["a"]["corrections"] == 1

    def test_human_turns_still_age_the_window(self) -> None:
        recs = [skill_use("a"), user("thanks"), user("next"), user("that's wrong")]
        assert ms.aggregate(recs, window=2)["a"]["corrections"] == 0

    def test_meta_false_is_a_normal_turn(self) -> None:
        recs = [skill_use("a"), _harness("that's wrong", isMeta=False)]
        assert ms.aggregate(recs)["a"]["corrections"] == 1


class TestPluginPrefixedNames:
    def test_prefixed_and_bare_merge_into_one_skill(self) -> None:
        stats = ms.aggregate([skill_use("project-toolkit:ship"), skill_use("ship")])
        assert stats == {"ship": {"invocations": 2, "corrections": 0}}

    def test_prefixed_correction_credited_to_bare_name(self) -> None:
        stats = ms.aggregate([skill_use("project-toolkit:ship"), user("that's wrong")])
        assert stats == {"ship": {"invocations": 1, "corrections": 1}}

    def test_name_without_colon_is_unchanged(self) -> None:
        assert ms.aggregate([skill_use("pr-review")]) == {
            "pr-review": {"invocations": 1, "corrections": 0}
        }

    @pytest.mark.parametrize("name", ["plugin:", ":"])
    def test_empty_remainder_keeps_the_raw_name(self, name: str) -> None:
        assert list(ms.aggregate([skill_use(name)])) == [name]

    def test_extract_skill_invocations_strips_prefix(self) -> None:
        assert mr.extract_skill_invocations(skill_use("project-toolkit:ship")) == ["ship"]

    def test_rank_in_repo_check_strips_prefix(self) -> None:
        stats = {"project-toolkit:ship": {"invocations": 1, "corrections": 0}}
        assert ms.rank(stats, known={"ship"})[0]["in_repo"] is True
        assert ms.rank(stats, known={"other"})[0]["in_repo"] is False


class TestQualifiedNamesAtEveryBoundary:
    def test_tasks_skill_argument_accepts_prefixed_name(self) -> None:
        recs = [user("ship the change"), skill_use("project-toolkit:ship")]
        assert ms.extract_tasks(recs, "project-toolkit:ship") == ["ship the change"]
        assert ms.extract_tasks(recs, "ship") == ["ship the change"]

    def test_slash_command_tag_with_plugin_prefix_is_counted(self) -> None:
        rec = user("<command-name>/project-toolkit:ship</command-name>")
        assert mr.extract_skill_invocations(rec) == ["ship"]

    def test_slash_command_tag_without_prefix_still_counted(self) -> None:
        assert mr.extract_skill_invocations(user("<command-name>/ship</command-name>")) == ["ship"]

    def test_last_prompt_prefixed_command_is_counted(self) -> None:
        rec = {"type": "last-prompt", "prompt": "<command-name>/p:ship</command-name>"}
        assert mr.extract_skill_invocations(rec) == ["ship"]

    def test_merge_stats_folds_qualified_keys(self) -> None:
        old = {"project-toolkit:ship": {"invocations": 4, "corrections": 1}}
        new = {"ship": {"invocations": 2, "corrections": 0}}
        assert ms.merge_stats([old, new]) == {"ship": {"invocations": 6, "corrections": 1}}


class TestHarnessTurnPrecision:
    PR_WATCH = (
        "Update on pull request #42 (https://example.invalid/pr/42), "
        "which T3 Code is watching for you:\n- All 8 required checks passed on abc1234."
    )

    def test_flagged_compact_summary_without_usual_opening_is_skipped(self) -> None:
        rec = _harness("Earlier work was wrong and got reverted.", isCompactSummary=True)
        assert ms.aggregate([skill_use("a"), rec])["a"]["corrections"] == 0

    def test_compact_summary_flag_false_is_a_normal_turn(self) -> None:
        rec = _harness("that's wrong", isCompactSummary=False)
        assert ms.aggregate([skill_use("a"), rec])["a"]["corrections"] == 1

    def test_quoted_task_notification_mid_sentence_counts(self) -> None:
        text = "no, that's wrong: your <task-notification> handler dropped the status"
        assert ms.aggregate([skill_use("a"), user(text)])["a"]["corrections"] == 1

    def test_leading_task_notification_envelope_is_skipped(self) -> None:
        text = "  \n<task-notification><status>failed</status>broken</task-notification>"
        assert ms.aggregate([skill_use("a"), user(text)])["a"]["corrections"] == 0

    def test_real_pr_watch_header_is_skipped(self) -> None:
        stats = ms.aggregate([skill_use("a"), user(self.PR_WATCH + " It is broken.")])
        assert stats["a"]["corrections"] == 0

    def test_human_text_opening_like_pr_watch_still_counts(self) -> None:
        text = "Update on pull request #42: the last change is wrong"
        assert ms.aggregate([skill_use("a"), user(text)])["a"]["corrections"] == 1


class TestExtractTasks:
    def test_captures_preceding_prompt(self) -> None:
        recs = [user("optimize the build skill"), skill_use("build")]
        assert ms.extract_tasks(recs, "build") == ["optimize the build skill"]

    def test_prompt_does_not_cross_a_session_boundary(self, tmp_path: Path) -> None:
        a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
        write_jsonl(a, [user("session A prompt")])
        write_jsonl(b, [skill_use("x"), user("session B prompt"), skill_use("x")])
        tasks = ms.extract_tasks(ms.iter_records([a, b]), "x")
        assert tasks == ["session B prompt"]

    def test_no_prompt_no_task(self) -> None:
        assert ms.extract_tasks([skill_use("x")], "x") == []

    def test_blank_prompt_ignored(self) -> None:
        assert ms.extract_tasks([user("   "), skill_use("x")], "x") == []
