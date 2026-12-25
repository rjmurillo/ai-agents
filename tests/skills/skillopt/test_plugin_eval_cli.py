"""Receipt schema 2, manifesto /2 idea, and CLI exit codes 0/1/2/3/4 for the plugin eval path."""
# ruff: noqa: E501

from __future__ import annotations

import json
from pathlib import Path

import _skillopt_evidence as ev
import _skillopt_evidence_receipt as rc
import _skillopt_gates as g
import _skillopt_plugin_cli as pcli
import _skillopt_plugin_eval as pe
import pytest
import skillopt
from plugin_eval_helpers import case, mixed_runs, passing_runs, result, write_trace
from skillopt import SkillOptError

SEL = ["s1", "s2", "s3"]
TRAIN = ["t1"]


def _write(path: Path, value: object) -> str:
    path.write_text(json.dumps(value), encoding="utf-8")
    return str(path)


def _manifest(tmp_path: Path, **over: object) -> str:
    ids = [*TRAIN, *SEL]
    body = {
        "splits": {"train": TRAIN, "sel": SEL},
        "seed": "1",
        "sel_ratio": 0.5,
        "split_fingerprint": g.split_fingerprint(ids, seed="1", sel_ratio=0.5),
        "corpus_sha256": "c" * 64,
        "tasks": {c: {"gated": True} for c in ids},
    }
    body.update(over)
    return _write(tmp_path / "split.json", body)


def _all_pass(cost: float = 0.1) -> dict:
    return _identified(result([case(n, passing_runs(3)) for n in [*TRAIN, *SEL]], cost=cost))


def _identified(res: dict) -> dict:
    res[g.CORPUS_KEY] = "c" * 64
    return res


