"""The time ship_pr.py gives a push must fit the pre-push hook.

`ship_pr.py` ships in a plugin and cannot read `lefthook.yml` or import
`scripts/validation`, so these tests bind the two sides. No test uses a measured
run time: hook time depends on the host and the diff. On a loaded 8-CPU host one
passing hook run took 538s (2026-12-31).

- A background push outlasts every timeout the pre-push hook declares, so a slow
  job hits its own limit first.
- A foreground push cannot promise that, because the host ends the call at 600s.
  There the tests only check that the CPU pressure waits leave most of the push
  time for hook work.
"""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from scripts.validation import git_hook_policy, pre_pr_headroom
from tests.require_support import require, require_equal
from tests.skills.ship.ship_helpers import publish

_LEFTHOOK = Path(__file__).resolve().parents[3] / "lefthook.yml"
_UNIT_SECONDS = {"s": 1, "m": 60}
_OLD_SEMGREP_WAIT = 420


def _seconds(job: dict) -> int:
    """The declared timeout of one job; a job without one has no upper bound."""
    match = re.fullmatch(r"(\d+)([sm])", str(job.get("timeout")))
    if match is None:
        pytest.fail(f"pre-push job {job.get('name')} declares no timeout in s or m")
    return int(match[1]) * _UNIT_SECONDS[match[2]]


def _longest(jobs: list[dict], *, parallel: bool) -> int:
    """The longest a job list can run when every job uses its whole timeout."""
    times = [
        _longest(job["group"]["jobs"], parallel=bool(job["group"].get("parallel")))
        if "group" in job
        else _seconds(job)
        for job in jobs
    ]
    return max(times) if parallel else sum(times)


def _hook_limit() -> int:
    hook = yaml.safe_load(_LEFTHOOK.read_text(encoding="utf-8"))["pre-push"]
    return _longest(hook["jobs"], parallel=bool(hook.get("parallel")))


@pytest.fixture
def push_timeout(owner, scripts, capsys, monkeypatch: pytest.MonkeyPatch):
    """Publish with the given flags and return the timeout the real push got."""
    common = scripts[0]
    _repo, body = owner
    real_git = common.git

    def run(*flags: str) -> float:
        timeouts: list[float] = []

        def git(args: list[str], **kwargs):
            if args[0] == "push":
                timeouts.append(kwargs["timeout"])
            return real_git(args, **kwargs)

        monkeypatch.setattr(common, "git", git)
        code, lines = publish(scripts, capsys, body, *flags)
        require(code == 0, str(lines))
        require_equal(len(timeouts), 1)
        return timeouts[0]

    return run


@pytest.fixture
def pressure_waits(monkeypatch: pytest.MonkeyPatch):
    """Both serial CPU pressure waits, as a workstation push runs them."""
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv(pre_pr_headroom.FAST_STAGE_RAN_ENV, "1")
    monkeypatch.setattr(pre_pr_headroom, "_in_container", lambda: False)

    def total() -> float:
        semgrep = git_hook_policy._semgrep_headroom_wait_seconds(
            git_hook_policy.SEMGREP_TIMEOUT_SECONDS
        )
        validation = pre_pr_headroom.wait_seconds()
        require(semgrep > 0 and validation > 0, "a pressure wait is off, so nothing was checked")
        return semgrep + validation

    return total


def test_a_background_push_outlasts_every_hook_timeout(push_timeout) -> None:
    timeout, limit = push_timeout("--background"), _hook_limit()
    assert timeout > limit, f"push gets {timeout:g}s; the hook may take {limit}s"


def test_a_background_push_leaves_the_create_reserve(push_timeout, scripts) -> None:
    timeout = push_timeout("--background")
    left = scripts[0].remaining_seconds() - timeout
    assert left >= scripts[3].PR_RESERVE_SECONDS, f"{left:g}s left for the PR create"


def test_slow_checks_shorten_a_background_push_and_keep_the_reserve(
    push_timeout, scripts, monkeypatch: pytest.MonkeyPatch
) -> None:
    common, pr = scripts[0], scripts[3]
    monkeypatch.setattr(common, "time", SimpleNamespace(monotonic=lambda: 1000.0))
    monkeypatch.setattr(common.run_budget, "deadline", 1000.0 + 50)  # 490 of 540s are spent
    timeout = push_timeout("--background")
    assert timeout == pr.BACKGROUND_PUSH_SECONDS + 50 - pr.PR_RESERVE_SECONDS


def test_a_foreground_push_still_ends_before_the_host_limit(push_timeout, scripts) -> None:
    common, pr = scripts[0], scripts[3]
    assert push_timeout() <= common.RUN_BUDGET_SECONDS - pr.PR_RESERVE_SECONDS


def test_the_pressure_waits_leave_most_of_a_foreground_push(push_timeout, pressure_waits) -> None:
    timeout, waits = push_timeout(), pressure_waits()
    assert waits < timeout / 2, f"the waits take {waits:g}s of a {timeout:g}s push"


def test_the_old_pair_does_not_fit(
    push_timeout, pressure_waits, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: with the old 420s wait, the two waits outlast a foreground push."""
    timeout = push_timeout()
    assert timeout < _hook_limit(), "the old limit already covered the hook timeouts"
    monkeypatch.setattr(git_hook_policy, "SEMGREP_HEADROOM_WAIT_SECONDS", _OLD_SEMGREP_WAIT)
    assert pressure_waits() > timeout, "the old 420s wait fits, so these tests prove nothing"


def test_a_job_without_a_timeout_fails_the_bound() -> None:
    with pytest.raises(pytest.fail.Exception, match="declares no timeout"):
        _longest([{"name": "unbounded"}], parallel=False)
