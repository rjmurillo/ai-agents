"""Served-model provenance on agent evidence (ADR-057 Amendment 2026-12-02 item 6).

The receipt attests which model served the runs. These tests reuse the throwaway repository of
``test_agent_rewrite_gate.py`` and its helpers.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

import pytest

from tests.validation.skill_rewrite_helpers import commit
from tests.validation.test_agent_rewrite_gate import (
    EDITED,
    Json,
    _agg,
    _edit_agent,
    _receipt,
    _run,
    _surface_of,
    _write_pass,
)
from tests.validation.test_agent_rewrite_gate import repo as agent_repo

if TYPE_CHECKING:
    from pathlib import Path

repo = agent_repo
agent_receipt = importlib.import_module("_skillopt_agent_receipt")
passes_mod = importlib.import_module("skill_rewrite_passes")


def _same(got: Json, want: Json) -> None:
    if got != want:
        pytest.fail(f"got {got!r}, want {want!r}")


@pytest.mark.parametrize(
    ("model", "verified", "aggregate", "valid"),
    [
        ("model-a", True, {}, True),
        ("model-a", False, {"pinned_model": "model-a"}, True),
        ("model-a", False, {"pinned_model": "model-b"}, False),
        ("model-a", False, {}, False),
        ("model-a", False, {"pinned_model": None}, False),
        (None, True, {}, False),
        ("", True, {}, False),
        ("  ", True, {}, False),
        (42, True, {}, False),
    ],
)
def test_agent_model_provenance(
    model: Json, aggregate: dict, *, verified: bool, valid: bool
) -> None:
    receipt = {"served_model": model, "served_model_verified": verified}
    findings = agent_receipt.model_findings(receipt, aggregate)
    if (not findings) is not valid:
        pytest.fail(f"findings {findings} for a receipt expected valid={valid}")


@pytest.mark.parametrize("verified", [True, False])
def test_agent_model_verification_comparability(*, verified: bool) -> None:
    receipt = {
        "served_model": "model-a",
        "served_model_verified": verified,
        "judge_model": "judge-a",
        "claude_version": "1",
        "ablation": "none",
    }
    base = passes_mod.Pass("baseline", receipt, {"startedAt": "2026-01-01T00:00:00Z"})
    candidate = passes_mod.Pass("candidate", dict(receipt), {"startedAt": "2026-01-01T00:01:00Z"})
    _same(passes_mod.comparable_findings(base, candidate, agent=True), [])
    candidate.receipt["served_model_verified"] = not verified
    _same(
        passes_mod.comparable_findings(base, candidate, agent=True),
        ["baseline and deciding pass differ in served_model_verified"],
    )
    _same(passes_mod.comparable_findings(base, candidate, agent=False), [])
    candidate.receipt.update(served_model="model-b", served_model_verified=verified)
    _same(
        passes_mod.comparable_findings(base, candidate, agent=True),
        ["baseline and deciding pass differ in served_model: 'model-a' vs 'model-b'"],
    )


@pytest.mark.parametrize(
    ("pin", "verified", "expected"),
    [
        ("model-a", False, (0, "unverified pinned-model fallback comparison")),
        (None, False, (1, "unverified served_model must equal aggregate pinned_model")),
        ("model-b", False, (1, "unverified served_model must equal aggregate pinned_model")),
        ("model-a", "false", (1, "served_model_verified must be a boolean")),
    ],
)
def test_agent_fallback_receipt_gate(
    repo: Path,
    capsys: pytest.CaptureFixture[str],
    pin: Json,
    verified: Json,
    expected: tuple[int, str],
) -> None:
    _edit_agent(repo, EDITED)
    for stamp, kind, text in [(0, "baseline", "qa agent\n"), (1, "candidate", EDITED)]:
        agg = _agg(stamp)
        if pin is not None:
            agg["pinned_model"] = pin
        receipt = _receipt(repo, agg, kind, _surface_of(text))
        receipt.update(served_model="model-a", served_model_verified=verified)
        _write_pass(repo, f"pass-{stamp}", agg, receipt)
    commit(repo, "synthetic provenance evidence")
    code, out = _run(repo, capsys)
    expected_code, message = expected
    if code != expected_code:
        pytest.fail(f"exit {code}, expected {expected_code}\n{out}")
    if message not in out:
        pytest.fail(f"{message!r} missing from\n{out}")


def test_the_fallback_label_prints_when_the_gate_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _edit_agent(repo, EDITED)
    for stamp, kind, text in [(0, "baseline", "qa agent\n"), (1, "candidate", EDITED)]:
        agg = _agg(stamp, runs=1 if stamp else 3)
        agg["pinned_model"] = "model-a"
        receipt = _receipt(repo, agg, kind, _surface_of(text))
        receipt.update(served_model="model-a", served_model_verified=False)
        _write_pass(repo, f"pass-{stamp}", agg, receipt)
    commit(repo, "synthetic failing provenance evidence")
    code, out = _run(repo, capsys)
    label = "unverified pinned-model fallback comparison"
    if code == 0 or label not in out:
        pytest.fail(f"exit {code}; the label must print on a failing run:\n{out}")
