"""Unit tests for the pure receipt math: run classes, headline, floors, flips, hashes."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import pytest

from tests.validation.skill_rewrite_helpers import _VALIDATION, aggregate, cases_mod, receipt_mod

assert _VALIDATION.is_dir()
rm = receipt_mod


def _run(*graders: tuple[str, bool, bool], **extra: object) -> dict:
    return {
        "graders": [{"name": n, "passed": p, "weight": 1, "scored": s} for n, p, s in graders],
        **extra,
    }


@pytest.mark.parametrize(
    ("scored", "required"), [(1, 1), (2, 2), (3, 2), (4, 3), (5, 4), (6, 4), (0, 0)]
)
def test_required_passes_is_ceil_two_thirds(scored: int, required: int) -> None:
    assert rm.required_passes(scored) == required


class TestRunClassification:
    """``case_stats`` goes through the adapter's own classifier (shared implementation)."""

    def test_every_expected_grader_passing_is_a_pass(self) -> None:
        stats = rm.case_stats([_run(("a", True, True), ("b", True, True))], {"a", "b"})
        assert (stats.passes, stats.runs) == (1, 1)

    def test_one_failing_expected_grader_fails_the_run(self) -> None:
        stats = rm.case_stats([_run(("a", True, True), ("b", False, True))], {"a", "b"})
        assert (stats.passes, stats.runs) == (0, 1)

    def test_missing_expected_grader_is_not_a_pass(self) -> None:
        stats = rm.case_stats([_run(("a", True, True))], {"a", "b"})
        assert stats.passes == 0

    def test_unscored_expected_grader_is_not_a_pass(self) -> None:
        stats = rm.case_stats([_run(("a", True, False))], {"a"})
        assert stats.passes == 0

    def test_a_judge_pass_cannot_stand_in_for_a_deterministic_grader(self) -> None:
        assert rm.case_stats([_run(("judge", True, True))], {"rx"}).passes == 0

    def test_an_aborted_run_is_unscored(self) -> None:
        stats = rm.case_stats([_run(("a", True, True), aborted=True)], {"a"})
        assert (stats.passes, stats.runs) == (0, 0)

    def test_a_run_with_an_error_is_unscored(self) -> None:
        stats = rm.case_stats([_run(("a", True, True), error="boom")], {"a"})
        assert (stats.passes, stats.runs) == (0, 0)

    def test_no_expected_graders_is_never_a_pass(self) -> None:
        assert rm.case_stats([_run(("a", True, True))], set()).passes == 0


class TestCaseStats:
    def test_two_of_three_passes(self) -> None:
        runs = [_run(("a", p, True)) for p in (True, True, False)]
        stats = rm.case_stats(runs, {"a"})
        assert (stats.passes, stats.runs, stats.passed, stats.flaky) == (2, 3, True, True)

    def test_unscored_runs_lower_n(self) -> None:
        runs = [_run(("a", True, True)), _run(("a", True, True), aborted=True)]
        assert rm.case_stats(runs, {"a"}).runs == 1

    def test_no_scored_run_is_not_a_pass(self) -> None:
        stats = rm.case_stats([_run(aborted=True)], {"a"})
        assert (stats.runs, stats.passed, stats.pass_rate) == (0, False, 0.0)


class TestHeadline:
    def test_recomputes_mean_of_case_means(self) -> None:
        assert rm.headline(aggregate({"S1": "FFF"}, n=2)) == pytest.approx(0.75)

    def test_stored_headline_off_by_more_than_epsilon_is_a_finding(self) -> None:
        agg = aggregate()
        agg["aggregates"]["overallScore"] = 0.5
        assert "recomputes to" in rm._headline_findings(agg, "x")[0]

    def test_stored_headline_within_epsilon_passes(self) -> None:
        agg = aggregate()
        agg["aggregates"]["overallScore"] += 1e-12
        assert rm._headline_findings(agg, "x") == []

    def test_empty_aggregate_has_no_headline(self) -> None:
        assert rm.headline({"cases": []}) is None


def _stats(passes: int, runs: int) -> object:
    return rm.CaseStats(passes, runs, ())


