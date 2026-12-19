"""Tests for the data files that the judge reads: tracks, checks, and fixture lists.

No live call, no network.
"""

from __future__ import annotations

import pytest

from evals.workflow_value import wv_checks as checks
from evals.workflow_value import wv_judge as judge
from tests.evals.workflow_value_judge_support import FIXTURES, MIN_FIXTURES, TASKS
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal


def test_every_track_formats_for_every_fixture() -> None:
    verify(len(FIXTURES) >= MIN_FIXTURES)
    for track_name, track in TASKS["tracks"].items():
        for fix_name, fixture in FIXTURES.items():
            label = f"{track_name}/{fix_name}"
            try:
                prompt = judge.task_prompt(track, fixture)
                items = judge.rubric(track, fixture)
            except KeyError as exc:
                pytest.fail(f"{label}: missing placeholder {exc}")
            verify("{" not in prompt, label)
            verify(all("{" not in item["text"] for item in items), label)
            verify(fixture["repo"] in prompt, label)
            if track["variant"] != "plan":
                verify(f"#{fixture['pr']['number']}" in prompt, label)


def test_every_check_name_is_registered() -> None:
    for track_name, track in TASKS["tracks"].items():
        unknown = [name for name in track["checks"] if name not in checks.CHECKS]
        verify(unknown == [], track_name)


def test_every_track_has_unique_rubric_ids_and_a_deliverable() -> None:
    for track_name, track in TASKS["tracks"].items():
        ids = [item["id"] for item in track["rubric"]]
        verify(ids and len(ids) == len(set(ids)), track_name)
        verify(track["deliverable"].endswith(".md"), track_name)
        verify("deliverable_exists" in track["checks"], track_name)


def test_fixture_lists_name_existing_files_without_overlap() -> None:
    pilot, scored = TASKS["pilot_fixtures"], TASKS["scored_fixtures"]
    names = set(FIXTURES)
    verify(pilot)
    verify(scored)
    verify(set(pilot) <= names)
    verify(set(scored) <= names)
    verify(set(pilot).isdisjoint(scored))
    verify_equal(len(scored), len(set(scored)))
    verify_equal(set(pilot) | set(scored), names)
