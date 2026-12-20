"""Tests for the rating check of `wv_splits_check.validate`.

The tag and both ratings of a task must be registered tags. A typo in a rating
once passed, and `tag_costs(..., rating="second_rating")` grouped the task under
a tag that no table lists.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_splits, wv_splits_check
from tests.evals.workflow_value_support import registered
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc

SPLITS = registered("splits.json")
TASKS = registered("tasks.json")
KEY = "review-pr/csvmerge"
FIELDS = ("tag", "first_rating", "second_rating")


def _entry_with(**fields: str) -> Doc:
    splits = copy.deepcopy(SPLITS)
    splits["task_tags"][KEY].update(fields)
    return splits


@pytest.mark.parametrize("field", FIELDS)
def test_validate_reports_a_typo_in_each_tag_field(field: str) -> None:
    problems = wv_splits_check.validate(_entry_with(**{field: "judgement"}), TASKS)
    line = f"{KEY}: {field} must be one of {wv_splits.TAGS}"
    verify(line in problems, f"{line!r} not in {problems}")


def test_a_typo_in_the_second_rating_names_the_field_even_when_the_tag_is_registered() -> None:
    entry = SPLITS["task_tags"][KEY]
    splits = _entry_with(first_rating=entry["tag"], second_rating="judgement")
    problems = wv_splits_check.validate(splits, TASKS)
    verify(f"{KEY}: second_rating must be one of {wv_splits.TAGS}" in problems, f"{problems}")
    verify(not any("first_rating" in line for line in problems), f"{problems}")
    verify(
        not any(line.startswith(f"{KEY}: tag must be one of") for line in problems), f"{problems}"
    )


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("tag", list(wv_splits.TAGS))
def test_a_registered_tag_in_a_field_gives_no_rating_problem(field: str, tag: str) -> None:
    problems = wv_splits_check.validate(_entry_with(**{field: tag}), TASKS)
    verify(not any("must be one of" in line for line in problems), f"{problems}")


@pytest.mark.parametrize("field", ["first_rating", "second_rating"])
def test_a_missing_rating_is_a_problem(field: str) -> None:
    splits = copy.deepcopy(SPLITS)
    del splits["task_tags"][KEY][field]
    problems = wv_splits_check.validate(splits, TASKS)
    verify(f"{KEY}: {field} must be one of {wv_splits.TAGS}" in problems, f"{problems}")


def test_the_committed_splits_have_no_problem() -> None:
    verify_equal(wv_splits_check.validate(SPLITS, TASKS), [])
