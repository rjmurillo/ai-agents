"""Config guards of the host budget gate (ADR-131 Amendment 2026-12-14)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import skill_description_budget as budget  # noqa: E402

from tests.test_skill_description_budget import _ROOT_CLAUDE, _ROOT_COPILOT  # noqa: E402
from tests.test_skill_description_budget_host import (  # noqa: E402
    _ALPHA_LISTING,
    _gated_repo,
    _host,
)


def test_ceiling_above_the_host_budget_is_a_config_error(tmp_path, monkeypatch, capsys):
    """The measured-plus-1 ratchet shape cannot admit a listing over the budget."""
    path = _gated_repo(
        tmp_path,
        monkeypatch,
        [_host(_ALPHA_LISTING - 1)],
        {"max_listing_chars": _ALPHA_LISTING + 1},
    )

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_CONFIG
    err = capsys.readouterr().err
    assert f"'max_listing_chars' {_ALPHA_LISTING + 1}" in err
    assert f"above the copilot-cli budget of {_ALPHA_LISTING - 1} chars" in err


def test_ceiling_equal_to_the_host_budget_is_accepted(tmp_path, monkeypatch):
    path = _gated_repo(
        tmp_path, monkeypatch, [_host(_ALPHA_LISTING)], {"max_listing_chars": _ALPHA_LISTING}
    )

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_OK


def test_ratchet_under_the_host_budget_still_fails_the_run(tmp_path, monkeypatch, capsys):
    """The gate does not replace the tighter ratchet: both lines hold."""
    path = _gated_repo(
        tmp_path, monkeypatch, [_host(200)], {"max_listing_chars": _ALPHA_LISTING - 1}
    )

    code = budget.main(["--budget-file", str(path), "--output-format", "json"])
    (entry,) = json.loads(capsys.readouterr().out)
    assert code == budget.EXIT_OVER_BUDGET
    assert entry["within_listing_ceiling"] is False
    assert entry["host_budget_gate"]["passed"] is True


def test_disputed_budget_cannot_gate(tmp_path, monkeypatch, capsys):
    path = _gated_repo(tmp_path, monkeypatch, [_host(30000, state="DISPUTED")])

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_CONFIG
    assert "is DISPUTED: only a MEASURED or INFERRED budget may gate" in capsys.readouterr().err


def test_disputed_budget_without_gate_roots_still_reports(tmp_path, monkeypatch, capsys):
    hosts = [_host(_ALPHA_LISTING), _host(30000, state="DISPUTED", gate_roots=[])]
    path = _gated_repo(tmp_path, monkeypatch, hosts)

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_OK
    out = capsys.readouterr().out
    assert "fit [DISPUTED] copilot-cli 30000: 1 of 1 skills keep a full entry" in out
    assert out.count("host budget gate [") == 1


@pytest.mark.parametrize(
    "gate_roots",
    [_ROOT_COPILOT, [5], [None], [_ROOT_COPILOT, _ROOT_COPILOT], ["no/such/root"], [_ROOT_CLAUDE]],
)
def test_bad_gate_roots_is_a_config_error(tmp_path, monkeypatch, capsys, gate_roots):
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING, gate_roots=gate_roots)])

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_CONFIG
    assert "gate_roots" in capsys.readouterr().err


def test_root_gated_by_two_budgets_is_a_config_error(tmp_path, monkeypatch, capsys):
    hosts = [_host(_ALPHA_LISTING), _host(_ALPHA_LISTING + 50, state="MEASURED")]
    path = _gated_repo(tmp_path, monkeypatch, hosts)

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_CONFIG
    assert f"gates root {_ROOT_COPILOT!r} twice" in capsys.readouterr().err
