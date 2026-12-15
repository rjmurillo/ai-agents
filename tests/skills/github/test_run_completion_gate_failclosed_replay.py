"""Fail-closed replays through the completion gate (v0.7.0 gap closure, workstream W7).

Each test hands ``run_completion_gate.main`` one verifier that failed in a
different way and reads the final verdict and exit code. ``subprocess.run`` is
the fake from ``session_refusal_helpers.py``, so no test reaches a host.

``REPLAYS`` holds what a user reads for each failure. Each replay test compares
its observed result with its row, and ``test_every_replay_result_is_distinct``
checks that no two rows read the same.
"""

from __future__ import annotations

from typing import NamedTuple

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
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
BLOCKED = {"all_passed": False, "row_passed": False}


def seen(rc: int, result: dict, replay: Replay) -> Replay:
    """Give the gate result as a ``Replay``.

    Returns:
        A row equal to ``replay`` only when the exit code, verdict, status, and reason match.
    """
    row = result["criteria"][0]
    # An empty expected reason matches only an empty reason, so the control cannot hide one.
    named = bool(replay.reason) and replay.reason in row["reason"]
    reason = replay.reason if named else row["reason"]
    return Replay(rc, result["verdict"], row["status"], reason)


def passed(result: dict) -> dict[str, bool]:
    """Give the two pass flags of a gate result.

    Returns:
        The gate-level flag and the flag of the first criterion row.
    """
    return {"all_passed": result["all_passed"], "row_passed": result["criteria"][0]["passed"]}


def test_answered_verifier_passes(run_gate):
    """The control: a verifier that answers and meets ``pass_when`` passes the gate."""
    rc, result = run_gate(Session({"a": PASSING}))
    verify_equal(seen(rc, result, REPLAYS["success"]), REPLAYS["success"])
    verify_equal(passed(result), {"all_passed": True, "row_passed": True})


def test_verifier_that_prints_no_report_fails(run_gate):
    rc, result = run_gate(Session({"a": proc(stdout="")}))
    row = REPLAYS["missing-verifier-report"]
    verify_equal(seen(rc, result, row), row)
    verify_equal(passed(result), BLOCKED)


@pytest.mark.parametrize("rest", [proc(stdout="{}"), REST_REFUSED], ids=["served", "refused"])
def test_killed_verifier_fails_and_never_reads_unknown(run_gate, rest):
    """A signal-killed verifier is a failed row, even when the session refuses GitHub.

    The refusal explains exits 2, 3, and 4 only, so a negative code stays failed.
    """
    rc, result = run_gate(Session({"a": proc(returncode=-9)}, rest=rest))
    verify_equal(seen(rc, result, REPLAYS["killed-child"]), REPLAYS["killed-child"])
    verify_equal(passed(result), BLOCKED)
    verify_equal(result["unknown_criteria"], [])


def test_refused_session_reads_unknown_not_pass(run_gate):
    rc, result = run_gate(Session({"a": VERIFIER_REFUSED}, rest=REST_REFUSED))
    verify_equal(seen(rc, result, REPLAYS["unknown-verdict"]), REPLAYS["unknown-verdict"])
    verify_equal(passed(result), BLOCKED)
    verify_equal(result["unknown_criteria"], ["a"])
    verify("UNKNOWN: this session refuses GitHub" in run_gate.stderr, run_gate.stderr)


def test_unavailable_source_fails(run_gate):
    """A verifier that could not reach its source fails the gate when the session is served."""
    rc, result = run_gate(Session({"a": VERIFIER_EXTERNAL_ERROR}))
    verify_equal(seen(rc, result, REPLAYS["unavailable-source"]), REPLAYS["unavailable-source"])
    verify_equal(passed(result), BLOCKED)


def test_one_unknown_row_never_outranks_a_failed_row(run_gate):
    """A definite failure beside an unknown row keeps the verdict at fail."""
    session = Session({"a": VERIFIER_REFUSED, "b": proc(returncode=-9)}, rest=REST_REFUSED)
    rc, result = run_gate(session)
    verify_equal((rc, result["verdict"]), (1, "fail"))


def test_every_replay_result_is_distinct():
    verify_equal(len(set(REPLAYS.values())), len(REPLAYS))
    reasons = [row.reason for row in REPLAYS.values()]
    verify_equal(len(set(reasons)), len(reasons))
    verify_equal([name for name, row in REPLAYS.items() if row.code == 0], ["success"])
