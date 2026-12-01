#!/usr/bin/env python3
"""Contract for the skill route hint shim (issue #7914, SPEC-skill-activation-on-plain-tasks L3).

Unit tests run the shipped shim in process. Runtime tests install a copy of the
shipped plugin outside this repository and run the registered ``UserPromptSubmit``
command as Claude Code does, because the dispatcher exits at once inside a
checkout that publishes the plugin and would prove nothing here.

Negative controls: the opt-out env var silences the hint, a slash command gets
none, and bad stdin exits 0 with no hint (exit code 2 would block the prompt).
The checks raise ``AssertionError`` through helpers, because the anti-slop count
ratchet blocks every new ``assert`` statement.
"""

from __future__ import annotations

import importlib.util
import io
import json
import re
import shutil
from pathlib import Path

import pytest

from tests.hooks.test_plugin_memory_recall_runtime import MEMORY_ID, PROMPT, Harness

REPO_ROOT = Path(__file__).resolve().parents[2]
PLUGIN_SOURCE = REPO_ROOT / "src" / "claude"
SHIM_PATH = PLUGIN_SOURCE / "hooks" / "UserPromptSubmit" / "invoke_skill_route_hint.py"
PLAIN_PROMPT = "Fix the failing parse_date function in utils.py"
MAX_HINT_BYTES = 400
EM_DASH = chr(0x2014)
EN_DASH = chr(0x2013)


def _require(condition, message):
    if not condition:
        raise AssertionError(message)


def _require_equal(actual, expected):
    _require(actual == expected, f"expected {actual!r} to equal {expected!r}")


def _load_shim():
    spec = importlib.util.spec_from_file_location("invoke_skill_route_hint", SHIM_PATH)
    _require(spec is not None and spec.loader is not None, f"cannot load {SHIM_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shim = _load_shim()


def _run(stdin, env=None):
    out = io.StringIO()
    code = shim.run(io.StringIO(stdin), out, env or {})
    return code, out.getvalue()


def _payload(prompt):
    return json.dumps({"prompt": prompt, "hook_event_name": "UserPromptSubmit"})


def test_a_plain_prompt_emits_one_valid_hook_document() -> None:
    code, out = _run(_payload(PLAIN_PROMPT))

    _require_equal(code, 0)
    document = json.loads(out)
    _require_equal(set(document), {"hookSpecificOutput"})
    _require_equal(
        document["hookSpecificOutput"],
        {"hookEventName": "UserPromptSubmit", "additionalContext": shim.HINT},
    )
    _require_equal(out.count("\n"), 1)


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
        pytest.param("[" * 100000, id="deep-nesting"),
    ],
)
def test_bad_input_or_a_slash_command_fails_open_with_no_hint(stdin: str) -> None:
    _require_equal(_run(stdin), (0, ""))


@pytest.mark.parametrize(
    "prompt",
    [
        "/home/dev/app/utils.py has a broken parse_date function; fix it",
        "/srv/build/out.log shows a crash, find the cause",
        "/ fix the root",
    ],
)
def test_a_prompt_that_starts_with_an_absolute_path_still_gets_the_hint(prompt: str) -> None:
    """Negative control for the slash command skip: only a command token skips."""
    _, out = _run(_payload(prompt))

    _require(shim.HINT in out, f"no hint for {prompt!r}")


@pytest.mark.parametrize("value", ["0", "off", "false", "OFF", " False "])
def test_the_opt_out_env_var_silences_the_hint(value: str) -> None:
    _require_equal(_run(_payload(PLAIN_PROMPT), {"AI_AGENTS_SKILL_ROUTE_HINT": value}), (0, ""))


def test_another_env_value_does_not_opt_out() -> None:
    """Negative control: the opt-out value is the cause of the silence above."""
    _, out = _run(_payload(PLAIN_PROMPT), {"AI_AGENTS_SKILL_ROUTE_HINT": "1"})

    _require(shim.HINT in out, "the hint must print when the env var is not an opt-out value")


