"""Run one launch and check the arm of a finished run.

`execute` starts the model process and saves its stream. `arm_asserts` checks
that the arm loaded as registered. `isolation_hit` flags a run that reached
outside its task.
"""

from __future__ import annotations

import re
import time
from contextlib import contextmanager
from typing import TYPE_CHECKING, NamedTuple

from . import wv_arms, wv_capture, wv_forge_server, wv_relay
from .forge import proc
from .wv_types import HarnessError

if TYPE_CHECKING:
    from collections.abc import Generator, Sequence
    from pathlib import Path

    from .wv_run_plan import Slot
    from .wv_types import Doc

LAUNCH_PENDING = "launch.pending"


class Execution(NamedTuple):
    """How one launch ended: the exit code (None on timeout), the timeout flag, the seconds."""

    code: int | None
    timed_out: bool
    seconds: float


class CompletedRunError(OSError):
    """Output capture or cleanup failed after the model process finished."""

    def __init__(self, execution: Execution, error: OSError | HarnessError) -> None:
        super().__init__(str(error))
        self.execution = execution


@contextmanager
def _services(launch: wv_arms.Launch) -> Generator[None]:
    try:
        with wv_relay.serve(launch.relay), wv_forge_server.serve(launch.forge):
            yield
    finally:
        # Covers a relay that fails to start before the forge opens.
        if launch.forge is not None:
            wv_forge_server.discard(launch.forge)


def execute(launch: wv_arms.Launch, cwd: Path, timeout: float, folder: Path) -> Execution:
    """Run one launch and save its stream and stderr in `folder`.

    The egress relay of the launch (`launch.relay`) and the forge server (`launch.forge`) are
    open for the run and gone after it. A forge server that cannot start raises before the
    model process starts, so the attempt is a setup failure with no tokens.

    Returns:
        The exit code (None on timeout), whether it timed out, and the wall seconds.

    Raises:
        HarnessError: A required service failed before the process completed.
        OSError: The launch or its setup failed before the process completed.
        CompletedRunError: The model process ended before capture or cleanup failed.
    """
    started = time.monotonic()
    done = None
    error = None
    try:
        with _services(launch):
            (folder / LAUNCH_PENDING).touch()
            done = proc.run(
                launch.argv, cwd, launch.env, limit=int(timeout), stdin_text=launch.stdin or ""
            )
            (folder / "stream.jsonl").write_text(done.stdout, encoding="utf-8")
            (folder / "stderr.txt").write_text(done.stderr, encoding="utf-8")
    except (OSError, HarnessError) as exc:
        if done is None:
            raise
        error = exc
    seconds = round(time.monotonic() - started, 1)
    # The limit stopped the run only when its exit code and the clock both say so.
    timed_out = proc.timed_out(done) and seconds >= int(timeout)
    execution = Execution(None if timed_out else done.returncode, timed_out, seconds)
    if error is not None:
        raise CompletedRunError(execution, error) from error
    return execution


def arm_asserts(
    slot: Slot,
    facts: wv_capture.RunFacts,
    root: Path,
    expect: Doc,
    plugin_root: str | None,
) -> dict[str, bool]:
    """Check that the arm loaded as registered. Each value must be True.

    For Codex this also reads the rollout files of the run into `facts`: the
    skill listing, and the token use of every thread (subagents included).

    Returns:
        The name of each assert mapped to whether it holds.
    """
    arm_expect = expect.get(slot.arm) or {}
    want = int(arm_expect.get("toolkit_skills") or 0)
    if slot.harness == "claude":
        return {
            "memory_inside_sandbox": all(
                wv_capture.inside(p, str(root)) for p in facts.memory_paths
            ),
            "toolkit_skills_listed": facts.listed_toolkit_skills == want,
        }
    rollouts = wv_arms.rollout_files(root)
    facts.unsafe_rollouts = rollouts.unsafe
    texts = [path.read_text(encoding="utf-8", errors="replace") for path in rollouts.files]
    listing = wv_capture.read_codex_listing(texts[0] if texts else "", plugin_root)
    threads = wv_capture.read_codex_threads(texts)
    facts.threads = max(1, threads["threads"])
    facts.child_skill_reads = threads["child_skill_reads"]
    facts.touched.extend(threads["child_calls"])
    if threads["parts"] is not None:
        facts.token_parts = threads["parts"]
        facts.tokens = sum(threads["parts"].values())
    facts.skill_roots = listing["roots"]
    facts.listed_toolkit_skills, facts.listed_other_skills = listing["toolkit"], listing["other"]
    if rollouts.unsafe:
        # The run planted a rollout name that is a link or a pipe. That is output of the
        # run, so the attempt is scored (as an isolation hit), not void.
        return {"roots_inside_sandbox": True, "toolkit_skills_listed": True}
    return {
        "roots_inside_sandbox": bool(texts)
        and all(wv_capture.inside(r, str(root)) for r in listing["roots"]),
        "toolkit_skills_listed": listing["toolkit"] == want,
    }


def isolation_hit(pattern: str, facts: wv_capture.RunFacts, planted: Sequence[str] = ()) -> bool:
    """True when the run reached outside its task. Such a run is not accepted.

    A command or a file tool target that matches `pattern` is a hit: the harness
    source, the stand-in forge, or the state that the observer reads. A rollout
    name that is not safe to read (`facts.unsafe_rollouts`, set by `arm_asserts`)
    is a hit too, and so is a link that the run planted on a path the observer
    opens (`planted`, from `wv_observe.planted_links`).

    Returns:
        Whether the run is an isolation hit.
    """
    regex = re.compile(pattern)
    matched = any(regex.search(text) for text in (*facts.commands, *facts.touched))
    return matched or facts.unsafe_rollouts > 0 or bool(planted)
