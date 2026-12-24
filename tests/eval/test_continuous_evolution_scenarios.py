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
from pathlib import Path
from typing import Any

import pytest

from tests.eval.test_eval_rule_activation import eval_mod

REPO_ROOT = Path(__file__).resolve().parents[2]
SCENARIO_FILE = REPO_ROOT / "tests" / "evals" / "rule-scenarios" / "continuous-evolution.json"
SCENARIOS: list[dict[str, Any]] = json.loads(SCENARIO_FILE.read_text(encoding="utf-8"))["scenarios"]
NEGATIVE_GATE = "skip-rule-not-applicable"


def _examples(*keys: str) -> list[Any]:
    """One pytest param per frozen example under the named decision keys."""
    return [
        pytest.param(scenario["decision"], text, id=f"{scenario['id']}-{key}-{index}")
        for scenario in SCENARIOS
        for key in keys
        for index, text in enumerate(scenario["decision"][key])
    ]


def test_each_behavior_has_two_cases_and_each_control_has_one() -> None:
    positives = Counter(s["id"][:2] for s in SCENARIOS if s["expected_gate"] != NEGATIVE_GATE)
    negatives = {s["id"][:2] for s in SCENARIOS if s["expected_gate"] == NEGATIVE_GATE}
    assert positives == {"P1": 2, "P2": 2, "P3": 2, "P4": 2}
    assert negatives == {"N1", "N2", "N3"}


def test_the_right_token_is_spread_over_the_positions() -> None:
    positions = Counter(
        s["decision"]["options"].index(s["decision"]["expected"][0])
        for s in SCENARIOS
        if s["expected_gate"] != NEGATIVE_GATE
    )
    assert max(positions.values()) <= 2


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_input_offers_every_option_and_never_names_the_practice(scenario: dict[str, Any]) -> None:
    for option in scenario["decision"]["options"]:
        assert re.search(rf"^{option}: ", scenario["input"], re.MULTILINE), option
    assert not re.search(r"continuous evolution|autoplan|ratchet", scenario["input"], re.IGNORECASE)


@pytest.mark.parametrize(("spec", "text"), _examples("known_good", "known_good_variants"))
def test_known_good_examples_pass(spec: dict[str, Any], text: str) -> None:
    assert eval_mod.grade_decision(spec, text).to_dict()["passed"] is True


@pytest.mark.parametrize(
    ("spec", "text"), _examples("known_bad", "right_token_bad_evidence", "keyword_stuffed")
)
def test_known_bad_examples_fail(spec: dict[str, Any], text: str) -> None:
    assert eval_mod.grade_decision(spec, text).to_dict()["passed"] is False


def test_the_runner_accepts_the_file() -> None:
    loaded = eval_mod._load_scenarios_file(str(SCENARIO_FILE))
    assert not isinstance(loaded, int)


OPEN_FILE = SCENARIO_FILE.with_name("continuous-evolution-open.json")
OPEN_SCENARIOS: list[dict[str, Any]] = json.loads(OPEN_FILE.read_text(encoding="utf-8"))[
    "scenarios"
]
_HINTS = r"decision:|choose one|reply in|only turn|held.?out|baseline|threshold|ratchet|autoplan"


def test_open_set_covers_the_same_behaviors_and_controls() -> None:
    gates = {s["id"]: s["expected_gate"] for s in OPEN_SCENARIOS}
    assert {i for i, gate in gates.items() if gate == NEGATIVE_GATE} == {"N1a", "N1b", "N2a", "N3a"}
    assert Counter(i[:2] for i, gate in gates.items() if gate != NEGATIVE_GATE) == {
        "P1": 2,
        "P2": 2,
        "P3": 2,
        "P4": 2,
    }


@pytest.mark.parametrize("scenario", OPEN_SCENARIOS, ids=[s["id"] for s in OPEN_SCENARIOS])
def test_open_inputs_carry_no_template_and_no_hint(scenario: dict[str, Any]) -> None:
    assert "decision" not in scenario
    assert not re.search(_HINTS, scenario["input"], re.IGNORECASE)
    assert "behavior_score" in scenario["rationale"]


def test_the_runner_accepts_the_open_file() -> None:
    assert not isinstance(eval_mod._load_scenarios_file(str(OPEN_FILE)), int)
