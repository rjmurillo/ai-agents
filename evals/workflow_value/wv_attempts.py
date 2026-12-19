"""Attempt rules of the runner: void causes, attempt numbers, breaker, and start checks.

Void causes, in the order the code checks them (setup failures are written by the runner):

1. `setup failed`: the sandbox, the arm, or the jail could not start.
2. `arm assert failed`: the arm was not set up as registered. A timed-out attempt is checked too.
3. `no model output`: the stream holds no model event.
4. `foreign model`: the stream shows a model that is not the registered one.
5. `observer fault`: the observer failed for a cause that is not the output of the run.

`confirm-models` in `wv_pipeline_models.py` adds two causes after the run, from the
provider log: `provider error` and `served model not confirmed`. The attempt budget
is in `wv_budget.py`.

Everything else is scored: a timeout, an error with model events, an isolation hit.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import traceback
from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import wv_arms, wv_freeze, wv_relay
from .forge import proc
from .forge.atomic import atomic_write
from .wv_budget import NO_MODEL_OUTPUT, SETUP_FAILED
from .wv_types import HarnessError

if TYPE_CHECKING:
    from . import wv_capture
    from .wv_types import Doc

# The model process ran, then the harness raised (stream reader, asserts, observer, checks).
# The run has no observation, so it is void under the observer cause, not an infra attempt.
RAISED_AFTER_RUN = "observer fault: the harness raised after the run"
# What one bad slot may raise without stopping the pool.
CAUGHT = (HarnessError, OSError, ValueError, LookupError, TypeError)
TEXT_LIMIT = 300
SITE_LIMIT = 120
HARNESS_DIR = Path(__file__).resolve().parent
VERSION_LIMIT = 20


class StartPaths(NamedTuple):
    """The folders a run starts from, all absolute."""

    repo: Path
    out: Path
    cache: Path
    protocol: Path
    protocol_sha256: str | None = None


def utc_now() -> str:
    """Return the current UTC time as an ISO 8601 text.

    Returns:
        The time, to the second, with a trailing Z.
    """
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def void_reason(
    facts: wv_capture.RunFacts, model: str, asserts: dict[str, bool], observer_fault: str | None
) -> str | None:
    """Return why an attempt is void, or None when it enters the score.

    Returns:
        The reason, or None.
    """
    failed = [name for name, ok in asserts.items() if not ok]
    if failed:
        return f"arm assert failed: {failed}"
    if facts.model_events == 0:
        return NO_MODEL_OUTPUT
    foreign = [m for m in facts.served_models if m != model]
    if foreign:
        return f"foreign model: {foreign}"
    return f"observer fault: {observer_fault}" if observer_fault else None


def next_attempt(name: str, out: Path) -> int:
    """Return the number of the next attempt of a slot.

    A folder with no `record.json` is an attempt that crashed. It counts, so a
    folder is never reused.

    Returns:
        One more than the highest `<name>-a<N>` folder in `out`, or 1.
    """
    pattern = re.compile(rf"^{re.escape(name)}-a(\d+)$")
    found = [int(m.group(1)) for p in out.iterdir() if (m := pattern.match(p.name))]
    return max(found, default=0) + 1


def failure_record(
    base: Doc, exc: Exception, cause: str = SETUP_FAILED, timing: Doc | None = None
) -> Doc:
    """Build the record of an attempt that raised. It writes nothing.

    `cause` is `SETUP_FAILED` when the model process did not run, and `RAISED_AFTER_RUN`
    when the harness raised after it ran. `timing` holds the fields that the run measured
    (`started_utc`, `elapsed_s`, `timed_out`, `exit_code`, `sandbox`). A failure after the run
    keeps them, so a model that timed out still reads `timed_out` with its duration.

    Returns:
        The record: the identity fields of `base`, the timing, the end time, and the void text.
    """
    text = f"{type(exc).__name__}: {exc}"[:TEXT_LIMIT]
    record = {**base, **(timing or {}), "ended_utc": utc_now(), "void": f"{cause}: {text}"}
    site = failure_site(exc)
    return {**record, "failure_site": site} if site else record


def failure_site(exc: BaseException) -> str | None:
    """Name the innermost harness frame of an exception, as `<path>:<line>`.

    The path is relative to the repository root (`evals/workflow_value/...`), so a record never
    holds a home folder. Frames of the standard library and of other packages are skipped: the
    site is the last frame whose file lives under `evals/workflow_value/`.

    Returns:
        The site text, at most `SITE_LIMIT` characters, or None when no harness frame is on the
        traceback.
    """
    site = None
    for frame, line in traceback.walk_tb(exc.__traceback__):
        path = Path(frame.f_code.co_filename).resolve()
        if path.is_relative_to(HARNESS_DIR):
            site = f"{path.relative_to(HARNESS_DIR.parent.parent).as_posix()}:{line}"
    return site[-SITE_LIMIT:] if site else None


def failure(
    folder: Path, base: Doc, exc: Exception, cause: str = SETUP_FAILED, timing: Doc | None = None
) -> Doc:
    """Write the record of an attempt that raised, and return it.

    Returns:
        The record of `failure_record`.
    """
    record = failure_record(base, exc, cause, timing)
    folder.mkdir(parents=True, exist_ok=True)
    atomic_write(folder / "record.json", json.dumps(record, indent=1))
    return record


def version_assert(shown: str | None, pinned: str) -> dict[str, bool]:
    """Compare the CLI version that the stream of a run reports with the protocol.

    The start check reads the version one time. An update of the CLI during a
    long run changes the arm, so each run checks the version that it reports.

    Returns:
        `{"cli_version": ok}`, or an empty mapping when the stream reports no version.
    """
    return {"cli_version": shown == _number(pinned)} if shown is not None else {}


class Breaker:
    """Stop a harness after a run of void attempts, counted in completion order."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._lock = threading.Lock()
        self._streak: defaultdict[str, int] = defaultdict(int)
        self._tripped: dict[str, str] = {}

    def note(self, harness: str, void: str | None) -> None:
        """Count one finished attempt. A scored attempt resets the count."""
        with self._lock:
            if not void:
                self._streak[harness] = 0
                return
            self._streak[harness] += 1
            if self._limit > 0 and self._streak[harness] >= self._limit:
                self._tripped[harness] = void

    def tripped(self, harness: str) -> bool:
        """Tell whether the harness is stopped.

        Returns:
            True after `limit` void attempts in a row.
        """
        with self._lock:
            return harness in self._tripped

    def lines(self) -> list[str]:
        """List one line per stopped harness.

        Returns:
            The harness name, the limit, and the last void text.
        """
        with self._lock:
            return [
                f"breaker: {name} stopped after {self._limit} void attempts in a row; last: {text}"
                for name, text in sorted(self._tripped.items())
            ]


