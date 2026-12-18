"""Tests that two starts on one run folder cannot both pass with different protocols."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from evals.workflow_value import wv_freeze
from tests.evals.workflow_value_freeze_support import _protocol, _repo
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


REPS = 3


def test_a_start_that_loses_the_race_compares_with_the_record_of_the_winner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    out = tmp_path / "runs"
    real = wv_freeze._claim  # the module function, read before the patch
    other = {**json.loads(_protocol(repo).read_text(encoding="utf-8")), "reps": 3}

    def other_start_wins(record: Path, text: str) -> bool:
        record.parent.mkdir(parents=True, exist_ok=True)
        winner = {**json.loads(text), "protocol_sha256": "other"}
        verify(real(record, json.dumps(winner)))
        return real(record, text)

    monkeypatch.setattr(wv_freeze, "_claim", other_start_wins)
    found = wv_freeze.stamp(out, _protocol(repo), repo)
    verify_equal(len(found), 1)
    verify(found[0].startswith("protocol_sha256: the run folder holds attempts of another value"))
    verify(not (out / wv_freeze.INVOCATIONS).exists())
    verify(other["reps"] == REPS)


def test_a_start_that_loses_the_race_with_the_same_identity_logs_its_invocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    out = tmp_path / "runs"
    real = wv_freeze._claim

    def same_start_wins(record: Path, text: str) -> bool:
        record.parent.mkdir(parents=True, exist_ok=True)
        verify(real(record, text))
        return real(record, text)

    monkeypatch.setattr(wv_freeze, "_claim", same_start_wins)
    verify_equal(wv_freeze.stamp(out, _protocol(repo), repo), [])
    verify_equal(len((out / wv_freeze.INVOCATIONS).read_text(encoding="utf-8").splitlines()), 1)


def test_claim_creates_once_and_leaves_no_temp_file(tmp_path: Path) -> None:
    record = tmp_path / "experiment.json"
    verify(wv_freeze._claim(record, "first"))
    verify(not wv_freeze._claim(record, "second"))
    verify_equal(record.read_text(encoding="utf-8"), "first")
    verify_equal([path.name for path in tmp_path.iterdir()], ["experiment.json"])
