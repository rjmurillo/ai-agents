"""Verify pre-PR scoping and advisory outcomes for reference review dates."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from scripts.validation.evidence import EvidenceState, pre_pr_policy
from scripts.validation.pre_pr_sequence import validate_skill_reference_review
from tests.validation.doc_date_drift_helpers import commit_head, make_repo, write_files

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.validation.evidence import CheckOutcome

REFERENCE = "src/claude/skills/example/references/"
TODAY = date(2026, 12, 19)
OVERDUE = "---\nreview-by: 2026-12-18\n---\n\n# Reference\n"


def _expect_outcome(
    outcome: CheckOutcome, state: EvidenceState, *, examined: int | None = None
) -> None:
    if outcome.state is not state or outcome.examined != examined:
        pytest.fail(f"Expected {state} with {examined} files examined, got {outcome!r}")
    if not pre_pr_policy().accepts(outcome):
        pytest.fail(f"Pre-PR policy rejected {outcome!r}")


def _expect_warnings(output: str, *paths: str) -> None:
    warnings = [
        line.partition(": review-by")[0] for line in output.splitlines() if "is past due" in line
    ]
    if warnings != sorted(paths):
        pytest.fail(f"Expected warnings on {paths!r}, got {warnings!r}. Output: {output}")


def test_body_edit_and_rename_warn(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    edited = REFERENCE + "edited.md"
    original = REFERENCE + "nested/original name.md"
    removed = REFERENCE + "deleted.md"
    untouched = REFERENCE + "untouched.md"
    root = make_repo(
        tmp_path, {edited: OVERDUE, original: OVERDUE, removed: OVERDUE, untouched: OVERDUE}
    )
    renamed = REFERENCE + "nested/資料 page.md"
    (root / original).rename(root / renamed)
    (root / removed).unlink()
    commit_head(root, {edited: OVERDUE + "\nEdited body.\n"})
    write_files(root, {edited: "# Uncommitted replacement\n"})

    outcome = validate_skill_reference_review(root, today=TODAY)

    _expect_outcome(outcome, EvidenceState.FAIL, examined=2)
    _expect_warnings(capsys.readouterr().out, edited, renamed)


def test_only_overdue_calendar_frontmatter_in_canonical_references_warns(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_repo(tmp_path)
    quoted = REFERENCE + "quoted.md"
    commit_head(
        root,
        {
            quoted: '---\nreview-by: "2026-12-18" # Calendar date\n---\n',
            REFERENCE + "today.md": "---\nreview-by: 2026-12-19\n---\n",
            REFERENCE + "future.md": "---\nreview-by: 2026-12-20\n---\n",
            REFERENCE + "impossible.md": "---\nreview-by: 2026-02-30\n---\n",
            REFERENCE + "explicit-timestamp.md": "---\nreview-by: !!timestamp 2026-12\n---\n",
            REFERENCE + "explicit-bool.md": "---\nreview-by: !!bool invalid\n---\n",
            REFERENCE + "explicit-int.md": "---\nreview-by: !!int ''\n---\n",
            REFERENCE + "null.md": "---\nreview-by: null\n---\n",
            REFERENCE + "body.md": "# Reference\n\nreview-by: 2026-12-18\n",
            "src/copilot-cli/skills/example/references/mirror.md": OVERDUE,
            "src/claude/skills/example/SKILL.md": OVERDUE,
            "src/claude/skills/example/assets/references/example.md": OVERDUE,
        },
    )

    outcome = validate_skill_reference_review(root, today=TODAY)

    _expect_outcome(outcome, EvidenceState.FAIL, examined=9)
    _expect_warnings(capsys.readouterr().out, quoted)


def test_empty_change_is_clean(tmp_path: Path) -> None:
    root = make_repo(tmp_path, {REFERENCE + "untouched.md": OVERDUE})

    outcome = validate_skill_reference_review(root, today=TODAY)

    _expect_outcome(outcome, EvidenceState.PASS, examined=0)


def test_unresolvable_base_is_skipped(tmp_path: Path) -> None:
    outcome = validate_skill_reference_review(tmp_path, today=TODAY)

    _expect_outcome(outcome, EvidenceState.SKIP)


def test_unreadable_diff_is_an_advisory_operational_failure(tmp_path: Path) -> None:
    root = make_repo(tmp_path)

    module = validate_skill_reference_review.__module__
    with patch(f"{module}.resolve_default_base_ref", return_value="missing-ref"):
        outcome = validate_skill_reference_review(root, today=TODAY)

    _expect_outcome(outcome, EvidenceState.BLOCKED)
