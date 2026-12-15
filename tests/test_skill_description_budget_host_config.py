"""Config guards of the host budget gate (ADR-131 Amendment 2026-12-14)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import skill_description_budget as budget

from tests.test_skill_description_budget import _ROOT_CLAUDE, _ROOT_COPILOT
from tests.test_skill_description_budget_host import (
    _ALPHA_LISTING,
    _expect_equal,
    _expect_false,
    _expect_in,
    _expect_output,
    _expect_true,
    _gated_repo,
    _host,
    _run_gate,
)


def test_ceiling_above_the_host_budget_is_a_config_error(tmp_path, monkeypatch, capsys):
    """The measured-plus-1 ratchet shape cannot admit a listing over the budget."""
    path = _gated_repo(
        tmp_path,
        monkeypatch,
        [_host(_ALPHA_LISTING - 1)],
        {"max_listing_chars": _ALPHA_LISTING + 1},
    )

    code, _, err = _run_gate(capsys, path)
    needles = [
        f"'max_listing_chars' {_ALPHA_LISTING + 1}",
        f"above the copilot-cli budget of {_ALPHA_LISTING - 1} chars",
    ]
    _expect_output(code, err, budget.EXIT_CONFIG, needles=needles)


def test_ceiling_equal_to_the_host_budget_is_accepted(tmp_path, monkeypatch):
    path = _gated_repo(
        tmp_path, monkeypatch, [_host(_ALPHA_LISTING)], {"max_listing_chars": _ALPHA_LISTING}
    )

    _expect_equal(budget.main(["--budget-file", str(path)]), budget.EXIT_OK, "exit code")


def test_ratchet_under_the_host_budget_still_fails_the_run(tmp_path, monkeypatch, capsys):
    """The gate does not replace the tighter ratchet: both lines hold."""
    path = _gated_repo(
        tmp_path, monkeypatch, [_host(200)], {"max_listing_chars": _ALPHA_LISTING - 1}
    )

    code, out, _ = _run_gate(capsys, path, "--output-format", "json")
    (entry,) = json.loads(out)
    gate = entry["host_budget_gate"]
    _expect_equal(code, budget.EXIT_OVER_BUDGET, "exit code")
    _expect_false(entry["within_listing_ceiling"], "within_listing_ceiling")
    _expect_true(gate["passed"], "host gate passed")


def test_disputed_budget_cannot_gate(tmp_path, monkeypatch, capsys):
    path = _gated_repo(tmp_path, monkeypatch, [_host(30000, state="DISPUTED")])

    code, _, err = _run_gate(capsys, path)
    needle = "is DISPUTED: only a MEASURED or INFERRED budget may gate"
    _expect_output(code, err, budget.EXIT_CONFIG, needles=[needle])


def test_disputed_budget_without_gate_roots_still_reports(tmp_path, monkeypatch, capsys):
    hosts = [_host(_ALPHA_LISTING), _host(30000, state="DISPUTED", gate_roots=[])]
    path = _gated_repo(tmp_path, monkeypatch, hosts)

    code, out, _ = _run_gate(capsys, path)
    needle = "fit [DISPUTED] copilot-cli 30000: 1 of 1 skills keep a full entry"
    _expect_output(code, out, budget.EXIT_OK, needles=[needle])
    _expect_equal(out.count("host budget gate ["), 1, "gate lines printed")


@pytest.mark.parametrize(
    "gate_roots",
    [_ROOT_COPILOT, [5], [None], [_ROOT_COPILOT, _ROOT_COPILOT], ["no/such/root"], [_ROOT_CLAUDE]],
)
def test_bad_gate_roots_is_a_config_error(tmp_path, monkeypatch, capsys, gate_roots):
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING, gate_roots=gate_roots)])

    code, _, err = _run_gate(capsys, path)
    _expect_equal(code, budget.EXIT_CONFIG, "exit code")
    _expect_in(err, "gate_roots")


def test_root_gated_by_two_budgets_is_a_config_error(tmp_path, monkeypatch, capsys):
    hosts = [_host(_ALPHA_LISTING), _host(_ALPHA_LISTING + 50, state="MEASURED")]
    path = _gated_repo(tmp_path, monkeypatch, hosts)

    code, _, err = _run_gate(capsys, path)
    _expect_output(code, err, budget.EXIT_CONFIG, needles=[f"gates root {_ROOT_COPILOT!r} twice"])
