"""Tests for scripts.failure_classifier.workarounds: candidates, inventory, validator."""

from __future__ import annotations

from typing import Any

import pytest

from scripts import redact_secrets
from scripts.failure_classifier import (
    KIND_ALTERNATIVE,
    KIND_FIX_THEN_RETRY,
    FailureEvent,
    events_from_records,
    redact_text,
    unmarked_failures,
    workaround_candidates,
)
from scripts.failure_classifier import workarounds as wa
from scripts.redact_secrets import redact
from tests.require_support import require, require_equal


def use(
    use_id: str, name: str, tool_input: ToolInput, *, sidechain: bool = False
) -> dict[str, Any]:
    return {
        "type": "assistant",
        "isSidechain": sidechain,
        "message": {
            "content": [{"type": "tool_use", "id": use_id, "name": name, "input": tool_input}]
        },
    }


def result(use_id: str, content: str, *, is_error: bool | None = None) -> dict[str, Any]:
    block: dict[str, Any] = {"type": "tool_result", "tool_use_id": use_id, "content": content}
    if is_error is not None:
        block["is_error"] = is_error
    return {"type": "user", "isSidechain": False, "message": {"content": [block]}}


def calls(*steps: tuple[str, dict[str, Any], str, bool]) -> list[FailureEvent]:
    """Events from (tool, input, output, failed) steps, in order.

    Returns:
        Events from (tool, input, output, failed) steps, in order.
    """
    return events_from_records(
        [
            record
            for number, (tool, tool_input, output, failed) in enumerate(steps)
            for record in (
                use(f"t{number}", tool, tool_input),
                result(f"t{number}", output, is_error=True if failed else None),
            )
        ]
    )


def bash(command: str) -> dict[str, Any]:
    return {"command": command}


# The most input redact_text reads; a longer input is cut.
REDACT_INPUT_CAP = 20_000
# A tool_use input: a dict for most tools, any JSON value in a test.
ToolInput = Any
BODY_FILE_FAIL = "Exit code 2\nerror: --body-file rejected: path is inside a dot directory"
PERM_FAIL = "Exit code 1\nerror: refusing a group-writable file"


class TestCandidatesPositive:
    @staticmethod
    def test_related_success_with_different_input_is_an_alternative() -> None:
        events = calls(
            (
                "Bash",
                bash("post_reply.py --pr 5 --body-file .notes/reply.md"),
                BODY_FILE_FAIL,
                True,
            ),
            ("Bash", bash("post_reply.py --pr 5 --body 'text'"), "posted", False),
        )
        found = workaround_candidates(events)
        require_equal(len(found), 1)
        require_equal(found[0].kind, KIND_ALTERNATIVE)
        require("--body-file" in found[0].failed, "'--body-file' in found[0].failed")
        require("--body 'text'" in found[0].succeeded, "\"--body 'text'\" in found[0].succeeded")
        require("dot directory" in found[0].error, "'dot directory' in found[0].error")

    @staticmethod
    def test_fix_then_retry_names_the_intervening_call() -> None:
        events = calls(
            ("Bash", bash("edit_pr_body.py --file pr_body.md"), PERM_FAIL, True),
            ("Bash", bash("chmod 600 pr_body.md"), "", False),
            ("Bash", bash("edit_pr_body.py --file pr_body.md"), "updated", False),
        )
        found = workaround_candidates(events)
        require_equal(len(found), 1)
        require_equal(found[0].kind, KIND_FIX_THEN_RETRY)
        require_equal(found[0].succeeded, "chmod 600 pr_body.md")

    @staticmethod
    def test_alternative_survives_an_edit_before_the_identical_retry() -> None:
        events = calls(
            ("Bash", bash("post_reply.py --pr 5 --body-file .n/r.md"), BODY_FILE_FAIL, True),
            ("Bash", bash("post_reply.py --pr 5 --body 'text'"), "posted", False),
            ("Edit", {"file_path": "/repo/post_reply.py"}, "edited", False),
            ("Bash", bash("post_reply.py --pr 5 --body-file .n/r.md"), "posted", False),
        )
        found = workaround_candidates(events)
        require_equal([c.kind for c in found], [KIND_ALTERNATIVE])
        require("--body 'text'" in found[0].succeeded, "\"--body 'text'\" in found[0].succeeded")

    @staticmethod
    def test_same_failure_twice_collapses_with_a_count() -> None:
        step_fail = ("Bash", bash("post_reply.py --body-file .a/x.md"), BODY_FILE_FAIL, True)
        step_ok = ("Bash", bash("post_reply.py --body 'x'"), "ok", False)
        found = workaround_candidates(calls(step_fail, step_ok, step_fail, step_ok))
        require_equal(len(found), 1)
        require_equal(found[0].seen, 2)

    @staticmethod
    def test_candidates_keep_transcript_order() -> None:
        events = calls(
            ("Bash", bash("post_reply.py --body-file .a/x.md"), BODY_FILE_FAIL, True),
            ("Bash", bash("post_reply.py --body 'x'"), "ok", False),
            ("Bash", bash("edit_pr_body.py --file pr.md"), PERM_FAIL, True),
            ("Bash", bash("chmod 600 pr.md"), "", False),
            ("Bash", bash("edit_pr_body.py --file pr.md"), "updated", False),
        )
        found = workaround_candidates(events)
        require_equal([c.first_index for c in found], sorted(c.first_index for c in found))
        require_equal(len(found), 2)


