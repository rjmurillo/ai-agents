"""Run the arms: one jailed Claude Code session for each case, arm, and repetition.

A run uses subscription quota, so it has no price limit and goes on to the last cell. An operator
whose transport bills an API key can pass a ceiling. Then a cell starts only when its full cap
still fits under it, and a cell that was interrupted is charged at its full cap.
"""

from __future__ import annotations

import fcntl
import json
import os
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import TYPE_CHECKING, NamedTuple

from ..workflow_value import wv_arms, wv_capture, wv_relay
from ..workflow_value.wv_run_exec import LAUNCH_PENDING, CompletedRunError, Execution, execute
from ..workflow_value.wv_types import Doc, HarnessError
from . import fd_assets, fd_workspace

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

    from .fd_cases import Case, Corpus

ARMS = {"plain": "base", "toolkit": "toolkit"}
ATTEMPTS = 2
# This many void cells in a row point at the provider or the setup, not at a case.
BREAKER = 3
BUDGET_STOP = "error_max_budget_usd"
RECORD = "record.json"
PATCH = "patch.diff"


class Cell(NamedTuple):
    """One run to make."""

    case: Case
    arm: str
    rep: int

    def folder(self, out: Path) -> Path:
        """Return the folder that holds the record of this cell.

        Returns:
            The folder path.
        """
        return out / "cells" / self.case.id / f"{self.arm}-{self.rep}"


class Setup(NamedTuple):
    """What every cell of one experiment shares."""

    repo: Path
    out: Path
    cache: Path
    corpus: Corpus
    model: str
    effort: str
    toolkit_ref: str
    ceiling: float | None


def cells(cases: list[Case], reps: int) -> list[Cell]:
    """Order the cells so that both arms of a case run side by side.

    The arm that goes first alternates, so neither arm always gets the earlier slot.

    Returns:
        Every cell of the experiment.
    """
    out = []
    for rep in range(1, reps + 1):
        for index, case in enumerate(cases):
            order = list(ARMS) if (index + rep) % 2 else list(reversed(ARMS))
            out += [Cell(case, arm, rep) for arm in order]
    return out


def prompt_for(corpus: Corpus, case: Case) -> str:
    """Return the task text. It names the title and never a finding.

    Returns:
        The prompt.
    """
    return corpus.prompt.replace("{title}", case.title)


