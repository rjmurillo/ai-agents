"""``pre_pr.py --jobs``: every worker adopts the caller's refresh-timeout results.

``base_refresh`` remembers each retried remote command of a run. In a serial run the
first refresh that times out twice is remembered, so each later gate that runs the same
command is BLOCKED at once. A worker starts empty, so without the caller's results it
would ask the remote again and could PASS where the serial run is BLOCKED.

Coverage:

- positive: the state holds the caller's timed-out result, and a worker that adopts it
  raises ``BaseRefreshTimeoutError`` without running the command.
- negative: an empty cache adds nothing, with or without the argument.
- edge: the state pickles, and it is a copy of the caller's results.

The remote command is replaced, so no test starts ``git``.
"""

from __future__ import annotations

import copy
import sys
from multiprocessing.reduction import ForkingPickler
from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import base_refresh
import checks_ci_parity
import checks_common
import pre_pr_jobs

_COMMAND = ("git", "fetch", "origin", "main")
_TIMED_OUT = (-1, "", "Command timed out after 45s")


@pytest.fixture(autouse=True)
def caller(monkeypatch: pytest.MonkeyPatch) -> None:
    """A caller whose resolver and warm-up answer, and whose refresh results are empty."""
    monkeypatch.setattr(checks_common, "resolve_branch_base_ref", lambda _root: "origin/main")
    monkeypatch.setattr(checks_ci_parity, "require_base_ref", lambda _root, _label: "origin/main")
    monkeypatch.setattr(checks_common, "fetch_lock", None)
    monkeypatch.setattr(base_refresh, "_retried", {})


def _warm_up_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the caller's warm-up run the remote command, which times out twice."""

    def require(_root: Path, _label: str) -> str:
        base_refresh.run_with_timeout_retry(
            lambda *_a, **_k: _TIMED_OUT, list(_COMMAND), "origin/main"
        )
        return "origin/main"

    monkeypatch.setattr(checks_ci_parity, "require_base_ref", require)


class TestWorkersShareTheCallersTimeouts:
    """A timeout the caller met is a timeout in each worker, as in the serial run."""

    @staticmethod
    def test_the_state_carries_the_results_of_the_caller(monkeypatch: pytest.MonkeyPatch) -> None:
        _warm_up_times_out(monkeypatch)

        _adopt, state = pre_pr_jobs.base_ref_worker_state(REPO_ROOT)

        expect_equal(state[4], ((_COMMAND, _TIMED_OUT),))
        expect_equal(copy.deepcopy(state), state)
        expect(bool(ForkingPickler.dumps(state)), "the pool can send the state to a worker")

    @staticmethod
    def test_a_worker_that_adopted_them_raises_without_asking_the_remote(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _warm_up_times_out(monkeypatch)
        adopt, state = pre_pr_jobs.base_ref_worker_state(REPO_ROOT)
        base_refresh.reset_refresh_timeouts()  # a worker starts empty
        asked: list[list[str]] = []

        def run(command: list[str], **_kwargs: float) -> tuple[int, str, str]:
            asked.append(command)
            return 0, "", ""

        adopt(*state)

        with pytest.raises(base_refresh.BaseRefreshTimeoutError):
            base_refresh.run_with_timeout_retry(run, list(_COMMAND), "origin/main")
        expect_equal(asked, [])

    @staticmethod
    def test_the_state_is_a_copy_of_the_results_of_the_caller() -> None:
        base_refresh._retried[_COMMAND] = _TIMED_OUT
        _adopt, state = pre_pr_jobs.base_ref_worker_state(REPO_ROOT)

        other = ("git", "ls-remote")
        base_refresh._retried[other] = (0, "", "")
        base_refresh._retried.pop(_COMMAND)

        expect_equal(state[4], ((_COMMAND, _TIMED_OUT),))

    @staticmethod
    def test_a_worker_holds_the_results_of_the_caller_and_no_other() -> None:
        other = ("git", "ls-remote")
        base_refresh._retried[other] = (0, "", "")

        pre_pr_jobs.adopt_base_ref_state(
            REPO_ROOT, {}, frozenset(), frozenset(), ((_COMMAND, _TIMED_OUT),)
        )

        expect_equal(base_refresh._retried, {_COMMAND: _TIMED_OUT})

    @staticmethod
    def test_a_caller_with_no_results_hands_over_none() -> None:
        _adopt, state = pre_pr_jobs.base_ref_worker_state(REPO_ROOT)

        expect_equal(state[4], ())

    @staticmethod
    @pytest.mark.parametrize("extra", [(), ((),)], ids=["no-argument", "empty-argument"])
    def test_an_empty_state_adds_nothing(extra: tuple[()] | tuple[tuple[()]]) -> None:
        pre_pr_jobs.adopt_base_ref_state(REPO_ROOT, {}, frozenset(), frozenset(), *extra)

        expect_equal(base_refresh._retried, {})