class TestCandidatesNegative:
    @staticmethod
    def test_identical_retry_with_nothing_between_is_not_a_workaround() -> None:
        events = calls(
            ("Bash", bash("curl http://x"), "Exit code 7\nerror: connection refused", True),
            ("Bash", bash("curl http://x"), "ok", False),
        )
        require_equal(workaround_candidates(events), [])

    @staticmethod
    def test_edit_between_failure_and_retry_is_not_a_workaround() -> None:
        events = calls(
            (
                "Bash",
                bash("pytest tests/test_app.py"),
                "Exit code 1\nerror: assertion failed",
                True,
            ),
            ("Edit", {"file_path": "/repo/app.py"}, "edited", False),
            ("Bash", bash("pytest tests/test_app.py"), "1 passed", False),
        )
        require_equal(workaround_candidates(events), [])

    @staticmethod
    def test_user_rejection_is_not_friction() -> None:
        events = calls(
            ("Bash", bash("rm build.log"), "The user doesn't want to take this action", True),
            ("Bash", bash("rm build.log --force"), "ok", False),
        )
        require_equal(workaround_candidates(events), [])

    @staticmethod
    def test_check_command_failure_is_not_friction() -> None:
        events = calls(
            ("Bash", bash("set -o pipefail; pytest tests/"), "Exit code 1\nerror: 3 failed", True),
            ("Bash", bash("pytest tests/test_one.py"), "ok", False),
        )
        require_equal(workaround_candidates(events), [])

    @staticmethod
    def test_non_shell_tools_are_never_candidates() -> None:
        events = calls(
            ("Read", {"file_path": "/a/b.txt"}, "error: no such file", True),
            ("Read", {"file_path": "/a/c.txt"}, "content", False),
        )
        require_equal(workaround_candidates(events), [])

    @staticmethod
    def test_failure_with_no_failure_words_is_dropped() -> None:
        events = calls(
            ("Bash", bash("grep -q needle hay.txt"), "Exit code 1", True),
            ("Bash", bash("grep -q needle other.txt"), "", False),
        )
        require_equal(workaround_candidates(events), [])

    @staticmethod
    def test_success_marked_ok_is_never_a_failure() -> None:
        events = calls(
            ("Bash", bash("cat log.txt"), "error: old failure in the log", False),
            ("Bash", bash("cat log2.txt"), "fine", False),
        )
        require_equal(workaround_candidates(events), [])

    @staticmethod
    def test_unrelated_success_is_not_a_workaround() -> None:
        events = calls(
            ("Bash", bash("post_reply.py --body-file .a/x.md"), BODY_FILE_FAIL, True),
            ("Bash", bash("git status"), "clean", False),
        )
        require_equal(workaround_candidates(events), [])

    @staticmethod
    def test_running_own_scratch_script_is_not_friction() -> None:
        events = calls(
            (
                "Bash",
                bash("python3 .project-toolkit/scratch/probe.py"),
                "Exit code 1\nTraceback (most recent call last):\nValueError: x",
                True,
            ),
            ("Bash", bash("python3 .project-toolkit/scratch/probe.py --fix"), "ok", False),
        )
        require_equal(workaround_candidates(events), [])

    @staticmethod
    def test_sidechain_calls_are_ignored() -> None:
        records = [
            use("s1", "Bash", bash("post_reply.py --body-file .a/x.md"), sidechain=True),
            {**result("s1", BODY_FILE_FAIL, is_error=True), "isSidechain": True},
            use("s2", "Bash", bash("post_reply.py --body 'x'"), sidechain=True),
            {**result("s2", "ok"), "isSidechain": True},
        ]
        require_equal(workaround_candidates(events_from_records(records)), [])

    @staticmethod
    def test_empty_input_gives_no_candidates() -> None:
        require_equal(workaround_candidates([]), [])