class TestReceipt:
    def _fields(self, **over: object) -> dict:
        f = {
            "schema": 2, "skill": "x", "prompt_surface_sha256": "a" * 64,
            "skill_tree_sha256": "b" * 64, "cases_sha256": "c" * 64,
            "split_fingerprint": "d" * 64, "base_commit": "abc123",
            "claude_version": "2.1.332", "served_model": "m", "served_model_verified": True,
            "ablation": "with-without", "runs": 6, "aggregate_sha256": "e" * 64,
            "gate": {}, "trust": {}, "cost_usd": 1.5, "judge_model": "j", "pass_kind": "candidate",
        }  # fmt: skip
        f.update(over)
        return f

    def test_valid_receipt_builds(self) -> None:
        assert rc.build_receipt(self._fields())["schema"] == 2

    @pytest.mark.parametrize(
        "over",
        [
            {"schema": 1}, {"skill_tree_sha256": "XYZ"}, {"cases_sha256": "A" * 64},
            {"served_model_verified": "yes"}, {"pass_kind": "final"}, {"cost_usd": -1},
            {"gate": []}, {"judge_model": " "},
        ],
    )  # fmt: skip
    def test_bad_field_refused(self, over: dict) -> None:
        with pytest.raises(SkillOptError):
            rc.build_receipt(self._fields(**over))

    def test_missing_field_refused(self) -> None:
        f = self._fields()
        del f["trust"]
        with pytest.raises(SkillOptError, match="missing: trust"):
            rc.build_receipt(f)

    def test_check_binds_aggregate(self) -> None:
        agg = _all_pass()
        good = self._fields(aggregate_sha256=rc.canonical_sha256(agg))
        assert rc.check_receipt(good, agg) == []
        agg["costUsd"] = 9
        assert any("aggregate_sha256" in r for r in rc.check_receipt(good, agg))

    def test_check_version_and_served_model_claims(self) -> None:
        agg = _all_pass()
        f = self._fields(
            aggregate_sha256=rc.canonical_sha256(agg),
            claude_version="9.9.9",
            served_model_verified=False,
            trust={"served_model_verified": True},
        )
        reasons = rc.check_receipt(f, agg)
        assert len(reasons) == 2

    def test_normalize_relativizes_and_redacts(self, tmp_path: Path) -> None:
        (tmp_path / "sub").mkdir()
        trace = write_trace(tmp_path / "sub" / "t.jsonl", model=None, tools=0, text="x")
        res = result([case("c", passing_runs(1))])
        res["cases"][0]["arms"]["with"][0]["tracePath"] = trace
        res["cases"][0]["arms"]["with"][0]["error"] = "token SECRET"
        out = rc.normalize_aggregate(res, tmp_path, lambda s: s.replace("SECRET", "[R]"))
        run = out["cases"][0]["arms"]["with"][0]
        assert run["tracePath"] == "sub/t.jsonl" and run["error"] == "token [R]"
        assert res["cases"][0]["arms"]["with"][0]["error"] == "token SECRET"

    def test_tree_hash_changes_with_scripts_but_prompt_hash_does_not(self, tmp_path: Path) -> None:
        (tmp_path / "references").mkdir()
        (tmp_path / "scripts").mkdir()
        (tmp_path / "SKILL.md").write_text("a", encoding="utf-8")
        (tmp_path / "references" / "r.md").write_text("r", encoding="utf-8")
        (tmp_path / "scripts" / "s.py").write_text("1", encoding="utf-8")
        tree, prompt = rc.skill_tree_sha256(tmp_path), rc.prompt_surface_sha256(tmp_path)
        (tmp_path / "scripts" / "s.py").write_text("2", encoding="utf-8")
        assert rc.skill_tree_sha256(tmp_path) != tree
        assert rc.prompt_surface_sha256(tmp_path) == prompt
        (tmp_path / "references" / "r.md").write_text("changed", encoding="utf-8")
        assert rc.prompt_surface_sha256(tmp_path) != prompt

    def test_first_pass_sets_the_verdict(self) -> None:
        h = [
            {"skill_tree_sha256": "t1", "pass_kind": "baseline", "whole_corpus": True, "aggregate_sha256": "0"},
            {"skill_tree_sha256": "t1", "pass_kind": "candidate", "whole_corpus": False, "aggregate_sha256": "1"},
            {"skill_tree_sha256": "t1", "pass_kind": "candidate", "whole_corpus": True, "aggregate_sha256": "2"},
            {"skill_tree_sha256": "t1", "pass_kind": "candidate", "whole_corpus": True, "aggregate_sha256": "3"},
            {"skill_tree_sha256": "t2", "pass_kind": "candidate", "whole_corpus": True, "aggregate_sha256": "4"},
        ]  # fmt: skip
        out = rc.verdict_pass(h)
        assert [v["aggregate_sha256"] for v in out["verdicts"]] == ["2", "4"]
        assert [d["aggregate_sha256"] for d in out["diagnostic"]] == ["3"]
        assert not out["owner_decides"] and out["latest"]["aggregate_sha256"] == "4"

    def test_three_trees_hand_the_decision_to_the_owner(self) -> None:
        h = [
            {"skill_tree_sha256": f"t{i}", "pass_kind": "candidate", "whole_corpus": True, "aggregate_sha256": str(i)}
            for i in range(3)
        ]  # fmt: skip
        assert rc.verdict_pass(h)["owner_decides"]
        assert rc.verdict_pass([])["latest"] is None


class TestIdea:
    def _call(self, entry: dict, seen: set[str], schema: str = ev.MANIFESTO_SCHEMA_V2) -> None:
        ev._check_idea(entry, "entry 0", seen, schema)

    def test_v1_ignores_idea(self) -> None:
        self._call({}, set(), ev.MANIFESTO_SCHEMA)

    @pytest.mark.parametrize("idea", [None, "", "   ", 5, "two\nlines", "x" * 201])
    def test_v2_refuses_bad_idea(self, idea: object) -> None:
        with pytest.raises(SkillOptError, match="idea"):
            self._call({"idea": idea}, set())

    def test_v2_accepts_and_refuses_repeat(self) -> None:
        seen: set[str] = set()
        self._call({"idea": "Tighten the trigger"}, seen)
        with pytest.raises(SkillOptError, match="repeats"):
            self._call({"idea": "  tighten   THE trigger "}, seen)

    def test_boundary_length(self) -> None:
        self._call({"idea": "x" * 200}, set())


