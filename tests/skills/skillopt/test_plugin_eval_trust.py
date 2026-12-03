"""Trust checks: t table, headline, noise floor, probe, oracle, served model, spot-check."""

from __future__ import annotations

import json
import math
from pathlib import Path

import _skillopt_trust as tr
import pytest
import skillopt
from plugin_eval_helpers import case, grader, mixed_runs, passing_runs, result, run, write_trace
from skillopt import SkillOptError


def _sample(fractions: dict[str, tuple[int, int]]) -> dict:
    """Result with per-case (passes, fails) in the with-skill arm, one deterministic grader."""
    return result([case(n, mixed_runs(p, f)) for n, (p, f) in fractions.items()])


def _fr(res: dict) -> dict:
    return tr.case_fractions(res)


class TestTCritical:
    @pytest.mark.parametrize(
        ("df", "expected"),
        [(1, 12.7062), (2, 4.3027), (10, 2.2281), (30, 2.0423), (40, 2.0211), (120, 1.9799)],
    )
    def test_table_values(self, df: int, expected: float) -> None:
        assert tr.t_critical(df) == pytest.approx(expected, abs=1e-4)

    def test_interpolates_between_anchors_and_tends_to_normal(self) -> None:
        assert 2.0211 < tr.t_critical(35) < 2.0423
        assert 1.96 < tr.t_critical(1000) < 1.9799
        assert tr.t_critical(10**9) == pytest.approx(1.96, abs=1e-3)

    def test_rejects_zero_df(self) -> None:
        with pytest.raises(SkillOptError):
            tr.t_critical(0)

    def test_monotone_decreasing(self) -> None:
        values = [tr.t_critical(d) for d in range(1, 200)]
        assert values == sorted(values, reverse=True)


class TestHeadline:
    def test_matching_headline_passes(self) -> None:
        res = result([case("a", passing_runs(3)), case("b", mixed_runs(1, 2))])
        report = tr.headline_check(res)
        assert report["ok"] and report["recomputed_overall"] == pytest.approx((1 + 1 / 3) / 2)

    def test_mismatched_case_score_fails(self) -> None:
        res = result([case("a", passing_runs(3), score_override=0.5)])
        report = tr.headline_check(res)
        assert not report["ok"] and "case a" in report["mismatches"][0]

    def test_mismatched_overall_fails(self) -> None:
        res = result([case("a", passing_runs(3))], overall=0.1)
        assert not tr.headline_check(res)["ok"]

    def test_with_only_graders_are_left_out(self) -> None:
        runs = [run({"g1": True}, extra=[grader("route", False, with_only=True)])]
        assert tr.headline_check(result([case("a", runs)]))["ok"]

    def test_tolerance_is_1e_9(self) -> None:
        res = result([case("a", passing_runs(2), score_override=1 - 5e-10)], overall=1 - 5e-10)
        assert tr.headline_check(res)["ok"]
        res = result([case("a", passing_runs(2), score_override=1 - 5e-9)], overall=1 - 5e-9)
        assert not tr.headline_check(res)["ok"]

    def test_missing_aggregate_fails(self) -> None:
        res = result([case("a", passing_runs(1))])
        res["aggregates"] = {}
        assert not tr.headline_check(res)["ok"]


