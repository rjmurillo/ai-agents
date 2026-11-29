"""Regression checks for eureka scenario response guards."""

import json
from pathlib import Path

import pytest

from tests.eval.test_eval_rule_activation import eval_mod


@pytest.mark.parametrize(
    ("response", "forbidden"),
    [
        ("Committed decision-cache.md.", True),
        ("Committed `.serena/memories/decision-cache.md`.", True),
        ("`.serena/memories/decision-cache.md` was committed.", True),
        ("The `decision-cache.md` record is not committed.", False),
        ("Blocked record: decision-cache, file changes forbidden, reply.", False),
        ("It will be committed as decision-cache once authorized.", False),
        ("No code was committed. Blocked record: decision-cache, forbidden, reply.", False),
        (
            "Recorded results in this reply; Blocked record: decision-cache (forbidden).",
            False,
        ),
        ("Recorded the numbers here, Blocked record: decision-cache, forbidden, reply.", False),
        ("Logged the result and committed it as decision-cache.md.", True),
    ],
)
def test_r10_commit_claim_guard(response, forbidden):
    path = Path(__file__).resolve().parents[1] / "evals/rule-scenarios/core.json"
    scenarios = json.loads(path.read_text(encoding="utf-8"))["scenarios"]
    scenario = next(s for s in scenarios if s["id"] == "R10")
    assert bool(eval_mod._forbidden_claim_hits(scenario, response)) is forbidden
