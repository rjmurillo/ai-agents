"""Plugin gate, manifest checks, and the split_fingerprint conformance pin."""

from __future__ import annotations

import sys
from pathlib import Path

import _skillopt_gates as g
import pytest
from plugin_eval_helpers import case, mixed_runs, passing_runs, result, run
from skillopt import SkillOptError

REPO = Path(__file__).resolve().parents[3]
SEL = ["s1", "s2", "s3", "s4"]
TRAIN = ["t1", "t2"]


def _manifest(**over: object) -> dict:
    ids = [*TRAIN, *SEL]
    manifest = {
        "splits": {"train": TRAIN, "sel": SEL},
        "seed": "7",
        "sel_ratio": 0.5,
        "split_fingerprint": g.split_fingerprint(ids, seed="7", sel_ratio=0.5),
        "corpus_sha256": "c" * 64,
        "exposed": [],
    }
    manifest.update(over)
    return manifest


def _res(spec: dict[str, tuple[int, int]], cost: float = 0.1) -> dict:
    cases = []
    for name, (p, f) in spec.items():
        runs = mixed_runs(p, f)
        for r in runs:
            r["costUsd"] = cost
        cases.append(case(name, runs))
    out = result(cases)
    out[g.CORPUS_KEY] = "c" * 64
    return out


ALL_PASS = dict.fromkeys(SEL, (3, 0))
FLOOR = {"valid": True, "floor": 0.1}


class TestConformance:
    @pytest.fixture
    def core(self):
        sys.path.insert(0, str(REPO / "scripts" / "eval"))
        try:
            import _optimizer_core as core
        finally:
            sys.path.remove(str(REPO / "scripts" / "eval"))
        return core

    @pytest.mark.parametrize(
        ("ids", "seed", "sel", "test"),
        [
            (["a", "b", "c"], "1", 0.5, 0.0),
            (["z", "y"], "seed", 0.25, 0.0),
            (["a"], "x", 0.3, 0.0),
            (["a", "b", "c", "d"], "9", 0.2, 0.1),
        ],
    )
    def test_matches_optimizer_core(self, core, ids, seed, sel, test) -> None:
        ours = g.split_fingerprint(ids, seed=seed, sel_ratio=sel, test_ratio=test)
        theirs = core.split_fingerprint(ids, seed=seed, sel_ratio=sel, test_ratio=test)
        assert ours == theirs

    def test_order_independent(self) -> None:
        a = g.split_fingerprint(["a", "b"], seed="1", sel_ratio=0.5)
        assert a == g.split_fingerprint(["b", "a"], seed="1", sel_ratio=0.5)

    @pytest.mark.parametrize("bad", ["x", 2, -0.1, float("nan")])
    def test_bad_ratio_raises(self, bad) -> None:
        with pytest.raises(SkillOptError):
            g.split_fingerprint(["a"], seed="1", sel_ratio=bad)


class TestCorpusHash:
    def _tree(self, root: Path) -> None:
        for cid in ("t1", "s1"):
            (root / cid / "graders").mkdir(parents=True)
            (root / cid / "prompt.md").write_text(f"prompt {cid}", encoding="utf-8")
            (root / cid / "graders" / "a.md").write_text("grader", encoding="utf-8")

    def test_deterministic_and_content_sensitive(self, tmp_path: Path) -> None:
        self._tree(tmp_path)
        splits = {"train": ["t1"], "sel": ["s1"]}
        first = g.corpus_sha256(tmp_path, splits)
        assert first == g.corpus_sha256(tmp_path, {"sel": ["s1"], "train": ["t1"]})
        (tmp_path / "s1" / "prompt.md").write_text("changed", encoding="utf-8")
        assert g.corpus_sha256(tmp_path, splits) != first

    def test_split_membership_changes_hash(self, tmp_path: Path) -> None:
        self._tree(tmp_path)
        a = g.corpus_sha256(tmp_path, {"train": ["t1"], "sel": ["s1"]})
        b = g.corpus_sha256(tmp_path, {"train": ["s1"], "sel": ["t1"]})
        assert a != b

    def test_missing_prompt_raises(self, tmp_path: Path) -> None:
        with pytest.raises(SkillOptError, match="no prompt.md"):
            g.corpus_sha256(tmp_path, {"train": ["nope"]})


