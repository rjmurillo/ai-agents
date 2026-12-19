"""Tests for the exit code rule of wv_capture.py on a Codex stream.

A command adds a skill read only when it exited with code 0. A failed `cat`
opened no file. References are noted for every command. No live call, no network.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_capture as cap
from tests.evals.workflow_value_capture_support import _stream
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

SKILL_READ = "cat /p/plugins/project-toolkit/1.0.0/skills/foo/SKILL.md"
REFERENCE_READ = "cat skills/foo/references/bar.md"


def _command(command: str, **fields: Json) -> Doc:
    item = {"type": "command_execution", "command": command, **fields}
    return {"type": "item.completed", "item": item}


def test_a_skill_read_that_exited_with_code_0_starts_the_skill() -> None:
    facts = cap.parse_codex(_stream(_command(SKILL_READ, exit_code=0)))
    verify_equal(facts.skill_reads, ["foo"])
    verify_equal(facts.started_skills(), ["foo"])


@pytest.mark.parametrize("code", [1, 2, 127, -1])
def test_a_skill_read_that_failed_starts_nothing(code: int) -> None:
    facts = cap.parse_codex(_stream(_command("cat skills/foo/SKILL.md", exit_code=code)))
    verify_equal(facts.skill_reads, [])
    verify_equal(facts.started_skills(), [])


def test_a_skill_read_with_no_exit_code_starts_nothing() -> None:
    facts = cap.parse_codex(_stream(_command(SKILL_READ)))
    verify_equal(facts.skill_reads, [])
    verify_equal(facts.started_skills(), [])


@pytest.mark.parametrize("code", [None, False, True, "0", 0.5])
def test_an_exit_code_that_is_not_the_integer_0_starts_nothing(code: Json) -> None:
    facts = cap.parse_codex(_stream(_command(SKILL_READ, exit_code=code)))
    verify_equal(facts.skill_reads, [])


def test_a_failed_command_still_counts_as_a_call_and_notes_its_references() -> None:
    command = "cat skills/foo/SKILL.md skills/foo/references/bar.md"
    facts = cap.parse_codex(_stream(_command(command, exit_code=1)))
    verify_equal(facts.skill_reads, [])
    verify_equal(facts.references, ["foo/bar"])
    verify_equal((facts.tool_calls, facts.commands), (1, [command]))


def test_a_reference_read_is_noted_whatever_the_exit_code() -> None:
    for fields in ({"exit_code": 0}, {"exit_code": 1}, {}):
        facts = cap.parse_codex(_stream(_command(REFERENCE_READ, **fields)))
        verify_equal(facts.references, ["foo/bar"])


def test_a_failed_read_does_not_hide_a_later_successful_read() -> None:
    wrong = _command("cat skills/foo/SKILL.md", exit_code=1)
    right = _command(SKILL_READ, exit_code=0)
    facts = cap.parse_codex(_stream(wrong, right))
    verify_equal(facts.started_skills(), ["foo"])
    verify_equal(facts.model_events, 2)
