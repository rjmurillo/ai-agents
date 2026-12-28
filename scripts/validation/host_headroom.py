"""Host-wide headroom for heavy pre-push stages (issue #6609).

Caps concurrent heavy stages via ``fcntl.flock`` lock files under the user's
cache directory (not ``/tmp``). A stage waits for host CPU pressure to drop
BEFORE claiming a slot so sleeping waiters never hoard slots, polls with
bounded jitter to avoid lockstep wakeups, prefers Linux ``/proc/pressure/cpu``
(``some avg10``) and ``/proc/stat`` (``procs_running``) over ``loadavg`` so
D-state ``in_iowait`` threads cannot falsely peg the gate, and raises
``HeadroomTimeoutError`` (``SystemExit(3)``) if every slot stays occupied for
the slot budget instead of running uncapped.

CPU pressure and a busy slot have separate budgets (issue #7843). A stage may
run under pressure, so that wait is short. It may not run without a slot, so
that wait can use all the time the caller's own deadline allows. Each holder
writes a record of itself into its lock file, and a waiter prints it.
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import random
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

_HAS_FLOCK = sys.platform != "win32"
if _HAS_FLOCK:
    import fcntl

SLOTS_ENV = "AI_AGENTS_HEAVY_STAGE_SLOTS"
MAX_LOAD_ENV = "AI_AGENTS_HEAVY_STAGE_MAX_LOAD"
MAX_PSI_ENV = "AI_AGENTS_HEAVY_STAGE_MAX_PSI"
SLOT_DIR_ENV = "AI_AGENTS_HEAVY_STAGE_SLOT_DIR"
DEFAULT_SLOTS = 3
DEFAULT_MAX_LOAD_PER_CPU = 1.0
# Initial heuristic for Linux CPU PSI `some avg10` (% wall time with >=1 task waiting on CPU);
# override with AI_AGENTS_HEAVY_STAGE_MAX_PSI if healthy pushes stall or contended pushes spike.
DEFAULT_MAX_CPU_PSI = 25.0
POLL_SECONDS = 5.0
POLL_JITTER_RATIO = 0.5
_CPU_PSI_PATH = Path("/proc/pressure/cpu")
_PROC_STAT_PATH = Path("/proc/stat")
_SLOT_LOCK_TEMPLATE = "slot-{}.lock"
_HOLDER_RECORD_BYTES = 8192

# Slot files this process holds; `other_stages` skips them.
_OWN_SLOTS: set[Path] = set()
_OWN_SLOTS_LOCK = threading.Lock()


@dataclass(frozen=True)
class Settings:
    """Concurrency cap and host CPU pressure limits.

    ``slots=0`` disables slot locking, ``max_load=0`` disables all CPU pressure
    waiting (including ``max_psi`` so callers omitting ``max_psi`` stay disabled),
    and ``max_psi=0`` disables only the Linux CPU PSI check.
    """

    slots: int
    max_load: float
    slot_dir: Path
    max_psi: float = DEFAULT_MAX_CPU_PSI


@dataclass(frozen=True)
class Grant:
    """What one stage got: a slot index (or none), and whether it had headroom."""

    slot: int | None
    headroom: bool
    waited: float


class HeadroomTimeoutError(SystemExit):
    """Raised with exit code 3 when every slot stays occupied for the slot budget."""


def default_max_load(cpus: int | None = None) -> float:
    """The load threshold when none is set: ``DEFAULT_MAX_LOAD_PER_CPU`` per CPU."""
    count = cpus if cpus is not None else (os.cpu_count() or 1)
    return DEFAULT_MAX_LOAD_PER_CPU * max(1, count)


def cache_home(source: Mapping[str, str]) -> Path:
    """This project's directory in the user's cache: ``XDG_CACHE_HOME``, else ``HOME/.cache``.

    The heavy-stage slots and the base-fetch locks (``base_fetch_lock``) both
    sit under it, so one rule finds both.

    Returns:
        The ``ai-agents`` directory under the cache root; it may not exist yet.
    """
    if cache := source.get("XDG_CACHE_HOME"):
        return Path(cache) / "ai-agents"
    return Path(source.get("HOME") or str(Path.home())) / ".cache" / "ai-agents"


def read_settings(env: Mapping[str, str] | None = None, *, cpus: int | None = None) -> Settings:
    """Read gate settings from ``env``; raise ``ValueError`` naming any bad variable."""
    source = os.environ if env is None else env
    raw_slots = source.get(SLOTS_ENV, "").strip()
    if not raw_slots:
        slots = DEFAULT_SLOTS
    elif raw_slots.isdecimal():
        slots = int(raw_slots)
    else:
        raise ValueError(f"{SLOTS_ENV} must be a nonnegative integer, got {raw_slots!r}")
    parsed: dict[str, float] = {}
    for env_name, default in (
        (MAX_LOAD_ENV, default_max_load(cpus)),
        (MAX_PSI_ENV, DEFAULT_MAX_CPU_PSI),
    ):
        raw = source.get(env_name, "").strip()
        if not raw:
            parsed[env_name] = default
            continue
        try:
            value = float(raw)
        except ValueError:
            value = -1.0
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{env_name} must be a nonnegative number, got {raw!r}")
        parsed[env_name] = value
    raw_dir = source.get(SLOT_DIR_ENV, "").strip()
    slot_dir = Path(raw_dir) if raw_dir else cache_home(source) / "heavy-stage-slots"
    return Settings(
        slots=slots,
        max_load=parsed[MAX_LOAD_ENV],
        slot_dir=slot_dir,
        max_psi=parsed[MAX_PSI_ENV],
    )


def load_average() -> float | None:
    """The 1-minute load average, or None where the platform has none."""
    if not hasattr(os, "getloadavg"):
        return None
    try:
        return float(os.getloadavg()[0])
    except OSError:
        return None


def cpu_psi_avg10(path: Path | None = None) -> float | None:
    """Linux CPU PSI ``some avg10`` percentage from ``/proc/pressure/cpu``, or None."""
    target = _CPU_PSI_PATH if path is None else path
    try:
        text = target.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        fields = line.split()
        if not fields or fields[0] != "some":
            continue
        for token in fields[1:]:
            if not token.startswith("avg10="):
                continue
            try:
                value = float(token.partition("=")[2])
            except ValueError:
                return None
            return value if math.isfinite(value) and value >= 0 else None
    return None


def procs_running(path: Path | None = None) -> int | None:
    """Runnable task count from ``/proc/stat`` (excludes D-state ``procs_blocked``)."""
    target = _PROC_STAT_PATH if path is None else path
    try:
        text = target.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0] == "procs_running":
            return int(fields[1]) if fields[1].isdecimal() else None
    return None


def _check_pressure(
    config: Settings, load: Callable[[], float | None] | None
) -> tuple[bool, str | None]:
    """Return ``(has_headroom, description)`` for current host CPU pressure."""
    # max_load <= 0 disables all CPU pressure checks (including max_psi) so callers
    # that construct Settings(slots=0, max_load=0.0, ...) stay disabled in CI/tests.
    if config.max_load <= 0:
        return True, None
    if load is None:
        psi = cpu_psi_avg10() if config.max_psi > 0 else None
        running = procs_running()
        if psi is not None or running is not None:
            parts: list[str] = []
            ok = True
            if psi is not None:
                ok = ok and psi < config.max_psi
                parts.append(f"cpu psi avg10 {psi:.1f}% (threshold {config.max_psi:.1f}%)")
            if running is not None:
                other_runnable = max(0, running - 1)
                ok = ok and other_runnable < config.max_load
                parts.append(f"runnable tasks {other_runnable} (threshold {config.max_load:.1f})")
            return ok, ", ".join(parts)
    current = (load_average if load is None else load)()
    if current is None:
        return True, "load average unavailable"
    ok = current < config.max_load
    relation = "below" if ok else "is at or above"
    return ok, f"load average {current:.1f} {relation} {config.max_load:.1f}"


def load_note(
    stage: str,
    *,
    load: Callable[[], float | None] | None = None,
    max_load: float | None = None,
    cpus: int | None = None,
    settings: Settings | None = None,
) -> str:
    """One line that says whether host load likely caused a stage failure."""
    count = cpus if cpus is not None else (os.cpu_count() or 1)
    if settings is None:
        try:
            settings = read_settings(cpus=count)
        except ValueError:
            settings = None
    threshold = (
        max_load
        if max_load is not None
        else (default_max_load(count) if settings is None else settings.max_load)
    )
    current = (load_average if load is None else load)()
    if current is None:
        return (
            f"NOTE: {stage}: host load average is unavailable here, so load "
            "cannot be ruled in or out as the cause."
        )
    others = 0 if settings is None else other_stages(settings)
    measured = f"host load average is {current:.1f} on {count} CPUs"
    if others:
        verb = "is" if others == 1 else "are"
        plural = "" if others == 1 else "s"
        return (
            f"NOTE: {stage}: {measured}, and {others} other heavy pre-push "
            f"stage{plural} {verb} running on this host. This failure is likely "
            "load from other work on the host, not this diff. Retry when load drops."
        )
    if threshold > 0 and current >= threshold:
        return (
            f"NOTE: {stage}: {measured}, at or above the {threshold:.1f} headroom "
            "threshold. This failure is likely load from other work on the "
            "host, not this diff. Retry when load drops."
        )
    return (
        f"NOTE: {stage}: {measured} and no other heavy pre-push stage holds a "
        "slot, so host load is not the likely cause."
    )


def other_stages(settings: Settings) -> int:
    """How many heavy-stage slots other processes hold right now."""
    if settings.slots <= 0 or not _HAS_FLOCK:
        return 0
    held = 0
    with _OWN_SLOTS_LOCK:
        owned = frozenset(_OWN_SLOTS)
    for index in range(settings.slots):
        path = settings.slot_dir / _SLOT_LOCK_TEMPLATE.format(index)
        if path in owned:
            continue
        try:
            fd = os.open(path, os.O_RDWR)
        except OSError:
            continue
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            held += 1
        except OSError:
            pass
        else:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)
    return held


def _write_holder(fd: int, stage: str) -> None:
    """Record this process in the lock file it holds. A failure costs only the record."""
    with contextlib.suppress(OSError):
        os.ftruncate(fd, 0)
        record = {"stage": stage, "pid": os.getpid(), "since": time.time(), "cwd": os.getcwd()}
        os.pwrite(fd, json.dumps(record).encode("utf-8"), 0)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except (OSError, OverflowError):
        return False
    return True


def _describe_holder(path: Path) -> str:
    """Name the holder that ``path`` records, or say that it is unknown.

    A checkout older than issue #7843 takes the lock and writes no record, so
    the file can be empty or can still name a process that is gone.
    """
    unknown = "holder unknown"
    try:
        with path.open("rb") as handle:
            record = json.loads(handle.read(_HOLDER_RECORD_BYTES))
    except (OSError, ValueError, RecursionError):
        return unknown
    if not isinstance(record, dict):
        return unknown
    stage, pid, since, cwd = (record.get(key) for key in ("stage", "pid", "since", "cwd"))
    if not (isinstance(stage, str) and isinstance(cwd, str)):
        return unknown
    if type(pid) is not int or pid <= 0 or not _pid_alive(pid):
        return unknown
    if type(since) is not float or not math.isfinite(since):
        return unknown
    held = max(0.0, time.time() - since)
    text = f"{stage}, pid {pid}, held {held:.0f}s, in {cwd}"
    return "".join(char if char.isprintable() else "?" for char in text)


def slot_holders(settings: Settings) -> str:
    """Who holds each heavy-stage slot, for a message about a busy host."""
    return "; ".join(
        f"slot {index}: {_describe_holder(settings.slot_dir / _SLOT_LOCK_TEMPLATE.format(index))}"
        for index in range(settings.slots)
    )


def _claim_slot(stage: str, config: Settings, out: TextIO) -> tuple[tuple[int, int] | None, bool]:
    """Lock the first free slot file; disable slots with a warning on OS errors."""
    try:
        config.slot_dir.mkdir(parents=True, exist_ok=True)
        for index in range(config.slots):
            path = config.slot_dir / _SLOT_LOCK_TEMPLATE.format(index)
            # O_NOFOLLOW: the holder record must not overwrite a file somewhere else.
            flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(path, flags, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                os.close(fd)
                continue
            except OSError:
                os.close(fd)
                raise
            with _OWN_SLOTS_LOCK:
                _OWN_SLOTS.add(path)
            _write_holder(fd, stage)
            return (index, fd), True
    except OSError as error:
        print(
            f"WARNING: {stage}: cannot use heavy-stage slots in "
            f"{config.slot_dir} ({error}); running without the host-wide cap.",
            file=out,
        )
        return None, False
    return None, True


def _pressure_detail(config: Settings, summary: str | None) -> str:
    if summary is not None:
        return summary
    return "pressure check disabled" if config.max_load <= 0 else "host pressure unavailable"


@contextmanager
def heavy_stage_slot(
    stage: str,
    wait_budget: float,
    *,
    slot_budget: float | None = None,
    settings: Settings | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    load: Callable[[], float | None] | None = None,
    jitter: Callable[[float, float], float] = random.uniform,
    stream: TextIO | None = None,
) -> Iterator[Grant]:
    """Hold a heavy-stage slot for the ``with`` body.

    CPU pressure delays the stage for at most ``wait_budget``. Busy slots delay
    it for at most ``slot_budget``, counted from the same start; it defaults to
    ``wait_budget`` and is never less.

    Slots are never hoarded while waiting on CPU pressure. Passing ``load=None``
    uses Linux ``/proc/pressure/cpu`` and ``/proc/stat`` (with ``load_average``
    fallback); passing an explicit ``load`` callable evaluates only that
    callable. If ``slot_budget`` expires with all configured slots occupied,
    raises ``HeadroomTimeoutError`` (exit 3) instead of running uncapped.
    """
    out = sys.stderr if stream is None else stream
    config = read_settings() if settings is None else settings
    use_slots = config.slots > 0 and _HAS_FLOCK
    slot_limit = max(wait_budget, wait_budget if slot_budget is None else slot_budget)
    start = clock()
    announced: set[str] = set()
    taken: tuple[int, int] | None = None
    low = POLL_SECONDS * (1.0 - POLL_JITTER_RATIO)
    high = POLL_SECONDS * (1.0 + POLL_JITTER_RATIO)
    try:
        while True:
            headroom, summary = _check_pressure(config, load)
            waited = clock() - start
            if headroom or waited >= wait_budget:
                if use_slots:
                    taken, use_slots = _claim_slot(stage, config, out)
                if not use_slots or taken is not None:
                    break
                limit = slot_limit
                blocker = "slots"
            else:
                limit = wait_budget
                blocker = "pressure"
            detail = _pressure_detail(config, summary)
            if waited >= limit:
                print(
                    f"ERROR: {stage}: no free heavy-stage slot after {waited:g}s "
                    f"(all {config.slots} slots in use; {detail}). "
                    f"Holders: {slot_holders(config)}. Refusing to run "
                    f"{stage} uncapped to prevent a host contention stampede; "
                    "retry when a holder finishes.",
                    file=out,
                )
                raise HeadroomTimeoutError(3)
            if blocker not in announced:
                reason = (
                    detail
                    if blocker == "pressure"
                    else f"all {config.slots} heavy-stage slots are in use ({slot_holders(config)})"
                )
                print(
                    f"{stage}: waiting up to {limit:g}s for host headroom: {reason}.",
                    file=out,
                )
                announced.add(blocker)
            delay = jitter(low, high)
            sleep(min(delay if math.isfinite(delay) and delay > 0 else low, limit - waited))
        if not headroom:
            detail = _pressure_detail(config, summary)
            slot_note = f"holding slot {taken[0]}" if taken is not None else "slots disabled"
            print(
                f"WARNING: {stage}: no host headroom after {waited:g}s ({detail}, "
                f"{config.slots} slots, {slot_note}); running {stage} anyway, since "
                "a gate is never skipped. A timeout or crash below is likely load, "
                "not this diff.",
                file=out,
            )
        elif announced:
            print(f"{stage}: host headroom after {waited:g}s; starting.", file=out)
        yield Grant(slot=None if taken is None else taken[0], headroom=headroom, waited=waited)
    finally:
        if taken is not None:
            path = config.slot_dir / _SLOT_LOCK_TEMPLATE.format(taken[0])
            with _OWN_SLOTS_LOCK:
                _OWN_SLOTS.discard(path)
            with contextlib.suppress(OSError):
                os.ftruncate(taken[1], 0)
            try:
                fcntl.flock(taken[1], fcntl.LOCK_UN)
            finally:
                os.close(taken[1])
