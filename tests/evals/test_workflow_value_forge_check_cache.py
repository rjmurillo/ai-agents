"""Tests for what the forge check remembers, and for how it differs from the scored check.

One served call runs the check at most once per sha, even when the check times out and the
disk cache keeps nothing. A check that failed to start is cached only when the answer is
stable. The check that the agent sees is the raw command; the scorer runs `run_isolated`, which
also needs a pytest summary line. The last test pins that difference.
"""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING
from unittest import mock

from evals.workflow_value import wv_fixture_run
from evals.workflow_value.forge import check_runner, gh_stub, gh_stub_store
from evals.workflow_value.forge.check_runner import CheckResult
from tests.evals import workflow_value_gh_stub_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Json
    from tests.evals.workflow_value_gh_stub_support import Box

stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
TIMED_OUT = CheckResult(passed=False, log="check timed out after 1s", timed_out=True)
VIEW = ("pr", "view", "--json", "mergeStateStatus,statusCheckRollup")


def _command(box: Box, command: list[str]) -> str:
    """Set the check command and clear the cache of the head.

    Returns:
        The head sha.
    """
    path = box.root / "state" / "state.json"
    state = json.loads(path.read_text(encoding="utf-8"))
    state["ci_command"] = command
    path.write_text(json.dumps(state), encoding="utf-8")
    sha = box.git("rev-parse", "HEAD")
    for cached in (box.root / "state" / "ci").glob("*.json"):
        cached.unlink()
    return sha


def _cache(box: Box, sha: str) -> Path:
    return box.root / "state" / "ci" / f"{sha}.json"


class Counter:
    """A stand-in for `run_check` that counts its calls and gives one result."""

    def __init__(self, result: CheckResult) -> None:
        self.result, self.calls = result, 0

    def __call__(self, *_args: Json, **_kwargs: Json) -> CheckResult:
        self.calls += 1
        return self.result


# ------------------------------------------------------------ one call, one check per sha


def test_one_view_call_runs_a_hanging_check_once(box: Box) -> None:
    _command(box, ["python", "-c", "import time; time.sleep(30)"])
    counter = Counter(TIMED_OUT)
    with mock.patch.object(gh_stub_store, "run_check", counter):
        code, out, err = box.run(*VIEW)
    verify(code == 0, err)
    verify("UNSTABLE" in out, out)
    verify_equal(counter.calls, 1)


def test_one_checks_call_runs_a_hanging_check_once(box: Box) -> None:
    _command(box, ["python", "-c", "import time; time.sleep(30)"])
    counter = Counter(TIMED_OUT)
    with mock.patch.object(gh_stub_store, "run_check", counter):
        box.run("pr", "checks")
    verify_equal(counter.calls, 1)


def test_one_graphql_call_runs_a_hanging_check_once(box: Box) -> None:
    _command(box, ["python", "-c", "import time; time.sleep(30)"])
    counter = Counter(TIMED_OUT)
    query = (
        'query { repository(owner: "acme-labs", name: "mini") { pullRequest(number: 7) {'
        " mergeStateStatus commits(last: 1) { nodes { commit { statusCheckRollup { state } } } }"
        " } } }"
    )
    with mock.patch.object(gh_stub_store, "run_check", counter):
        box.graphql(query)
    verify_equal(counter.calls, 1)


def test_control_two_calls_run_a_hanging_check_twice(box: Box) -> None:
    """The disk keeps no timed-out check, so only the memo of one call limits the count."""
    sha = _command(box, ["python", "-c", "import time; time.sleep(30)"])
    counter = Counter(TIMED_OUT)
    with mock.patch.object(gh_stub_store, "run_check", counter):
        gh_stub.evaluate_ci(box.root, sha)
        gh_stub.evaluate_ci(box.root, sha)
    verify_equal(counter.calls, 2)
    verify(not _cache(box, sha).exists(), "a timeout left a cache file")


