"""An unusable gateway URL stops a live runner as a configuration error (issue #7647).

A gateway that is down is an external failure and stays exit 3: see
`test_durable_routing_gateway.py`. No CLI and no hub starts here.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import pytest

from tests.eval._credential_test_support import reset_cache
from tests.eval._durable_live_test_support import cli as durable_cli
from tests.eval._gateway_test_support import GATEWAY_TOKEN, clear_claude_env, export_gateway
from tests.eval._routing_runner_test_support import cli as routing_cli
from tests.eval.test_durable_routing_gateway import _durable_run, _routing_run
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

check = sys.modules["eval_transport.gateway_check"]

_BAD_URL = "127.0.0.1:8319"


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_claude_env(monkeypatch)
    reset_cache()


def _expect_refused(printed: str) -> None:
    expect("ANTHROPIC_BASE_URL is not a usable URL" in printed, printed)
    expect(GATEWAY_TOKEN not in printed, "GATEWAY_TOKEN is in stderr")


def test_a_durable_run_refuses_an_unusable_url(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export_gateway(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", _BAD_URL)

    code, envs = _durable_run(monkeypatch, tmp_path)

    expect_equal(code, durable_cli.EXIT_CONFIG)
    expect_equal(envs, [])
    expect_equal(list(tmp_path.iterdir()), [])
    _expect_refused(capsys.readouterr().err)


def test_a_durable_plan_ignores_an_unusable_url(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    export_gateway(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", _BAD_URL)

    expect_equal(durable_cli.main([]), durable_cli.EXIT_OK)
    expect_equal(capsys.readouterr().err, "")


def test_a_routing_run_refuses_an_unusable_url(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export_gateway(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", _BAD_URL)
    out = tmp_path / "rows.jsonl"
    out.touch()

    rows = _routing_run(monkeypatch, out, ["codex", "claude"])

    expect_equal(rows, [routing_cli.EXIT_CONFIG])
    _expect_refused(capsys.readouterr().err)


def test_a_codex_run_ignores_the_claude_gateway_url(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    export_gateway(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", _BAD_URL)

    code, envs = _durable_run(monkeypatch, tmp_path / "durable", harness="codex")
    rows = _routing_run(monkeypatch, tmp_path / "rows.jsonl", ["codex"])

    expect(code != durable_cli.EXIT_CONFIG, "the codex run was refused")
    expect(bool(envs), "no codex child started")
    expect_equal(rows[0], routing_cli.EXIT_OK)


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"ANTHROPIC_BASE_URL": _BAD_URL},
        {"ANTHROPIC_BASE_URL": "http://127.0.0.1:8319", "ANTHROPIC_AUTH_TOKEN": GATEWAY_TOKEN},
    ],
)
def test_only_a_full_pair_with_a_bad_url_is_a_problem(env: dict[str, str]) -> None:
    expect_equal(check.base_url_problem(env), None)
    bad = {"ANTHROPIC_BASE_URL": _BAD_URL, "ANTHROPIC_AUTH_TOKEN": GATEWAY_TOKEN}
    expect(check.base_url_problem(bad) is not None, "the bad URL was accepted")
