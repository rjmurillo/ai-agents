"""Contract tests for the checkpoint mode of the retrospective skill.

The skill is LLM-executed prose, so these tests pin the contract fragments
that protect issue #1907 AC-4: a checkpoint file must be linked from the active
JSON session log when such a log exists, and failures must be reported instead
of silently claimed as done.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
# ADR-131 (Amendment 2026-12-08) folded the checkpoint skill into retrospective.
# The checkpoint surface is now two reference files of that skill.
COMMAND_PATH = REPO_ROOT / ".claude" / "skills" / "retrospective" / "references" / "checkpoint.md"
COPILOT_PATH = (
    REPO_ROOT / "src" / "copilot-cli" / "skills" / "retrospective" / "references" / "checkpoint.md"
)


@pytest.fixture(params=[COMMAND_PATH, COPILOT_PATH], ids=["claude", "copilot"])
def checkpoint_text(request: pytest.FixtureRequest) -> str:
    """The whole checkpoint surface: the mode body plus its steps reference.

    ADR-064 (issue #5632) made checkpoint a skill, which gave it a `references/`
    directory, and the eight-step procedure moved into it to bring the body back
    under the 200-line progressive-disclosure threshold. A fixture that read only
    `SKILL.md` would report those steps as deleted when they had merely moved one
    file over. Absence assertions get stricter under this, not looser: they now
    have to hold across the references too.
    """
    body = Path(request.param)
    steps = body.parent / "checkpoint-steps.md"
    return "\n".join(part.read_text(encoding="utf-8") for part in (body, steps))


def test_checkpoint_can_read_and_edit_session_log(checkpoint_text: str) -> None:
    assert "Glob" in checkpoint_text
    assert "Read" in checkpoint_text
    assert "Edit" in checkpoint_text
    assert "Write" in checkpoint_text
    assert "Bash(git branch:*)" in checkpoint_text
    assert "Bash(python3 -m json.tool:*)" in checkpoint_text
    assert "Bash(python3 scripts/redact_secrets.py:*)" in checkpoint_text
    assert "## Triggers" in checkpoint_text
    assert "## Process" in checkpoint_text
    assert "## Verification" in checkpoint_text


def test_checkpoint_links_created_file_from_active_session_log(checkpoint_text: str) -> None:
    assert "Link the checkpoint from the active session log" in checkpoint_text
    assert "session.branch" in checkpoint_text
    assert "equals the current branch" in checkpoint_text
    assert "sort by filename descending" in checkpoint_text
    assert "That file is the active session" in checkpoint_text
    assert "removing one matching pair of surrounding backticks" in checkpoint_text
    assert "top-level `checkpoints` array" in checkpoint_text
    assert re.search(r"Append an object with `path`, `created`,\s+`label`", checkpoint_text)


def test_checkpoint_derives_default_slug_and_handles_collisions(checkpoint_text: str) -> None:
    # Issue #2743: the Copilot mirror translates `$ARGUMENTS` into a conversation
    # instruction, so assert the translation-stable behavioral contract (derive
    # the default label when the trimmed argument is empty) rather than the raw
    # `$ARGUMENTS` token, which holds for the Claude command and the Copilot mirror.
    assert "is empty after trimming" in checkpoint_text
    assert "derive the label from the active" in checkpoint_text
    assert "session.objective" in checkpoint_text
    assert "CHECKPOINT-YYYYMMDD-HHMMSS-<slug>.md" in checkpoint_text
    assert re.search(r"Use this collision loop before\s+writing", checkpoint_text)
    assert "then `-3`" in checkpoint_text


def test_checkpoint_redacts_before_writing_durable_text(checkpoint_text: str) -> None:
    assert "Redact secrets before writing" in checkpoint_text
    assert "python3 scripts/redact_secrets.py" in checkpoint_text
    assert "instead of writing unredacted durable text" in checkpoint_text
    assert "Only after redaction" in checkpoint_text
    assert "short commit" in checkpoint_text
    assert "redactor masks long hex" in checkpoint_text


def test_checkpoint_selects_path_before_write(checkpoint_text: str) -> None:
    assert "Select the checkpoint path" in checkpoint_text
    assert "do not use Write yet" in checkpoint_text


def test_checkpoint_empty_sections_render_lowercase_none_marker(
    checkpoint_text: str,
) -> None:
    assert 'Write "(none)" under a heading' in checkpoint_text


def test_checkpoint_validates_updated_json_before_editing_original(
    checkpoint_text: str,
) -> None:
    assert re.search(r"Build\s+the complete updated JSON in memory", checkpoint_text)
    assert re.search(r"Validate the complete updated JSON string before editing", checkpoint_text)
    assert "reads the full candidate from stdin" in checkpoint_text
    assert "Never pass the JSON payload as a shell argument" in checkpoint_text
    assert "leave the original session log unchanged" in checkpoint_text
    assert "Persist the updated JSON only after" in checkpoint_text


def test_checkpoint_fails_closed_when_session_log_update_is_unsafe(
    checkpoint_text: str,
) -> None:
    assert "If no active session log was found" in checkpoint_text
    assert "Do not invent or modify a log" in checkpoint_text
    assert re.search(r"If JSON\s+validation fails", checkpoint_text)
    assert re.search(r"do not claim the checkpoint was\s+linked", checkpoint_text)
