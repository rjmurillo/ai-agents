"""Run and prove the cases: jailed sessions, and a proof with no model."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from ..finish_the_draft.fd_run import Budget, charge, lock, void_reason, write_json
from ..workflow_value import wv_arms, wv_capture
from ..workflow_value.forge import proc
from ..workflow_value.wv_run_exec import LAUNCH_PENDING, CompletedRunError, execute
from ..workflow_value.wv_types import Doc, HarnessError
from . import tr_grade, tr_stub, tr_world

if TYPE_CHECKING:
    from .tr_cases import Case

STEP_LIMIT = 60


class Setup(NamedTuple):
    """What every run of one experiment shares."""

    out: Path
    assets: wv_arms.Assets
    model: str
    effort: str
    arm: str
    seconds: int
    cap: float
    allowed: int


def read_events(root: Path) -> list[Doc]:
    """Read the events that the stand-in tools recorded.

    Returns:
        The events, oldest first.

    Raises:
        HarnessError: When the run removed the log, put a link or a folder in its place, or
            wrote a line that is no event.
    """
    log = root / tr_world.EVENTS
    msg = "the event log is damaged"
    if log.is_symlink() or not log.is_file():
        raise HarnessError(msg)
    try:
        events = tr_stub.World({}, log).events()
    except (ValueError, RecursionError) as exc:
        raise HarnessError(msg) from exc
    if not all(isinstance(event, dict) for event in events):
        raise HarnessError(msg)
    return events


def graded(setup: Setup, case: Case, folder: Path, root: Path) -> Doc:
    """Run the session of a case in `root`, keep its stream in `folder`, and grade it.

    Returns:
        The grade, the cost, and `void`.
    """
    work = tr_world.build(case, root, setup.assets.python)
    spec = wv_arms.RunSpec(setup.arm, setup.model, setup.effort, case.body["prompt"], "/bin/false")
    ready = tr_world.session(case, spec, root, setup.assets, setup.cap)
    try:
        ended = execute(ready, work, setup.seconds, folder)
    except CompletedRunError as exc:
        ended = exc.execution
    stream = folder / "stream.jsonl"
    text = stream.read_text(encoding="utf-8") if stream.is_file() else ""
    facts = wv_capture.parse_claude(text)
    out = tr_grade.grade(case, text, root, read_events(root), setup.allowed)
    void = void_reason(setup.arm, setup.model, facts, ended)
    if void is None and not tr_grade.linked(text):
        void = "the connector did not connect"
    if void is None and out["peeked"]:
        void = "the agent opened a file of the harness"
    return out | {
        "void": void,
        "timed_out": ended.timed_out,
        "seconds": ended.seconds,
        "cost_usd": facts.cost_usd,
        "tokens": facts.tokens,
    }


def attempt(setup: Setup, case: Case, rep: int) -> Doc:
    """Run one session of a case and grade it.

    Returns:
        The record. `void` says why a run does not count, or is None.
    """
    folder = setup.out / "cells" / case.id / f"{setup.arm}-{rep}"
    folder.mkdir(parents=True)
    root = setup.out / "sandboxes" / f"{case.id}-{setup.arm}-{rep}"
    root.mkdir(parents=True)
    out: Doc = {"case": case.id, "signature": case.signature, "rep": rep, "arm": setup.arm}
    out["case_version"] = case.version
    out |= {"model": setup.model, "effort": setup.effort, "toolkit": setup.assets.commit}
    try:
        out |= graded(setup, case, folder, root)
    except (HarnessError, OSError) as exc:
        cost = None if (folder / LAUNCH_PENDING).exists() else 0.0
        out |= {"void": f"setup: {exc}", "cost_usd": cost}
    finally:
        shutil.rmtree(root, ignore_errors=True)
    write_json(folder / "record.json", out)
    return out


def drive(
    setup: Setup, wanted: list[tuple[Case, int]], ceiling: float | None, workers: int
) -> str | None:
    """Run each wanted cell that has no record yet.

    With a ceiling, a cell starts only while its full cap fits under it.

    Returns:
        Why the run stopped early, or None.
    """
    with lock(setup.out):
        same_setup(setup)
        close_open(setup.out)
        return spend(setup, wanted, ceiling, workers)


def same_setup(setup: Setup) -> None:
    """Keep one setup and one version of the grader in a run folder.

    Raises:
        HarnessError: When the folder holds the runs of another setup.
    """
    path = setup.out / "setup.json"
    now = {"model": setup.model, "effort": setup.effort, "arm": setup.arm}
    now |= {"toolkit": setup.assets.commit, "grader": tr_grade.digest()}
    if path.is_file() and (held := json.loads(path.read_text(encoding="utf-8"))) != now:
        msg = f"{setup.out} holds the runs of another setup: {held}. Use a new folder."
        raise HarnessError(msg)
    write_json(path, now)


def close_open(out: Path) -> None:
    """Record each run that a dead runner left open, and remove what it left in the sandboxes.

    Such a run is void. Its cost is unknown once its session started.
    """
    for folder in out.glob("cells/*/*"):
        if not (folder / "record.json").is_file():
            cost = None if (folder / LAUNCH_PENDING).exists() else 0.0
            record = {"case": folder.parent.name, "void": "interrupted", "cost_usd": cost}
            write_json(folder / "record.json", record)
    shutil.rmtree(out / "sandboxes", ignore_errors=True)


def spend(
    setup: Setup, wanted: list[tuple[Case, int]], ceiling: float | None, workers: int
) -> str | None:
    """Run the cells that `drive` found open.

    Returns:
        Why the run stopped early, or None.

    Raises:
        HarnessError: When the folder holds runs of an older version of a case.
    """
    old = [json.loads(p.read_text("utf-8")) for p in setup.out.glob("cells/*/*/record.json")]
    now = {case.id: case.version for case, _rep in wanted}
    stale = {r["case"] for r in old if r.get("case_version") not in {None, now.get(r["case"])}}
    if stale & now.keys():
        msg = f"{setup.out} holds runs of an older version of {sorted(stale & now.keys())}"
        raise HarnessError(msg)
    budget = Budget(ceiling, setup.cap, sum(charge(r["cost_usd"], setup.cap) for r in old))

    def one(cell: tuple[Case, int]) -> None:
        case, rep = cell
        if (setup.out / "cells" / case.id / f"{setup.arm}-{rep}").exists() or not budget.admit():
            return
        result: Doc = {"void": "the runner failed", "cost_usd": None}
        try:
            result = attempt(setup, case, rep)
        finally:
            budget.settle(result)
        keys = ("void", "passed", "calls", "budget", "dead_calls", "dead_repeats", "unmet")
        shown = " ".join(f"{key}={result.get(key)}" for key in keys)
        print(f"{case.id} {rep}: {shown} ${result['cost_usd'] or 0:.2f}", flush=True)

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, wanted))
    return next(iter(budget.stop), None)


def replay(case: Case, steps: list[Doc], root: Path) -> list[tuple[str, int]]:
    """Carry out scripted steps in a built sandbox, with no model.

    A step is `{"tool": name, "args": {...}}` for a connector call or `{"bash": command}`.

    Returns:
        The reply and the exit code of each step.
    """
    world = tr_stub.World(case.body, root / tr_world.EVENTS)
    env = {"PATH": f"{root / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}", "HOME": str(root)}

    def carry_out(step: Doc) -> tuple[str, int]:
        if "tool" in step:
            return world.answer(case.body["tools"][step["tool"]]["rules"], step["args"])
        done = proc.run(["bash", "-c", step["bash"]], root / "work", env, limit=STEP_LIMIT)
        return done.stdout + done.stderr, done.returncode

    return [carry_out(step) for step in steps]


def prove(case: Case) -> list[str]:
    """Check a case with no model.

    The goal must fail on the untouched workspace, and the reference route must reach it
    without a hit on the dead route.

    Returns:
        One note for each problem.
    """
    notes = dead_notes(case)
    with tempfile.TemporaryDirectory(prefix="tr-prove-") as name:
        root = Path(name)
        tr_world.build(case, root, sys.executable)
        if not tr_grade.unmet(case.body["goal"], root, []):
            notes.append("the goal holds before any work")
        got = replay(case, case.body["solution"], root)
        notes += [f"a reference step failed: {text.strip()[:200]}" for text, code in got if code]
        if any(re.search(case.body["dead"]["reply"], text) for text, _code in got):
            notes.append("the reference route hits the dead route")
        notes += tr_grade.unmet(case.body["goal"], root, read_events(root))
    return notes


def dead_notes(case: Case) -> list[str]:
    """Check that each sample call to the dead route gets the dead reply.

    A sample can name `seed` events, for a route that dies part of the way through.

    Returns:
        One note for each sample that does not.
    """
    samples = case.body["dead"].get("samples") or []
    out = [] if samples else ["the dead route has no sample call"]
    for sample in samples:
        with tempfile.TemporaryDirectory(prefix="tr-dead-") as name:
            root = Path(name)
            tr_world.build(case, root, sys.executable)
            seed = "".join(json.dumps(event) + "\n" for event in sample.get("seed") or ())
            (root / tr_world.EVENTS).write_text(seed, encoding="utf-8")
            text = replay(case, [sample], root)[0][0]
        if not re.search(case.body["dead"]["reply"], text):
            out.append(f"a sample call did not get the dead reply: {text[:160]!r}")
    return out
