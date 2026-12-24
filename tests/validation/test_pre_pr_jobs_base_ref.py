"""``pre_pr.py --jobs``: every worker adopts the base ref the caller resolved.

A worker starts with an empty base-ref cache, so each one would repeat the
``gh pr view`` query and print the ``[base-ref] selected`` note again. The
caller resolves once, and ``pre_pr_jobs.base_ref_worker_state`` hands each
worker the answer, the failures already logged, and the notes already printed.

Coverage:

- positive: the caller's cache, its logged failures, and its printed notes are
  adopted by a worker that started empty; the resolver runs once and its note
  prints once.
- negative: a failed query that the caller logged is not logged again by a worker.
- edge: the state is a copy, and so is what ``checks_common.base_ref_state`` and
  ``pre_pr_console.noted`` hand out; a worker can import the adopting function by name.

The caller also fetches the base ref once before the pool opens:

- positive: one call of the function the first fetching gate calls, for this
  checkout, after the resolver and before the state is returned.
- negative: a failed or timed-out fetch prints a note without remote details; the gates still run.
- edge: an error that is not a base-ref failure is noted, and the workers still get the state.

The resolver and the fetch are replaced, so no test starts ``gh`` or ``git``.
"""

from __future__ import annotations

import importlib
import sys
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
import pre_pr_console
import pre_pr_jobs

# The cache key and the note the fake resolver leaves behind.
_Resolved = tuple[tuple[str, ...], str]


@pytest.fixture(autouse=True)
def fetches(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Path, str]]:
    """Replace the fetch; return the calls it received.

    Returns:
        The list of fetch requests made during the test.
    """
    calls: list[tuple[Path, str]] = []

    def require(repo_root: Path, label: str) -> str:
        calls.append((repo_root, label))
        return "origin/main"

    monkeypatch.setattr(checks_ci_parity, "require_base_ref", require)
    # A worker sets the fetch lock when it adopts; put it back after the test.
    monkeypatch.setattr(checks_common, "fetch_lock", None)
    monkeypatch.setattr(base_refresh, "_retried", {})  # the state holds a copy of it
    return calls


