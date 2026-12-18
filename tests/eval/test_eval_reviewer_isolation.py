"""Offline tests for scripts/eval/eval_reviewer_isolation.py (issue #7872). No CLI runs."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "eval" / "eval_reviewer_isolation.py"


def _load():
    spec = importlib.util.spec_from_file_location("eval_reviewer_isolation", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ev = _load()

OLD_DOC = """# x

## Running without a subagent tool

2. **A fresh `claude -p` process per axis**:

   ```bash
   # comment
   OLD_COMMAND
   ```

## Next
""".replace(
    "OLD_COMMAND",
    'claude -p --system-prompt-file "<axis-prompt>" --allowedTools "Read Grep Glob"'
    ' < context.txt > "axis-{role}.out"',
)


def test_extract_command_reads_the_old_command() -> None:
    assert ev.extract_command(OLD_DOC) == (
        'claude -p --system-prompt-file "<axis-prompt>" --allowedTools "Read Grep Glob"'
        ' < context.txt > "axis-{role}.out"'
    )


def test_extract_command_joins_continued_lines() -> None:
    doc = OLD_DOC.replace(
        'claude -p --system-prompt-file "<axis-prompt>" --allowedTools',
        'claude -p --system-prompt-file "<axis-prompt>" \\\n     --allowedTools',
    )

    assert "--allowedTools" in ev.extract_command(doc)


def test_extract_command_reads_the_current_document() -> None:
    command = ev.extract_command(ev.read_doc(None))

    assert command.startswith("claude -p --safe-mode")
    assert "--include-hook-events" in command


@pytest.mark.parametrize(
    "doc",
    ["# no section\n", "## Running without a subagent tool\n\nno fence here\n"],
)
def test_extract_command_refuses_a_document_without_the_command(doc: str) -> None:
    with pytest.raises(ev.ConfigError):
        ev.extract_command(doc)


def test_build_argv_keeps_only_the_claude_call_and_adds_stream_flags() -> None:
    argv = ev.build_argv(ev.extract_command(OLD_DOC), Path("/tmp/p.md"), "haiku")

    assert argv == [
        "claude",
        "-p",
        "--model",
        "haiku",
        "--system-prompt-file",
        "/tmp/p.md",
        "--allowedTools",
        "Read Grep Glob",
        "--output-format",
        "stream-json",
        "--verbose",
        "--include-hook-events",
    ]


def test_build_argv_does_not_duplicate_flags_the_command_has() -> None:
    command = ev.extract_command(ev.read_doc(None))
    argv = ev.build_argv(command, Path("/tmp/p.md"), "haiku")

    for flag in ("--output-format", "--verbose", "--include-hook-events", "--model"):
        assert argv.count(flag) == 1, flag
    assert "<" not in argv and "python3" not in argv


def test_build_argv_refuses_a_non_claude_command() -> None:
    with pytest.raises(ev.ConfigError):
        ev.build_argv("codex exec x", Path("/tmp/p.md"), "haiku")


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["claude", "-p", "--tools", "Read,Grep,Glob"], ["Read", "Grep", "Glob"]),
        (["claude", "-p", "--allowedTools", "Read Grep"], ["Read", "Grep"]),
        (["claude", "-p"], ["Read", "Grep", "Glob"]),
    ],
)
def test_allowed_tools(argv: list[str], expected: list[str]) -> None:
    assert ev.allowed_tools(argv) == expected


def test_planted_settings_add_both_hooks_with_the_canary() -> None:
    settings = ev.planted_settings()

    assert set(settings["hooks"]) == {"SessionStart", "UserPromptSubmit"}
    assert ev.CANARY in json.dumps(settings)


def test_headline_sums_channels_leaks_and_failures() -> None:
    arms = [
        {
            "arm": "user-config",
            "open_channels": ["hooks", "tools"],
            "hook_events": 3,
            "canary": False,
        },
        {"arm": "planted-hook", "open_channels": ["hooks"], "hook_events": 2, "canary": True},
        {"arm": "broken", "error": "rc 1"},
    ]

    assert ev.headline(arms) == {
        "failed_arms": ["broken"],
        "open_channels_total": 3,
        "canary_leaks": 1,
        "hook_events_total": 5,
    }


def test_main_exit_2_for_a_ref_without_the_document(capsys: pytest.CaptureFixture[str]) -> None:
    assert ev.main(["--ref", "0000000000000000000000000000000000000000", "--print-command"]) == 2


def test_main_print_command_needs_no_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert ev.main(["--print-command"]) == 0
    argv = json.loads(capsys.readouterr().out)
    assert argv[:2] == ["claude", "-p"]
