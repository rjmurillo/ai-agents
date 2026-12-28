"""The runner tests do not run real gates (issue #7859)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from unittest.mock import patch

import pytest

from scripts.validation.pre_pr import main, run_all_validations
from tests.validation.pre_pr_main_helpers import sequence_with_passing_gates

_SEQUENCE = run_all_validations.__globals__["_SEQUENCE"]
_NEW_GATE = "A Gate Added Later"


def _defect(_repo_root: Any, _args: Any) -> bool:
    return False


@pytest.fixture
def new_gate_with_a_defect(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, ...]:
    """The live sequence plus a new gate that finds a defect in the tree."""
    sequence = (*_SEQUENCE, replace(_SEQUENCE[0], name=_NEW_GATE, run=_defect))
    monkeypatch.setattr("pre_pr_sequence._SEQUENCE", sequence)
    return sequence


def test_a_new_gate_with_a_defect_needs_no_helper_edit(
    new_gate_with_a_defect: tuple[Any, ...],
) -> None:
    stubs = sequence_with_passing_gates()
    assert [gate.name for gate in stubs] == [gate.name for gate in new_gate_with_a_defect]
    with patch("pre_pr_sequence._SEQUENCE", new=stubs):
        assert main([]) == 0


def test_a_stub_differs_from_its_gate_only_in_run() -> None:
    stubs = sequence_with_passing_gates()
    pairs = list(zip(stubs, _SEQUENCE, strict=True))
    assert [stub.name for stub, gate in pairs if stub.run is gate.run] == []
    assert [replace(stub, run=gate.run) for stub, gate in pairs] == list(_SEQUENCE)


@pytest.mark.parametrize("name", [_SEQUENCE[0].name, _SEQUENCE[-1].name])
def test_a_gate_that_fails_still_blocks_the_run(name: str) -> None:
    with patch("pre_pr_sequence._SEQUENCE", new=sequence_with_passing_gates(failing=name)):
        assert main([]) == 1
