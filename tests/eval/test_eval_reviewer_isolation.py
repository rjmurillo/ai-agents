"""Offline tests for scripts/eval/eval_reviewer_isolation.py (issue #7872). No CLI runs."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from tests.require_support import require, require_equal

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "eval" / "eval_reviewer_isolation.py"
EXIT_CONFIG = 2
PROMPT = Path("axis-prompt.md")


def _load():
    spec = importlib.util.spec_from_file_location("eval_reviewer_isolation", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ev = _load()

OLD_COMMAND = (
    'claude -p --system-prompt-file "<axis-prompt>" --allowedTools "Read Grep Glob"'
    ' < context.txt > "axis-{role}.out"'
)
OLD_DOC = f"""# x

## Running without a subagent tool

2. **A fresh `claude -p` process per axis**:

   ```bash
   # comment
   {OLD_COMMAND}
   ```

## Next
"""


def test_extract_command_reads_the_old_command() -> None:
    require_equal(ev.extract_command(OLD_DOC), OLD_COMMAND)


def test_extract_command_reads_the_current_document() -> None:
    command = ev.extract_command(ev.read_doc(None))

    require(command.startswith("claude -p --safe-mode"), command)
    require("--include-hook-events" in command, command)


@pytest.mark.parametrize(
    "doc",
    [
        "# no section\nclaude -p --x\n",
        "## Running without a subagent tool\n\nno command here\n## Next\nclaude -p --x\n",
    ],
)
def test_extract_command_refuses_a_document_without_the_command(doc: str) -> None:
    with pytest.raises(ValueError, match="no `claude -p` command"):
        ev.extract_command(doc)


def test_build_argv_keeps_only_the_claude_call_and_adds_stream_flags() -> None:
    argv = ev.build_argv(OLD_COMMAND, PROMPT, "haiku")

    require_equal(
        argv,
        [
            "claude",
            "-p",
            "--model",
            "haiku",
            "--system-prompt-file",
            "axis-prompt.md",
            "--allowedTools",
            "Read Grep Glob",
            "--output-format",
            "stream-json",
            "--verbose",
            "--include-hook-events",
        ],
    )


def test_build_argv_does_not_duplicate_flags_the_command_has() -> None:
    argv = ev.build_argv(ev.extract_command(ev.read_doc(None)), PROMPT, "haiku")

    for flag in ("--output-format", "--verbose", "--include-hook-events", "--model"):
        require_equal((flag, argv.count(flag)), (flag, 1))
    require("<" not in argv and "python3" not in argv, argv)


def test_build_argv_refuses_a_non_claude_command() -> None:
    with pytest.raises(ValueError, match="does not start with `claude -p`"):
        ev.build_argv("codex exec x", PROMPT, "haiku")


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["claude", "-p", "--tools", "Read,Grep,Glob"], ("Read", "Grep", "Glob")),
        (["claude", "-p", "--allowedTools", "Read Grep"], ("Read", "Grep")),
        (["claude", "-p"], ("Read", "Grep", "Glob")),
    ],
)
def test_allowed_tools(argv: list[str], expected: tuple[str, ...]) -> None:
    require_equal(ev.allowed_tools(argv), expected)


def test_planted_settings_add_both_hooks_with_the_canary() -> None:
    settings = json.loads(ev.planted_settings())

    require_equal(set(settings["hooks"]), {"SessionStart", "UserPromptSubmit"})
    require(ev.CANARY in json.dumps(settings))


def test_stream_facts_reads_version_and_first_turn_tokens() -> None:
    usage = {"input_tokens": 4, "cache_creation_input_tokens": 3000, "cache_read_input_tokens": 6}
    events = [
        {"type": "system", "subtype": "init", "claude_code_version": "9.9.9"},
        {"type": "assistant", "message": {"usage": usage}},
        {"type": "assistant", "message": {"usage": {"input_tokens": 99}}},
    ]
    stdout = "\n".join(["noise", *(json.dumps(e) for e in events)])

    require_equal(ev.stream_facts(stdout), ("9.9.9", 3010))
    require_equal(ev.stream_facts(""), (None, 0))


def test_headline_sums_channels_leaks_and_failures() -> None:
    arms = [
        {"arm": "user-config", "open_channels": ["hooks", "tools"], "hook_events": 3, "canary": 0},
        {"arm": "planted-hook", "open_channels": ["hooks"], "hook_events": 2, "canary": 1},
        {"arm": "broken", "open_channels": [], "hook_events": 0, "canary": 0, "error": "rc 1"},
    ]

    require_equal(
        ev.headline(arms),
        {
            "failed_arms": ["broken"],
            "open_channels_total": 3,
            "canary_leaks": 1,
            "hook_events_total": 5,
        },
    )


def test_main_exit_2_for_a_ref_without_the_document() -> None:
    ref = "0000000000000000000000000000000000000000"

    require_equal(ev.main(["--ref", ref, "--print-command"]), EXIT_CONFIG)


def test_main_exit_2_for_a_command_that_is_not_claude_p() -> None:
    require_equal(ev.main(["--command", "echo hello", "--print-command"]), EXIT_CONFIG)


def test_main_print_command_needs_no_cli(capsys: pytest.CaptureFixture[str]) -> None:
    require_equal(ev.main(["--print-command"]), 0)
    require_equal(json.loads(capsys.readouterr().out)[:2], ["claude", "-p"])
