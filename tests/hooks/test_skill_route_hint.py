#!/usr/bin/env python3
"""Contract for the skill route hint shim (issue #7914, SPEC-skill-activation-on-plain-tasks L3).

Unit tests run the shipped shim in process. Runtime tests install a copy of the
shipped plugin outside this repository and run the registered ``UserPromptSubmit``
command as Claude Code does, because the dispatcher exits at once inside a
checkout that publishes the plugin and would prove nothing here.

Negative controls: the opt-out env var silences the hint, a slash command gets
none, and bad stdin exits 0 with no hint (exit code 2 would block the prompt).
"""

from __future__ import annotations

import importlib.util
import io
import json
import re
import shutil
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

from tests.hooks.test_plugin_memory_recall_runtime import (
    MEMORY_ID,
    PROMPT,
    TIMEOUT_SECONDS,
    Harness,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PLUGIN_SOURCE = REPO_ROOT / "src" / "claude"
SHIM_PATH = PLUGIN_SOURCE / "hooks" / "UserPromptSubmit" / "invoke_skill_route_hint.py"
PLAIN_PROMPT = "Fix the failing parse_date function in utils.py"
MAX_HINT_BYTES = 400


def _load_shim() -> ModuleType:
    spec = importlib.util.spec_from_file_location("invoke_skill_route_hint", SHIM_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shim = _load_shim()


def _run(stdin: str, env: dict[str, str] | None = None) -> tuple[int, str]:
    out = io.StringIO()
    code = shim.run(io.StringIO(stdin), out, env or {})
    return code, out.getvalue()


def _payload(prompt: object) -> str:
    return json.dumps({"prompt": prompt, "hook_event_name": "UserPromptSubmit"})


def test_a_plain_prompt_emits_one_valid_hook_document() -> None:
    code, out = _run(_payload(PLAIN_PROMPT))

    assert code == 0
    document = json.loads(out)
    assert set(document) == {"hookSpecificOutput"}
    assert document["hookSpecificOutput"] == {
        "hookEventName": "UserPromptSubmit",
        "additionalContext": shim.HINT,
    }
    assert out.count("\n") == 1


@pytest.mark.parametrize(
    "stdin",
    [
        "",
        "not json",
        "[]",
        "null",
        "{}",
        '{"prompt": 7}',
        '{"prompt": null}',
        '{"prompt": "   "}',
        '{"prompt": "/project-toolkit:build"}',
    ],
)
def test_bad_input_or_a_slash_command_fails_open_with_no_hint(stdin: str) -> None:
    assert _run(stdin) == (0, "")


@pytest.mark.parametrize("value", ["0", "off", "false", "OFF", " False "])
def test_the_opt_out_env_var_silences_the_hint(value: str) -> None:
    assert _run(_payload(PLAIN_PROMPT), {"AI_AGENTS_SKILL_ROUTE_HINT": value}) == (0, "")


def test_another_env_value_does_not_opt_out() -> None:
    """Negative control: the opt-out value is the cause of the silence above."""
    _, out = _run(_payload(PLAIN_PROMPT), {"AI_AGENTS_SKILL_ROUTE_HINT": "1"})

    assert shim.HINT in out


def test_main_exits_zero_with_no_hint_when_run_raises(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(*_args: object) -> int:
        raise RuntimeError("boom")

    monkeypatch.setattr(shim, "run", boom)

    assert shim.main() == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "RuntimeError: boom" in captured.err


def test_the_hint_names_only_skills_that_ship_in_the_plugin() -> None:
    plugin_name = json.loads(
        (PLUGIN_SOURCE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )["name"]
    assert shim.PLUGIN_NAME == plugin_name

    named = set(re.findall(rf"{re.escape(plugin_name)}:([a-z0-9-]+)", shim.HINT))

    assert named == set(shim.ROUTED_SKILLS)
    for skill in named:
        assert (PLUGIN_SOURCE / "skills" / skill / "SKILL.md").is_file(), skill


def test_the_hint_is_short_and_adds_no_dashes() -> None:
    assert len(shim.HINT.encode("utf-8")) <= MAX_HINT_BYTES
    assert chr(0x2014) not in shim.HINT
    assert chr(0x2013) not in shim.HINT


# --- runtime: the registered command, from a consumer repository ---


@pytest.fixture
def harness(tmp_path: Path) -> Harness:
    if shutil.which("git") is None:
        pytest.skip("git is required to create the consumer repository")
    return Harness(tmp_path)


def _run_command_with_stdin(harness: Harness, stdin: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", harness.command],
        cwd=harness.consumer,
        env=harness.env(),
        input=stdin,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=TIMEOUT_SECONDS,
    )


def test_registered_command_adds_the_hint_on_a_plain_prompt_with_no_memory_hit(
    harness: Harness,
) -> None:
    result = harness.run(prompt=PLAIN_PROMPT)

    assert result.returncode == 0, result.stderr
    assert shim.HINT in result.stdout
    assert "<memory-context>" not in result.stdout
    assert "Traceback" not in result.stderr


def test_registered_command_keeps_the_memory_block_beside_the_hint(harness: Harness) -> None:
    result = harness.run(prompt=PROMPT)

    assert result.returncode == 0, result.stderr
    assert "<memory-context>" in result.stdout, (MEMORY_ID, result.stdout, result.stderr)
    assert shim.HINT in result.stdout


def test_registered_command_adds_no_hint_when_opted_out(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: the shim is the source of the hint above."""
    monkeypatch.setenv("AI_AGENTS_SKILL_ROUTE_HINT", "off")

    result = harness.run(prompt=PLAIN_PROMPT)

    assert result.returncode == 0, result.stderr
    assert shim.HINT not in result.stdout


def test_registered_command_adds_no_hint_for_a_slash_command(harness: Harness) -> None:
    result = harness.run(prompt="/project-toolkit:build add a retry")

    assert result.returncode == 0, result.stderr
    assert shim.HINT not in result.stdout


@pytest.mark.parametrize("stdin", ["", "not json", "[1]", '{"prompt": 3}'])
def test_registered_command_fails_open_on_bad_stdin(harness: Harness, stdin: str) -> None:
    result = _run_command_with_stdin(harness, stdin)

    assert result.returncode == 0, result.stderr
    assert shim.HINT not in result.stdout
    assert "Traceback" not in result.stderr