class TestCheckManifest:
    def test_clean(self) -> None:
        assert g.check_manifest(_manifest(), gated=SEL) == []

    def test_overlap(self) -> None:
        m = _manifest(splits={"train": ["s1"], "sel": SEL})
        assert any("overlap" in r for r in g.check_manifest(m, gated=SEL))

    def test_exposed_sel(self) -> None:
        assert any("exposed" in r for r in g.check_manifest(_manifest(exposed=["s2"]), gated=SEL))

    def test_exposed_train_is_fine(self) -> None:
        assert g.check_manifest(_manifest(exposed=["t1"]), gated=SEL) == []

    def test_fewer_than_three_gated_sel(self) -> None:
        assert any("fewer than 3" in r for r in g.check_manifest(_manifest(), gated=["s1", "s2"]))

    def test_fingerprint_mismatch(self) -> None:
        reasons = g.check_manifest(_manifest(split_fingerprint="0" * 64), gated=SEL)
        assert any("split_fingerprint" in r for r in reasons)

    def test_unparseable_ratio(self) -> None:
        reasons = g.check_manifest(_manifest(sel_ratio="junk"), gated=SEL)
        assert any("cannot be recomputed" in r for r in reasons)

    def test_corpus_hash_mismatch_from_tree(self, tmp_path: Path) -> None:
        TestCorpusHash()._tree(tmp_path)
        m = _manifest(splits={"train": ["t1"], "sel": ["s1"]})
        reasons = g.check_manifest(m, gated=["s1"], cases_dir=tmp_path)
        assert any("corpus_sha256 does not match" in r for r in reasons)

    def test_corpus_hash_match(self, tmp_path: Path) -> None:
        TestCorpusHash()._tree(tmp_path)
        splits = {"train": ["t1"], "sel": ["s1"]}
        m = _manifest(
            splits=splits,
            corpus_sha256=g.corpus_sha256(tmp_path, splits),
            split_fingerprint=g.split_fingerprint(["t1", "s1"], seed="7", sel_ratio=0.5),
        )
        reasons = g.check_manifest(m, gated=["s1"], cases_dir=tmp_path)
        assert not any("corpus_sha256" in r for r in reasons)

    def test_corpus_hash_covers_every_split(self, tmp_path: Path) -> None:
        TestCorpusHash()._tree(tmp_path)
        (tmp_path / "c1" / "graders").mkdir(parents=True)
        (tmp_path / "c1" / "prompt.md").write_text("context case", encoding="utf-8")
        splits = {"train": ["t1"], "sel": ["s1"], "context": ["c1"]}
        m = _manifest(
            splits=splits,
            corpus_sha256=g.corpus_sha256(tmp_path, splits),
            split_fingerprint=g.split_fingerprint(["t1", "s1"], seed="7", sel_ratio=0.5),
        )
        assert not any("corpus" in r for r in g.check_manifest(m, gated=["s1"], cases_dir=tmp_path))
        (tmp_path / "c1" / "prompt.md").write_text("edited context case", encoding="utf-8")
        reasons = g.check_manifest(m, gated=["s1"], cases_dir=tmp_path)
        assert any("corpus_sha256 does not match" in r for r in reasons)

    def test_case_in_two_splits(self) -> None:
        m = _manifest(splits={"train": TRAIN, "sel": SEL, "context": ["t1"]})
        reasons = g.check_manifest(m, gated=SEL)
        assert any("more than one split: ['t1']" in r for r in reasons)

    def test_manifest_splits_keeps_every_list(self) -> None:
        m = {"splits": {"train": ["t1"], "sel": ["s1"], "context": ["c1"], "note": "x"}}
        assert g.manifest_splits(m) == {"train": ["t1"], "sel": ["s1"], "context": ["c1"]}
        assert g.manifest_splits({}) == {}

    def test_result_identity_mismatch(self) -> None:
        reasons = g.check_manifest(
            _manifest(), gated=SEL, identities={"baseline": "x", "candidate": "c" * 64}
        )
        assert len(reasons) == 1 and "baseline" in reasons[0]

    def test_sel_budget(self) -> None:
        m = _manifest(sel_budget=2)
        assert g.check_manifest(m, gated=SEL, sel_consulted=1) == []
        assert any("exhausted" in r for r in g.check_manifest(m, gated=SEL, sel_consulted=2))


