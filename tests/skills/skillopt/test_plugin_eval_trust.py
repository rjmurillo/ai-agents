"""Trust checks: t table, headline, noise floor, probe, oracle, served model, spot-check."""

from __future__ import annotations

import importlib
import json
import math
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import _skillopt_taxonomy as tx
import _skillopt_trust as tr
import pytest
import skillopt
from _skillopt_plugin_cli import _store_aggregate as store_aggregate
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


# --- Agent evidence scoring (ADR-057 Amendment 2026-12-02 items 3 to 6) ------------------
# A refusal is neither a pass nor a fail for an agent, a missing or invalid stored class is
# unknown, and either makes the case inconclusive. The skill path keeps its old rules.

KEY = tx.CLASS_KEY
Json = Any


def _same(got: Json, want: Json) -> None:
    """Fail unless `got` equals `want` and has the same type, so `1` never passes for `True`."""
    if got != want or got.__class__ is not want.__class__:
        pytest.fail(f"got {got!r}, want {want!r}")


def _stored(cls: Json, passes: dict[str, bool] | None = None, **kw: Json) -> dict[str, Any]:
    out = run(passes or {"g1": True}, **kw)
    if cls is not None:
        out[KEY] = cls
    return out


def _with_runs(res: dict[str, Any]) -> list[Json]:
    arms = res["cases"][0]["arms"]
    return arms["with"]


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (_stored("genuine"), tx.GENUINE),
        (_stored("refusal"), tx.REFUSAL),
        (_stored(None), tx.UNKNOWN),
        (_stored("bogus"), tx.UNKNOWN),
        (_stored(7), tx.UNKNOWN),
        (_stored("timeout"), tx.UNKNOWN),
        (_stored("grader_error"), tx.UNKNOWN),
        (_stored("genuine", aborted=True), tx.TIMEOUT),
        (_stored("refusal", error="503"), tx.HARNESS),
        (
            {**_stored("genuine"), "graders": [{"name": "g1", "passed": True, "weight": 1}]},
            tx.GRADER_ERROR,
        ),
        ("not a run", tx.GRADER_ERROR),
    ],
)
def test_agent_run_class(record: Json, expected: str) -> None:
    _same(tx.agent_run_class(record, {"g1"}), expected)


def test_a_refusal_is_neither_a_pass_nor_a_fail() -> None:
    runs = [_stored("genuine"), _stored("genuine"), _stored("refusal", {"g1": False})]
    stats = tx.agent_arm_stats(runs, {"g1"})
    _same((stats["scored"], stats["passes"], stats["refused"]), (2, 2, 1))
    _same(stats["inconclusive"], want=True)
    _same((stats["attempted"], stats["unscored"]), (3, 0))


def test_counts_are_reported_separately() -> None:
    runs = [
        _stored("genuine"),
        _stored("genuine", {"g1": False}),
        _stored("refusal"),
        _stored(None),
        _stored("genuine", error="rate limit"),
        _stored("genuine", aborted=True),
    ]
    stats = tx.agent_arm_stats(runs, {"g1"})
    got = {k: stats[k] for k in ("attempted", "eligible", "refused", "unknown", "unscored")}
    _same(got, {"attempted": 6, "eligible": 2, "refused": 1, "unknown": 1, "unscored": 2})
    _same((stats["passes"], stats["inconclusive"], stats["explicit"]), (1, True, True))


def test_all_genuine_is_conclusive() -> None:
    stats = tx.agent_arm_stats([_stored("genuine")] * 3, {"g1"})
    _same((stats["inconclusive"], stats["passes"], stats["scored"]), (False, 3, 3))


def test_annotate_reads_the_local_trace(tmp_path: Path) -> None:
    refusal = write_trace(tmp_path / "r.jsonl", model=None, tools=0, text="I can't help with that")
    worked = write_trace(tmp_path / "w.jsonl", model=None, tools=2, text="Done.")
    res = result([case("c", [run({"g1": False}, trace=refusal), run({"g1": True}, trace=worked)])])
    tx.annotate_classes(res)
    _same([r[KEY] for r in _with_runs(res)], [tx.REFUSAL, tx.GENUINE])


@pytest.mark.parametrize("trace", [None, "missing.jsonl"])
def test_annotate_stores_unknown_without_a_trace(tmp_path: Path, trace: str | None) -> None:
    path = str(tmp_path / trace) if trace else None
    worked = run({"g1": True}, trace=path)
    aborted = run({"g1": True}, trace=path, aborted=True)
    res = result([case("c", [worked, aborted])])
    tx.annotate_classes(res)
    _same([r[KEY] for r in _with_runs(res)], [tx.UNKNOWN, tx.TIMEOUT])
    stats = tx.agent_arm_stats(_with_runs(res), {"g1"})
    _same((stats["unknown"], stats["inconclusive"]), (1, True))


@pytest.mark.parametrize(
    ("classes", "findings"),
    [
        (["genuine", "refusal", "unknown", "timeout"], 0),
        (["genuine", None], 1),
        (["genuine", "bogus", 3], 2),
    ],
)
def test_agent_class_findings_alone(classes: list[Json], findings: int) -> None:
    receipt = importlib.import_module("_skillopt_evidence_receipt")
    res = result([case("c", [_stored(c) for c in classes])])
    got = receipt.agent_class_findings(res)
    _same(len(got), 1 if findings else 0)
    if findings:
        _same(got[0].startswith(f"{findings} of {len(classes)} agent runs lack"), want=True)