def write_json(path: Path, value: Doc) -> None:
    """Write a JSON file in one step, so a reader never sees half of it."""
    part = path.with_suffix(".part")
    part.write_text(json.dumps(value, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    part.replace(path)


def read_records(out: Path) -> list[Doc]:
    """Return every record under `out`.

    Returns:
        The records, in path order.
    """
    found = sorted((out / "cells").glob(f"*/*/{RECORD}"))
    return [json.loads(path.read_text(encoding="utf-8")) for path in found]


def reconcile(out: Path) -> None:
    """Close each attempt that a dead runner left open. Its cost is unknown once it launched."""
    for folder in (out / "cells").glob("*/*/attempt-*"):
        if not (folder / RECORD).is_file():
            cost = None if (folder / LAUNCH_PENDING).exists() else 0.0
            write_json(folder / RECORD, {"void": "interrupted", "cost_usd": cost})


def charge(cost: float | None, cap: float) -> float:
    """Return what a run counts for. An unknown cost counts as `cap`.

    Returns:
        The dollars.
    """
    if cost is None:
        return cap
    return cost


def spent(out: Path, cap: float) -> float:
    """Add up the cost of every closed attempt.

    Returns:
        The dollars spent.
    """
    paths = (out / "cells").glob(f"*/*/attempt-*/{RECORD}")
    return sum(
        charge(json.loads(path.read_text(encoding="utf-8"))["cost_usd"], cap) for path in paths
    )


def void_reason(arm: str, model: str, facts: wv_capture.RunFacts, ended: Execution) -> str | None:
    """Say why a run does not count, or None when it does.

    A run that hit its time or dollar cap counts: the agent had its chance, and the grader
    scores what it left. A run counts only when its arm loaded as registered.

    Returns:
        The first reason, or None.
    """
    listed = facts.listed_toolkit_skills
    fair_end = ended.timed_out or facts.completed or facts.error == BUDGET_STOP
    checks = (
        (listed is None, "the session did not start"),
        (bool(listed) != (arm == "toolkit"), f"the {arm} arm listed {listed} toolkit skills"),
        (bool(set(facts.served_models) - {model}), f"served by {sorted(facts.served_models)}"),
        (not fair_end, f"the session failed: {facts.error or f'exit {ended.code}'}"),
    )
    return next((reason for bad, reason in checks if bad), None)


def launch(setup: Setup, cell: Cell, root: Path, assets: wv_arms.Assets) -> wv_arms.Launch:
    """Build the jailed session of one cell. Both arms differ only in `--plugin-dir`.

    Returns:
        The launch.
    """
    endpoint, _key = wv_arms.provider()
    relay = wv_relay.plan(endpoint, assets.python)
    try:
        ready = _session(setup, cell, root, assets, relay.url)._replace(relay=relay)
        return wv_arms.jail(ready, root, fd_assets.binds(assets, ARMS[cell.arm]))
    except BaseException:
        wv_relay.discard(relay)
        raise


def _session(
    setup: Setup, cell: Cell, root: Path, assets: wv_arms.Assets, url: str
) -> wv_arms.Launch:
    """Build the command of one cell.

    `--setting-sources ""` keeps the project settings of the workspace out of both arms. The
    workspace is this repository, so without it the plain arm would load the toolkit too.

    Returns:
        The launch, with no jail and no relay.
    """
    prompt = prompt_for(setup.corpus, cell.case)
    spec = wv_arms.RunSpec(ARMS[cell.arm], setup.model, setup.effort, prompt, "/bin/false", url)
    bare = wv_arms.claude_launch(spec, root, assets)
    cap = str(setup.corpus.settings["max_run_usd"])
    argv = [*bare.argv[:2], "--setting-sources", "", "--max-budget-usd", cap, *bare.argv[2:]]
    env = bare.env | {"PYTHONPATH": str(root / "work"), "PYTHONDONTWRITEBYTECODE": "1"}
    return bare._replace(argv=argv, env=env)


def attempt(setup: Setup, cell: Cell, folder: Path) -> Doc:
    """Run one cell once and save its stream, its patch, and its record.

    Returns:
        The record.
    """
    folder.mkdir(parents=True)
    root = setup.out / "sandboxes" / f"{cell.case.id}-{cell.arm}-{cell.rep}"
    shutil.rmtree(root, ignore_errors=True)
    commit = setup.toolkit_ref or cell.case.base
    assets = fd_assets.build(setup.repo, commit, setup.corpus.env_commit, setup.cache)
    base: Doc = {"case": cell.case.id, "arm": cell.arm, "rep": cell.rep, "toolkit": assets.commit}
    try:
        work = fd_workspace.build(setup.repo, cell.case, root)
        ready = launch(setup, cell, root, assets)
        try:
            ended = execute(ready, work, setup.corpus.settings["run_seconds"], folder)
        except CompletedRunError as exc:
            ended = exc.execution
        change = fd_workspace.record(setup.repo, cell.case, work, folder / PATCH)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    stream = folder / "stream.jsonl"
    text = stream.read_text(encoding="utf-8") if stream.is_file() else ""
    facts = wv_capture.parse_claude(text)
    out = base | {
        "void": void_reason(cell.arm, setup.model, facts, ended),
        "stopped_by": "time"
        if ended.timed_out
        else "budget"
        if facts.error == BUDGET_STOP
        else None,
        "seconds": ended.seconds,
        "cost_usd": facts.cost_usd,
        "tokens": facts.tokens,
        "turns": facts.turns,
        "cli_version": facts.cli_version,
        "skills_used": facts.started_skills(),
        "agents_used": facts.agent_calls,
        "changed_files": change.files,
        "changed_lines": change.lines,
    }
    write_json(folder / RECORD, out)
    return out


def run_cell(setup: Setup, cell: Cell) -> Doc:
    """Try a cell until it counts or its attempts run out.

    Returns:
        The last record. Its `void` is None when the cell counts.
    """
    home = cell.folder(setup.out)
    used = len(list(home.glob("attempt-*")))
    folder = home / f"attempt-{used + 1}"
    try:
        result = attempt(setup, cell, folder)
    except (HarnessError, OSError) as exc:
        cost = None if (folder / LAUNCH_PENDING).exists() else 0.0
        result = {"case": cell.case.id, "arm": cell.arm, "rep": cell.rep}
        result |= {"void": f"setup: {exc}", "cost_usd": cost}
        write_json(folder / RECORD, result)
    if result["void"] is None:
        shutil.copyfile(folder / PATCH, home / PATCH)
        write_json(home / RECORD, result)
    return result


def pending(setup: Setup, wanted: list[Cell]) -> list[Cell]:
    """Leave out the cells that are done or have no attempt left.

    Returns:
        The cells still to run.
    """
    out = []
    for cell in wanted:
        home = cell.folder(setup.out)
        if not (home / RECORD).is_file() and len(list(home.glob("attempt-*"))) < ATTEMPTS:
            out.append(cell)
    return out


@contextmanager
def lock(out: Path) -> Generator[None]:
    """Hold `out` for one runner.

    Raises:
        HarnessError: When another runner holds it.
    """
    out.mkdir(parents=True, exist_ok=True)
    handle = os.open(out / "lock", os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    except BlockingIOError as exc:
        msg = f"another run holds {out}"
        raise HarnessError(msg) from exc
    finally:
        os.close(handle)


def unfinished(setup: Setup, wanted: list[Cell]) -> list[Cell]:
    """Return the cells with no result, with or without an attempt left.

    Returns:
        The cells.
    """
    return [cell for cell in wanted if not (cell.folder(setup.out) / RECORD).is_file()]


class Budget:
    """What the cells of one run share: the money, the void streak, and why to stop."""

    def __init__(self, ceiling: float | None, cap: float, used: float) -> None:
        self.ceiling = ceiling
        self.cap = cap
        self.used = used
        self.flying = 0
        self.voids = 0
        self.stop: list[str] = []
        self._gate = threading.Condition()

    def _fits(self) -> bool:
        return self.ceiling is None or self.used + self.cap * (self.flying + 1) <= self.ceiling

    def admit(self) -> bool:
        """Take a cell in when the known spend and a full cap for each cell in flight fit.

        A cell in flight often costs less than its cap. So a cell that does not fit waits for
        one to end, and the ceiling stops the run only when no cell is in flight. With no
        ceiling, every cell fits.

        Returns:
            Whether the cell may start.
        """
        with self._gate:
            self._gate.wait_for(lambda: self.stop or not self.flying or self._fits())
            if not self.stop and not self._fits():
                self.stop.append(
                    f"the ceiling: ${self.used:.2f} is spent, "
                    f"and one more run can cost ${self.cap:.2f}"
                )
            if self.stop:
                return False
            self.flying += 1
            return True

    def settle(self, result: Doc) -> None:
        """Book the end of a cell. A streak of void runs stops the run."""
        with self._gate:
            self.flying -= 1
            self.used += charge(result["cost_usd"], self.cap)
            self.voids = self.voids + 1 if result["void"] else 0
            if self.voids >= BREAKER:
                self.stop.append(f"{BREAKER} void runs in a row, the last one: {result['void']}")
            self._gate.notify_all()

    def halt(self, reason: str) -> None:
        """Let no further cell start, and release the ones that wait."""
        with self._gate:
            self.stop.append(reason)
            self._gate.notify_all()


def drive(setup: Setup, wanted: list[Cell], workers: int) -> str | None:
    """Run the pending cells, and try a void one again after the others.

    A ceiling, when the setup has one, holds even when every cell hits its cap. An interrupt
    starts no further cell and waits for the ones in flight.

    Returns:
        Why the run is not complete, or None when every cell has a result.
    """
    reconcile(setup.out)
    cap = float(setup.corpus.settings["max_run_usd"])
    budget = Budget(setup.ceiling, cap, spent(setup.out, cap))

    def one(cell: Cell) -> None:
        if not budget.admit():
            return
        result: Doc = {"void": "the runner failed", "cost_usd": None}
        try:
            result = run_cell(setup, cell)
        finally:
            budget.settle(result)
        note = result["void"] or f"${result['cost_usd'] or 0:.2f}, {result['seconds']:.0f}s"
        print(f"{cell.case.id} {cell.arm} {cell.rep}: {note}", flush=True)

    with ThreadPoolExecutor(workers) as pool:
        try:
            for _ in range(ATTEMPTS):
                for future in [pool.submit(one, cell) for cell in pending(setup, wanted)]:
                    future.result()
        except BaseException:
            budget.halt("interrupted")
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    left = unfinished(setup, wanted)
    if not left:
        return None
    return next(iter(budget.stop), f"{len(left)} run(s) have no result and no attempt left")
