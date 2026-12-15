"""Fail-closed replays through the completion gate (v0.7.0 gap closure, workstream W7).

Each test hands ``run_completion_gate.main`` one verifier that failed in a
different way and reads the final verdict and exit code. ``subprocess.run`` is
the fake from ``session_refusal_helpers.py``, so no test reaches a host.

``REPLAYS`` holds what a user reads for each failure. Each replay test asserts
its observed result against its row, and ``test_every_replay_result_is_distinct``
asserts no two rows read the same.
"""

from __future__ import annotations

from typing import NamedTuple

import pytest

from tests.skills.github.session_refusal_helpers import (
    PASSING,
    REST_REFUSED,
    VERIFIER_EXTERNAL_ERROR,
    VERIFIER_REFUSED,
    Session,
    proc,
)


class Replay(NamedTuple):
    """The exit code, the verdict, the row status, and the reason text that names the cause."""

    code: int
    verdict: str
    status: str
    reason: str


REPLAYS = {
    "success": Replay(0, "pass", "passed", ""),
    "missing-verifier-report": Replay(1, "fail", "failed", "not a JSON object"),
    "killed-child": Replay(1, "fail", "failed", "command exited non-zero (-9)"),
    "unknown-verdict": Replay(3, "unknown", "unknown", "session refuses GitHub"),
    "unavailable-source": Replay(1, "fail", "failed", "command exited non-zero (3)"),
}


def seen(rc: int, result: dict, replay: Replay) -> Replay:
    """Give the gate result as a ``Replay``, equal to ``replay`` only when all four parts match."""
    row = result["criteria"][0]
    reason = replay.reason if replay.reason in row["reason"] else row["reason"]
    return Replay(rc, result["verdict"], row["status"], reason)


def test_answered_verifier_passes(run_gate):
    """The control: a verifier that answers and meets ``pass_when`` passes the gate."""
    rc, result = run_gate(Session({"a": PASSING}))
    assert seen(rc, result, REPLAYS["success"]) == REPLAYS["success"]
    assert (result["all_passed"], result["criteria"][0]["passed"]) == (True, True)


def test_verifier_that_prints_no_report_fails(run_gate):
    rc, result = run_gate(Session({"a": proc(stdout="")}))
    assert (
        seen(rc, result, REPLAYS["missing-verifier-report"]) == REPLAYS["missing-verifier-report"]
    )
    assert (result["all_passed"], result["criteria"][0]["passed"]) == (False, False)


@pytest.mark.parametrize("rest", [proc(stdout="{}"), REST_REFUSED], ids=["served", "refused"])
def test_killed_verifier_fails_and_never_reads_unknown(run_gate, rest):
    """A signal-killed verifier is a failed row, even when the session refuses GitHub.

    The refusal explains exits 2, 3, and 4 only, so a negative code stays failed.
    """
    rc, result = run_gate(Session({"a": proc(returncode=-9)}, rest=rest))
    assert seen(rc, result, REPLAYS["killed-child"]) == REPLAYS["killed-child"]
    assert (result["all_passed"], result["criteria"][0]["passed"]) == (False, False)
    assert result["unknown_criteria"] == []


def test_refused_session_reads_unknown_not_pass(run_gate):
    rc, result = run_gate(Session({"a": VERIFIER_REFUSED}, rest=REST_REFUSED))
    assert seen(rc, result, REPLAYS["unknown-verdict"]) == REPLAYS["unknown-verdict"]
    assert (result["all_passed"], result["criteria"][0]["passed"]) == (False, False)
    assert result["unknown_criteria"] == ["a"]
    assert "UNKNOWN: this session refuses GitHub" in run_gate.stderr


def test_unavailable_source_fails(run_gate):
    """A verifier that could not reach its source fails the gate when the session is served."""
    rc, result = run_gate(Session({"a": VERIFIER_EXTERNAL_ERROR}))
    assert seen(rc, result, REPLAYS["unavailable-source"]) == REPLAYS["unavailable-source"]
    assert (result["all_passed"], result["criteria"][0]["passed"]) == (False, False)


def test_one_unknown_row_never_outranks_a_failed_row(run_gate):
    """A definite failure beside an unknown row keeps the verdict at fail."""
    session = Session({"a": VERIFIER_REFUSED, "b": proc(returncode=-9)}, rest=REST_REFUSED)
    rc, result = run_gate(session)
    assert (rc, result["verdict"]) == (1, "fail")


def test_every_replay_result_is_distinct():
    assert len(set(REPLAYS.values())) == len(REPLAYS)
    reasons = [row.reason for row in REPLAYS.values()]
    assert len(set(reasons)) == len(reasons)
    assert [name for name, row in REPLAYS.items() if row.code == 0] == ["success"]
