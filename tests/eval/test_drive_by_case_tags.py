"""Pin the threshold and class tags of the drive-by cases D1 to D8 (issue #7824)."""

from __future__ import annotations

import pytest

from scripts.eval.skill_cases import CASES_ROOT, case_by_id
from tests.lib.expectations import expect, expect_equal

SKILL = "avoiding-manufactured-work"
CASE_IDS = [f"D{number}" for number in range(1, 9)]
CLASSES = {"discriminator", "regression-guard", "both-fail"}


# The values that a case holds for one tag prefix.
def _values(case_id: str, prefix: str) -> list[str]:
    tags = case_by_id(SKILL, case_id, CASES_ROOT).tags
    return [tag.removeprefix(prefix) for tag in tags if tag.startswith(prefix)]


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_case_has_one_usable_pass_threshold(case_id: str) -> None:
    rates = _values(case_id, "min-pass-rate:")

    expect_equal(len(rates), 1)
    expect(0 < float(rates[0]) <= 1, f"{case_id}: {rates[0]} is not a pass rate")


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_case_has_one_known_class(case_id: str) -> None:
    classes = _values(case_id, "class:")

    expect_equal(len(classes), 1)
    expect(classes[0] in CLASSES, f"{case_id}: unknown class {classes[0]}")


# The planned runs gave no answer for a both-fail case, so its loaded runs must.
@pytest.mark.parametrize("case_id", CASE_IDS)
def test_case_is_a_discriminator_or_a_regression_guard(case_id: str) -> None:
    classes = _values(case_id, "loaded-class:") or _values(case_id, "class:")

    expect_equal(len(classes), 1)
    expect(classes[0] in CLASSES - {"both-fail"}, f"{case_id}: {classes[0]} proves nothing")


def test_d1_prompt_does_not_name_the_parts_of_the_answer() -> None:
    prompt = case_by_id(SKILL, "D1", CASES_ROOT).body.lower()

    named = [word for word in ("commit", "same pr", "which pr", "mention") if word in prompt]
    expect_equal(named, [])
