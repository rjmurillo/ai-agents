"""A held-out group, its ledger, and the commands that spend it.

Shared by the ledger lock tests. Nothing here names the lease module, so the
fault scenarios also run against the lock it replaced.
"""

from __future__ import annotations

import contextlib
import contextvars
import importlib.util
import io
import json
import multiprocessing
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, TypeAlias, TypeVar

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable

T = TypeVar("T")
Document: TypeAlias = dict[str, str | int | float | bool | None]
Outcome: TypeAlias = tuple[int, Document]

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "eval" / "optimize-artifact.py"
DAY = 86400.0
KILLED = 9
CAP = 3
_TASKS = 24
_JOIN_SECONDS = 60


def _load():
    spec = importlib.util.spec_from_file_location("optimize_artifact_lock_faults", SCRIPT)
    if spec is None or spec.loader is None:
        pytest.fail(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    # The script puts its own directory on the path. Undo that, so later tests
    # cannot import its siblings by accident.
    before = sys.path.copy()
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = before
    return module


oa = _load()
# The optimizer's private helpers, by name. The tests replace some of them.
internals = vars(oa)


def expect_equal(actual: T, expected: T) -> None:
    if actual != expected:
        pytest.fail(f"expected {expected!r}, got {actual!r}")


def expect(what: str, *, ok: bool) -> None:
    if not ok:
        pytest.fail(what)


def call(argv: list[str]) -> Outcome:
    """Run one command in process, in its own context, as a new process would.

    Returns:
        The exit code and the one JSON document the command printed.
    """
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = contextvars.copy_context().run(oa.main, argv)
    return code, json.loads(out.getvalue())


def _child(argv: list[str], answer: str) -> None:
    code, document = call(argv)
    Path(answer).write_text(json.dumps([code, document]), encoding="utf-8")


def _dying_child(argv: list[str]) -> None:
    internals["_read_results"] = lambda _path: os._exit(KILLED)
    oa.main(argv)


def revealed(outcomes: list[Outcome]) -> int:
    """Count the commands that scored the group: a report prints only a score.

    Returns:
        How many of `outcomes` show a held-out result.
    """
    return sum(bool(doc.get("compared") or "score" in doc) for _, doc in outcomes)


class Bench:
    def __init__(self, root: Path, ledgers: Path) -> None:
        self.root = root
        self.ledgers = ledgers
        every = {f"t{index}": True for index in range(_TASKS)}
        self.candidate = _results(root / "cand.json", every)
        self.incumbent = _results(root / "inc.json", every | {"t0": False, "t1": False})
        tasks, self.split = root / "tasks.txt", root / "split.json"
        tasks.write_text("\n".join(every) + "\n", encoding="utf-8")
        drawn = ["--tasks", str(tasks), "--seed", "s", "--test-ratio", "0.25"]
        expect_equal(call(["split", *drawn, "--out", str(self.split)])[0], 0)
        record = json.loads(self.split.read_text(encoding="utf-8"))
        self.fingerprint = record["fingerprint"]
        self.key = internals["_holdout_key"](record)
        self.report_key = internals["_holdout_key"](record, "test")
        self.lock = ledgers / f"{self.key}.lock"

    def gate(self) -> list[str]:
        files = ["--incumbent", str(self.incumbent), "--candidate", str(self.candidate)]
        budget = ["--max-consultations", str(CAP), "--incumbent-fingerprint", self.fingerprint]
        return ["gate", *files, "--split", str(self.split), *budget]

    def report(self) -> list[str]:
        return ["report", "--results", str(self.candidate), "--split", str(self.split)]

    def kill_a_gate(self) -> None:
        child = multiprocessing.get_context("spawn").Process(
            target=_dying_child, args=(self.gate(),)
        )
        child.start()
        child.join(_JOIN_SECONDS)
        expect_equal(child.exitcode, KILLED)
        expect("the killed gate was expected to leave its lock", ok=self.lock.exists())

    def race(self, gates: int) -> list[Outcome]:
        spawn = multiprocessing.get_context("spawn")
        answers = [self.root / f"answer-{index}.json" for index in range(gates)]
        children = [spawn.Process(target=_child, args=(self.gate(), str(a))) for a in answers]
        for child in children:
            child.start()
        for child in children:
            child.join(_JOIN_SECONDS)
        pairs = [json.loads(answer.read_text(encoding="utf-8")) for answer in answers]
        return [(code, document) for code, document in pairs]

    def age(self, seconds: float) -> None:
        then = self.lock.stat().st_mtime - seconds
        os.utime(self.lock, (then, then))

    def spent(self) -> int:
        return _count(self.ledgers / f"{self.key}.ledger")

    def reports_spent(self) -> int:
        return _count(self.ledgers / f"{self.report_key}.test-ledger")


def _count(path: Path) -> int:
    if not path.exists():
        return 0
    return int(json.loads(path.read_text(encoding="utf-8"))["consultations"])


def _results(path: Path, results: dict[str, bool]) -> Path:
    provenance = {
        "schema": internals["_PROVENANCE_SCHEMA"],
        "extractor_version": internals["_EXTRACTOR_VERSION"],
        "input_path": path.name,
        "input_digest": "0" * 64,
        "results_digest": internals["_results_digest"](results),
        "upstream_scorer": "test",
        "upstream_model": "test-model",
        "upstream_seed": "test-seed",
        "kind": "agent",
        "group": "all",
        "variant": "agent",
        "reduce": internals["_DEFAULT_REDUCER"],
        "pass_threshold": 1.0,
    }
    envelope = {
        "schema": "optimizer-results/1",
        "corpus": None,
        "provenance": provenance,
        "results": results,
    }
    path.write_text(json.dumps(envelope), encoding="utf-8")
    return path


def once_before(monkeypatch: pytest.MonkeyPatch, name: str, action: Callable[[], None]) -> None:
    """Run `action` once, just before the first call to the optimizer's `name`."""
    real, pending = internals[name], [action]

    def paused(*args: str) -> str:
        if pending:
            pending.pop()()
        return real(*args)

    monkeypatch.setitem(internals, name, paused)


def make_bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Bench:
    ledgers, work = tmp_path / "ledgers", tmp_path / "work"
    ledgers.mkdir()
    work.mkdir()
    monkeypatch.setenv("EVAL_LEDGER_DIR", str(ledgers))
    return Bench(work, ledgers)