def version_text(argv: list[str]) -> str:
    try:
        done = proc.run(argv, Path.cwd(), dict(os.environ), limit=VERSION_LIMIT)
    except OSError:
        return ""
    return (done.stdout or done.stderr).strip()


def _number(text: str) -> str:
    found = re.search(r"\d+(?:\.\d+)+", text)
    return found.group(0) if found else text


def bind_errors(assets: wv_arms.Assets, slot_arms: list[str]) -> list[str]:
    """Check the runtime binds of every arm of the plan, before the first run.

    `jail_binds` refuses a bind that restores a masked folder or shows shared content of
    the hidden home (a flat `~/.local/bin` install). Called per attempt it would void each
    attempt as `setup failed`, so the start checks call it once per arm.

    Returns:
        One line per refusal, without repeats. An empty list means every arm can bind.
    """
    found: list[str] = []
    for arm in sorted(set(slot_arms)):
        try:
            wv_arms.jail_binds(assets, arm)
        except HarnessError as exc:
            found.append(f"arm {arm}: {exc}")
    return found


def check_versions(cfg: Doc, harnesses: list[str]) -> list[str]:
    """Compare the CLI versions and the jq version with the protocol.

    Returns:
        One line per mismatch.
    """
    found: list[str] = []
    for name in harnesses:
        pinned = str(cfg["harnesses"][name]["cli"])
        shown = version_text([name, "--version"])
        number = re.escape(_number(pinned))
        if not re.search(rf"(?<![\d.]){number}(?![\d.])", shown):
            found.append(f"{name} --version prints {shown!r}, the protocol pins {pinned!r}")
    jq = version_text(["jq", "--version"])
    if jq != cfg["jq"]:
        found.append(f"jq --version prints {jq!r}, the protocol pins {cfg['jq']!r}")
    return found


def start_errors(paths: StartPaths, cfg: Doc, harnesses: list[str]) -> list[str]:
    """Run the start checks of a run, in order, and stop at the first group that fails.

    Returns:
        The error lines. An empty list means the run can start.
    """
    try:
        wv_arms.check_hidden([paths.repo, paths.out, paths.cache])
    except HarnessError as exc:
        return [str(exc)]
    if re.search(cfg["isolation_regex"], str(paths.out)):
        return [f"the run folder {paths.out} matches the isolation pattern; pick another folder"]
    if endpoint := wv_relay.endpoint_errors():
        return endpoint
    return check_versions(cfg, harnesses) or wv_freeze.stamp(
        paths.out, paths.protocol, paths.repo, expected_sha=paths.protocol_sha256
    )
