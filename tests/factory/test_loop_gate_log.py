"""The reader of a failed ``pre_pr.py`` log, fed with the output of the real report code."""

from __future__ import annotations

from itertools import zip_longest

import pytest

from scripts.factory.loop_core import REPO_ROOT
from scripts.factory.loop_gate_log import only_ratchets_stopped_at_limit
from scripts.validation import checks_ratchet, pre_pr_report
from scripts.validation.evidence import (
    CheckOutcome,
    EvidenceState,
    aggregate,
    coerce_outcome,
    pre_pr_policy,
)
from tests.factory.factory_helpers import check_flag

RATCHETS = coerce_outcome("Count Ratchets", result=False)
OTHER_FAIL = coerce_outcome("Ruff", result=False)
OTHER_BLOCKED = CheckOutcome(
    validator="Python Duplicate Code Detection",
    state=EvidenceState.BLOCKED,
    scope="python tree",
    reason="tool.absent",
    detail="no locked jscpd runner: run 'npm ci --ignore-scripts' first",
)
LICENSED_BLOCKED = CheckOutcome(
    validator="validate_yaml_style",
    state=EvidenceState.BLOCKED,
    scope="yaml files",
    reason="tool.absent",
    detail="yamllint not found",
)
PASSED = (0, "", "")
TIMED_OUT = (-1, "", "Command timed out after 1799s")
OVER_A_CEILING = (1, "", "ruff count ratchet: 3 > 2")


def _gate_log(
    capfd: pytest.CaptureFixture[str],
    ratchets: tuple[tuple[int, str, str], ...],
    outcomes: tuple[CheckOutcome, ...],
) -> str:
    """Print a gate run with the report code of ``pre_pr.py``.

    Returns:
        The log, with both streams in one file as a job writes it.
    """
    names = [ratchet.job_name for ratchet in checks_ratchet.RATCHETS]
    results = dict(zip_longest(names, ratchets, fillvalue=PASSED))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(checks_ratchet, "_prepare_base_oid", lambda _root: "base")
        patch.setattr(checks_ratchet, "_run_ratchets", lambda *_: results)
        checks_ratchet.validate_count_ratchets(REPO_ROOT)
    section = "".join(capfd.readouterr())
    summary = aggregate("pre-PR", outcomes, pre_pr_policy())
    pre_pr_report.print_blocking_guidance(summary)
    return (
        f"=== Count Ratchets ===\n{section}\n=== Nested Test Detection ===\n[PASS]\n"
        f"=== Validation Summary ===\n{capfd.readouterr().out}"
    )


@pytest.mark.parametrize(
    "outcomes",
    [
        pytest.param((RATCHETS,), id="only-the-limit"),
        pytest.param((RATCHETS, LICENSED_BLOCKED), id="a-blocked-check-that-does-not-block"),
    ],
)
def test_the_time_limit_of_the_ratchets_alone_lets_a_gate_go_on(
    capfd: pytest.CaptureFixture[str], outcomes: tuple[CheckOutcome, ...]
) -> None:
    log = _gate_log(capfd, (TIMED_OUT,), outcomes)
    check_flag(only_ratchets_stopped_at_limit(log), "goes on", expected=True)


@pytest.mark.parametrize(
    ("ratchets", "outcomes"),
    [
        pytest.param((TIMED_OUT,), (RATCHETS, OTHER_BLOCKED), id="a-blocked-check-that-blocks"),
        pytest.param((TIMED_OUT,), (RATCHETS, OTHER_FAIL), id="another-failed-check"),
        pytest.param((TIMED_OUT,), (OTHER_BLOCKED,), id="only-another-check"),
        pytest.param((OVER_A_CEILING,), (RATCHETS,), id="a-count-over-its-ceiling"),
        pytest.param((TIMED_OUT, OVER_A_CEILING), (RATCHETS,), id="the-limit-and-a-count"),
    ],
)
def test_each_other_cause_stops_the_gate(
    capfd: pytest.CaptureFixture[str],
    ratchets: tuple[tuple[int, str, str], ...],
    outcomes: tuple[CheckOutcome, ...],
) -> None:
    log = _gate_log(capfd, ratchets, outcomes)
    check_flag(only_ratchets_stopped_at_limit(log), "goes on", expected=False)


@pytest.mark.parametrize("keep", [slice(0), slice(200), slice(-40, None)])
def test_a_log_without_both_parts_stops_the_gate(
    capfd: pytest.CaptureFixture[str], keep: slice
) -> None:
    log = _gate_log(capfd, (TIMED_OUT,), (RATCHETS,))[keep]
    check_flag(only_ratchets_stopped_at_limit(log), "goes on", expected=False)
