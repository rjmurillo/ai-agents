"""The plugin eval ledger with no price limit, or with only one of the two limits (#8518)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest
import skillopt
from plugin_eval_helpers import case, passing_runs, result, write_json

from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

HOST_FLAG = "--max-cost-usd"


@pytest.fixture
def commands(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Stand in for the host: record each command, and report a pass that cost 1000 USD.

    Returns:
        The commands the host got, oldest first.
    """
    seen: list[list[str]] = []

    def host(command: list[str], cwd: Path, **_: str | bool | float | dict[str, str]) -> None:
        seen.append(command)
        body = result([case("t1", passing_runs(3))], cost=0.1) | {"costUsd": 1000.0}
        write_json(cwd / command[command.index("--json") + 1], body)

    monkeypatch.setattr("subprocess.run", host)
    return seen


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    return tmp_path / "ledger.jsonl"


def _init(ledger: Path, *flags: str) -> int:
    return skillopt.main(["ledger-init", "--ledger", str(ledger), *flags])


def _pass(ledger: Path, name: str, *extra: str) -> int:
    plugin, cases = ledger.parent / "plugin", ledger.parent / "cases"
    (plugin / ".claude-plugin").mkdir(parents=True, exist_ok=True)
    (plugin / ".claude-plugin" / "plugin.json").write_text("{}", encoding="utf-8")
    (cases / "t1").mkdir(parents=True, exist_ok=True)
    flags = {
        "--plugin-root": plugin,
        "--cases-dir": cases,
        "--work-dir": ledger.parent / name,
        "--ledger": ledger,
        "--stage": "base",
        "--skill": "x",
        "--kind": "trust",
        "--judge-model": "j",
    }
    return skillopt.main(["run", *(str(x) for pair in flags.items() for x in pair), *extra])


def _lines(ledger: Path, kind: str) -> list[dict[str, float | str | None]]:
    lines = map(json.loads, ledger.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line["type"] == kind]


def test_ledger_init_needs_no_ceiling(ledger: Path) -> None:
    expect_equal(_init(ledger, "--stage", "a"), 0)
    header = _lines(ledger, "header")[0]
    expect_equal((header["ceiling_usd"], header["stages"]), (None, {"a": None}))
    expect_equal(skillopt.main(["ledger-status", "--ledger", str(ledger)]), 0)


@pytest.mark.parametrize("stage", ["=5", "a=", "a=many", "a=-1", "a=nan"])
def test_ledger_init_refuses_a_bad_stage(ledger: Path, stage: str) -> None:
    expect_equal(_init(ledger, "--stage", stage), 2)


@pytest.mark.parametrize("again", ["a", "a=9"])
def test_ledger_init_refuses_a_repeated_stage(ledger: Path, again: str) -> None:
    expect_equal(_init(ledger, "--stage", "a=5", "--stage", again), 2)
    expect(not ledger.exists(), "a refused header reached the ledger")


# The first pass has no history to project from, and that refuses only under a limit.
@pytest.mark.parametrize("projection", [(), ("--planned-runs", "3")])
def test_no_limit_needs_no_projection_and_sends_no_host_cap(
    ledger: Path, commands: list[list[str]], projection: tuple[str, ...]
) -> None:
    _init(ledger, "--stage", "base")
    # The first pass costs 1000 USD at list price and does not stop the second.
    expect_equal([_pass(ledger, name, *projection) for name in ("one", "two")], [0, 0])
    expect_equal([HOST_FLAG in command for command in commands], [False, False])
    settled = [(line["cost_usd"], line["overrun"]) for line in _lines(ledger, "settle")]
    expect_equal(settled, [(1000.0, False)] * 2)


@pytest.mark.parametrize(
    ("limits", "balance"),
    [
        (("--ceiling-usd", "10", "--stage", "base"), "remaining total balance 10.00"),
        (("--stage", "base=5"), "remaining stage 'base' balance 5.00"),
    ],
)
def test_either_limit_alone_still_binds(
    ledger: Path,
    commands: list[list[str]],
    limits: tuple[str, ...],
    balance: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _init(ledger, *limits)
    expect_equal([_pass(ledger, "one"), _pass(ledger, "two", "--planned-runs", "3")], [2, 2])
    expect_equal(_pass(ledger, "three", "--projected-usd", "50"), 3)
    expect(balance in capsys.readouterr().err, f"no {balance!r} in the refusal")
    expect_equal((commands, _lines(ledger, "reserve")), ([], []))
    expect_equal(_pass(ledger, "four", "--projected-usd", "2"), 0)
    expect_equal(commands[0][commands[0].index(HOST_FLAG) + 1], "2.0000")
