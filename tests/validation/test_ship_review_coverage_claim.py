"""The /ship template must claim only the coverage a review marker declares."""

from __future__ import annotations

from pathlib import Path

from tests.require_support import require as verify

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SHIP_TEMPLATE = REPO_ROOT / "templates" / "skills" / "ship.SKILL.md.tmpl"
UNCONDITIONAL = "a passing marker covers golden-principles, taste-lints, and code-quality"


def _text() -> str:
    return SHIP_TEMPLATE.read_text(encoding="utf-8")


def test_ship_makes_no_unconditional_standards_claim() -> None:
    verify(UNCONDITIONAL not in _text())
    verify("already runs the same canonical axes" not in _text())


def test_ship_reports_declared_axes_and_keeps_skipped_distinct() -> None:
    text = _text()
    verify("Coverage is what the marker declares" in text)
    verify("`NOT RUN`, not passed" in text)


def test_ship_names_the_required_axis_mechanism() -> None:
    verify("--require-axis" in _text())