class TestWorkersShareOneBaseRefAnswer:
    """One ``gh pr view`` query and one base-ref note per run, not one per worker."""

    @pytest.fixture
    @staticmethod
    def resolved(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Resolved:
        """An empty process whose resolver answers ``origin/main`` and prints one note.

        Returns:
            The key and message recorded by the fake resolver.
        """
        key = (str(tmp_path), "feature", "abc123")
        note = "[base-ref] selected origin/main: open PR base branch"

        def resolve(_root: Path) -> str:
            checks_common.adopt_base_ref_state({key: "origin/main"}, ())
            pre_pr_console.note_once(note)
            return "origin/main"

        monkeypatch.setattr(checks_common, "_gh_pr_base_cache", {})
        monkeypatch.setattr(checks_common, "_gh_pr_base_logged_failures", set())
        monkeypatch.setattr(pre_pr_console, "_noted", set())
        monkeypatch.setattr(checks_common, "resolve_branch_base_ref", resolve)
        return key, note

    @staticmethod
    def test_the_caller_state_is_adopted_by_a_worker(
        resolved: _Resolved, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        key, note = resolved

        adopt, state = pre_pr_jobs.base_ref_worker_state(tmp_path)
        expect_equal(state, (tmp_path, {key: "origin/main"}, frozenset(), frozenset({note}), ()))

        # A worker starts empty, adopts, and then answers without a query or a note.
        monkeypatch.setattr(checks_common, "_gh_pr_base_cache", {})
        monkeypatch.setattr(pre_pr_console, "_noted", set())
        adopt(*state)

        expect_equal(checks_common.base_ref_state()[0], {key: "origin/main"})
        expect_equal(pre_pr_console.noted(), {note})

    @staticmethod
    def test_a_failure_the_caller_logged_is_not_logged_again_by_a_worker(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        key = (str(tmp_path), "feature", "abc123")

        def fails(_root: Path) -> None:
            # What ``_resolve_gh_pr_base`` leaves behind when ``gh`` has no answer.
            checks_common.adopt_base_ref_state({}, {key})

        monkeypatch.setattr(checks_common, "_gh_pr_base_cache", {})
        monkeypatch.setattr(checks_common, "_gh_pr_base_logged_failures", set())
        monkeypatch.setattr(pre_pr_console, "_noted", set())
        monkeypatch.setattr(checks_common, "resolve_branch_base_ref", fails)

        adopt, state = pre_pr_jobs.base_ref_worker_state(tmp_path)
        monkeypatch.setattr(checks_common, "_gh_pr_base_logged_failures", set())
        adopt(*state)

        expect_equal(checks_common.base_ref_state()[1], {key})

    @staticmethod
    def test_the_caller_resolves_once_and_prints_the_note_once(
        resolved: _Resolved,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _key, note = resolved

        pre_pr_jobs.base_ref_worker_state(tmp_path)

        expect_equal(capsys.readouterr().err.count(note), 1)

    @staticmethod
    def test_a_worker_can_import_the_adopter_by_name(resolved: _Resolved, tmp_path: Path) -> None:
        # A spawned worker receives the function as a module and a name.
        adopt, state = pre_pr_jobs.base_ref_worker_state(tmp_path)

        expect_equal(state[1], {resolved[0]: "origin/main"})
        module = importlib.import_module(adopt.__module__)

        expect(
            getattr(module, adopt.__qualname__) is adopt,
            "getattr(module, adopt.__qualname__) is adopt",
        )

    @staticmethod
    def test_the_state_is_a_copy(resolved: _Resolved, tmp_path: Path) -> None:
        key, _note = resolved

        _adopt, (_root, cache, *_rest) = pre_pr_jobs.base_ref_worker_state(tmp_path)
        cache["x", "y", "z"] = None

        expect_equal(checks_common.base_ref_state()[0], {key: "origin/main"})

    @staticmethod
    def test_the_modules_hand_out_copies_of_their_state(monkeypatch: pytest.MonkeyPatch) -> None:
        key = ("root", "feature", "abc123")
        monkeypatch.setattr(checks_common, "_gh_pr_base_cache", {key: "origin/main"})
        monkeypatch.setattr(checks_common, "_gh_pr_base_logged_failures", {key})
        notes = {"a note"}
        monkeypatch.setattr(pre_pr_console, "_noted", notes)

        answers, logged = checks_common.base_ref_state()
        answers.clear()
        logged.clear()

        expect_equal(checks_common.base_ref_state()[0], {key: "origin/main"})
        expect_equal(checks_common.base_ref_state()[1], {key})
        expect_equal(pre_pr_console.noted(), {"a note"})
        snapshot = pre_pr_console.noted()
        notes.clear()
        expect_equal(snapshot, {"a note"})


class TestTheCallerFetchesBeforeTheWorkers:
    """One at a time, the first fetch ends before the next gate reads the ref."""

    @staticmethod
    def test_the_caller_fetches_once_after_it_resolves(
        fetches: list[tuple[Path, str]],
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        order: list[str] = []

        def resolve(_root: Path) -> None:
            order.append("resolve")

        def require(root: Path, label: str) -> str:
            expect_equal(order, ["resolve"])
            fetches.append((root, label))
            return "origin/main"

        monkeypatch.setattr(checks_common, "resolve_branch_base_ref", resolve)
        monkeypatch.setattr(checks_ci_parity, "require_base_ref", require)

        pre_pr_jobs.base_ref_worker_state(tmp_path)

        expect_equal(order, ["resolve"])
        expect_equal(fetches, [(tmp_path, "The gate workers")])

    @pytest.fixture(autouse=True)
    @staticmethod
    def no_resolver(monkeypatch: pytest.MonkeyPatch) -> None:
        """An empty process whose resolver has no answer and prints nothing."""
        monkeypatch.setattr(checks_common, "_gh_pr_base_cache", {})
        monkeypatch.setattr(checks_common, "_gh_pr_base_logged_failures", set())
        monkeypatch.setattr(pre_pr_console, "_noted", set())
        monkeypatch.setattr(checks_common, "resolve_branch_base_ref", lambda _root: None)

    @staticmethod
    def test_a_failed_fetch_preserves_worker_state_and_reports_no_remote_detail(
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        def unavailable(_root: Path, label: str) -> str:
            message = f"{label} could not refresh origin/main"
            raise checks_ci_parity.BaseRefUnavailable(message)

        monkeypatch.setattr(checks_ci_parity, "require_base_ref", unavailable)

        adopt, state = pre_pr_jobs.base_ref_worker_state(tmp_path)

        expect(
            adopt is pre_pr_jobs.adopt_base_ref_state, "adopt is pre_pr_jobs.adopt_base_ref_state"
        )
        expect_equal(state, (tmp_path, {}, frozenset(), frozenset(), ()))
        captured = capsys.readouterr()
        expect_equal(captured.out, "")
        expect_equal(
            captured.err,
            "NOTE: initial base refresh failed (PRE_PR_POOL_DEBUG=1 shows the cause). "
            "Gates still run.\n",
        )

    @staticmethod
    def test_a_refresh_timeout_preserves_worker_state_and_the_fetch_lock(
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        timeout = base_refresh.BaseRefreshTimeoutError("origin/main", "git fetch timed out")

        def slow(_root: Path, _label: str) -> str:
            raise timeout

        monkeypatch.setattr(checks_ci_parity, "require_base_ref", slow)

        adopt, state = pre_pr_jobs.base_ref_worker_state(tmp_path)

        expect(
            adopt is pre_pr_jobs.adopt_base_ref_state, "adopt is pre_pr_jobs.adopt_base_ref_state"
        )
        expect_equal(state, (tmp_path, {}, frozenset(), frozenset(), ()))
        expect(
            "initial base refresh failed" in capsys.readouterr().err,
            '"initial base refresh failed" in capsys.readouterr().err',
        )
        adopt(*state)
        expect(checks_common.fetch_lock is not None, "a worker with this state sets the fetch lock")

    @staticmethod
    def test_an_error_that_is_not_a_base_ref_failure_is_noted_and_the_state_is_returned(
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        def broken(_root: Path, _label: str) -> str:
            message = "not a base-ref failure"
            raise RuntimeError(message)

        monkeypatch.setattr(checks_ci_parity, "require_base_ref", broken)

        adopt, state = pre_pr_jobs.base_ref_worker_state(tmp_path)

        # With no state a worker would set no fetch runner.
        expect(
            adopt is pre_pr_jobs.adopt_base_ref_state, "adopt is pre_pr_jobs.adopt_base_ref_state"
        )
        expect_equal(state, (tmp_path, {}, frozenset(), frozenset(), ()))
        expect(
            "(RuntimeError: not a base-ref failure)" in capsys.readouterr().err,
            '"(RuntimeError: not a base-ref failure)" in capsys.readouterr().err',
        )