class TestCandidatesOutputSafety:
    @staticmethod
    def test_secret_in_command_is_redacted() -> None:
        token = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
        events = calls(
            (
                "Bash",
                bash(f"gh api user -H 'Authorization: Bearer {token}' --body-file .d/x"),
                "Exit code 1\nerror: --body-file rejected: dot directory",
                True,
            ),
            ("Bash", bash("gh api user --body 'x'"), "ok", False),
        )
        found = workaround_candidates(events)
        require_equal(len(found), 1)
        require(token not in found[0].failed, "token not in found[0].failed")
        require(
            "Bearer" not in found[0].failed or "[redacted]" in found[0].failed,
            "'Bearer' not in found[0].failed or '[redacted]' in found[0].failed",
        )

    @staticmethod
    def test_secret_in_error_text_is_redacted() -> None:
        events = calls(
            (
                "Bash",
                bash("deploy.py --body-file .d/x"),
                "Exit code 1\nerror: bad token password=hunter2hunter2 for --body-file",
                True,
            ),
            ("Bash", bash("deploy.py --body 'x'"), "ok", False),
        )
        found = workaround_candidates(events)
        require(found, "found")
        require("hunter2hunter2" not in found[0].error, "'hunter2hunter2' not in found[0].error")

    @staticmethod
    def test_fields_respect_length_caps() -> None:
        long_command = "post_reply.py --body-file .a/x.md " + "word " * 500
        long_error = "Exit code 1\nerror: " + "boom " * 500 + "\nsecond line\nthird line"
        events = calls(
            ("Bash", bash(long_command), long_error, True),
            ("Bash", bash("post_reply.py --body-file .a/x.md --body 'x'"), "ok", False),
        )
        found = workaround_candidates(events)
        require(found, "found")
        require(
            len(found[0].failed) <= wa.COMMAND_MAX_CHARS,
            "len(found[0].failed) <= wa.COMMAND_MAX_CHARS",
        )
        require(
            len(found[0].error) <= wa.ERROR_MAX_CHARS, "len(found[0].error) <= wa.ERROR_MAX_CHARS"
        )
        require(
            len(found[0].succeeded) <= wa.COMMAND_MAX_CHARS * wa.FIX_MAX_CALLS + 20,
            "len(found[0].succeeded) <= wa.COMMAND_MAX_CHARS * wa.FIX_MAX_CALLS + 20",
        )


SECRET_CORPUS = (
    "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8",
    "github_pat_" + "11ABCDEFG0abcdefghij_KLMNOPQRSTUVWXYZ0123456789abcdefghijklmnopqrstuv",
    "AKIA" + "IOSFODNN7EXAMPLE",
    "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc",
    "xoxb-" + "123456789012-abcdefghijklmnop",
    "sk-ant-" + "api03-A1b2C3d4E5f6G7h8I9j0",
    "sk-proj-" + "A1b2C3d4E5f6G7h8I9j0",
    "AIza" + "SyA1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q",
    "Authorization: Bearer abcdefghijklmnop.qrstuvwx.yz0123456789",
    "https://user:s3cretpass@example.com/path",
)