class TestCompare:
    def _ids(self, n: int, before: tuple[int, int], after: tuple[int, int]) -> tuple[dict, dict]:
        return (
            {f"S{i}": _stats(*before) for i in range(n)},
            {f"S{i}": _stats(*after) for i in range(n)},
        )

    def test_unchanged_passes(self) -> None:
        b, a = self._ids(8, (3, 3), (3, 3))
        assert rm.compare(b, a, 3, False)["verdict"] == "PASS"

    def test_a_flip_blocks_even_when_another_case_improves(self) -> None:
        b, a = self._ids(8, (3, 3), (3, 3))
        b["S0"], a["S0"] = _stats(3, 3), _stats(0, 3)
        b["S1"], a["S1"] = _stats(0, 3), _stats(3, 3)
        result = rm.compare(b, a, 3, False)
        assert result["verdict"] == "FAIL" and result["regressions"] == ["S0"]

    def test_unstable_baseline_case_is_not_a_regression_but_must_pass_after(self) -> None:
        b, a = self._ids(8, (3, 3), (3, 3))
        b["S0"], a["S0"] = _stats(2, 3), _stats(2, 3)
        result = rm.compare(b, a, 3, False)
        assert result["regressions"] == [] and result["verdict"] == "FAIL"

    def test_majority_unstable_baseline_is_inconclusive(self) -> None:
        b, a = self._ids(4, (2, 3), (3, 3))
        assert "stable baseline" in rm.compare(b, a, 3, False)["reasons"][0]

    def test_security_tier_needs_every_run_to_pass(self) -> None:
        b, a = self._ids(8, (5, 5), (4, 5))
        assert "security tier" in " ".join(rm.compare(b, a, 5, True)["reasons"])

    def test_forty_percent_flake_boundary(self) -> None:
        b, a = self._ids(2, (5, 5), (2, 5))
        assert "flake" in " ".join(rm.compare(b, a, 3, False)["reasons"])
        b, a = self._ids(2, (5, 5), (3, 5))
        assert "flake" not in " ".join(rm.compare(b, a, 3, False)["reasons"])


class TestFloors:
    def test_eight_gated_and_six_carried_clears(self) -> None:
        assert rm.floor_findings({f"S{i}": _stats(3, 3) for i in range(8)}, 3) == []

    def test_seven_gated_cases_fail(self) -> None:
        assert (
            "gated-case floor: 7"
            in rm.floor_findings({f"S{i}": _stats(3, 3) for i in range(7)}, 3)[0]
        )

    def test_five_carried_fail(self) -> None:
        before = {f"S{i}": _stats(3, 3) for i in range(5)} | {
            f"T{i}": _stats(0, 3) for i in range(3)
        }
        assert "carried floor: 5" in rm.floor_findings(before, 3)[0]

    def test_a_baseline_scored_below_n_is_not_carried(self) -> None:
        before = {f"S{i}": _stats(2, 2) for i in range(8)}
        assert "carried floor: 0" in rm.floor_findings(before, 3)[0]


class TestWriterConformance:
    """The gate and the skillopt writer share one canonical hash and one receipt shape."""

    def test_the_writers_own_receipt_passes_the_shared_check(self) -> None:
        from _skillopt_evidence_receipt import REQUIRED_FIELDS, build_receipt, canonical_sha256

        agg = aggregate()
        fields: dict[str, Any] = dict.fromkeys(REQUIRED_FIELDS, "x")
        fields.update(
            schema=2,
            aggregate_sha256=canonical_sha256(agg),
            prompt_surface_sha256="a" * 64,
            skill_tree_sha256="b" * 64,
            cases_sha256="c" * 64,
            split_fingerprint="d" * 64,
            served_model_verified=True,
            pass_kind="candidate",
            cost_usd=1.0,
            gate={},
            trust={},
            runs=6,
            claude_version=agg["claudeVersion"],
        )
        receipt = build_receipt(fields)
        assert rm.check_receipt(receipt, agg) == []

    def test_an_edited_aggregate_breaks_the_binding(self) -> None:
        from _skillopt_evidence_receipt import canonical_sha256

        agg = aggregate()
        receipt = {"aggregate_sha256": canonical_sha256(agg)}
        agg["aggregates"]["overallScore"] = 0.0
        assert canonical_sha256(agg) != receipt["aggregate_sha256"]

    def test_first_whole_corpus_candidate_pass_decides(self) -> None:
        history = [
            {"skill_tree_sha256": "t", "pass_kind": "candidate", "whole_corpus": False},
            {"skill_tree_sha256": "t", "pass_kind": "candidate", "whole_corpus": True, "n": 1},
            {"skill_tree_sha256": "t", "pass_kind": "candidate", "whole_corpus": True, "n": 2},
        ]
        verdict = rm.verdict_pass(history)
        assert [e["n"] for e in verdict["verdicts"]] == [1] and not verdict["owner_decides"]

    def test_three_trees_with_first_passes_hand_the_decision_to_the_owner(self) -> None:
        history = [
            {"skill_tree_sha256": t, "pass_kind": "candidate", "whole_corpus": True} for t in "abc"
        ]
        assert rm.verdict_pass(history)["owner_decides"] is True


def _tree(files: dict[str, dict[str, str]], splits: dict[str, list[str]] | None = None):
    tree = cases_mod.CaseTree(files=files)
    tree.splits = splits or {"all": sorted(files)}
    return tree