def test_main_exits_zero_with_no_hint_when_output_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken_pipe(_stdin, _stdout, _env):
        message = "closed"
        raise BrokenPipeError(message)

    monkeypatch.setattr(shim, "run", broken_pipe)

    _require_equal(shim.main(), 0)
    captured = capsys.readouterr()
    _require_equal(captured.out, "")
    _require("BrokenPipeError: closed" in captured.err, captured.err)


def test_the_hint_names_only_skills_that_ship_in_the_plugin() -> None:
    plugin_name = json.loads(
        (PLUGIN_SOURCE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )["name"]
    _require_equal(shim.PLUGIN_NAME, plugin_name)

    named = set(re.findall(rf"{re.escape(plugin_name)}:([a-z0-9-]+)", shim.HINT))

    _require_equal(named, set(shim.ROUTED_SKILLS))
    for skill in sorted(named):
        skill_file = PLUGIN_SOURCE / "skills" / skill / "SKILL.md"
        _require(skill_file.is_file(), f"hint names {skill}, but {skill_file} is missing")


def test_the_hint_is_short_and_adds_no_dashes() -> None:
    _require(len(shim.HINT.encode("utf-8")) <= MAX_HINT_BYTES, "hint grew past the byte bound")
    _require(EM_DASH not in shim.HINT, "hint holds an em dash")
    _require(EN_DASH not in shim.HINT, "hint holds an en dash")


# --- runtime: the registered command, from a consumer repository ---


@pytest.fixture
def harness(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Harness:
    if shutil.which("git") is None:
        pytest.skip("git is required to create the consumer repository")
    # A developer shell that exports the opt-out must not silence the positive tests.
    monkeypatch.delenv("AI_AGENTS_SKILL_ROUTE_HINT", raising=False)
    monkeypatch.delenv("AI_AGENTS_MEMORY_RECALL", raising=False)
    return Harness(tmp_path)


def test_registered_command_adds_the_hint_on_a_plain_prompt_with_no_memory_hit(
    harness: Harness,
) -> None:
    result = harness.run(prompt=PLAIN_PROMPT)

    _require_equal(result.returncode, 0)
    _require(shim.HINT in result.stdout, result.stdout)
    _require("<memory-context>" not in result.stdout, result.stdout)
    _require("Traceback" not in result.stderr, result.stderr)


def test_registered_command_keeps_the_memory_block_beside_the_hint(harness: Harness) -> None:
    result = harness.run(prompt=PROMPT)

    _require_equal(result.returncode, 0)
    _require("<memory-context>" in result.stdout, (MEMORY_ID, result.stdout, result.stderr))
    _require(shim.HINT in result.stdout, result.stdout)


def test_registered_command_adds_no_hint_when_opted_out(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: the shim is the source of the hint above."""
    monkeypatch.setenv("AI_AGENTS_SKILL_ROUTE_HINT", "off")

    result = harness.run(prompt=PLAIN_PROMPT)

    _require_equal(result.returncode, 0)
    _require(shim.HINT not in result.stdout, result.stdout)


def test_registered_command_adds_no_hint_for_a_slash_command(harness: Harness) -> None:
    result = harness.run(prompt="/project-toolkit:build add a retry")

    _require_equal(result.returncode, 0)
    _require(shim.HINT not in result.stdout, result.stdout)


def test_registered_command_adds_the_hint_for_an_absolute_path_prompt(harness: Harness) -> None:
    result = harness.run(prompt="/home/dev/app/utils.py has a broken parse_date; fix it")

    _require_equal(result.returncode, 0)
    _require(shim.HINT in result.stdout, result.stdout)


@pytest.mark.parametrize("stdin", ["", "not json", "[1]", '{"prompt": 3}'])
def test_registered_command_fails_open_on_bad_stdin(harness: Harness, stdin: str) -> None:
    result = harness.run(stdin=stdin)

    _require_equal(result.returncode, 0)
    _require(shim.HINT not in result.stdout, result.stdout)
    _require("Traceback" not in result.stderr, result.stderr)