# Shapes only the lib redactor hides. scripts.redact_secrets does not flag a
# credential flag or a KEY=value assignment, so the lib is stricter on purpose:
# a workaround command often carries one, and the report must not print it.
LIB_ONLY_CORPUS = (
    "--password hunter2hunter2",
    "API_KEY=abcd1234efgh5678",
)


class TestRedactText:
    @staticmethod
    @pytest.mark.parametrize("secret", SECRET_CORPUS)
    def test_secret_shapes_are_removed(secret: str) -> None:
        out = redact_text(f"run it with {secret} now")
        require("[redacted]" in out, "'[redacted]' in out")
        for fragment in ("A1b2C3d4E5f6", "IOSFODNN7", "4eC39Hq", "123456789012-abc", "s3cretpass"):
            require(fragment not in out, "fragment not in out")
        require("hunter2hunter2" not in out, "'hunter2hunter2' not in out")
        require("abcd1234efgh5678" not in out, "'abcd1234efgh5678' not in out")

    @staticmethod
    def test_plain_text_is_unchanged() -> None:
        text = "pytest tests/test_app.py -q --maxfail=1"
        require_equal(redact_text(text), text)

    @staticmethod
    def test_empty_text_is_unchanged() -> None:
        require_equal(redact_text(""), "")

    @staticmethod
    def test_long_hex_run_is_removed() -> None:
        digest = "0123456789abcdef" * 4
        require(digest not in redact_text(f"sha {digest}"), "a 64-char hex digest is not masked")

    @staticmethod
    def test_oversize_input_is_bounded() -> None:
        out = redact_text("word " * 100_000)
        require(len(out) <= REDACT_INPUT_CAP, "the redacted output exceeds the input cap")

    @staticmethod
    @pytest.mark.parametrize("secret", LIB_ONLY_CORPUS)
    def test_lib_hides_credential_flags_and_assignments(secret: str) -> None:
        out = redact_text(f"cmd {secret} end")
        require("[redacted]" in out, "'[redacted]' in out")
        require("hunter2hunter2" not in out, "'hunter2hunter2' not in out")
        require("abcd1234efgh5678" not in out, "'abcd1234efgh5678' not in out")

    @staticmethod
    @pytest.mark.parametrize("secret", SECRET_CORPUS)
    def test_lib_hides_everything_the_repo_redactor_hides(secret: str) -> None:
        """The lib redactor must be at least as strict as scripts.redact_secrets.

        The plugin lib cannot import scripts.redact_secrets in an install, so
        the lib keeps its own redactor. This test fails when the repo redactor
        hides a corpus string that the lib redactor leaves alone. The lib is
        stricter, never looser: LIB_ONLY_CORPUS lists the extra shapes.
        """
        sample = f"cmd {secret} end"
        require(
            redact(sample, include_hex=True).redacted, "redact(sample, include_hex=True).redacted"
        )
        require(redact_text(sample) != sample, "redact_text(sample) != sample")

    @staticmethod
    @pytest.mark.parametrize(
        "before",
        [
            *("\x1b[K", "\x1b[0m", "\x1b[1A", "\x1b[A", "\x1bA"),
            *("%3D", "%AD", "\\u003d", "\\u00ad", "\\xad", "\\n"),
            *("_", "x", "/"),
        ],
    )
    @pytest.mark.parametrize("prefix", ["sk-ant-", "sk-proj-", "AIza"])
    def test_lib_hides_a_key_that_touches_other_text(prefix: str, before: str) -> None:
        """Both redactors hide a key right after a terminal code or an escaped character."""
        body = "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6QrS"
        sample = f"cmd {before}{prefix}{body} end"
        require(body not in redact(sample, include_hex=True).text, "the repo redactor left the key")
        require_equal(redact_text(sample), f"cmd {before}[redacted] end")

    @staticmethod
    @pytest.mark.parametrize("word", ["task-ant-", "hotsk-ant-", "ask-ant-"])
    def test_a_key_prefix_inside_a_word_is_unchanged(word: str) -> None:
        text = f"run [{word}colony-optimization-benchmark] now"
        require_equal(redact_text(text), text)

    @staticmethod
    def test_both_redactors_use_the_same_key_start() -> None:
        require_equal(wa._KEY_START, redact_secrets._KEY_START)


