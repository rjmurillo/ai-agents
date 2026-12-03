"""Tests for the started round the ledger hands back to record, review, and unavailable,
and for gate failing closed when it cannot log the round it starts (issue #7983 review).
"""

from __future__ import annotations

import json

import pytest
from _sol_loop_helpers import (
    _argv,
    _artifact_root,
    _gate,
    _log_dir,
    _record,
    _reply,
    mod,
)


def _break_started_round(tmp_path, value):
    """Set the started file's round to ``value``; ``...`` removes the field."""
    (path,) = _log_dir(tmp_path).glob("*-started*.json")
    record = json.loads(path.read_text(encoding="utf-8"))
    if value is ...:
        del record["round"]
    else:
        record["round"] = value
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


@pytest.mark.parametrize("command", ["record", "unavailable"])
@pytest.mark.parametrize(
    "bad_round",
    [..., "1", "../../evil", True, 0, -3],
    ids=["missing", "string", "path-like", "bool", "zero", "negative"],
)
def test_started_file_with_a_bad_round_never_reaches_the_log_name(
    tmp_path, critic_file, capsys, command, bad_round
):
    # Review finding on #7983: the round of a ledger file is untrusted data.
    _gate(tmp_path, critic_file)
    started = _break_started_round(tmp_path, bad_round)
    capsys.readouterr()

    if command == "record":
        code = _record(tmp_path, critic_file, _reply(tmp_path))
    else:
        code = mod.main(_argv("unavailable", tmp_path, critic_file, "--failure-class", "timeout"))
    capsys.readouterr()

    assert code in (mod.EXIT_OK, mod.EXIT_UNAVAILABLE)
    (new,) = [p for p in _log_dir(tmp_path).glob("*.json") if p != started]
    record = json.loads(new.read_text(encoding="utf-8"))
    # The fallback is the count of rounds used so far plus one, an int of at least 1.
    assert isinstance(record["round"], int) and not isinstance(record["round"], bool)
    assert record["round"] >= 1
    assert new.parent == _log_dir(tmp_path)
    assert f"-r{record['round']}-" in new.name
    assert ".." not in new.name and "/" not in new.name
    assert record["completes"] == started.name


def test_gate_prints_no_proceed_when_the_started_log_cannot_be_written(
    tmp_path, critic_file, capsys
):
    # The started log is what counts the round, so PROCEED without it lets a round run uncounted.
    _artifact_root(tmp_path).write_text("not a directory", encoding="utf-8")

    code = _gate(tmp_path, critic_file)
    captured = capsys.readouterr()

    assert code == mod.EXIT_CONFIG
    assert "PROCEED" not in captured.out
    assert "run log not written" in captured.err