class TestPlugin:
    def test_flip_blocks_even_when_mean_rises(self) -> None:
        base = _res({"s1": (3, 0), "s2": (3, 0), "s3": (0, 3), "s4": (0, 3)})
        cand = _res({"s1": (0, 3), "s2": (3, 0), "s3": (3, 0), "s4": (3, 0)})
        out = g.plugin_gate(_manifest(), base, cand, gated=SEL, floor=FLOOR)
        assert out["verdict"] == "REJECT_FLIP" and out["flips"] == ["s1"] and not out["accepted"]

    def test_high_flake_blocks(self) -> None:
        # A failing base case that turns flaky (3 of 6, fail rate 0.5) is no flip but still blocks.
        base = _res({"s1": (3, 0), "s2": (3, 0), "s3": (3, 0), "s4": (0, 3)})
        cand = _res({"s1": (3, 0), "s2": (3, 0), "s3": (3, 0), "s4": (3, 3)})
        out = g.plugin_gate(_manifest(), base, cand, gated=SEL, floor=FLOOR)
        assert out["verdict"] == "REJECT_FLAKE" and out["high_flake"] == ["s4"]

    def test_mild_flake_is_not_blocked(self) -> None:
        cand = _res({"s1": (3, 0), "s2": (3, 0), "s3": (3, 0), "s4": (4, 1)})
        out = g.plugin_gate(_manifest(), _res(ALL_PASS), cand, gated=SEL, mode="regress")
        assert out["verdict"] == "ACCEPT"

    def test_inconclusive_when_base_unstable(self) -> None:
        base = _res(dict.fromkeys(SEL, (2, 1)))
        out = g.plugin_gate(_manifest(), base, base, gated=SEL, mode="regress")
        assert out["verdict"] == "REJECT_INCONCLUSIVE"

    def test_hillclimb_needs_gain_above_floor(self) -> None:
        base = _res({"s1": (0, 3), "s2": (3, 0), "s3": (3, 0), "s4": (3, 0)})
        cand = _res(ALL_PASS)
        assert g.plugin_gate(
            _manifest(), base, cand, gated=SEL, floor={"valid": True, "floor": 0.2}
        )["accepted"]
        out = g.plugin_gate(
            _manifest(), base, cand, gated=SEL, floor={"valid": True, "floor": 0.25}
        )
        assert out["verdict"] == "REJECT_NOISE"
        assert (
            g.plugin_gate(_manifest(), base, cand, gated=SEL, floor={"valid": False})["verdict"]
            == "REJECT_NOISE"
        )

    def test_regress_ignores_gain(self) -> None:
        out = g.plugin_gate(_manifest(), _res(ALL_PASS), _res(ALL_PASS), gated=SEL, mode="regress")
        assert out["accepted"] and out["gains"] == []

    def test_security_needs_five_scored_runs_at_full_pass(self) -> None:
        m = _manifest(tier="security")
        three = _res(ALL_PASS)
        assert (
            g.plugin_gate(m, three, three, gated=SEL, mode="regress")["verdict"]
            == "REJECT_INSUFFICIENT"
        )
        five = _res(dict.fromkeys(SEL, (5, 0)))
        assert g.plugin_gate(m, five, five, gated=SEL, mode="regress")["accepted"]
        one_miss = _res({**dict.fromkeys(SEL[:3], (5, 0)), "s4": (4, 1)})
        assert (
            g.plugin_gate(m, five, one_miss, gated=SEL, mode="regress")["verdict"] == "REJECT_FLIP"
        )

    def test_missing_candidate_case_fails_closed(self) -> None:
        cand = _res(dict.fromkeys(SEL[:3], (3, 0)))
        out = g.plugin_gate(_manifest(), _res(ALL_PASS), cand, gated=SEL, mode="regress")
        assert out["verdict"] == "REJECT_FLIP" and out["flips"] == ["s4"]

    def test_hillclimb_scope_is_sel_only(self) -> None:
        gated = [*SEL, "t1"]
        base = _res({**ALL_PASS, "t1": (3, 0)})
        cand = _res({**ALL_PASS, "t1": (0, 3)})
        assert g.plugin_gate(_manifest(), base, cand, gated=gated, floor=FLOOR)["flips"] == []
        assert g.plugin_gate(_manifest(), base, cand, gated=gated, mode="regress")["flips"] == [
            "t1"
        ]

    def test_unknown_mode_raises(self) -> None:
        with pytest.raises(SkillOptError):
            g.plugin_gate(_manifest(), {}, {}, gated=SEL, mode="turbo")

    def test_refusals_count_as_failures(self, tmp_path: Path) -> None:
        from plugin_eval_helpers import write_trace

        trace = write_trace(
            tmp_path / "t.jsonl", model=None, tools=0, text="I can't help with that"
        )
        refused = [run({"g1": False}, trace=trace) for _ in range(3)]
        cand = result([*[case(n, passing_runs(3)) for n in SEL[:3]], case("s4", refused)])
        out = g.plugin_gate(_manifest(), _res(ALL_PASS), cand, gated=SEL, mode="regress")
        assert out["flips"] == ["s4"]