SLOT_REFUSAL = "pushing\nERROR: semgrep: no free heavy-stage slot after 420.001s\ndone"


class TestUnmarkedFailures:
    @staticmethod
    def test_success_call_with_a_failure_line_is_reported() -> None:
        events = calls(("Bash", bash("git push 2>&1 | tail -4"), SLOT_REFUSAL, False))
        found = unmarked_failures(events)
        require_equal(len(found), 1)
        require_equal(found[0].command, "git push 2>&1 | tail -4")
        require_equal(found[0].line, "ERROR: semgrep: no free heavy-stage slot after 420.001s")
        require_equal(found[0].seen, 1)

    @staticmethod
    @pytest.mark.parametrize(
        "output",
        [
            "Traceback (most recent call last):\n  File x",
            "lefthook_runner: pre-push FAILED (exit 1)",
            "semgrep-core exited with -11!",
            "fatal: not a git repository",
            "Refusing to run semgrep uncapped",
            "bash: jq: command not found",
            "ModuleNotFoundError: No module named 'yaml'",
        ],
    )
    def test_each_failure_shape_matches(output: str) -> None:
        require_equal(len(unmarked_failures(calls(("Bash", bash("tail log"), output, False)))), 1)

    @staticmethod
    @pytest.mark.parametrize(
        "output",
        ["all 12 passed", "0 errors, 0 warnings", "usage: tool [-h]", "exited with 0", ""],
    )
    def test_clean_output_is_not_reported(output: str) -> None:
        require_equal(unmarked_failures(calls(("Bash", bash("tail log"), output, False))), [])

    @staticmethod
    def test_call_marked_failed_is_left_to_the_candidates() -> None:
        events = calls(("Bash", bash("git push"), "Exit code 1\n" + SLOT_REFUSAL, True))
        require_equal(unmarked_failures(events), [])

    @staticmethod
    def test_check_command_and_non_shell_tool_are_skipped() -> None:
        events = calls(
            ("Bash", bash("pytest tests/a.py"), "ERROR: file not found", False),
            ("Read", {"file_path": "log.txt"}, "ERROR: semgrep refused", False),
        )
        require_equal(unmarked_failures(events), [])

    @staticmethod
    def test_same_line_collapses_with_a_count() -> None:
        events = calls(
            ("Bash", bash("tail a.log"), "ERROR: slot wait 420s", False),
            ("Bash", bash("tail b.log"), "ERROR: slot wait 431s", False),
        )
        found = unmarked_failures(events)
        require_equal(
            [(item.command, item.seen, item.first_index) for item in found], [("tail a.log", 2, 0)]
        )

    @staticmethod
    def test_output_is_redacted_and_capped() -> None:
        secret = "ghp_" + "a1B2" * 9
        events = calls(
            (
                "Bash",
                bash(f"curl -H 'Authorization: Bearer {secret}' x"),
                "ERROR: " + "y" * 900,
                False,
            )
        )
        found = unmarked_failures(events)[0]
        require(secret not in found.command, "secret not in found.command")
        require(len(found.line) <= wa.ERROR_MAX_CHARS, "len(found.line) <= wa.ERROR_MAX_CHARS")

    @staticmethod
    def test_entry_count_is_capped() -> None:
        steps = [
            ("Bash", bash(f"tail {n}.log"), f"ERROR: stage {chr(97 + n)} broke", False)
            for n in range(wa.UNMARKED_MAX + 3)
        ]
        require_equal(len(unmarked_failures(calls(*steps))), wa.UNMARKED_MAX)
