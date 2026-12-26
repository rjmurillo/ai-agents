"""The Forge refuses a bad subject or window (issue #8535)."""

from __future__ import annotations

import pytest

from scripts.forge.schema import ForgeError, Subject, Window


@pytest.mark.parametrize(
    ("kind", "name", "effort"),
    [
        ("skill", "../model", ""),
        ("skill", "Review", ""),
        ("skill", "review\n", ""),
        ("skill", "review", "high"),
        ("model", "claude-opus-5-6", ""),
        ("model", "claude-opus-5-6", "../x"),
        ("tool", "bash", ""),
    ],
)
def test_a_subject_that_is_not_a_plain_id_is_refused(kind: str, name: str, effort: str) -> None:
    with pytest.raises(ForgeError):
        Subject.parse(kind, name, effort)


@pytest.mark.parametrize(
    ("start", "end"),
    [("2026-12-08", "2026-12-08"), ("2026-12-09", "2026-12-08"), ("20261201", "2026-12-08")],
)
def test_a_window_that_is_not_two_ordered_dates_is_refused(start: str, end: str) -> None:
    with pytest.raises(ForgeError):
        Window.parse(start, end)
