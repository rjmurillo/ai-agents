"""Attempt rules of the runner: void causes, attempt budget, breaker, and start checks.

Void causes, in the order the code checks them (setup failures are written by the runner):

1. `setup failed`: the sandbox, the arm, or the jail could not start.
2. `arm assert failed`: the arm was not set up as registered. A timed-out attempt is checked too.
3. `no model output`: the stream holds no model event.
4. `foreign model`: the stream shows a model that is not the registered one.
7. `observer fault`: the observer failed for a cause that is not the output of the run.

Everything else is scored: a timeout, an error with model events, an isolation hit.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import wv_arms, wv_freeze
from .forge import proc
from .forge.gh_stub_store import atomic_write
from .wv_types import HarnessError

if TYPE_CHECKING:
    from . import wv_capture
    from .wv_types import Doc

# Causes that come from the machine, not from the arm. They have their own budget.
SETUP_FAILED = "setup failed"
# The model process ran, then the harness raised (stream reader, asserts, observer, checks).
# The run has no observation, so it is void under the observer cause, not an infra attempt.
RAISED_AFTER_RUN = "observer fault: the harness raised after the run"
INFRA_PREFIXES = (SETUP_FAILED, "no model output")
# What one bad slot may raise without stopping the pool.
CAUGHT = (HarnessError, OSError, ValueError, LookupError, TypeError)
TEXT_LIMIT = 300
VERSION_LIMIT = 20


class StartPaths(NamedTuple):
    """The folders a run starts from, all absolute."""

    repo: Path
    out: Path
    cache: Path
    protocol: Path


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
        return "no model output"
    foreign = [m for m in facts.served_models if m != model]
    if foreign:
        return f"foreign model: {foreign}"
    return f"observer fault: {observer_fault}" if observer_fault else None


def is_infra(void: str | None) -> bool:
    """Tell whether a void text names an infrastructure cause.

    Returns:
        True for a setup failure or an attempt with no model output.
    """
    return bool(void) and str(void).startswith(INFRA_PREFIXES)


def slot_finished(records: list[Doc], cfg: Doc) -> bool:
    """Tell whether a slot needs no more attempts.

    A slot is finished when its last attempt is scored, when it has
    `max_attempts` void attempts that are not infra attempts, or when it has
    `max_infra_attempts` infra attempts.

    Returns:
        True when the slot stops.
    """
    voids = [str(r["void"]) for r in records if r.get("void")]
    infra = sum(1 for text in voids if is_infra(text))
    return (
        bool(records and not records[-1].get("void"))
        or len(voids) - infra >= int(cfg["max_attempts"])
        or infra >= int(cfg["max_infra_attempts"])
    )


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


def failure(folder: Path, base: Doc, exc: Exception, cause: str = SETUP_FAILED) -> Doc:
    """Write the record of an attempt that raised, and return it.

    `cause` is `SETUP_FAILED` when the model process did not run, and
    `RAISED_AFTER_RUN` when the harness raised after it ran.

    Returns:
        The record: the identity fields of `base`, the end time, and the void text.
    """
    text = f"{type(exc).__name__}: {exc}"[:TEXT_LIMIT]
    record = {**base, "ended_utc": utc_now(), "void": f"{cause}: {text}"}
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


def _version(argv: list[str]) -> str:
    try:
        done = proc.run(argv, Path.cwd(), dict(os.environ), limit=VERSION_LIMIT)
    except OSError:
        return ""
    return (done.stdout or done.stderr).strip()


def _number(text: str) -> str:
    found = re.search(r"\d+(?:\.\d+)+", text)
    return found.group(0) if found else text


def check_versions(cfg: Doc, harnesses: list[str]) -> list[str]:
    """Compare the CLI versions and the jq version with the protocol.

    Returns:
        One line per mismatch.
    """
    found: list[str] = []
    for name in harnesses:
        pinned = str(cfg["harnesses"][name]["cli"])
        shown = _version([name, "--version"])
        number = re.escape(_number(pinned))
        if not re.search(rf"(?<![\d.]){number}(?![\d.])", shown):
            found.append(f"{name} --version prints {shown!r}, the protocol pins {pinned!r}")
    jq = _version(["jq", "--version"])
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
    return check_versions(cfg, harnesses) or wv_freeze.stamp(paths.out, paths.protocol, paths.repo)