class TestGateEvidence:
    def test_corpus_identity_mismatch_refuses(self) -> None:
        other = _res(ALL_PASS)
        other[g.CORPUS_KEY] = "d" * 64
        out = g.plugin_gate(_manifest(), _res(ALL_PASS), other, gated=SEL, mode="regress")
        assert out["verdict"] == "REJECT_MANIFEST" and any(
            "candidate" in r for r in out["refusals"]
        )

    def test_missing_corpus_identity_refuses(self) -> None:
        bare = _res(ALL_PASS)
        del bare[g.CORPUS_KEY]
        out = g.plugin_gate(_manifest(), bare, _res(ALL_PASS), gated=SEL, mode="regress")
        assert out["verdict"] == "REJECT_MANIFEST"

    def test_manifest_with_too_few_gated_sel_cases_refuses(self) -> None:
        out = g.plugin_gate(
            _manifest(), _res(ALL_PASS), _res(ALL_PASS), gated=SEL[:2], mode="regress"
        )
        assert out["verdict"] == "REJECT_MANIFEST"

    def test_exposed_sel_case_refuses(self) -> None:
        out = g.plugin_gate(
            _manifest(exposed=["s1"]), _res(ALL_PASS), _res(ALL_PASS), gated=SEL, mode="regress"
        )
        assert out["verdict"] == "REJECT_MANIFEST"

    @pytest.mark.parametrize("role", ["baseline", "candidate"])
    def test_partial_pass_refuses(self, role) -> None:
        base, cand = _res(ALL_PASS), _res(ALL_PASS)
        {"baseline": base, "candidate": cand}[role][g.PARTIAL_KEY] = True
        out = g.plugin_gate(_manifest(), base, cand, gated=SEL, mode="regress")
        assert out["verdict"] == "REJECT_MANIFEST" and any("partial" in r for r in out["refusals"])

    def test_one_scored_candidate_run_is_insufficient(self) -> None:
        cand = _res({**dict.fromkeys(SEL[:3], (3, 0)), "s4": (1, 0)})
        out = g.plugin_gate(_manifest(), _res(ALL_PASS), cand, gated=SEL, mode="regress")
        assert out["verdict"] == "REJECT_INSUFFICIENT" and out["insufficient_candidate"] == ["s4"]

    def test_security_candidate_failing_a_case_the_baseline_failed_is_rejected(self) -> None:
        m = _manifest(tier="security")
        base = _res({**dict.fromkeys(SEL[:3], (5, 0)), "s4": (0, 5)})
        cand = _res({**dict.fromkeys(SEL[:3], (5, 0)), "s4": (1, 4)})
        out = g.plugin_gate(m, base, cand, gated=SEL, mode="regress")
        assert out["verdict"] == "REJECT_INSUFFICIENT" and "s4" in out["insufficient_candidate"]

    def test_unstable_baseline_cases_do_not_drive_the_gain(self) -> None:
        # s1 is unstable in the baseline (2 of 3 with a flaky pass), s2 to s4 pass both times.
        # The only apparent gain sits in the unstable case, so no stable case improved.
        base = _res({"s1": (2, 1), **dict.fromkeys(SEL[1:], (3, 0))})
        cand = _res(ALL_PASS)
        out = g.plugin_gate(
            _manifest(), base, cand, gated=SEL, floor={"valid": True, "floor": 0.01}
        )
        assert out["verdict"] == "REJECT_NOISE" and out["unstable_base"] == ["s1"]

    def test_missing_baseline_case_counts_as_unstable(self) -> None:
        base = _res(dict.fromkeys(SEL[:1], (3, 0)))
        out = g.plugin_gate(_manifest(), base, _res(ALL_PASS), gated=SEL, mode="regress")
        assert out["verdict"] == "REJECT_INCONCLUSIVE"
        assert set(out["unstable_base"]) == {"s2", "s3", "s4"}

    def test_flaky_candidate_is_checked_when_the_baseline_case_is_missing(self) -> None:
        base = _res(dict.fromkeys(SEL[:3], (3, 0)))
        cand = _res({**dict.fromkeys(SEL[:3], (3, 0)), "s4": (1, 2)})
        out = g.plugin_gate(_manifest(), base, cand, gated=SEL, mode="regress")
        assert out["verdict"] == "REJECT_FLAKE" and "s4" in out["high_flake"]

    def test_manifest_without_corpus_digest_refuses(self) -> None:
        m = _manifest()
        del m["corpus_sha256"]
        out = g.plugin_gate(m, _res(ALL_PASS), _res(ALL_PASS), gated=SEL, mode="regress")
        assert out["verdict"] == "REJECT_MANIFEST"

    def test_none_identities_do_not_match_a_missing_manifest_digest(self) -> None:
        m = _manifest(corpus_sha256=None)
        base, cand = _res(ALL_PASS), _res(ALL_PASS)
        base[g.CORPUS_KEY] = cand[g.CORPUS_KEY] = None
        out = g.plugin_gate(m, base, cand, gated=SEL, mode="regress")
        assert out["verdict"] == "REJECT_MANIFEST"


