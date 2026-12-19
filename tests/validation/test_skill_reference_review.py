"""Pre-PR review date advisories on committed source reference edits."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

from scripts.validation.evidence import EvidenceState, pre_pr_policy
from scripts.validation.pre_pr_sequence import validate_skill_reference_review
from tests.build_scripts.orphan_test_helpers import git

if TYPE_CHECKING:
    from pathlib import Path

_REFERENCES = "src/claude/skills/example/references"
_PAST_DUE = "---\nreview-by: 2026-12-18\n---\n\n# Reference\n"


def _write(root: Path, relative: str, text: str = _PAST_DUE) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _commit(root: Path) -> None:
    git(root, "add", "-A")
    git(root, "commit", "-qm", "Reference changes")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create a branch with a separate local base and a fixed UTC clock.

    Returns:
        Root directory of the fixture repository.
    """
    clock = Mock(wraps=datetime)
    clock.now.return_value = datetime(2026, 12, 19, tzinfo=UTC)
    monkeypatch.setattr("check_skill_reference_review.datetime", clock)
    git(tmp_path, "init", "-q", "-b", "main")
    _write(tmp_path, f"{_REFERENCES}/untouched.md")
    _write(tmp_path, f"{_REFERENCES}/deleted.md")
    _commit(tmp_path)
    git(tmp_path, "update-ref", "refs/remotes/origin/main", "main")
    git(tmp_path, "switch", "-qc", "feature")
    return tmp_path


def test_reports_overdue_dates_from_the_pr_snapshot(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    first = f"{_REFERENCES}/nested/quoted.md"
    second = f"{_REFERENCES}/with space 日本語.md"
    _write(repo, first, _PAST_DUE.replace("2026-12-18", '"2026-12-18"'))
    tagged = _PAST_DUE.replace("2026-12-18\n", "!!timestamp 2026-12-18\nmisc: !!bool maybe\n")
    _write(repo, second, tagged)
    _write(repo, "src/copilot-cli/skills/example/references/mirror.md")
    git(repo, "rm", "-q", f"{_REFERENCES}/deleted.md")
    _commit(repo)
    _write(repo, first, _PAST_DUE.replace("2026-12-18", "2026-12-20"))
    _write(repo, f"{_REFERENCES}/untracked.md")

    outcome = validate_skill_reference_review(repo)

    if outcome.state is not EvidenceState.FAIL or not pre_pr_policy().accepts(outcome):
        pytest.fail(f"expected an accepted advisory, got {outcome}")
    expected_paths = (first, second)
    expected_messages = [f"  {path}: review-by 2026-12-18 has passed." for path in expected_paths]
    review_messages = [
        line for line in capsys.readouterr().out.splitlines() if "has passed." in line
    ]
    if review_messages != expected_messages or outcome.findings != len(expected_paths):
        pytest.fail(f"expected {expected_messages}, got {review_messages} and {outcome}")


@pytest.mark.parametrize(
    "text",
    [
        _PAST_DUE.replace("2026-12-18", "2026-12-19"),
        _PAST_DUE.replace("2026-12-18", "2026-12-20"),
        _PAST_DUE.replace("2026-12-18", '"20261218"'),
        _PAST_DUE.replace("2026-12-18", "2026-02-30"),
        _PAST_DUE.replace("2026-12-18", "!!timestamp 2026-02-30"),
        _PAST_DUE.replace("2026-12-18", "[2026-12-18]"),
        _PAST_DUE.replace("2026-12-18", "["),
        "# Markdown only\n\nreview-by: 2026-12-18\n",
    ],
    ids=[
        "today",
        "future",
        "compact",
        "invalid-day",
        "invalid-tagged-day",
        "array",
        "yaml",
        "body",
    ],
)
def test_requires_a_past_calendar_date_in_frontmatter(repo: Path, text: str) -> None:
    _write(repo, f"{_REFERENCES}/note.md", text)
    _commit(repo)

    outcome = validate_skill_reference_review(repo)

    if outcome.state is not EvidenceState.PASS or outcome.examined != 1:
        pytest.fail(f"expected one examined reference without findings, got {outcome}")


@pytest.mark.parametrize(
    "content",
    [b"\xff", b"---\nother: " + b"[" * 1000 + b"0" + b"]" * 1000 + b"\n---\n"],
    ids=["invalid-encoding", "deep-yaml"],
)
def test_reports_unreadable_reference_as_incomplete(repo: Path, content: bytes) -> None:
    relative = f"{_REFERENCES}/unreadable.md"
    _write(repo, relative).write_bytes(content)
    _commit(repo)

    outcome = validate_skill_reference_review(repo)

    if outcome.state is not EvidenceState.BLOCKED or relative not in outcome.detail:
        pytest.fail(f"expected {relative} to be reported as unreadable, got {outcome}")
    if not pre_pr_policy().accepts(outcome):
        pytest.fail(f"the pre-PR policy rejected an incomplete advisory: {outcome}")


def test_reports_unavailable_base_as_incomplete(repo: Path) -> None:
    git(repo, "update-ref", "-d", "refs/remotes/origin/main")

    outcome = validate_skill_reference_review(repo)

    if outcome.state is not EvidenceState.BLOCKED or not pre_pr_policy().accepts(outcome):
        pytest.fail(f"expected an incomplete advisory accepted by pre-PR policy, got {outcome}")


def test_uses_the_stacked_pr_base(repo: Path) -> None:
    relative = f"{_REFERENCES}/restored.md"
    _write(repo, relative)
    _commit(repo)
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(repo, "branch", "release", "HEAD^")
    git(repo, "branch", "--set-upstream-to=release", "feature")

    outcome = validate_skill_reference_review(repo)

    if outcome.state is not EvidenceState.FAIL or outcome.findings != 1:
        pytest.fail(f"expected the overdue reference to appear against release, got {outcome}")
