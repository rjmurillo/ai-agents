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

from types import SimpleNamespace

import pytest

from scripts.ci.lefthook_budget_model import declared_budget, flatten, load_config
from scripts.validation import git_hook_policy, pre_pr_headroom
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.skills.ship.conftest import git
from tests.skills.ship.ship_helpers import publish

_OLD_SEMGREP_WAIT = 420


def _hook_limit() -> float:
    return declared_budget(load_config(), "pre-push")[0]


@pytest.fixture
def push_timeout(owner, scripts, capsys, monkeypatch: pytest.MonkeyPatch):
    """Publish with the given flags and record the timeout the real push got.

    Returns:
        A function that takes publish flags and gives the push timeout in seconds.
    """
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
        verify(code == 0, str(lines))
        verify_equal(len(timeouts), 1)
        return timeouts[0]

    return run


@pytest.fixture
def pressure_waits(monkeypatch: pytest.MonkeyPatch):
    """Both serial CPU pressure waits, as a workstation push runs them.

    Returns:
        A function that gives the two waits in seconds, added together.
    """
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv(pre_pr_headroom.FAST_STAGE_RAN_ENV, "1")
    monkeypatch.setattr(pre_pr_headroom, "_in_container", lambda: False)

    def total() -> float:
        semgrep = git_hook_policy.SEMGREP_HEADROOM_WAIT_SECONDS
        validation = pre_pr_headroom.wait_seconds()
        verify(semgrep > 0 and validation > 0, "a pressure wait is off, so nothing was checked")
        return semgrep + validation

    return total


def test_a_background_push_outlasts_every_hook_timeout(push_timeout) -> None:
    timeout, limit = push_timeout("--background"), _hook_limit()
    verify(timeout > limit, f"push gets {timeout:g}s; the hook may take {limit}s")


def test_slow_checks_shorten_a_background_push_and_keep_the_reserve(
    push_timeout, scripts, monkeypatch: pytest.MonkeyPatch
) -> None:
    common, pr = scripts[0], scripts[3]
    monkeypatch.setattr(common, "time", SimpleNamespace(monotonic=lambda: 1000.0))
    monkeypatch.setattr(common.run_budget, "_deadline", 1000.0 + 50)  # 490 of 540s are spent
    timeout = push_timeout("--background")
    verify_equal(timeout, pr.BACKGROUND_PUSH_SECONDS + 50 - pr.PR_RESERVE_SECONDS)


def test_a_foreground_push_still_ends_before_the_host_limit(push_timeout, scripts) -> None:
    common, pr = scripts[0], scripts[3]
    verify(push_timeout() <= common.RUN_BUDGET_SECONDS - pr.PR_RESERVE_SECONDS)


def test_the_pressure_waits_leave_most_of_a_foreground_push(push_timeout, pressure_waits) -> None:
    timeout, waits = push_timeout(), pressure_waits()
    verify(waits < timeout / 2, f"the waits take {waits:g}s of a {timeout:g}s push")


def test_the_old_pair_does_not_fit(
    push_timeout, pressure_waits, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: with the old 420s wait, the two waits outlast a foreground push."""
    timeout = push_timeout()
    verify(timeout < _hook_limit(), "the old limit already covered the hook timeouts")
    monkeypatch.setattr(git_hook_policy, "SEMGREP_HEADROOM_WAIT_SECONDS", _OLD_SEMGREP_WAIT)
    verify(pressure_waits() > timeout, "the old 420s wait fits, so these tests prove nothing")


def test_every_pre_push_job_declares_a_timeout() -> None:
    """A job without one counts as zero above, and has no upper bound."""
    entries = load_config()["pre-push"]["jobs"]
    verify_equal([job for entry in entries for job in flatten(entry) if "timeout" not in job], [])


def test_a_branch_switch_during_the_push_does_not_change_the_pr_head(
    owner, fakes, scripts, capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, body = owner
    real_git = scripts[0].git

    def push_then_switch(args: list[str], **kwargs):
        done = real_git(args, **kwargs)
        if args[0] == "push":
            git(repo, "switch", "-c", "feat/other")
        return done

    monkeypatch.setattr(scripts[0], "git", push_then_switch)
    code, lines = publish(scripts, capsys, body)
    verify(code == 0, str(lines))
    verify_equal(git(repo, "branch", "--show-current"), "feat/other")
    create = fakes.calls("new_pr")[0]
    verify_equal(create[create.index("--head") + 1], "feat/ship-change")
