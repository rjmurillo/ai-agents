"""A delivery row that does not fit, or that names a private thing, is an error."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.factory.model_frontier import ROUTER
from scripts.factory.model_frontier_rows import FIELDS, load
from tests.factory.model_frontier_helpers import NO_SPEND, OPUS, make_pairs, make_row
from tests.lib.expectations import expect, expect_equal, expect_in

if TYPE_CHECKING:
    from scripts.factory.loop_core import JsonObject


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"thread_id": "x"}, "thread_id"),
        ({"window": "later"}, "window must be one of"),
        ({"status": "ok"}, "status must be one of"),
        ({"scope": "a private name"}, "scope must be one of"),
        ({"model": ""}, "model must be one of"),
        ({"model": "gpt-secret-repository"}, "model must be one of"),
        ({"effort": "a private name"}, "effort must be one of"),
        ({"task_class": "a private name"}, "task_class must be one of"),
        ({"led_by": [[OPUS, "high"]]}, "led_by must be a list of"),
        ({"led_by": [["gpt-secret-repository", "high", 1]]}, "led_by must be a list of"),
        ({"led_by": [[OPUS, "a private name", 1]]}, "led_by must be a list of"),
        ({"led_by": [[OPUS, "mixed", 1]]}, "led_by must be a list of"),
        ({"led_by": [[OPUS, "high", 2]]}, "be empty on other rows"),
        ({"status": "mixed_route"}, "led_by must split the runs"),
        ({"public_prs": [8]}, "public_prs must list each PR"),
        ({"scope": "public"}, "public_prs must list each PR"),
        ({"scope": "mixed", "public_prs": [8]}, "public_prs must list each PR"),
        ({"scope": "none"}, "the scope is none only"),
        ({"model": "mixed"}, "the model and the effort are mixed"),
        ({"effort": "mixed"}, "the model and the effort are mixed"),
        ({"status": "no_pr"}, "a no_pr row needs a spend and no PR"),
        ({"status": "no_pr", "merged": 0, **NO_SPEND}, "a no_pr row needs a spend"),
        ({"status": "open_pr"}, "an open_pr row needs an open PR"),
        ({"status": "open_pr", "open": 1}, "and no merged or closed PR"),
        ({"status": "open_pr", "merged": 0, "closed": 1, "open": 1}, "and no merged or closed PR"),
        ({"spend_low_usd": 0}, "a counted row needs prices above 0"),
        ({"runs": -1}, "runs must be a count"),
        ({"merged": True}, "merged must be a count"),
        ({"advisor_usd": -1}, "advisor_usd must be null or a price"),
        ({"codex_usd": "1"}, "codex_usd must be null or a price"),
        ({"spend_low_usd": float("nan")}, "spend_low_usd must be null or a price"),
        ({"public_prs": ["8"]}, "public_prs must be a list"),
        ({"public_prs": [8, 8]}, "a list of different PR numbers"),
        ({"spend_low_usd": 11}, "are not a range"),
        ({"spend_low_usd": None}, "are not a range"),
        (NO_SPEND, "a counted row needs prices"),
        ({"merged": 0}, "and a merged or closed PR"),
    ],
)
def test_a_row_that_does_not_fit_is_an_error_with_its_line(
    change: JsonObject, message: str
) -> None:
    with pytest.raises(ValueError, match="line 2: ") as caught:
        make_pairs(make_row(), make_row(**change))
    expect_in(message, str(caught.value))


def test_a_missing_field_a_second_use_of_a_pr_and_an_empty_file_are_errors() -> None:
    short = make_row()
    del short["runs"]
    shared = make_row(scope="public", public_prs=[7])
    for rows, message in (
        ((short,), "line 1: fields that do not fit: \\['runs'\\]"),
        ((shared, shared), "line 2: PR 7 is also on line 1"),
        ((), "no rows"),
    ):
        with pytest.raises(ValueError, match=message):
            make_pairs(*rows)
    with pytest.raises(ValueError, match="the row is not an object"):
        load("[]")


def test_the_committed_rows_hold_no_private_identity() -> None:
    lines = (ROUTER / "frontier/deliveries.jsonl").read_text(encoding="utf-8").splitlines()
    for row in map(json.loads, lines):
        expect_equal(row.keys(), FIELDS.keys())
        expect(row["scope"] in {"public", "mixed"} or not row["public_prs"], f"PRs on {row}")
