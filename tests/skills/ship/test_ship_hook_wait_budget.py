"""The pre-push CPU pressure waits must fit the time ship_pr.py gives a push.

`ship_pr.py` ships in a plugin and cannot import `scripts/validation`, so this
test is what binds the two sides. Each value comes from the code that uses it:
the push timeout from `_push_now`, the waits from the functions the hook calls.

The waits run one after the other: lefthook runs `security-scan` before the
group that holds `pre-pr-validation`. The check does not cover:

- slot waits (issue #7843), which outlast a push on purpose and fail closed.
- pushes that also run the conditional e2e and local-workflow jobs.
- a scan longer than `_SCAN`. The 9,719-line `git_hook_policy.py` alone made a
  three-file scan take 171s on a loaded 8-CPU host (2026-12-31).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from scripts.validation import git_hook_policy, pre_pr_headroom
from tests.require_support import require, require_equal

# Hook work, in seconds: the longest run on record for the current hook, rounded up.
# Group (5) in gate-latency-w8/pre-push-markdown-warm-head.md, a sum over parallel jobs.
_FAST_STAGE = 37
# 100 files with one semgrep job, from the comment in `_semgrep_command`.
_SCAN = 93
# `pre_pr.py --compact --jobs 8` after its wait, timed by hand on a loaded 8-CPU host,
# 2026-12-31. The 228s and 240s runs named in pre_pr_headroom.py predate that worker pool.
_VALIDATION = 180
_HOOK_WORK = _FAST_STAGE + _SCAN + _VALIDATION
# Tree, review and body checks spend the run budget before the push starts (about 5s),
# and git still has to upload after the hook.
_MARGIN = 30


@pytest.fixture
def push_allowance(scripts, monkeypatch: pytest.MonkeyPatch) -> float:
    """The timeout a push gets when it starts with the whole run budget left."""
    common, _detect, _preflight, pr = scripts
    monkeypatch.setattr(common, "remaining_seconds", lambda: float(common.RUN_BUDGET_SECONDS))
    timeouts: list[float] = []

    def git(_args: list[str], *, timeout: float, **_kwargs: object) -> object:
        timeouts.append(timeout)
        return common.Completed(0, "", "")

    monkeypatch.setattr(common, "git", git)
    context = SimpleNamespace(branch="feat/x", root=None)
    require(pr._push_now(context, SimpleNamespace(add=lambda *_args: None)))
    require_equal(len(timeouts), 1)
    return timeouts[0]


@pytest.fixture
def hook_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """A workstation push: no CI, no container, started by the hook."""
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv(pre_pr_headroom.FAST_STAGE_RAN_ENV, "1")
    monkeypatch.setattr(pre_pr_headroom, "_in_container", lambda: False)


def _spare_seconds(push_allowance: float) -> float:
    """Push time left after both full pressure waits and the recorded hook work."""
    semgrep = git_hook_policy._semgrep_headroom_wait_seconds(
        git_hook_policy.SEMGREP_TIMEOUT_SECONDS
    )
    validation = pre_pr_headroom.wait_seconds()
    require(semgrep > 0 and validation > 0, "a pressure wait is off, so nothing was checked")
    return push_allowance - semgrep - validation - _HOOK_WORK


@pytest.mark.usefixtures("hook_host")
def test_a_push_outlasts_both_pressure_waits_and_the_hook_work(push_allowance: float) -> None:
    spare = _spare_seconds(push_allowance)
    require(spare >= _MARGIN, f"{spare:g}s spare of a {push_allowance:g}s push; need {_MARGIN}s")


@pytest.mark.usefixtures("hook_host")
def test_the_old_semgrep_wait_does_not_fit(
    push_allowance: float, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: half of semgrep's 840s deadline used the whole push."""
    monkeypatch.setattr(git_hook_policy, "SEMGREP_HEADROOM_WAIT_SECONDS", 420)
    require(_spare_seconds(push_allowance) < 0, "the old 420s wait must not fit")