class TestCorpusHash:
    FILES = {
        "S2": {"prompt.md": "bb", "graders/rx.md": "cc"},
        "S1": {"prompt.md": "aa"},
    }

    def test_matches_the_documented_encoding_computed_independently(self) -> None:
        doc = [
            {
                "split": "all",
                "cases": [
                    {"id": "S1", "files": [["prompt.md", "aa"]]},
                    {"id": "S2", "files": [["graders/rx.md", "cc"], ["prompt.md", "bb"]]},
                ],
            }
        ]
        raw = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        want = hashlib.sha256(raw.encode()).hexdigest()
        assert cases_mod.corpus_sha256(_tree(self.FILES)) == want

    def test_pinned_value(self) -> None:
        got = cases_mod.corpus_sha256(_tree(self.FILES))
        assert got == "e9dc2bfbe4c26c41b1a16d72342fbc8d453d8979f78b4c86ccd459cc797af395"

    def test_dict_order_does_not_change_the_hash(self) -> None:
        reordered = {"S1": self.FILES["S1"], "S2": dict(reversed(list(self.FILES["S2"].items())))}
        assert cases_mod.corpus_sha256(_tree(reordered)) == cases_mod.corpus_sha256(
            _tree(self.FILES)
        )

    def test_a_changed_file_hash_changes_the_corpus_hash(self) -> None:
        other = {**self.FILES, "S1": {"prompt.md": "zz"}}
        assert cases_mod.corpus_sha256(_tree(other)) != cases_mod.corpus_sha256(_tree(self.FILES))

    def test_moving_a_case_between_splits_changes_both_hashes_but_rewording_only_one(self) -> None:
        one = _tree(self.FILES, {"sel": ["S1"], "train": ["S2"]})
        two = _tree(self.FILES, {"sel": ["S2"], "train": ["S1"]})
        assert cases_mod.split_fingerprint(one) != cases_mod.split_fingerprint(two)
        assert cases_mod.corpus_sha256(one) != cases_mod.corpus_sha256(two)
        reworded = _tree(
            {**self.FILES, "S1": {"prompt.md": "zz"}}, {"sel": ["S1"], "train": ["S2"]}
        )
        assert cases_mod.split_fingerprint(reworded) == cases_mod.split_fingerprint(one)
        assert cases_mod.corpus_sha256(reworded) != cases_mod.corpus_sha256(one)


class TestDeclaredFingerprint:
    def test_a_declared_fingerprint_is_used_as_written(self) -> None:
        tree = _tree(TestCorpusHash.FILES, {"sel": ["S1"], "train": ["S2"]})
        tree.declared_fingerprint = "ab" * 32
        assert cases_mod.split_fingerprint(tree) == "ab" * 32

    def test_without_a_declaration_the_membership_hash_is_used(self) -> None:
        tree = _tree(TestCorpusHash.FILES, {"sel": ["S1"], "train": ["S2"]})
        assert tree.declared_fingerprint is None
        assert len(cases_mod.split_fingerprint(tree)) == 64


class TestGraderMembership:
    def _tree_with(self, *graders: cases_mod.Grader) -> cases_mod.CaseTree:
        tree = _tree({"S1": {"prompt.md": "a"}})
        tree.graders = {"S1": list(graders)}
        return tree

    def test_llm_only_case_is_advisory(self) -> None:
        assert self._tree_with(cases_mod.Grader("j", "llm", None)).gated == []

    def test_with_only_route_grader_is_not_gated(self) -> None:
        tree = self._tree_with(cases_mod.Grader("route-x", "tool_used", "with"))
        assert tree.gated == []

    def test_arm_both_route_grader_gates(self) -> None:
        tree = self._tree_with(cases_mod.Grader("route-x", "tool_used", "both"))
        assert tree.gated == ["S1"]