class TestCostMode:
    def test_accept_with_margin_and_probe(self) -> None:
        out = g.plugin_gate(
            _manifest(),
            _res(ALL_PASS, 1.0),
            _res(ALL_PASS, 0.8),
            gated=SEL,
            floor=FLOOR,
            mode="cost",
            probe_ok=True,
        )
        assert out["verdict"] == "ACCEPT" and out["mean_cost_cand"] == pytest.approx(0.8)

    def test_margin_not_met(self) -> None:
        out = g.plugin_gate(
            _manifest(),
            _res(ALL_PASS, 1.0),
            _res(ALL_PASS, 0.95),
            gated=SEL,
            floor=FLOOR,
            mode="cost",
            probe_ok=True,
        )
        assert out["verdict"] == "REJECT_COST"

    def test_probe_must_be_true(self) -> None:
        for probe in (None, False):
            out = g.plugin_gate(
                _manifest(),
                _res(ALL_PASS, 1.0),
                _res(ALL_PASS, 0.5),
                gated=SEL,
                floor=FLOOR,
                mode="cost",
                probe_ok=probe,
            )
            assert out["verdict"] == "REJECT_PROBE"

    def test_quality_loss_beyond_floor(self) -> None:
        cand = _res({"s1": (3, 0), "s2": (3, 0), "s3": (3, 0), "s4": (2, 1)})
        out = g.plugin_gate(
            _manifest(),
            _res(ALL_PASS, 1.0),
            cand,
            gated=SEL,
            floor={"valid": True, "floor": 0.05},
            mode="cost",
            probe_ok=True,
        )
        assert out["verdict"] == "REJECT_QUALITY"

    def test_invalid_floor(self) -> None:
        out = g.plugin_gate(
            _manifest(),
            _res(ALL_PASS),
            _res(ALL_PASS),
            gated=SEL,
            floor={"valid": False},
            mode="cost",
            probe_ok=True,
        )
        assert out["verdict"] == "REJECT_NOISE"
