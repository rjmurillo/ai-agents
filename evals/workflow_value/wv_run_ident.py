"""Names and identity fields of one attempt: the sandbox folder and the record head."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import TYPE_CHECKING

from . import wv_attempts, wv_fixture

if TYPE_CHECKING:
    from .wv_run_plan import RunConfig, Slot
    from .wv_types import Doc


def opaque_name(run_id: str) -> str:
    """Return the sandbox folder name of a run: 16 hex digits of the hash of its id.

    Returns:
        A name that does not show the arm.
    """
    return hashlib.sha256(run_id.encode()).hexdigest()[:16]


def _identity(slot: Slot, attempt: int, config: RunConfig) -> Doc:
    harness = config.cfg["harnesses"][slot.harness]
    return {
        "run_id": f"{slot.name()}-a{attempt}",
        "harness": slot.harness,
        "arm": slot.arm,
        "fixture": slot.fixture,
        "track": slot.track,
        "rep": slot.rep,
        "attempt": attempt,
        "started_utc": wv_attempts.utc_now(),
        "requested_model": harness["model"],
        "effort": harness["effort"],
        "protocol_sha256": config.protocol_sha256,
    }


def _make_sandbox(folder: Path, out: Path, fixture: Doc, variant: str) -> wv_fixture.Sandbox:
    name = opaque_name(folder.name)
    real = out / "sandboxes" / name
    real.parent.mkdir(parents=True, exist_ok=True)
    sandbox = wv_fixture.materialize(fixture, variant, real)
    (folder / "sandbox").symlink_to(Path("..") / "sandboxes" / name)
    return sandbox