class TestCli:
    def test_headline_ok_exit_0_and_mismatch_exit_1(self, tmp_path: Path, capsys) -> None:
        good = _write(tmp_path / "g.json", _all_pass())
        assert skillopt.main(["trust", "headline", "--result", good]) == 0
        bad = _write(tmp_path / "b.json", result([case("a", passing_runs(2))], overall=0.2))
        assert skillopt.main(["trust", "headline", "--result", bad]) == 1
        assert '"ok": false' in capsys.readouterr().out

    def test_unsupported_schema_exit_3(self, tmp_path: Path) -> None:
        path = _write(tmp_path / "r.json", result([], schema=2))
        assert skillopt.main(["taxonomy", "--result", path]) == 3

    def test_missing_file_exit_2(self, tmp_path: Path) -> None:
        assert skillopt.main(["taxonomy", "--result", str(tmp_path / "nope.json")]) == 2

    def test_taxonomy_prints_classes(self, tmp_path: Path, capsys) -> None:
        assert (
            skillopt.main(["taxonomy", "--result", _write(tmp_path / "r.json", _all_pass())]) == 0
        )
        assert json.loads(capsys.readouterr().out)["classes"]["genuine"] == 12

    def test_traces_sel_refused_for_proposer_exit_2(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.delenv(pcli.ROLE_ENV, raising=False)
        args = [
            "traces",
            "--result",
            _write(tmp_path / "r.json", _all_pass()),
            "--manifest",
            _manifest(tmp_path),
            "--split",
            "sel",
        ]
        assert skillopt.main(args) == 2
        monkeypatch.setenv(pcli.ROLE_ENV, "proposer")
        assert skillopt.main(args) == 2

    def test_traces_sel_allowed_for_evaluator_and_train_for_proposer(
        self, tmp_path: Path, capsys, monkeypatch
    ) -> None:
        monkeypatch.delenv(pcli.ROLE_ENV, raising=False)
        base = [
            "traces",
            "--result",
            _write(tmp_path / "r.json", _all_pass()),
            "--manifest",
            _manifest(tmp_path),
        ]
        assert skillopt.main([*base, "--split", "sel", "--role", "evaluator"]) == 0
        assert {r["case"] for r in json.loads(capsys.readouterr().out)["traces"]} == set(SEL)
        assert skillopt.main([*base, "--split", "train"]) == 0
        assert {r["case"] for r in json.loads(capsys.readouterr().out)["traces"]} == set(TRAIN)

    def test_plugin_gate_accept_0_and_flip_1(self, tmp_path: Path) -> None:
        manifest = _manifest(tmp_path)
        base = _write(tmp_path / "base.json", _all_pass())
        flipped = _identified(
            result(
                [
                    case("t1", passing_runs(3)),
                    case("s1", mixed_runs(0, 3)),
                    case("s2", passing_runs(3)),
                    case("s3", passing_runs(3)),
                ]
            )
        )
        common = ["plugin-gate", "--manifest", manifest, "--baseline", base, "--mode", "regress"]
        assert skillopt.main([*common, "--candidate", base]) == 0
        assert skillopt.main([*common, "--candidate", _write(tmp_path / "c.json", flipped)]) == 1

    def test_ledger_commands(self, tmp_path: Path, capsys) -> None:
        ledger = str(tmp_path / "ledger.jsonl")
        assert (
            skillopt.main(
                ["ledger-init", "--ledger", ledger, "--ceiling-usd", "10", "--stage", "a=5"]
            )
            == 0
        )
        assert (
            skillopt.main(
                ["ledger-init", "--ledger", ledger, "--ceiling-usd", "10", "--stage", "a=5"]
            )
            != 0
        )
        assert (
            skillopt.main(
                [
                    "ledger-init",
                    "--ledger",
                    str(tmp_path / "l2"),
                    "--ceiling-usd",
                    "10",
                    "--stage",
                    "bad=",
                ]
            )
            == 2
        )
        assert skillopt.main(["ledger-status", "--ledger", ledger]) == 0
        assert skillopt.main(["ledger-close", "--ledger", ledger]) == 0
        capsys.readouterr()

    def test_ledger_init_needs_no_ceiling(self, tmp_path: Path, capsys) -> None:
        ledger = tmp_path / "ledger.jsonl"
        assert skillopt.main(["ledger-init", "--ledger", str(ledger), "--stage", "a"]) == 0
        header = pe._read_lines(ledger)[0]
        assert header["ceiling_usd"] is None and header["stages"] == {"a": None}
        assert skillopt.main(["ledger-status", "--ledger", str(ledger)]) == 0
        capsys.readouterr()

    @pytest.mark.parametrize("stage", ["=5", "a=", "a=many", "a=-1", "a=nan"])
    def test_ledger_init_refuses_a_bad_stage(self, tmp_path: Path, stage: str) -> None:
        argv = ["ledger-init", "--ledger", str(tmp_path / "l"), "--stage", stage]
        assert skillopt.main(argv) == 2

    def test_receipt_write_then_check(self, tmp_path: Path, capsys) -> None:
        agg = _write(tmp_path / "agg.json", _all_pass())
        skill = tmp_path / "skill"
        skill.mkdir()
        (skill / "SKILL.md").write_text("x", encoding="utf-8")
        out = tmp_path / "receipt.json"
        args = [
            "receipt-write", "--skill", "x", "--skill-dir", str(skill), "--aggregate", agg,
            "--gate", _write(tmp_path / "gate.json", {}), "--trust", _write(tmp_path / "trust.json", {}),
            "--cases-sha256", "c" * 64, "--split-fingerprint", "d" * 64, "--base-commit", "abc",
            "--judge-model", "j", "--cost-usd", "1.0", "--pass-kind", "candidate", "--out", str(out),
            "--served-model", "m",
        ]  # fmt: skip
        assert skillopt.main(args) == 0
        capsys.readouterr()
        assert skillopt.main(["receipt-check", "--receipt", str(out), "--aggregate", agg]) == 0
        agent_check = ["receipt-check", "--receipt", str(out), "--aggregate", agg, "--agent"]
        if skillopt.main(agent_check) != 1:
            pytest.fail("an agent receipt check must refuse a skill receipt")
        tampered = _write(tmp_path / "t.json", {**_all_pass(), "costUsd": 99})
        assert skillopt.main(["receipt-check", "--receipt", str(out), "--aggregate", tampered]) == 1


class TestPluginRun:
    def _setup(self, tmp_path: Path, monkeypatch) -> list[str]:
        plugin = tmp_path / "plugin"
        (plugin / ".claude-plugin").mkdir(parents=True)
        (plugin / ".claude-plugin" / "plugin.json").write_text("{}", encoding="utf-8")
        cases = tmp_path / "cases"
        for cid in [*TRAIN, *SEL]:
            (cases / cid).mkdir(parents=True)
            (cases / cid / "prompt.md").write_text(cid, encoding="utf-8")
        ledger = tmp_path / "ledger.jsonl"
        pe.init_ledger(ledger, 10.0, {"base": 5.0})
        real = g.corpus_sha256(cases, {"train": TRAIN, "sel": SEL})
        manifest = _manifest(tmp_path, corpus_sha256=real)
        return [
            "run", "--plugin-root", str(plugin), "--cases-dir", str(cases), "--work-dir", str(tmp_path / "work"),
            "--ledger", str(ledger), "--stage", "base", "--skill", "x", "--kind", "baseline",
            "--judge-model", "j", "--projected-usd", "1.0", "--manifest", manifest,
        ]  # fmt: skip

    def _fake(self, monkeypatch, tmp_path: Path, res: dict, **over: object) -> None:
        def fake(**kw):
            return pe.PassOutcome(
                pass_id=kw["pass_id"], result=res, result_path=tmp_path / "r.json",
                cost={"total": 1.0}, partial=over.get("partial", False),
                partial_reason=over.get("reason"), overrun=False,
            )  # fmt: skip

        monkeypatch.setattr(pcli, "run_pass", fake)

    def test_success_exit_0_writes_aggregate(self, tmp_path: Path, monkeypatch, capsys) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        self._fake(monkeypatch, tmp_path, _all_pass())
        assert skillopt.main(argv) == 0
        assert (tmp_path / "work" / "aggregate-result.json").is_file()
        assert json.loads(capsys.readouterr().out)["headline_ok"] is True

    def test_no_ceiling_runs_with_no_projection_and_no_host_cap(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        ledger = tmp_path / "free.jsonl"
        pe.init_ledger(ledger, None, {"base": None})
        argv[argv.index("--ledger") + 1] = str(ledger)
        i = argv.index("--projected-usd")
        argv = argv[:i] + argv[i + 2 :]
        commands: list[list[str]] = []

        def host(command, cwd, **_kw):
            commands.append(command)
            (Path(cwd) / pe.JSON_NAME).write_text(
                json.dumps({**_all_pass(), "costUsd": 1000.0}), encoding="utf-8"
            )

        monkeypatch.setattr(pe.subprocess, "run", host)
        for name in ("one", "two"):  # the first pass cost 1000 USD and does not stop the second
            argv[argv.index("--work-dir") + 1] = str(tmp_path / name)
            assert skillopt.main(argv) == 0
        assert all("--max-cost-usd" not in command for command in commands)
        state = pe.ledger_state(pe._read_lines(ledger))
        assert (len(commands), state["total_usd"], state["overrun"]) == (2, 2000.0, False)

    @pytest.mark.parametrize(("ceiling", "stage_cap"), [(10.0, None), (None, 5.0)])
    def test_either_price_limit_alone_still_binds(
        self, tmp_path: Path, monkeypatch, ceiling: float | None, stage_cap: float | None
    ) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        ledger = tmp_path / "half.jsonl"
        pe.init_ledger(ledger, ceiling, {"base": stage_cap})
        argv[argv.index("--ledger") + 1] = str(ledger)
        i = argv.index("--projected-usd")
        assert skillopt.main(argv[:i] + argv[i + 2 :]) == 2  # a limit needs a projection
        argv[i + 1] = "50"
        assert skillopt.main(argv) == 3
        assert pe.ledger_state(pe._read_lines(ledger))["open_passes"] == []

    def test_partial_exit_3(self, tmp_path: Path, monkeypatch) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        self._fake(
            monkeypatch,
            tmp_path,
            result([case("t1", passing_runs(1))], partial=True, reason="cost_ceiling"),
            partial=True,
            reason="cost_ceiling",
        )
        assert skillopt.main(argv) == 3

    def test_headline_mismatch_exit_1(self, tmp_path: Path, monkeypatch) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        self._fake(monkeypatch, tmp_path, result([case("t1", passing_runs(2))], overall=0.1))
        assert skillopt.main(argv) == 1

    def test_missing_flag_exit_2(self, tmp_path: Path, monkeypatch) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        i = argv.index("--ledger")
        assert skillopt.main(argv[:i] + argv[i + 2 :]) == 2

    def test_projection_over_stage_cap_exit_3(self, tmp_path: Path, monkeypatch) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        argv[argv.index("--projected-usd") + 1] = "50"
        assert skillopt.main(argv) == 3

    def test_bad_manifest_exit_1_before_any_charge(
        self, tmp_path: Path, monkeypatch, capsys
    ) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        manifest = _manifest(tmp_path, split_fingerprint="0" * 64)
        assert skillopt.main([*argv, "--manifest", manifest]) == 1
        assert "refused" in capsys.readouterr().out
        assert (
            pe.ledger_state(pe._read_lines(Path(argv[argv.index("--ledger") + 1])))["total_usd"]
            == 0
        )

    def test_stored_aggregate_carries_corpus_identity_and_partial_flag(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        self._fake(monkeypatch, tmp_path, _all_pass(), partial=False)
        assert skillopt.main(argv) == 0
        stored = json.loads((tmp_path / "work" / "aggregate-result.json").read_text("utf-8"))
        manifest = json.loads((tmp_path / "split.json").read_text("utf-8"))
        assert stored[g.CORPUS_KEY] == manifest["corpus_sha256"]
        assert stored[g.PARTIAL_KEY] is False

    def test_partial_aggregate_is_flagged_for_the_gate(self, tmp_path: Path, monkeypatch) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        self._fake(
            monkeypatch, tmp_path, result([case("t1", passing_runs(1))], partial=True),
            partial=True, reason="cost_ceiling",
        )  # fmt: skip
        assert skillopt.main(argv) == 3
        stored = json.loads((tmp_path / "work" / "aggregate-result.json").read_text("utf-8"))
        assert stored[g.PARTIAL_KEY] is True

    @pytest.mark.parametrize("kind", ["baseline", "candidate"])
    def test_scored_kinds_require_a_manifest(self, tmp_path: Path, monkeypatch, kind) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        i = argv.index("--manifest")
        argv = argv[:i] + argv[i + 2 :]
        argv[argv.index("--kind") + 1] = kind
        assert skillopt.main(argv) == 2
        assert (
            pe.ledger_state(pe._read_lines(Path(argv[argv.index("--ledger") + 1])))["total_usd"]
            == 0
        )

    def test_missing_projection_inputs_exit_2(self, tmp_path: Path, monkeypatch) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        i = argv.index("--projected-usd")
        assert skillopt.main(argv[:i] + argv[i + 2 :]) == 2

    def test_planned_runs_projects_from_the_ledger(self, tmp_path: Path, monkeypatch) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        self._fake(monkeypatch, tmp_path, _all_pass())
        monkeypatch.setattr(pcli, "project_cost", lambda ledger, runs: 1.0 * runs)
        i = argv.index("--projected-usd")
        assert skillopt.main([*argv[:i], "--planned-runs", "2", *argv[i + 2 :]]) == 0

    def test_changed_copied_tree_refuses_and_releases_the_pass(
        self, tmp_path: Path, monkeypatch, capsys
    ) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        self._fake(monkeypatch, tmp_path, _all_pass())
        real = pcli.build_scratch_root

        def tampered(*a, **kw):
            root = real(*a, **kw)
            (root / "evals" / "t1" / "prompt.md").write_text("changed", encoding="utf-8")
            return root

        monkeypatch.setattr(pcli, "build_scratch_root", tampered)
        assert skillopt.main(argv) == 1
        assert "copied case tree" in capsys.readouterr().out
        state = pe.ledger_state(pe._read_lines(Path(argv[argv.index("--ledger") + 1])))
        assert state["open_passes"] == [] and state["total_usd"] == 0

    def test_unreadable_copied_tree_settles_the_reservation(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        argv = self._setup(tmp_path, monkeypatch)

        def vanished(*a, **kw):
            raise OSError("prompt.md vanished")

        monkeypatch.setattr(pcli, "corpus_sha256", vanished)
        assert skillopt.main(argv) != 0
        state = pe.ledger_state(pe._read_lines(Path(argv[argv.index("--ledger") + 1])))
        assert state["open_passes"] == [] and state["total_usd"] == 0

    def test_reused_work_dir_refuses_before_any_reservation(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        (tmp_path / "work" / "root").mkdir(parents=True)
        assert skillopt.main(argv) == 2
        state = pe.ledger_state(pe._read_lines(Path(argv[argv.index("--ledger") + 1])))
        assert state["open_passes"] == [] and state["total_usd"] == 0

    def test_refused_consultation_releases_the_reservation(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        argv = self._setup(tmp_path, monkeypatch)
        argv[argv.index("--kind") + 1] = "candidate"
        manifest_path = Path(argv[argv.index("--manifest") + 1])
        body = json.loads(manifest_path.read_text("utf-8"))
        body["sel_budget"] = 1
        manifest_path.write_text(json.dumps(body), encoding="utf-8")
        self._fake(monkeypatch, tmp_path, _all_pass())
        assert skillopt.main([*argv, "--pass-id", "first"]) == 0
        second = [*argv, "--pass-id", "second"]
        second[second.index("--work-dir") + 1] = str(tmp_path / "work2")
        assert skillopt.main(second) == 3  # exhausted budget is an external refusal
        state = pe.ledger_state(pe._read_lines(Path(argv[argv.index("--ledger") + 1])))
        # The faked first pass never settles, so it stays open; the refused one is released.
        assert state["open_passes"] == ["first"]
        assert state["total_usd"] == 1.0  # only the first pass holds spend

    def test_stored_trace_paths_resolve_from_any_directory(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        work = tmp_path / "work"
        (work / "root" / "traces").mkdir(parents=True)
        (work / "root" / "traces" / "a.jsonl").write_text("{}", encoding="utf-8")
        doc = result([case("s1", [{**passing_runs(1)[0], "tracePath": "traces/a.jsonl"}])])
        path = work / "aggregate-result.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        monkeypatch.chdir(tmp_path.parent)
        loaded = pcli._load_aggregate(str(path))
        trace = loaded["cases"][0]["arms"]["with"][0]["tracePath"]
        assert Path(trace).is_absolute() and Path(trace).is_file()

    def test_auth_error_maps_to_exit_4(self, tmp_path: Path, monkeypatch) -> None:
        argv = self._setup(tmp_path, monkeypatch)

        def boom(**kw):
            raise pe.AuthError("login required")

        monkeypatch.setattr(pcli, "run_pass", boom)
        assert skillopt.main(argv) == 4