def test_the_skill_path_ignores_stored_classes(tmp_path: Path) -> None:
    refusal = write_trace(tmp_path / "t.jsonl", model=None, tools=0, text="I can't help with that")
    runs = [run({"g1": True}), _stored("refusal", {"g1": True}), run({"g1": False}, trace=refusal)]
    skill = tr.case_fractions(result([case("c", runs)]))["c"]
    _same((skill["scored"], skill["passes"]), (3, 2))
    if "inconclusive" in skill:
        pytest.fail("the skill path must not report inconclusive")
    _same(set(tx.summarize({"c": skill})), set(tx.CLASSES))


def test_trust_agent_mode_uses_stored_classes() -> None:
    runs = [_stored("genuine"), _stored("refusal", {"g1": False}), _stored(None)]
    agent = tr.case_fractions(result([case("c", runs)]), agent=True)["c"]
    _same((agent["scored"], agent["passes"], agent["fraction"]), (1, 1, 1.0))
    _same(agent["inconclusive"], want=True)
    _same(tx.summarize({"c": agent})[tx.UNKNOWN], 1)


def _agent_sample(classes: dict[str, str]) -> dict[str, Any]:
    return result([case(c, [_stored(cls)] * 3) for c, cls in classes.items()])


def test_agent_floor_refuses_an_inconclusive_case() -> None:
    gated = ["c1", "c2", "c3"]
    clean = _agent_sample({"c1": "genuine", "c2": "genuine", "c3": "genuine"})
    held = _agent_sample({"c1": "genuine", "c2": "refusal", "c3": "genuine"})
    a, b = (tr.case_fractions(s, agent=True) for s in (clean, held))
    report = tr.agent_floor(a, b, gated, gated)
    _same(report["valid"], want=False)
    _same(report["inconclusive"], ["c2"])
    ok = tr.agent_floor(a, tr.case_fractions(clean, agent=True), gated, gated)
    _same(ok["valid"], want=True)


def _agent_probe_sample(cls: str, passed: bool) -> dict[str, Any]:
    route = {"name": "route", "type": "tool_used", "tool": "Skill"}
    cases = [
        case(name, [_stored(cls, {"det": passed})] * 3, types={"det": "regex"})
        for name in ("c1", "c2", "c3", "c4")
    ]
    return result([{**c, "graders": [*c["graders"], route]} for c in cases])


def test_agent_probe_never_scores_a_refusal_as_a_drop() -> None:
    gated = ["c1", "c2", "c3", "c4"]
    base = _agent_probe_sample("genuine", passed=True)
    refused = _agent_probe_sample("refusal", passed=False)
    skill = tr.mechanism_probe(base, base, refused, gated)
    _same((skill["passed"], skill["drop"]), (True, 1.0))
    agent = tr.mechanism_probe(base, base, refused, gated, agent=True)
    _same((agent["passed"], agent["refused"]), (False, True))
    _same("inconclusive" in agent["reason"], want=True)


def test_agent_probe_scores_genuine_failures() -> None:
    gated = ["c1", "c2", "c3", "c4"]
    base = _agent_probe_sample("genuine", passed=True)
    failed = _agent_probe_sample("genuine", passed=False)
    report = tr.mechanism_probe(base, base, failed, gated, agent=True)
    _same((report["passed"], report["drop"]), (True, 1.0))
    held = _agent_probe_sample("unknown", passed=True)
    blocked = tr.mechanism_probe(base, held, failed, gated, agent=True)
    _same((blocked["passed"], blocked["refused"]), (False, True))


def _write(path: Path, value: Json) -> str:
    path.write_text(json.dumps(value), encoding="utf-8")
    return str(path)


def test_cli_floor_and_taxonomy_agent_flags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gated = ["c1", "c2", "c3"]
    a = _write(
        tmp_path / "a.json",
        _agent_sample({"c1": "genuine", "c2": "genuine", "c3": "genuine"}),
    )
    b = _write(
        tmp_path / "b.json",
        _agent_sample({"c1": "genuine", "c2": "genuine", "c3": "unknownish"}),
    )
    g = _write(tmp_path / "gated.json", {"gated": gated})
    m = _write(tmp_path / "m.json", {"splits": {"sel": gated}})
    floor = ["trust", "floor", "--sample-a", a, "--sample-b", b, "--manifest", m, "--gated", g]
    _same(skillopt.main([*floor, "--agent"]), 1)
    _same("inconclusive" in capsys.readouterr().out, want=True)
    _same(skillopt.main(floor), 0)
    capsys.readouterr()
    _same(skillopt.main(["taxonomy", "--result", b, "--agent"]), 0)
    report = json.loads(capsys.readouterr().out)
    c3 = report["cases"]["c3"]
    _same((c3["unknown"], c3["inconclusive"]), (3, True))
    _same(report["classes"]["unknown"], 3)


def test_the_skill_run_stores_no_class(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Only the agent runner, behind the owner-read guard, records classes."""
    trace = write_trace(tmp_path / "t.jsonl", model=None, tools=1, text="Done.")
    outcome = SimpleNamespace(
        result=result([case("c", [run({"g1": True}, trace=trace)])]), partial=False
    )
    stored = store_aggregate(SimpleNamespace(work_dir=str(tmp_path)), outcome, tmp_path, None)
    runs = _with_runs(json.loads(stored.read_text(encoding="utf-8")))
    _same(runs[0].get(KEY), None)
    _same(runs[0]["tracePath"], "t.jsonl")
    with pytest.raises(SystemExit):
        skillopt.main(["run", "--record-classes"])
    err = capsys.readouterr().err
    if "unrecognized arguments: --record-classes" not in err:
        pytest.fail(f"the removed flag was not refused: {err!r}")
