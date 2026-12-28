"""The runner tests do not run real gates (issue #7859)."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from scripts.validation.pre_pr import main, run_all_validations
from tests.lib.expectations import expect_equal
from tests.validation.pre_pr_main_helpers import sequence_with_passing_gates

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

    from scripts.validation.pre_pr_sequence import _Gate

_SEQUENCE = run_all_validations.__globals__["_SEQUENCE"]
_NEW_GATE = "A Gate Added Later"


def _defect(_repo_root: Path, _args: argparse.Namespace) -> bool:
    return False


@pytest.fixture
def new_gate_with_a_defect(monkeypatch: pytest.MonkeyPatch) -> tuple[_Gate, ...]:
    """The live sequence plus a new gate that finds a defect in the tree.

    Returns:
        The patched sequence.
    """
    sequence = (*_SEQUENCE, replace(_SEQUENCE[0], name=_NEW_GATE, run=_defect))
    monkeypatch.setattr("pre_pr_sequence._SEQUENCE", sequence)
    return sequence


def test_a_new_gate_with_a_defect_needs_no_helper_edit(
    new_gate_with_a_defect: tuple[_Gate, ...],
) -> None:
    stubs = sequence_with_passing_gates()
    expect_equal([gate.name for gate in stubs], [gate.name for gate in new_gate_with_a_defect])
    with patch("pre_pr_sequence._SEQUENCE", new=stubs):
        expect_equal(main([]), 0)


def test_a_stub_differs_from_its_gate_only_in_run() -> None:
    stubs = sequence_with_passing_gates()
    pairs = list(zip(stubs, _SEQUENCE, strict=True))
    expect_equal([stub.name for stub, gate in pairs if stub.run is gate.run], [])
    expect_equal([replace(stub, run=gate.run) for stub, gate in pairs], list(_SEQUENCE))


@pytest.mark.parametrize("name", [_SEQUENCE[0].name, _SEQUENCE[-1].name])
def test_a_gate_that_fails_still_blocks_the_run(name: str) -> None:
    with patch("pre_pr_sequence._SEQUENCE", new=sequence_with_passing_gates(failing=name)):
        expect_equal(main([]), 1)
