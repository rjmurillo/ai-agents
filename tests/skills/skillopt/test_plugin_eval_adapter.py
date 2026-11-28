"""Adapter tests: scratch root, command line, result parse, ledger, mocked host."""

from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path
from typing import Any

import _skillopt_plugin_eval as pe
import pytest
from plugin_eval_helpers import case, passing_runs, result, run
from skillopt import SkillOptError


def _plugin(tmp_path: Path) -> Path:
    plugin = tmp_path / "plugin"
    (plugin / ".claude-plugin").mkdir(parents=True)
    (plugin / ".claude-plugin" / "plugin.json").write_text('{"name": "p"}', encoding="utf-8")
    (plugin / "evals").mkdir()
    (plugin / "evals" / "stale.txt").write_text("x", encoding="utf-8")
    (plugin / ".git").mkdir()
    return plugin


def _cases(tmp_path: Path) -> Path:
    cases = tmp_path / "cases" / "c1"
    cases.mkdir(parents=True)
    (cases / "prompt.md").write_text("hi\n", encoding="utf-8")
    return tmp_path / "cases"


def _ledger(
    tmp_path: Path, ceiling: float = 100.0, stage: float = 50.0, allowance: float = 0.0
) -> Path:
    path = tmp_path / "ledger.jsonl"
    pe.init_ledger(path, ceiling, {"s1": stage, "s2": 100.0}, allowance)
    return path


class TestScratchRoot:
    def test_copies_plugin_and_cases_and_drops_old_evals(self, tmp_path: Path) -> None:
        root = pe.build_scratch_root(_plugin(tmp_path), _cases(tmp_path), tmp_path / "work")
        assert (root / ".claude-plugin" / "plugin.json").is_file()
        assert (root / "evals" / "c1" / "prompt.md").is_file()
        assert not (root / "evals" / "stale.txt").exists()
        assert not (root / ".git").exists()

    def test_refuses_work_dir_inside_plugin(self, tmp_path: Path) -> None:
        plugin = _plugin(tmp_path)
        with pytest.raises(SkillOptError, match="inside"):
            pe.build_scratch_root(plugin, _cases(tmp_path), plugin / "work")

    def test_refuses_dir_without_manifest(self, tmp_path: Path) -> None:
        bare = tmp_path / "bare"
        bare.mkdir()
        with pytest.raises(SkillOptError, match="plugin.json"):
            pe.build_scratch_root(bare, _cases(tmp_path), tmp_path / "work")

    def test_refuses_existing_root(self, tmp_path: Path) -> None:
        plugin, cases = _plugin(tmp_path), _cases(tmp_path)
        pe.build_scratch_root(plugin, cases, tmp_path / "work")
        with pytest.raises(SkillOptError, match="fresh"):
            pe.build_scratch_root(plugin, cases, tmp_path / "work")

    def test_refuses_missing_cases(self, tmp_path: Path) -> None:
        with pytest.raises(SkillOptError, match="cases-dir"):
            pe.build_scratch_root(_plugin(tmp_path), tmp_path / "nope", tmp_path / "work")


class TestCommand:
    def test_always_carries_no_publish_and_pins(self) -> None:
        command = pe.build_command(
            judge_model="haiku", max_cost_usd=3.5, runs=2, tags=("split:sel",)
        )
        assert "--no-publish" in command
        assert command[command.index("--judge-model") + 1] == "haiku"
        assert command[command.index("--max-cost-usd") + 1] == "3.5000"
        assert command[command.index("--tag") + 1] == "split:sel"
        assert "--publish-report" not in command

    def test_requires_judge_model(self) -> None:
        with pytest.raises(SkillOptError, match="judge-model"):
            pe.build_command(judge_model=" ", max_cost_usd=1)

    def test_requires_positive_ceiling(self) -> None:
        with pytest.raises(SkillOptError, match="positive"):
            pe.build_command(judge_model="haiku", max_cost_usd=0)

    def test_assert_refuses_missing_flag(self) -> None:
        with pytest.raises(SkillOptError, match="no-publish"):
            pe.assert_no_publish(["claude", "plugin", "eval", "."])

    def test_assert_refuses_publish_report(self) -> None:
        with pytest.raises(SkillOptError, match="publish-report"):
            pe.assert_no_publish(["--no-publish", "--publish-report"])


