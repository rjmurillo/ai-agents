"""Tests for gated acceptance, cost tokens, and registered pairs of the workflow-value scorer.

Expected values are worked by hand in each test, not read back from the module.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_resample as wr
from evals.workflow_value import wv_score as ws
from evals.workflow_value import wv_score_gate as gate
from evals.workflow_value import wv_score_pairs as pairs
from tests.evals.workflow_value_score_support import EVAL_DIR, row, tc
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc

BAND = ws.Band(0.8, 1.25)
PASS = {"a": True, "b": True}


def _gated(**overrides: object) -> bool:
    return gate.gated_of({"checks": PASS, "judge": {"x": False}, **overrides})


def test_gated_needs_every_check_and_a_clean_run() -> None:
    verify(_gated())
    verify(not _gated(checks={"a": True, "b": False}))
    verify(not _gated(void="foreign model"))
    verify(not _gated(timed_out=True))
    verify(not _gated(isolation_hit=True))


def test_gated_ignores_the_judge() -> None:
    verify(_gated(judge={"x": False}, accepted=False))
    verify(_gated(judge=None, accepted=False))


def test_gated_is_false_for_empty_or_missing_checks() -> None:
    verify(not _gated(checks={}))
    verify(not gate.gated_of({}))


def test_a_stored_gated_field_stands() -> None:
    verify(gate.gated_of({"gated": True, "checks": {}}))
    verify(not gate.gated_of({"gated": False, "checks": PASS}))


def test_accepted_under_picks_the_reading() -> None:
    both = {"checks": PASS, "accepted": False}
    verify(gate.accepted_under(both, gate.GATED))
    verify(not gate.accepted_under(both, gate.JUDGED))
    verify(gate.accepted_under({"accepted": True}, gate.JUDGED))


def test_an_unknown_acceptance_raises() -> None:
    with pytest.raises(ValueError, match="acceptance"):
        gate.accepted_under({}, "both")
    with pytest.raises(ValueError, match="acceptance"):
        ws.track_costs([row()], "")


def test_cost_tokens_prefers_an_integer_provider_count() -> None:
    verify_equal(gate.cost_tokens({"provider_tokens": 7, "tokens": 5}), 7)
    verify_equal(gate.cost_tokens({"provider_tokens": 0, "tokens": 5}), 0)
    verify_equal(gate.cost_tokens({"provider_tokens": None, "tokens": 5}), 5)
    verify_equal(gate.cost_tokens({"tokens": 5}), 5)
    verify_equal(gate.cost_tokens({"provider_tokens": "7", "tokens": 5}), 5)
    verify_equal(gate.cost_tokens({"provider_tokens": True, "tokens": 5}), 5)
    verify_equal(gate.cost_tokens({"provider_tokens": None}), None)


def test_token_differences_counts_both_figures() -> None:
    rows: list[Doc] = [
        {"provider_tokens": 5, "tokens": 5},
        {"provider_tokens": 6, "tokens": 5},
        {"provider_tokens": 6, "tokens": None},
        {"provider_tokens": None, "tokens": 5},
        {"tokens": 5},
    ]
    verify_equal(gate.token_differences(rows), (2, 2))
    verify_equal(gate.token_differences([]), (0, 0))


def test_cost_of_counts_by_the_acceptance_it_is_given() -> None:
    rows = [row(checks=PASS, accepted=False), row(checks=PASS, accepted=True)]
    verify_equal(ws.cost_of(rows, gate.GATED).accepted, 2)
    verify_equal(ws.cost_of(rows, gate.JUDGED).accepted, 1)
    verify_equal(ws.cost_of(rows, gate.GATED).acceptance, gate.GATED)


def test_cost_of_totals_the_cost_tokens() -> None:
    rows = [row(tokens=10, provider_tokens=12), row(tokens=20), row(tokens=None, provider_tokens=3)]
    cost = ws.cost_of(rows, gate.JUDGED)
    verify_equal((cost.tokens_low, cost.missing_usage), (35, 0))


def test_track_costs_reads_gated_and_judged_apart() -> None:
    rows = [row(checks=PASS, accepted=False, rep=1), row(checks=PASS, accepted=True, rep=2)]
    verify_equal(ws.track_costs(rows, gate.GATED)["claude", "base", "t1"].accepted, 2)
    verify_equal(ws.track_costs(rows, gate.JUDGED)["claude", "base", "t1"].accepted, 1)


def test_discarded_counts_cost_tokens() -> None:
    first = row(attempt=1, tokens=10, provider_tokens=15, void="x")
    verify_equal(ws.discarded([first, row(attempt=2)]), {("claude", "base", "t1"): (1, 15)})


def test_read_pair_refuses_a_cost_built_under_another_acceptance() -> None:
    arm, base = ws.cost_of([row()], gate.GATED), ws.cost_of([row()], gate.JUDGED)
    with pytest.raises(ValueError, match="acceptance"):
        ws.read_pair(arm, base, BAND, gate.GATED)
    with pytest.raises(ValueError, match="acceptance"):
        ws.read_pair(base, base, BAND, gate.GATED)
    verify_equal(ws.read_pair(base, base, BAND, gate.JUDGED).verdict, ws.TIES)


def _aa_costs(aa_tokens: int, acceptance: str) -> dict[ws.Key, ws.TrackCost]:
    def cell(arm: str, tokens: int) -> list[Doc]:
        return [row(arm=arm, track="t1", rep=r, tokens=tokens, checks=PASS) for r in (1, 2, 3)]

    return ws.track_costs(cell("aa", aa_tokens) + cell("base", 100), acceptance)


def test_aa_control_reads_the_acceptance_it_is_given() -> None:
    costs = _aa_costs(300, gate.GATED)
    verify(
        not ws.aa_control(costs, "claude", ("aa", "base"), ws.Rule(BAND, gate.GATED), ["t1"])[
            "holds"
        ]
    )
    with pytest.raises(ValueError, match="acceptance"):
        ws.aa_control(costs, "claude", ("aa", "base"), ws.Rule(BAND, gate.JUDGED), ["t1"])


def test_aa_control_allows_the_verdict_of_a_track_inside_the_control() -> None:
    costs = _aa_costs(100, gate.GATED)
    result = ws.aa_control(costs, "claude", ("aa", "base"), ws.Rule(BAND, gate.GATED), ["t1"])
    verify_equal(ws.verdict_ok(result), {"t1": True})
    verify(result["holds"])


def test_aa_control_withholds_every_track_when_a_registered_track_is_missing() -> None:
    costs = _aa_costs(100, gate.GATED)
    result = ws.aa_control(costs, "claude", ("aa", "base"), ws.Rule(BAND, gate.GATED), ["t1", "t2"])
    verify_equal(ws.verdict_ok(result), {"t1": False, "t2": False})
    verify_equal(result["missing"], ["t2"])
    verify(not result["holds"])


def test_aa_control_withholds_only_the_no_reading_track() -> None:
    zero = [row(arm=a, track="t2", rep=1, tokens=0, checks=PASS) for a in ("aa", "base")]
    costs = {**_aa_costs(100, gate.GATED), **ws.track_costs(zero, gate.GATED)}
    result = ws.aa_control(costs, "claude", ("aa", "base"), ws.Rule(BAND, gate.GATED), ["t1", "t2"])
    verify_equal(ws.verdict_ok(result), {"t1": True, "t2": False})
    verify(result["holds"])


def test_aa_control_withholds_a_track_that_reads_no_reading() -> None:
    zero = [row(arm=a, track="t1", rep=1, tokens=0, checks=PASS) for a in ("aa", "base")]
    costs = ws.track_costs(zero, gate.GATED)
    result = ws.aa_control(costs, "claude", ("aa", "base"), ws.Rule(BAND, gate.GATED), ["t1"])
    verify_equal(result["no_reading"], ["t1"])
    verify_equal(ws.verdict_ok(result), {"t1": False})
    verify(result["holds"])


def test_aa_control_withholds_every_track_when_it_fails() -> None:
    costs = _aa_costs(300, gate.GATED)
    result = ws.aa_control(costs, "claude", ("aa", "base"), ws.Rule(BAND, gate.GATED), ["t1"])
    verify_equal(result["outside"], ["t1"])
    verify_equal(ws.verdict_ok(result), {"t1": False})


def _protocol(**extra: object) -> dict[str, object]:
    arms = {
        "claude": {"arms": ["base", "toolkit", "lean", "aa"]},
        "codex": {"arms": ["base", "toolkit", "aa"]},
    }
    return {"harnesses": arms, **extra}


def test_registered_pairs_come_from_the_protocol_file() -> None:
    cfg = json.loads((EVAL_DIR / "protocol.json").read_text(encoding="utf-8"))
    claude = [(p.arm, p.reference) for p in pairs.registered_pairs(cfg)["claude"]]
    verify_equal(claude, [("toolkit", "base"), ("lean", "base"), ("lean", "toolkit")])
    codex = [(p.arm, p.reference) for p in pairs.registered_pairs(cfg)["codex"]]
    verify_equal(codex, [("toolkit", "base")])


def test_the_lean_against_toolkit_pair_states_its_limit() -> None:
    cfg = json.loads((EVAL_DIR / "protocol.json").read_text(encoding="utf-8"))
    lean = next(p for p in pairs.registered_pairs(cfg)["claude"] if p.reference == "toolkit")
    verify("base and A/A pools only" in lean.limit)


@pytest.mark.parametrize(
    "pair",
    [
        {"arm": "ghost", "reference": "base"},
        {"arm": "lean", "reference": "ghost"},
        {"arm": "base", "reference": "base"},
        {"arm": "lean"},
    ],
)
def test_a_pair_with_an_unknown_arm_or_no_reference_raises(pair: dict[str, str]) -> None:
    cfg = _protocol(pairs={"claude": [pair]})
    with pytest.raises(ValueError, match="pair"):
        pairs.registered_pairs(cfg)


def test_a_protocol_with_no_pairs_raises() -> None:
    with pytest.raises(ValueError, match="pairs"):
        pairs.registered_pairs(_protocol())


def test_read_pairs_reads_each_registered_pair_per_track() -> None:
    cfg = _protocol(pairs={"claude": [{"arm": "lean", "reference": "toolkit", "limit": "x"}]})
    rows = [row(arm=a, tokens=t, checks=PASS) for a, t in (("lean", 50), ("toolkit", 100))]
    costs = ws.track_costs(rows, gate.GATED)
    out = pairs.read_pairs(
        costs, "claude", pairs.registered_pairs(cfg)["claude"], ws.Rule(BAND, gate.GATED)
    )
    verify_equal(list(out), [("lean", "toolkit")])
    verify_equal(out["lean", "toolkit"]["t1"].verdict, ws.WINS)


def test_resample_pools_follow_the_acceptance_and_cost_tokens() -> None:
    runs = [row(checks=PASS, accepted=False, tokens=10, provider_tokens=100) for _ in range(4)]
    gated = wr.aa_spread(runs, 2, 10, 1, gate.GATED)["t1"]
    judged = wr.aa_spread(runs, 2, 10, 1, gate.JUDGED)["t1"]
    verify_equal((gated["accepted"], judged["accepted"]), (4, 0))
    verify_equal(gated["ratios"], [1.0] * 10)
    verify_equal(judged["no_quotient"], 10)


def test_resample_hold_reads_the_acceptance_it_is_given() -> None:
    runs = [row(checks=PASS, accepted=False) for _ in range(4)]
    held = wr.aa_hold(runs, 2, 10, 1, ws.Rule(BAND, gate.GATED))
    verify_equal(held["tracks"]["t1"][ws.TIES], 10)
    verify_equal(wr.aa_hold(runs, 2, 10, 1, ws.Rule(BAND, gate.JUDGED))["tracks"]["t1"][ws.TIES], 0)


def test_tc_default_acceptance_is_judged() -> None:
    verify_equal(tc(1, 1).acceptance, gate.JUDGED)
