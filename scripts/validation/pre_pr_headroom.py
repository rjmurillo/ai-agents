"""Host headroom for the pre-push ``pre-pr-validation`` job.

On a loaded shared host the job's fixed lefthook timeout killed a clean diff
partway through light gates. The other heavy stages already take one host-wide
slot and wait for load to drop before their clock starts (issue #6609,
``host_headroom``). This module gives ``pre_pr.py`` the same wait.

The wait runs in the hook context only, the one that sets
``AI_AGENTS_PRE_PR_FAST_STAGE_RAN``. Direct runs, CI, and managed containers
keep the current behavior. When the wait runs out with a free slot (or slots
disabled), the gates run under that slot with a warning naming load; when every
configured slot stays occupied for the slot wait, ``HeadroomTimeoutError``
exits 3 (external contention) instead of running uncapped.

Both waits spend part of the fixed Lefthook deadline. The pressure wait is
short, because the gates may run under load (issue #7845). The slot wait can
use everything above the validation reserve, because a push that finds every
slot busy has to wait for one or fail (issue #7843). The generated-staleness
gate has its own clamp and starts its clock after admission.

``load_allowance`` applies in the same context as the waits: it gives the worker
pool more time when its limit runs out on a busy host.
"""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

# check_generated_staleness imports by bare name, as pre_pr.py does, so the
# outer-cap clock reset lands on the module instance the gate reads.
# host_headroom imports by package name, as git_hook_policy does, because mypy
# rejects one file under two module names.
_VALIDATION_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = str(_VALIDATION_DIR.parents[1])
for _entry in (_PROJECT_ROOT, str(_VALIDATION_DIR)):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

import check_generated_staleness  # noqa: E402

from scripts.validation import host_headroom  # noqa: E402

FAST_STAGE_RAN_ENV = "AI_AGENTS_PRE_PR_FAST_STAGE_RAN"
LEFTHOOK_TIMEOUT_SECONDS = 1200
# The November 10 hook sample peaked at 228.31s. In #7845 the gates were
# still running after roughly 240s, so reserve twice that time for launch
# overhead and validation.
VALIDATION_RESERVE_SECONDS = 480
# The gates left in the hook take about 32 s (ADR-135, 2027-01-01). A wait for load must not
# cost more than the run it protects: factory lanes hold their shared lock during a push.
HEADROOM_WAIT_SECONDS = 10
SLOT_WAIT_SECONDS = LEFTHOOK_TIMEOUT_SECONDS - VALIDATION_RESERVE_SECONDS
# Twice the worker pool's 210 s leaves 60 s of the validation reserve. Launch, the
# report, and a rerun of a gate whose worker died late must fit in that.
MAX_LOAD_FACTOR = 2.0

# Seam for tests: they replace the slot with a recorder.
_heavy_stage_slot = host_headroom.heavy_stage_slot


def _in_container() -> bool:
    try:
        from run_workflow_local_test import _is_remote_container
    except ImportError:
        return False
    return bool(_is_remote_container())


def wait_seconds() -> float:
    """The bounded wait: zero outside the hook, in CI, and in a container."""
    if os.environ.get(FAST_STAGE_RAN_ENV) != "1" or os.environ.get("CI") or _in_container():
        return 0.0
    return float(HEADROOM_WAIT_SECONDS)


def load_allowance(limit: float, waiting_for: str) -> float:
    """Grow a ``limit`` that ran out by the 1-minute load per CPU.

    Prints the load and the new limit, which holds once the caller adds the
    result. Load average also counts this run's own gates and tasks that wait on
    I/O. Here that only lengthens a capped limit. The heavy-stage load settings
    do not apply.

    Returns:
        The seconds to add: zero on an idle host and wherever ``wait_seconds``
        is zero.
    """
    if wait_seconds() <= 0:
        return 0.0
    load = host_headroom.load_average()
    busy_above = host_headroom.default_max_load()
    factor, shown = 1.0, "unavailable"
    if load is not None:
        factor, shown = min(MAX_LOAD_FACTOR, max(1.0, load / busy_above)), f"{load:.1f}"
    print(
        f"NOTE: --jobs: the {limit:.0f} s limit ran out in the wait for {waiting_for}; 1-minute "
        f"load {shown}, busy above {busy_above:.0f}; the limit is now {limit * factor:.0f} s.",
        file=sys.stderr,
    )
    return limit * (factor - 1.0)


def _report_remaining_cap(started: float) -> None:
    remaining = max(0.0, LEFTHOOK_TIMEOUT_SECONDS - (time.monotonic() - started))
    print(
        f"pre-pr-validation: about {remaining:.0f}s left under the "
        f"{LEFTHOOK_TIMEOUT_SECONDS}s Lefthook cap, excluding launcher time.",
        file=sys.stderr,
    )


@contextmanager
def headroom_stage(on_error: Callable[[str], None] | None = None) -> Iterator[bool]:
    """Hold a heavy-stage slot and start the staleness gate's clock after admission.

    Yields False without waiting when the wait is zero, and False when the
    ``AI_AGENTS_HEAVY_STAGE_*`` settings are bad (the error goes to stderr and
    the job runs, since a gate is never skipped); True once the wait finished.

    Raises:
        host_headroom.HeadroomTimeoutError: All slots stayed occupied.
    """
    started = time.monotonic()
    wait = wait_seconds()
    if wait <= 0:
        yield False
        return
    try:
        settings = host_headroom.read_settings()
    except ValueError as error:
        print(f"WARNING: pre-pr-validation: {error}; running without a wait.", file=sys.stderr)
        yield False
        return
    with ExitStack() as stack:
        slot = _heavy_stage_slot(
            "pre-pr-validation", wait, slot_budget=SLOT_WAIT_SECONDS, settings=settings
        )
        try:
            grant = stack.enter_context(slot)
        except host_headroom.HeadroomTimeoutError:
            _report_remaining_cap(started)
            raise
        if not grant.headroom or grant.waited >= wait:
            _report_remaining_cap(started)
        check_generated_staleness._PROCESS_START = time.monotonic()
        yield True