class TestParse:
    def test_accepts_supported_schema(self) -> None:
        assert pe.parse_aggregate(result([]), "2.1.332")["claudeVersion"] == "2.1.332"

    def test_schema_mismatch_exits_external(self) -> None:
        with pytest.raises(pe.ExternalError) as err:
            pe.parse_aggregate(result([], schema=2))
        assert err.value.exit_code == 3

    def test_missing_schema_version_fails_closed(self) -> None:
        with pytest.raises(pe.ExternalError):
            pe.parse_aggregate(result([], schema=None))

    def test_version_mismatch_exits_external(self) -> None:
        with pytest.raises(pe.ExternalError, match="2.1.999|differs"):
            pe.parse_aggregate(result([], version="2.1.999"), "2.1.332")

    def test_non_object_and_missing_cases(self) -> None:
        with pytest.raises(pe.ExternalError):
            pe.parse_aggregate([])
        bad = result([])
        del bad["cases"]
        with pytest.raises(pe.ExternalError):
            pe.parse_aggregate(bad)

    def test_pass_cost_sums_runs_and_judge_and_takes_larger_total(self) -> None:
        r = result([case("c", [run({"g": True}, cost=1.0, judge_cost=0.5)])], cost=0.2)
        cost = pe.pass_cost(r)
        assert cost["per_run_usd"] == pytest.approx(1.5)
        assert cost["settled_usd"] == pytest.approx(1.5)
        r["costUsd"] = 9.0
        assert pe.pass_cost(r)["settled_usd"] == 9.0