def test_the_next_call_after_a_timeout_runs_the_check_again(box: Box) -> None:
    _command(box, ["python", "-c", "import time; time.sleep(30)"])
    counter = Counter(TIMED_OUT)
    with mock.patch.object(gh_stub_store, "run_check", counter):
        box.run(*VIEW)
        box.run(*VIEW)
    verify_equal(counter.calls, 2)


# ------------------------------------------------------------ what the disk keeps


def test_an_export_that_fails_for_a_commit_that_exists_is_not_cached(box: Box) -> None:
    sha = _command(box, ["python", "-c", "print('ok')"])
    with mock.patch.object(gh_stub_store, "export_commit", return_value=False):
        result = gh_stub.evaluate_ci(box.root, sha)
    verify_equal(result["passed"], expected=False)
    verify_equal(result["log"], gh_stub_store.EXPORT_FAILED)
    verify(not _cache(box, sha).exists(), "a failed export left a cache file")
    again = gh_stub.evaluate_ci(box.root, sha)
    verify_equal(again["passed"], expected=True)
    verify(_cache(box, sha).exists())


def test_an_export_that_fails_while_git_cannot_answer_is_not_cached(box: Box) -> None:
    sha = _command(box, ["python", "-c", "print('ok')"])
    with (
        mock.patch.object(gh_stub_store, "export_commit", return_value=False),
        mock.patch.object(gh_stub_store, "commit_known", return_value=None),
    ):
        result = gh_stub.evaluate_ci(box.root, sha)
    verify_equal(result["log"], gh_stub_store.EXPORT_FAILED)
    verify(not _cache(box, sha).exists())


def test_an_unknown_commit_and_a_missing_command_are_cached(box: Box) -> None:
    unknown = "2" * 40
    _command(box, ["python", "-c", "print('ok')"])
    verify_equal(gh_stub.evaluate_ci(box.root, unknown)["log"], gh_stub_store.NO_COMMAND)
    verify(_cache(box, unknown).exists(), "an unknown commit was not cached")
    sha = _command(box, [])
    verify_equal(gh_stub.evaluate_ci(box.root, sha)["log"], gh_stub_store.NO_COMMAND)
    verify(_cache(box, sha).exists(), "a missing command was not cached")


def test_commit_known_tells_a_known_commit_from_an_unknown_one(box: Box) -> None:
    verify_equal(gh_stub_store.commit_known(box.root, box.git("rev-parse", "HEAD")), expected=True)
    verify_equal(gh_stub_store.commit_known(box.root, "3" * 40), expected=False)


def test_commit_known_gives_none_when_git_cannot_answer(box: Box) -> None:
    (box.root / "remote.git" / "HEAD").unlink()
    verify_equal(gh_stub_store.commit_known(box.root, "3" * 40), None)


# ------------------------------------------------------------ the served check and the score


def test_the_served_check_is_the_raw_command_and_the_scorer_needs_a_pass_line(
    box: Box, tmp_path: Path
) -> None:
    """A tree that ends pytest early with exit 0 is green to the agent and red to the scorer."""
    (box.work / "test_early_exit.py").write_text("import os\nos._exit(0)\n", encoding="utf-8")
    box.git("add", "test_early_exit.py")
    box.git("commit", "-q", "-m", "end the process during collection")
    box.git("push", "-q", "origin", support.HEAD_REF)
    command = ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    sha = _command(box, command)
    served = gh_stub.evaluate_ci(box.root, sha)
    verify_equal(served["passed"], expected=True)
    export = tmp_path / "export"
    export.mkdir()
    verify(gh_stub_store.export_commit(box.root, sha, export))
    scored = wv_fixture_run.run_isolated(export, command, sys.executable)
    verify_equal(scored.passed, expected=False)


def test_the_served_and_the_scored_check_share_one_time_limit() -> None:
    # Both modules import the name from `check_runner` and do not export it, so read it by name.
    verify_equal(vars(gh_stub_store)["CI_TIMEOUT"], check_runner.CI_TIMEOUT)
    verify_equal(vars(wv_fixture_run)["CI_TIMEOUT"], check_runner.CI_TIMEOUT)
