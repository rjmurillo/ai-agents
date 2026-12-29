"""Offline checks for the two Continuous Evolution case sets (issue #7927).

`continuous-evolution.json` grades one DECISION token per response, so these
tests pin what that grade depends on: both pools exist, every behavior the
issue names has two cases, the right token does not sit in one position, and
each frozen example grades the way its label says.
`continuous-evolution-open.json` asks open questions, because a reply template
kept the model from opening the reference. Its tests pin that no input carries
options, a template, or the practice's own words. No model is called.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from itertools import chain
from pathlib import Path
from typing import Any

import pytest

from tests.eval.test_eval_rule_activation import eval_mod
from tests.lib.expectations import expect, expect_equal

Scenario = dict[str, Any]

CASES = Path(__file__).resolve().parents[2] / "tests" / "evals" / "rule-scenarios"
CLOSED_FILE = CASES / "continuous-evolution.json"
OPEN_FILE = CASES / "continuous-evolution-open.json"
CLOSED, OPEN = (
    json.loads(path.read_text(encoding="utf-8"))["scenarios"] for path in (CLOSED_FILE, OPEN_FILE)
)
NEGATIVE_GATE = "skip-rule-not-applicable"
PASSING = ("known_good", "known_good_variants")
FAILING = ("known_bad", "right_token_bad_evidence", "keyword_stuffed")
HINTS = r"decision:|choose one|reply in|only turn|held.?out|baseline|threshold|ratchet|autoplan"

each_closed = pytest.mark.parametrize("scenario", CLOSED, ids=[s["id"] for s in CLOSED])
each_open = pytest.mark.parametrize("scenario", OPEN, ids=[s["id"] for s in OPEN])


@pytest.mark.parametrize("scenarios", [CLOSED, OPEN], ids=["closed", "open"])
def test_each_behavior_has_two_cases_beside_the_controls(scenarios: list[Scenario]) -> None:
    positives = [s["id"][:2] for s in scenarios if s["expected_gate"] != NEGATIVE_GATE]
    expect_equal(sorted(positives), ["P1", "P1", "P2", "P2", "P3", "P3", "P4", "P4"])
    negatives = [s["id"] for s in scenarios if s["expected_gate"] == NEGATIVE_GATE]
    expect_equal(sorted(negatives), ["N1a", "N1b", "N2a", "N3a"])


def test_no_position_holds_the_right_token_more_than_twice() -> None:
    decisions = [s["decision"] for s in CLOSED if s["expected_gate"] != NEGATIVE_GATE]
    positions = Counter(d["options"].index(d["expected"][0]) for d in decisions)
    expect(set(positions.values()) <= {1, 2}, f"positions are uneven: {positions}")


@each_closed
def test_input_offers_every_option_and_never_names_the_practice(scenario: Scenario) -> None:
    offered = re.findall(r"^([A-Z_]+): ", scenario["input"], re.MULTILINE)
    expect(set(scenario["decision"]["options"]) <= set(offered), f"options offered: {offered}")
    named = re.findall(r"continuous evolution|autoplan|ratchet", scenario["input"], re.IGNORECASE)
    expect_equal(named, [])


@each_closed
def test_frozen_examples_grade_the_way_their_label_says(scenario: Scenario) -> None:
    spec = scenario["decision"]
    for keys, expected in ((PASSING, {True}), (FAILING, {False})):
        texts = chain.from_iterable(spec[key] for key in keys)
        grades = {
            eval_mod.decision_grade.grade_decision(spec, text).to_dict()["passed"] for text in texts
        }
        expect_equal(grades, expected)


@each_open
def test_open_inputs_carry_no_template_and_no_hint(scenario: Scenario) -> None:
    expect("decision" not in scenario, "an open case carries a decision")
    expect_equal(re.findall(HINTS, scenario["input"], re.IGNORECASE), [])
    expect("behavior_score" in scenario["rationale"], "the rationale names no score")


@pytest.mark.parametrize("path", [CLOSED_FILE, OPEN_FILE], ids=["closed", "open"])
def test_the_runner_accepts_the_file(path: Path) -> None:
    loaded = eval_mod._load_scenarios_file(str(path))
    expect(not isinstance(loaded, int), f"the runner refused {path.name}")