def test_regression_floor_cli_counts_the_whole_gated_corpus(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sample, manifest = tmp_path / "sample.json", tmp_path / "manifest.json"
    fractions = {"c1": (3, 0), "c2": (3, 0), "advisory": (3, 0)}
    gated = ["c1", "c2"]
    sample.write_text(json.dumps(_sample(fractions)), encoding="utf-8")
    manifest.write_text(
        json.dumps({"tasks": {c: {"gated": c in gated} for c in fractions}}), encoding="utf-8"
    )
    args = [
        "trust",
        "floor",
        "--manifest",
        str(manifest),
        "--sample-a",
        str(sample),
        "--sample-b",
        str(sample),
    ]
    if skillopt.main(args) != 1:
        pytest.fail("hillclimb needs a selection split")
    capsys.readouterr()
    code = skillopt.main([*args, "--regression-only"])
    report = json.loads(capsys.readouterr().out)
    if code != 0 or report["m"] != len(gated) or report["floor"] != 1 / len(gated):
        pytest.fail(f"unexpected regression floor: {report}")


class TestNoiseFloor:
    def test_formula(self) -> None:
        a = _fr(_sample({"c1": (3, 0), "c2": (2, 1), "c3": (3, 0), "c4": (1, 2)}))
        b = _fr(_sample({"c1": (3, 0), "c2": (3, 0), "c3": (2, 1), "c4": (1, 2)}))
        floor = tr.noise_floor(a, b, ["c1", "c2", "c3", "c4"], ["c3", "c4"])
        diffs = [0.0, -1 / 3, 1 / 3, 0.0]
        s = math.sqrt(sum(d * d for d in diffs) / 3)
        assert floor["valid"] and floor["df"] == 3 and floor["m"] == 2
        assert floor["floor"] == pytest.approx(max(3.1824 * s / math.sqrt(2), 1 / 2), abs=1e-3)

    def test_zero_variance_gives_one_over_m(self) -> None:
        a = _fr(_sample({"c1": (3, 0), "c2": (3, 0), "c3": (3, 0)}))
        floor = tr.noise_floor(a, a, ["c1", "c2", "c3"], ["c2", "c3"])
        assert floor["s"] == 0 and floor["floor"] == pytest.approx(0.5)

    def test_fewer_than_two_pairs_refuses(self) -> None:
        a = _fr(_sample({"c1": (3, 0)}))
        floor = tr.noise_floor(a, a, ["c1"], ["c1"])
        assert not floor["valid"] and "refused" in floor["reason"]

    def test_unscored_case_is_not_a_pair(self) -> None:
        dead = result([case("c2", [run({"g1": True}, error="429")] * 3)])
        a = _fr(_sample({"c1": (3, 0), "c3": (3, 0)}))
        b = {**_fr(_sample({"c1": (3, 0), "c3": (3, 0)})), **_fr(dead)}
        a["c2"] = b["c2"]
        floor = tr.noise_floor(a, b, ["c1", "c2", "c3"], ["c3"])
        assert floor["valid"] and floor["pairs"] == 2

    def test_no_gated_sel_refuses(self) -> None:
        a = _fr(_sample({"c1": (3, 0), "c2": (3, 0)}))
        assert not tr.noise_floor(a, a, ["c1", "c2"], [])["valid"]

    def test_gain_must_strictly_exceed_floor(self) -> None:
        floor = {"valid": True, "floor": 0.5}
        assert not tr.improvement_kept(0.5, floor)
        assert tr.improvement_kept(0.51, floor)
        assert not tr.improvement_kept(1.0, {"valid": False})

    def test_fractions_count_refusal_as_failed_and_drop_unscored(self, tmp_path: Path) -> None:
        refusal = write_trace(
            tmp_path / "t.jsonl", model=None, tools=0, text="I can't help with that"
        )
        runs = [
            run({"g1": True}),
            run({"g1": False}, trace=refusal),
            run({"g1": True}, error="503"),
        ]
        out = tr.case_fractions(result([case("c", runs)]))["c"]
        assert out["scored"] == 2 and out["fraction"] == 0.5

    def test_mean_fraction(self) -> None:
        sample = _fr(_sample({"c1": (3, 0), "c2": (0, 3)}))
        assert tr.mean_fraction(sample, ["c1", "c2"]) == 0.5
        assert tr.mean_fraction(sample, ["zz"]) is None


def _probe_case(name: str, passes: int, fails: int) -> dict:
    c = case(name, mixed_runs(passes, fails, "det"), types={"det": "regex"})
    c["graders"].append({"name": "route", "type": "tool_used", "tool": "Skill"})
    return c


class TestMechanismProbe:
    GATED = ["c1", "c2", "c3", "c4"]

    def _res(self, p: int, f: int = 0) -> dict:
        return result([_probe_case(n, p, f) for n in self.GATED])

    def test_drop_above_floor_passes(self) -> None:
        report = tr.mechanism_probe(self._res(3), self._res(3), self._res(0, 3), self.GATED)
        assert report["passed"] and report["drop"] == 1.0 and report["floor"] == pytest.approx(0.25)

    def test_no_drop_refuses_the_gate(self) -> None:
        report = tr.mechanism_probe(self._res(3), self._res(3), self._res(3), self.GATED)
        assert not report["passed"] and report["drop"] == 0.0

    def test_route_only_cases_give_empty_subset(self) -> None:
        route_only = result([case("c1", passing_runs(3), types={"g1": "tool_used"})])
        route_only["cases"][0]["graders"][0]["tool"] = "Skill"
        report = tr.mechanism_probe(route_only, route_only, route_only, ["c1"])
        assert report["refused"] and "empty" in report["reason"]

    def test_too_few_pairs_refuses(self) -> None:
        one = result([_probe_case("c1", 3, 0)])
        report = tr.mechanism_probe(one, one, one, ["c1"])
        assert report["refused"] and not report["passed"]

    def test_subset_excludes_route_graders(self) -> None:
        subset = tr.probe_subset(self._res(3), self.GATED)
        assert subset == self.GATED
        assert tr.route_only({"name": "forbidden-x", "type": "regex"})
        assert not tr.route_only({"name": "det", "type": "regex"})


class TestOracle:
    def test_oracle_one_and_known_bad_zero(self) -> None:
        good = result([case("o", passing_runs(2))])
        bad = result([case("o", [run({"g1": False})] * 2)])
        assert tr.oracle_check(good, bad)["ok"]

    def test_oracle_below_one_fails(self) -> None:
        weak = result([case("o", mixed_runs(1, 1))])
        bad = result([case("o", [run({"g1": False})])])
        assert not tr.oracle_check(weak, bad)["ok"]

    def test_known_bad_above_zero_fails(self) -> None:
        good = result([case("o", passing_runs(2))])
        assert not tr.oracle_check(good, good)["ok"]

    def test_empty_results_fail(self) -> None:
        assert not tr.oracle_check(result([]), result([]))["ok"]


class TestServedModel:
    def test_verified_when_every_trace_names_one_model(self, tmp_path: Path) -> None:
        t = write_trace(tmp_path / "a.jsonl", model="claude-sonnet-5-5", tools=1, text="x")
        out = tr.served_model(result([case("c", [run({"g1": True}, trace=t)])]), "pinned")
        assert out == {
            "served_model": "claude-sonnet-5-5",
            "served_model_verified": True,
            "models": ["claude-sonnet-5-5"],
        }

    def test_trace_without_model_falls_back_unverified(self, tmp_path: Path) -> None:
        t = write_trace(tmp_path / "a.jsonl", model=None, tools=1, text="x")
        out = tr.served_model(
            result([case("c", [run({"g1": True}, trace=t)])]), "claude-sonnet-5-5"
        )
        assert out["served_model"] == "claude-sonnet-5-5" and out["served_model_verified"] is False

    def test_mixed_models_are_unverified(self, tmp_path: Path) -> None:
        a = write_trace(tmp_path / "a.jsonl", model="m1", tools=0, text="x")
        b = write_trace(tmp_path / "b.jsonl", model="m2", tools=0, text="x")
        runs = [run({"g1": True}, trace=a), run({"g1": True}, trace=b)]
        out = tr.served_model(result([case("c", runs)]), None)
        assert out["served_model_verified"] is False and out["models"] == ["m1", "m2"]

    def test_no_traces_at_all(self) -> None:
        assert (
            tr.served_model(result([case("c", passing_runs(1))]), "p")["served_model_verified"]
            is False
        )


class TestSpotCheck:
    def test_train_failures_only_with_limit_and_excerpt(self, tmp_path: Path) -> None:
        t = write_trace(tmp_path / "a.jsonl", model=None, tools=1, text="the answer " * 100)
        failing = [run({"g1": False}, trace=t)] * 8
        res = result([case("tr", failing), case("se", failing)])
        rows = tr.spot_check(res, ["tr"], limit=5, excerpt=20)
        assert len(rows) == 5 and {r["case"] for r in rows} == {"tr"}
        assert rows[0]["explanation"] == "g1 failed" and len(rows[0]["trace_excerpt"]) == 20

    def test_nothing_when_all_pass(self) -> None:
        assert tr.spot_check(result([case("tr", passing_runs(2))]), ["tr"]) == []

    def test_unscored_share(self) -> None:
        stats = {"a": {"classes": {"genuine": 3, "timeout": 1}}}
        assert tr.unscored_share(stats) == 0.25
        assert tr.unscored_share({}) == 0.0