class TestHashConformanceWithTheWriter:
    """The gate recomputes the hashes the skillopt writer produces, from git and from a tree."""

    def _skill(self, root):
        import subprocess

        skill = root / "src/claude/skills/demo"
        (skill / "references").mkdir(parents=True)
        (skill / "scripts").mkdir()
        (skill / "SKILL.md").write_text("body\n", encoding="utf-8")
        (skill / "references/r.md").write_text("ref\n", encoding="utf-8")
        (skill / "scripts/s.py").write_text("x = 1\n", encoding="utf-8")
        for args in (
            ("init", "-q"),
            ("add", "-A"),
            ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x"),
        ):
            subprocess.run(["git", *args], cwd=root, check=True)
        return skill

    def test_skill_tree_and_surface_hashes_equal_the_writers(self, tmp_path) -> None:
        import check_skill_rewrite_evidence as gate
        import skill_rewrite_skills as skills
        from _skillopt_evidence_receipt import prompt_surface_sha256, skill_tree_sha256

        skill = self._skill(tmp_path)
        git_ = skills.Git(tmp_path)
        rel = "src/claude/skills/demo"
        assert gate.skill_tree_sha256(git_, "HEAD", rel) == skill_tree_sha256(skill)
        assert gate.prompt_surface_sha256(git_, "HEAD", rel) == prompt_surface_sha256(skill)

    def test_the_corpus_hash_equals_the_writers(self, tmp_path) -> None:
        import hashlib

        from _skillopt_plugin_gate import corpus_sha256

        cases = tmp_path / "cases"
        files: dict[str, dict[str, str]] = {}
        for cid in ("S1", "S2"):
            (cases / cid / "graders").mkdir(parents=True)
            (cases / cid / "prompt.md").write_text(f"p {cid}\n", encoding="utf-8")
            (cases / cid / "graders/g.md").write_text(f"g {cid}\n", encoding="utf-8")
            files[cid] = {
                rel: hashlib.sha256((cases / cid / rel).read_bytes()).hexdigest()
                for rel in ("prompt.md", "graders/g.md")
            }
        splits = {"train": ["S1"], "sel": ["S2"]}
        assert cases_mod.corpus_sha256(_tree(files, splits)) == corpus_sha256(cases, splits)

    def test_the_corpus_hash_equals_the_writers_with_a_context_split(self, tmp_path) -> None:
        """A third split hashes the same on both sides once skillopt reads every split."""
        import hashlib

        from _skillopt_plugin_gate import corpus_sha256, manifest_splits

        cases = tmp_path / "cases"
        files: dict[str, dict[str, str]] = {}
        for cid in ("S1", "S2", "C1"):
            (cases / cid / "graders").mkdir(parents=True)
            (cases / cid / "prompt.md").write_text(f"p {cid}\n", encoding="utf-8")
            (cases / cid / "graders/g.md").write_text(f"g {cid}\n", encoding="utf-8")
            files[cid] = {
                rel: hashlib.sha256((cases / cid / rel).read_bytes()).hexdigest()
                for rel in ("prompt.md", "graders/g.md")
            }
        splits = {"train": ["S1"], "sel": ["S2"], "context": ["C1"]}
        writer = corpus_sha256(cases, manifest_splits({"splits": splits}))
        assert cases_mod.corpus_sha256(_tree(files, splits)) == writer
        assert writer != corpus_sha256(cases, {"train": ["S1"], "sel": ["S2"]})

    def test_the_gate_reader_hashes_what_the_writer_hashes(self, tmp_path) -> None:
        """A scaffolded case hashes case.yaml and scaffold files on both sides.

        Sidecars stay out.
        """
        import subprocess

        import skill_rewrite_skills as skills
        from _skillopt_plugin_gate import corpus_sha256

        cases = tmp_path / "evals/skills/demo"
        layout = {
            "S1/prompt.md": "p S1\n",
            "S1/graders/g.md": "g S1\n",
            "S1/decision.json": "{}\n",
            "S2/prompt.md": "p S2\n",
            "S2/graders/g.md": "g S2\n",
            "S2/case.yaml": 'schema_version: "1.1"\n',
            "S2/scaffold": 'exec python3 "$(dirname "$0")/scaffold_repo"\n',
            "S2/scaffold_repo": "print('repo')\n",
        }
        for rel, text in layout.items():
            (cases / rel).parent.mkdir(parents=True, exist_ok=True)
            (cases / rel).write_text(text, encoding="utf-8")
        for args in (
            ("init", "-q"),
            ("add", "-A"),
            ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x"),
        ):
            subprocess.run(["git", *args], cwd=tmp_path, check=True)
        tree = cases_mod.read_tree(skills.Git(tmp_path), "HEAD", "demo")
        assert sorted(tree.files["S2"]) == [
            "case.yaml",
            "graders/g.md",
            "prompt.md",
            "scaffold",
            "scaffold_repo",
        ]
        assert "decision.json" not in tree.files["S1"]
        splits = {"train": ["S1"], "sel": ["S2"]}
        tree.splits = splits
        want = corpus_sha256(cases, splits)
        assert cases_mod.corpus_sha256(tree) == want
        (cases / "S2/scaffold_repo").write_text("print('changed')\n", encoding="utf-8")
        assert corpus_sha256(cases, splits) != want

    def test_the_gate_and_the_writer_agree_on_a_tree_without_symlinks(self) -> None:
        """No tracked symlink sits under src/claude/skills, so the writer's skip never differs."""
        import subprocess

        out = subprocess.run(
            ["git", "ls-files", "-s", "src/claude/skills"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            cwd=_VALIDATION.parents[1],
        ).stdout
        assert [ln for ln in out.splitlines() if ln.startswith("120000")] == []
