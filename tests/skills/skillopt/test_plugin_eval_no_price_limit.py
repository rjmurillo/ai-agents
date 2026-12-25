"""The plugin eval ledger with no price limit, or with only one of the two limits (#8518)."""

from __future__ import annotations

import json
from pathlib import Path

import _skillopt_plugin_eval as pe
import pytest
import skillopt
from plugin_eval_helpers import case, passing_runs, result


@pytest.fixture
def commands(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Stand in for the host: record each command, and report a pass that cost 1000 USD."""
    seen: list[list[str]] = []

    def host(command: list[str], cwd: Path, **_more: object) -> None:
        seen.append(command)
        body = result([case("t1", passing_runs(3))], cost=0.1) | {"costUsd": 1000.0}
        (Path(cwd) / pe.JSON_NAME).write_text(json.dumps(body), encoding="utf-8")

    monkeypatch.setattr(pe.subprocess, "run", host)
    return seen


def _pass(tmp_path: Path, ledger: Path, name: str, *extra: str) -> int:
    plugin, cases = tmp_path / "plugin", tmp_path / "cases"
    (plugin / ".claude-plugin").mkdir(parents=True, exist_ok=True)
    (plugin / ".claude-plugin" / "plugin.json").write_text("{}", encoding="utf-8")
    (cases / "t1").mkdir(parents=True, exist_ok=True)
    flags = {
        "--plugin-root": plugin,
        "--cases-dir": cases,
        "--work-dir": tmp_path / name,
        "--ledger": ledger,
        "--stage": "base",
        "--skill": "x",
        "--kind": "trust",
        "--judge-model": "j",
    }
    return skillopt.main(["run", *(str(x) for pair in flags.items() for x in pair), *extra])


def test_ledger_init_needs_no_ceiling(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.jsonl"
    assert skillopt.main(["ledger-init", "--ledger", str(ledger), "--stage", "a"]) == 0
    header = pe._read_lines(ledger)[0]
    assert header["ceiling_usd"] is None and header["stages"] == {"a": None}
    assert skillopt.main(["ledger-status", "--ledger", str(ledger)]) == 0


@pytest.mark.parametrize("stage", ["=5", "a=", "a=many", "a=-1", "a=nan"])
def test_ledger_init_refuses_a_bad_stage(tmp_path: Path, stage: str) -> None:
    argv = ["ledger-init", "--ledger", str(tmp_path / "l"), "--stage", stage]
    assert skillopt.main(argv) == 2


def test_no_limit_needs_no_projection_and_sends_no_host_cap(
    tmp_path: Path, commands: list[list[str]]
) -> None:
    ledger = tmp_path / "ledger.jsonl"
    pe.init_ledger(ledger, None, {"base": None})
    # The first pass costs 1000 USD at list price and does not stop the second.
    assert [_pass(tmp_path, ledger, name) for name in ("one", "two")] == [0, 0]
    assert len(commands) == 2 and all("--max-cost-usd" not in c for c in commands)
    state = pe.ledger_state(pe._read_lines(ledger))
    assert (state["total_usd"], state["overrun"]) == (2000.0, False)


@pytest.mark.parametrize(("ceiling", "stage_cap"), [(10.0, None), (None, 5.0)])
def test_either_limit_alone_still_binds(
    tmp_path: Path, commands: list[list[str]], ceiling: float | None, stage_cap: float | None
) -> None:
    ledger = tmp_path / "ledger.jsonl"
    pe.init_ledger(ledger, ceiling, {"base": stage_cap})
    assert _pass(tmp_path, ledger, "one") == 2  # a limit needs a projection
    assert _pass(tmp_path, ledger, "two", "--projected-usd", "50") == 3
    assert commands == [] and pe.ledger_state(pe._read_lines(ledger))["open_passes"] == []
    assert _pass(tmp_path, ledger, "three", "--projected-usd", "2") == 0
    assert commands[0][commands[0].index("--max-cost-usd") + 1] == "2.0000"