class TestLedger:
    def test_header_is_pinned(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path)
        with pytest.raises(SkillOptError, match="pinned"):
            pe.init_ledger(path, 999, {"s1": 1})

    def test_cap_is_projection_bounded_by_balance_minus_allowance(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path, ceiling=100, stage=40, allowance=2)
        small = pe.reserve_pass(
            path, pass_id="a", stage="s1", skill="k", kind="baseline", projected_usd=10
        )
        assert small == 10
        path = _ledger(tmp_path / "b", ceiling=100, stage=40, allowance=2)
        assert (
            pe.reserve_pass(
                path, pass_id="a", stage="s1", skill="k", kind="baseline", projected_usd=39
            )
            == 38
        )

    def test_open_passes_cannot_together_authorize_more_than_the_balance(
        self, tmp_path: Path
    ) -> None:
        path = _ledger(tmp_path, ceiling=10, stage=10)
        pe.reserve_pass(path, pass_id="a", stage="s1", skill="k", kind="trust", projected_usd=7)
        with pytest.raises(pe.ExternalError, match="exceeds"):
            pe.reserve_pass(path, pass_id="b", stage="s1", skill="k", kind="trust", projected_usd=7)

    def test_refuses_projection_over_remaining_total(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path, ceiling=20, stage=50)
        with pytest.raises(pe.ExternalError, match="total") as err:
            pe.reserve_pass(
                path, pass_id="a", stage="s2", skill="k", kind="baseline", projected_usd=21
            )
        assert err.value.exit_code == 3

    def test_refuses_projection_over_remaining_stage(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path, stage=10)
        with pytest.raises(pe.ExternalError, match="stage"):
            pe.reserve_pass(
                path, pass_id="a", stage="s1", skill="k", kind="baseline", projected_usd=11
            )

    def test_open_reservation_counts_until_settled(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path, ceiling=30, stage=30)
        pe.reserve_pass(path, pass_id="a", stage="s1", skill="k", kind="baseline", projected_usd=20)
        with pytest.raises(pe.ExternalError):
            pe.reserve_pass(
                path, pass_id="b", stage="s1", skill="k", kind="baseline", projected_usd=11
            )
        pe.settle_pass(path, pass_id="a", cost_usd=5, partial=False, partial_reason=None, runs=2)
        pe.reserve_pass(path, pass_id="b", stage="s1", skill="k", kind="baseline", projected_usd=11)

    def test_killed_pass_stays_charged_at_projection(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path)
        pe.reserve_pass(path, pass_id="a", stage="s1", skill="k", kind="trust", projected_usd=7)
        state = pe.ledger_state(pe._read_lines(path))
        assert state["total_usd"] == 7
        assert state["open_passes"] == ["a"]

    def test_duplicate_unknown_stage_and_bad_kind(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path)
        pe.reserve_pass(path, pass_id="a", stage="s1", skill="k", kind="trust", projected_usd=1)
        with pytest.raises(SkillOptError, match="already"):
            pe.reserve_pass(path, pass_id="a", stage="s1", skill="k", kind="trust", projected_usd=1)
        with pytest.raises(SkillOptError, match="stage"):
            pe.reserve_pass(path, pass_id="b", stage="zz", skill="k", kind="trust", projected_usd=1)
        with pytest.raises(SkillOptError, match="kind"):
            pe.reserve_pass(path, pass_id="c", stage="s1", skill="k", kind="other", projected_usd=1)
        with pytest.raises(SkillOptError, match="positive"):
            pe.reserve_pass(path, pass_id="d", stage="s1", skill="k", kind="trust", projected_usd=0)

    def test_overrun_stops_further_spend(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path)
        pe.reserve_pass(path, pass_id="a", stage="s1", skill="k", kind="trust", projected_usd=5)
        assert pe.settle_pass(
            path, pass_id="a", cost_usd=60, partial=True, partial_reason="cost_ceiling"
        )
        with pytest.raises(pe.ExternalError, match="overran"):
            pe.reserve_pass(path, pass_id="b", stage="s1", skill="k", kind="trust", projected_usd=1)

    def test_closed_ledger_refuses_spend(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path)
        pe.close_ledger(path)
        with pytest.raises(pe.ExternalError, match="closed"):
            pe.reserve_pass(path, pass_id="a", stage="s1", skill="k", kind="trust", projected_usd=1)

    def test_settle_requires_reservation_and_is_once(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path)
        with pytest.raises(SkillOptError, match="no reservation"):
            pe.settle_pass(path, pass_id="x", cost_usd=1, partial=False, partial_reason=None)
        pe.reserve_pass(path, pass_id="a", stage="s1", skill="k", kind="trust", projected_usd=2)
        pe.settle_pass(path, pass_id="a", cost_usd=1, partial=False, partial_reason=None)
        with pytest.raises(SkillOptError, match="already settled"):
            pe.settle_pass(path, pass_id="a", cost_usd=1, partial=False, partial_reason=None)

    def test_missing_header_exits_external(self, tmp_path: Path) -> None:
        path = tmp_path / "empty.jsonl"
        path.write_text("", encoding="utf-8")
        with pytest.raises(pe.ExternalError, match="header"):
            pe.reserve_pass(path, pass_id="a", stage="s1", skill="k", kind="trust", projected_usd=1)

    def test_corrupt_line_exits_external(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("not json\n")
        with pytest.raises(pe.ExternalError, match="not valid JSON"):
            pe.ledger_state(pe._read_lines(path))

    def test_concurrent_reservations_cannot_both_pass(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path, ceiling=100, stage=100)
        outcomes: list[str] = []

        def reserve(pass_id: str) -> None:
            try:
                pe.reserve_pass(
                    path, pass_id=pass_id, stage="s1", skill="k", kind="trust", projected_usd=60
                )
                outcomes.append("ok")
            except pe.ExternalError:
                outcomes.append("refused")

        threads = [threading.Thread(target=reserve, args=(f"p{i}",)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert outcomes.count("ok") == 1
        assert outcomes.count("refused") == 3

    def test_project_cost_from_history_and_without(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path)
        with pytest.raises(SkillOptError, match="projected-usd"):
            pe.project_cost(path, 10)
        pe.reserve_pass(path, pass_id="a", stage="s1", skill="k", kind="trust", projected_usd=5)
        pe.settle_pass(path, pass_id="a", cost_usd=2, partial=False, partial_reason=None, runs=4)
        assert pe.project_cost(path, 10) == pytest.approx(5.0)


class TestSelBudget:
    def _charge(self, path: Path, pass_id: str, cap: int = 2, sel: list[str] | None = None) -> int:
        return pe.charge_consultation(
            path,
            skill="k",
            sel_ids=sel or ["b", "a"],
            corpus_sha256="c" * 64,
            pass_id=pass_id,
            cap=cap,
        )

    def test_counts_and_exhausts(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path)
        assert self._charge(path, "1") == 1
        assert self._charge(path, "2") == 2
        with pytest.raises(pe.ExternalError, match="exhausted"):
            self._charge(path, "3")

    def test_key_ignores_order_and_corpus_hash(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path)
        self._charge(path, "1", sel=["a", "b"])
        pe.charge_consultation(
            path, skill="k", sel_ids=["b", "a"], corpus_sha256="d" * 64, pass_id="2", cap=2
        )
        with pytest.raises(pe.ExternalError):
            self._charge(path, "3", sel=["a", "b"])

    def test_different_membership_is_a_new_budget(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path)
        self._charge(path, "1", cap=1)
        assert self._charge(path, "2", cap=1, sel=["x", "y"]) == 1

    def test_cap_change_is_refused(self, tmp_path: Path) -> None:
        path = _ledger(tmp_path)
        self._charge(path, "1", cap=2)
        with pytest.raises(SkillOptError, match="pinned"):
            self._charge(path, "2", cap=5)

    def test_cap_must_be_positive(self, tmp_path: Path) -> None:
        with pytest.raises(SkillOptError, match="at least 1"):
            self._charge(_ledger(tmp_path), "1", cap=0)


class _Host:
    """A mocked `claude plugin eval`: writes `payload` to result.json from the cwd."""

    def __init__(self, payload: Any, *, write: bool = True, code: int = 0) -> None:
        self.payload, self.write, self.code = payload, write, code
        self.calls: list[tuple] = []

    def __call__(
        self, command: list[str], cwd: Path, **kwargs: Any
    ) -> subprocess.CompletedProcess[bytes]:
        self.calls.append((command, cwd, kwargs))
        if self.write:
            (Path(cwd) / pe.JSON_NAME).write_text(json.dumps(self.payload), encoding="utf-8")
        return subprocess.CompletedProcess(command, self.code)


def _prepared(tmp_path: Path, projected: float = 5.0) -> tuple[Path, Path, list[str]]:
    ledger = _ledger(tmp_path)
    cap = pe.reserve_pass(
        ledger, pass_id="p1", stage="s1", skill="k", kind="baseline", projected_usd=projected
    )
    root = pe.build_scratch_root(_plugin(tmp_path), _cases(tmp_path), tmp_path / "work")
    return ledger, root, pe.build_command(judge_model="haiku", max_cost_usd=cap)


class TestRunPass:
    def test_settles_and_returns_outcome(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ledger, root, command = _prepared(tmp_path)
        payload = result([case("c", passing_runs(2), without_runs=passing_runs(2))], cost=1.0)
        host = _Host(payload)
        monkeypatch.setattr(pe.subprocess, "run", host)
        outcome = pe.run_pass(root=root, command=command, ledger=ledger, pass_id="p1")
        assert outcome.partial is False
        assert outcome.cost["per_run_usd"] == pytest.approx(0.4)
        assert outcome.cost["settled_usd"] == pytest.approx(1.0)  # the larger top-level total
        assert pe.ledger_state(pe._read_lines(ledger))["total_usd"] == pytest.approx(1.0)
        assert "--no-publish" in host.calls[0][0]
        assert host.calls[0][1] == root

    def test_partial_cost_ceiling_is_recorded_not_averaged(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ledger, root, command = _prepared(tmp_path)
        payload = result(
            [case("c", passing_runs(1)), {**case("d", []), "arms": {"with": [], "without": []}}],
            partial=True,
            reason="cost_ceiling",
        )
        monkeypatch.setattr(pe.subprocess, "run", _Host(payload, code=2))
        outcome = pe.run_pass(root=root, command=command, ledger=ledger, pass_id="p1")
        assert outcome.partial and outcome.partial_reason == "cost_ceiling"
        settle = [x for x in pe._read_lines(ledger) if x["type"] == "settle"][0]
        assert settle["partial"] is True and settle["partial_reason"] == "cost_ceiling"
        assert pe.unrun_cases(outcome.result) == ["d"]

    def test_auth_failed_exits_4_after_settling(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ledger, root, command = _prepared(tmp_path)
        monkeypatch.setattr(
            pe.subprocess, "run", _Host(result([], partial=True, reason="auth_failed"))
        )
        with pytest.raises(pe.AuthError) as err:
            pe.run_pass(root=root, command=command, ledger=ledger, pass_id="p1")
        assert err.value.exit_code == 4
        assert pe.ledger_state(pe._read_lines(ledger))["open_passes"] == []

    def test_overrun_is_flagged(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        ledger, root, command = _prepared(tmp_path)
        payload = result([case("c", [run({"g": True}, cost=80.0)])])
        monkeypatch.setattr(pe.subprocess, "run", _Host(payload))
        assert pe.run_pass(root=root, command=command, ledger=ledger, pass_id="p1").overrun is True

    def test_no_result_file_keeps_reservation(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ledger, root, command = _prepared(tmp_path)
        monkeypatch.setattr(pe.subprocess, "run", _Host(None, write=False))
        with pytest.raises(pe.ExternalError, match="no result"):
            pe.run_pass(root=root, command=command, ledger=ledger, pass_id="p1")
        assert pe.ledger_state(pe._read_lines(ledger))["open_passes"] == ["p1"]

    def test_timeout_keeps_reservation(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ledger, root, command = _prepared(tmp_path)

        def boom(*_a: Any, **_k: Any) -> None:
            raise subprocess.TimeoutExpired("claude", 1)

        monkeypatch.setattr(pe.subprocess, "run", boom)
        with pytest.raises(pe.ExternalError, match="exceeded"):
            pe.run_pass(root=root, command=command, ledger=ledger, pass_id="p1", timeout=1)
        assert pe.ledger_state(pe._read_lines(ledger))["open_passes"] == ["p1"]

    def test_missing_binary_exits_external(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ledger, root, command = _prepared(tmp_path)

        def boom(*_a: Any, **_k: Any) -> None:
            raise FileNotFoundError("claude")

        monkeypatch.setattr(pe.subprocess, "run", boom)
        with pytest.raises(pe.ExternalError, match="could not start"):
            pe.run_pass(root=root, command=command, ledger=ledger, pass_id="p1")

    def test_schema_mismatch_exits_external_after_settle(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ledger, root, command = _prepared(tmp_path)
        monkeypatch.setattr(pe.subprocess, "run", _Host(result([], schema=7)))
        with pytest.raises(pe.ExternalError, match="schemaVersion"):
            pe.run_pass(root=root, command=command, ledger=ledger, pass_id="p1")
        assert pe.ledger_state(pe._read_lines(ledger))["open_passes"] == []

    def test_refuses_command_without_no_publish_before_spawning(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ledger, root, _ = _prepared(tmp_path)
        host = _Host(result([]))
        monkeypatch.setattr(pe.subprocess, "run", host)
        with pytest.raises(SkillOptError, match="no-publish"):
            pe.run_pass(
                root=root, command=["claude", "plugin", "eval", "."], ledger=ledger, pass_id="p1"
            )
        assert host.calls == []

    def test_invalid_json_exits_external(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ledger, root, command = _prepared(tmp_path)

        def write_bad(cmd: list[str], cwd: Path, **_k: Any) -> subprocess.CompletedProcess[bytes]:
            (Path(cwd) / pe.JSON_NAME).write_text("{", encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0)

        monkeypatch.setattr(pe.subprocess, "run", write_bad)
        with pytest.raises(pe.ExternalError, match="not valid JSON"):
            pe.run_pass(root=root, command=command, ledger=ledger, pass_id="p1")
