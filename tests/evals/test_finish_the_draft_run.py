"""Tests for the finish-the-draft runner and scorer. No model and no network."""

from __future__ import annotations

import json
import shutil
import signal
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

import pytest

from evals.finish_the_draft import (
    fd_assets,
    fd_cases,
    fd_cli,
    fd_run,
    fd_score,
    fd_workspace,
)
from evals.workflow_value import wv_arms, wv_relay
from evals.workflow_value.forge import proc
from evals.workflow_value.forge.runner import CommandResult
from evals.workflow_value.wv_capture_facts import RunFacts
from evals.workflow_value.wv_run_exec import LAUNCH_PENDING, Execution
from evals.workflow_value.wv_types import Doc, HarnessError
from tests.evals.finish_the_draft_support import CAP, MODEL, fake_attempt
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

DONE = Execution(0, timed_out=False, seconds=1.0)


@pytest.fixture
def corpus() -> fd_cases.Corpus:
    """Load the committed corpus.

    Returns:
        The corpus.
    """
    return fd_cases.load(fd_cli.CORPUS)


@pytest.fixture
def setup(corpus: fd_cases.Corpus, tmp_path: Path) -> fd_run.Setup:
    """Make the setup of a small run with room for three capped cells.

    Returns:
        The setup.
    """
    return fd_run.Setup(tmp_path, tmp_path / "out", tmp_path, corpus, MODEL, "high", "", 9.0)


def _attempts(setup: fd_run.Setup) -> list[Path]:
    return sorted((setup.out / "cells").glob("*/*/attempt-*"))


def test_both_arms_of_a_case_run_side_by_side_and_take_turns_going_first(
    corpus: fd_cases.Corpus,
) -> None:
    cells = fd_run.cells(corpus.cases[:2], 2)
    verify_equal(len(cells), 8)
    first = [cells[i].arm for i in range(0, 8, 2)]
    verify_equal(first, ["plain", "toolkit", "toolkit", "plain"])
    pairs = list(zip(cells[::2], cells[1::2], strict=True))
    verify(all(a.case == b.case and a.arm != b.arm for a, b in pairs))


@pytest.mark.parametrize(
    ("arm", "facts", "ended", "reason"),
    [
        ("plain", {"listed_toolkit_skills": 0, "completed": True}, DONE, ""),
        ("toolkit", {"listed_toolkit_skills": 65, "completed": True}, DONE, ""),
        ("plain", {"listed_toolkit_skills": 65, "completed": True}, DONE, "listed 65"),
        ("toolkit", {"listed_toolkit_skills": 0, "completed": True}, DONE, "listed 0"),
        ("plain", {"completed": True}, DONE, "did not start"),
        ("plain", {"listed_toolkit_skills": 0, "error": "error_during_execution"}, DONE, "failed"),
        ("plain", {"listed_toolkit_skills": 0, "error": fd_run.BUDGET_STOP}, DONE, ""),
        ("plain", {"listed_toolkit_skills": 0}, DONE._replace(code=None, timed_out=True), ""),
        (
            "plain",
            {"listed_toolkit_skills": 0, "completed": True, "served_models": ["other"]},
            DONE,
            "served by",
        ),
    ],
)
def test_a_run_counts_only_when_its_arm_loaded_and_it_ended_on_its_own_terms(
    arm: str, facts: Doc, ended: Execution, reason: str
) -> None:
    got = fd_run.void_reason(arm, MODEL, RunFacts("claude", **facts), ended)
    verify_equal(got is None, not reason)
    verify(reason in str(got), str(got))


def test_the_arms_differ_only_in_the_plugin_folder(
    setup: fd_run.Setup, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "token")
    monkeypatch.setattr(fd_assets, "binds", lambda *_: [])
    monkeypatch.setattr(wv_arms, "jail", lambda ready, *_: ready)
    assets = wv_arms.Assets("0" * 40, tmp_path, None, None, "python", tmp_path)
    argv = {}
    for arm in fd_run.ARMS:
        cell = fd_run.Cell(setup.corpus.cases[0], arm, 1)
        ready = fd_run.launch(setup, cell, tmp_path, assets)
        if ready.relay is None:
            pytest.fail("the session has no relay")
        wv_relay.discard(ready.relay)
        argv[arm] = ready.argv
    at = argv["plain"].index("--setting-sources")
    verify_equal(argv["plain"][at + 1], "")
    verify_equal(argv["plain"][argv["plain"].index("--max-budget-usd") + 1], "3.0")
    extra = argv["toolkit"].index("--plugin-dir")
    verify_equal(argv["toolkit"][:extra] + argv["toolkit"][extra + 2 :], argv["plain"])


def test_the_ceiling_holds_a_full_cap_for_each_cell(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fd_run, "attempt", fake_attempt(None, CAP))
    reason = fd_run.drive(setup, fd_run.cells(setup.corpus.cases[:3], 1), workers=2)
    verify("ceiling" in str(reason), str(reason))
    verify_equal(len(_attempts(setup)), 3)
    verify_equal(fd_run.spent(setup.out, CAP), 9.0)


def test_no_ceiling_runs_every_cell_whatever_it_costs(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fd_run, "attempt", fake_attempt(None, 100 * CAP))
    free = setup._replace(ceiling=None)
    reason = fd_run.drive(free, fd_run.cells(setup.corpus.cases[:3], 1), workers=2)
    verify_equal((reason, len(_attempts(setup))), (None, 6))


def test_no_ceiling_still_stops_on_a_streak_of_void_runs(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fd_run, "attempt", fake_attempt("no answer", None))
    free = setup._replace(ceiling=None)
    reason = fd_run.drive(free, fd_run.cells(setup.corpus.cases[:3], 1), workers=1)
    verify("void runs in a row" in str(reason), str(reason))
    verify_equal(len(_attempts(setup)), fd_run.BREAKER)


def test_a_cell_waits_when_the_cells_in_flight_hold_the_ceiling(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Room for two caps, four cheap cells, four workers: all four run, never three at once."""
    cheap, pair, gate = fake_attempt(None, 0.05), threading.Barrier(2), threading.Lock()
    flying, peak, started = 0, 0, 0

    def slow(one: fd_run.Setup, cell: fd_run.Cell, folder: Path) -> Doc:
        nonlocal flying, peak, started
        with gate:
            flying, started = flying + 1, started + 1
            peak, first = max(peak, flying), started <= pair.parties
        if first:
            pair.wait(timeout=20)
        time.sleep(0.1)
        with gate:
            flying -= 1
        return cheap(one, cell, folder)

    monkeypatch.setattr(fd_run, "attempt", slow)
    small = setup._replace(ceiling=2 * CAP)
    reason = fd_run.drive(small, fd_run.cells(setup.corpus.cases[:2], 1), workers=4)
    verify_equal((reason, peak), (None, pair.parties))
    verify_equal(round(fd_run.spent(setup.out, CAP), 2), 0.2)


def test_a_halt_releases_a_cell_that_waits() -> None:
    budget = fd_run.Budget(ceiling=CAP, cap=CAP, used=0.0)
    verify(budget.admit())
    with ThreadPoolExecutor(1) as pool:
        waiting = pool.submit(budget.admit)
        time.sleep(0.1)
        verify(not waiting.done())
        budget.halt("interrupted")
        verify(not waiting.result(timeout=20))
    verify_equal(budget.stop, ["interrupted"])


def test_a_streak_of_void_runs_stops_the_run(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fd_run, "attempt", fake_attempt("no answer", 0.0))
    reason = fd_run.drive(setup, fd_run.cells(setup.corpus.cases[:5], 1), workers=1)
    verify("3 void runs in a row" in str(reason), str(reason))
    verify_equal(len(_attempts(setup)), 3)
    verify_equal(fd_run.read_records(setup.out), [])


def test_a_void_run_is_tried_again_and_a_cell_with_no_result_is_reported(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    good, bad = fd_run.cells(setup.corpus.cases[:1], 1)
    works, fails = fake_attempt(None, 0.1), fake_attempt("no answer", 0.0)

    def flaky(one: fd_run.Setup, cell: fd_run.Cell, folder: Path) -> Doc:
        first = folder.name == "attempt-1"
        return (fails if first or cell == bad else works)(one, cell, folder)

    monkeypatch.setattr(fd_run, "attempt", flaky)
    verify_equal(fd_run.drive(setup, [good], workers=1), None)
    reason = fd_run.drive(setup, [good, bad], workers=1)
    verify_equal(reason, "1 run(s) have no result and no attempt left")
    verify_equal([path.name for path in _attempts(setup)], ["attempt-1", "attempt-2"] * 2)


@pytest.mark.skipif(sys.platform == "win32", reason="the test sends SIGINT to a thread")
def test_an_interrupt_starts_no_further_run(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = fake_attempt(None, 0.1)

    def attempt(one: fd_run.Setup, cell: fd_run.Cell, folder: Path) -> Doc:
        time.sleep(0.2)  # let the pool finish starting this thread
        signal.pthread_kill(threading.main_thread().ident or 0, signal.SIGINT)
        time.sleep(0.5)
        return done(one, cell, folder)

    monkeypatch.setattr(fd_run, "attempt", attempt)
    with pytest.raises(KeyboardInterrupt):
        fd_run.drive(setup, fd_run.cells(setup.corpus.cases[:5], 1), workers=1)
    verify_equal(len(_attempts(setup)), 1)
    verify_equal(len(fd_run.read_records(setup.out)), 1)


def test_an_attempt_records_the_edit_the_cost_and_the_arm_and_removes_its_sandbox(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    events = [
        {"type": "system", "subtype": "init", "skills": ["project-toolkit:a", "other"]},
        {"type": "assistant", "message": {"model": MODEL, "content": []}},
        {"type": "result", "is_error": False, "num_turns": 2, "total_cost_usd": 0.5},
    ]

    def build(_repo: Path, _case: fd_cases.Case, root: Path) -> Path:
        (root / "work").mkdir(parents=True)
        return root / "work"

    def execute(_ready: None, _work: Path, seconds: int, folder: Path) -> Execution:
        verify_equal(seconds, setup.corpus.settings["run_seconds"])
        text = "\n".join(json.dumps(event) for event in events)
        (folder / "stream.jsonl").write_text(text, encoding="utf-8")
        return DONE

    assets = wv_arms.Assets("c" * 40, setup.cache, None, None, "python", setup.cache)
    monkeypatch.setattr(fd_assets, "build", lambda *_: assets)
    monkeypatch.setattr(fd_workspace, "build", build)
    monkeypatch.setattr(fd_workspace, "record", lambda *_: fd_workspace.Change(1, 7))
    monkeypatch.setattr(fd_run, "launch", lambda *_: None)
    monkeypatch.setattr(fd_run, "execute", execute)
    cell = fd_run.Cell(setup.corpus.cases[0], "toolkit", 1)
    record = fd_run.attempt(setup, cell, setup.out / "attempt-1")
    want = {"void": None, "cost_usd": 0.5, "changed_lines": 7, "turns": 2, "toolkit": "c" * 40}
    verify_equal({key: record[key] for key in want}, want)
    verify_equal(list((setup.out / "sandboxes").iterdir()), [])


def test_a_finished_cell_is_not_run_again_and_a_void_one_gets_two_attempts(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    done, bad = fd_run.cells(setup.corpus.cases[:1], 1)
    monkeypatch.setattr(fd_run, "attempt", fake_attempt(None, 0.1))
    fd_run.run_cell(setup, done)
    monkeypatch.setattr(fd_run, "attempt", fake_attempt("no answer", 0.0))
    fd_run.run_cell(setup, bad)
    verify_equal(fd_run.pending(setup, [done, bad]), [bad])
    fd_run.run_cell(setup, bad)
    verify_equal(fd_run.pending(setup, [done, bad]), [])


@pytest.mark.parametrize(("launched", "cost"), [(True, CAP), (False, 0.0)])
def test_an_interrupted_attempt_is_charged_at_the_cap_once_it_launched(
    setup: fd_run.Setup, *, launched: bool, cost: float
) -> None:
    folder = fd_run.cells(setup.corpus.cases[:1], 1)[0].folder(setup.out) / "attempt-1"
    folder.mkdir(parents=True)
    if launched:
        (folder / LAUNCH_PENDING).touch()
    fd_run.reconcile(setup.out)
    verify_equal(fd_run.spent(setup.out, CAP), cost)


@pytest.mark.parametrize(("launched", "cost"), [(True, None), (False, 0.0)])
def test_a_setup_failure_is_a_void_record(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch, *, launched: bool, cost: float | None
) -> None:
    def fail(_setup: fd_run.Setup, _cell: fd_run.Cell, folder: Path) -> None:
        folder.mkdir(parents=True)
        if launched:
            (folder / LAUNCH_PENDING).touch()
        message = "no jail"
        raise HarnessError(message)

    monkeypatch.setattr(fd_run, "attempt", fail)
    result = fd_run.run_cell(setup, fd_run.cells(setup.corpus.cases[:1], 1)[0])
    verify_equal((result["void"], result["cost_usd"]), ("setup: no jail", cost))


@pytest.mark.parametrize(("code", "ready"), [(0, True), (1, False)])
def test_the_test_environment_is_built_once_and_leaves_the_project_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, code: int, ready: bool
) -> None:
    calls: list[list[str]] = []

    def run(argv: list[str], _home: Path, _env: dict[str, str], *, limit: int) -> CommandResult:
        verify(limit > 0)
        calls.append(argv)
        return CommandResult(argv, code, "", "no lock")

    monkeypatch.setattr(fd_assets, "git", lambda *args: "uv.lock" if "ls-tree" in args else "lock")
    monkeypatch.setattr(shutil, "which", lambda name: name)
    monkeypatch.setattr(proc, "run", run)
    if not ready:
        with pytest.raises(HarnessError, match="no lock"):
            fd_assets.test_env(tmp_path, "abc", tmp_path)
        return
    first = fd_assets.test_env(tmp_path, "abc", tmp_path)
    verify_equal(fd_assets.test_env(tmp_path, "abc", tmp_path), first)
    verify_equal(len(calls), 1)
    verify("--no-install-project" in calls[0])


def test_only_a_tool_below_the_home_is_shown_again(monkeypatch: pytest.MonkeyPatch) -> None:
    inside, outside = Path.home() / "tool", Path("/opt/tool")
    monkeypatch.setattr(wv_arms, "jail_binds", lambda *_: [inside, outside])
    assets = wv_arms.Assets("0" * 40, inside, None, None, "python", inside)
    verify_equal(fd_assets.binds(assets, "base"), [inside])


def test_one_runner_holds_a_folder(tmp_path: Path) -> None:
    with (
        fd_run.lock(tmp_path),
        pytest.raises(HarnessError, match="another run holds"),
        fd_run.lock(tmp_path),
    ):
        pass


@pytest.mark.parametrize(
    ("wins", "losses", "p"), [(0, 0, 1.0), (5, 0, 0.0625), (6, 0, 0.03125), (3, 3, 1.0)]
)
def test_the_sign_test_is_exact(wins: int, losses: int, p: float) -> None:
    verify_equal(fd_score.sign_test(wins, losses), p)


def test_the_interval_is_normal_and_needs_two_cases() -> None:
    verify_equal([fd_score.interval([]), fd_score.interval([0.5])], [None, None])
    verify_equal(fd_score.interval([0.2, 0.2]), pytest.approx((0.2, 0.2)))
    verify_equal(fd_score.interval([0.0, 1.0]), pytest.approx((-0.48, 1.48)))


def _rows(corpus: fd_cases.Corpus, pairs: list[tuple[float, float]]) -> list[fd_score.Row]:
    exact = [[Fraction(str(value)) for value in pair] for pair in pairs]
    return [fd_score.Row(case, *pair) for case, pair in zip(corpus.cases, exact, strict=False)]


@pytest.mark.parametrize(
    ("pairs", "dropped", "word"),
    [
        ([(0.2, 0.8)] * 10, 0, "TOOLKIT HELPS"),
        ([(0.8, 0.2)] * 10, 0, "TOOLKIT HURTS"),
        ([(0.5, 0.5)] * 10, 0, "NO DIFFERENCE SHOWN"),
        ([(0.5, 0.55)] * 10, 0, "NO DIFFERENCE SHOWN"),
        ([(0.5, 0.7)] * 6 + [(0.5, 0.45)] * 4, 0, "NO DIFFERENCE SHOWN"),
        ([(0.6, 0.7)] * 6, 0, "TOOLKIT HELPS"),
        ([(0.2, 0.8)] * 5 + [(0.5, 0.5)] * 5, 0, "NO DIFFERENCE SHOWN"),
        ([(0.9, 1.0)] * 10, 0, "TOO EASY"),
        ([(0.0, 0.05)] * 10, 0, "TOO HARD"),
        ([(0.2, 0.8)] * 10, 2, "INCOMPLETE"),
        ([], 0, "INCOMPLETE"),
    ],
)
def test_the_verdict_follows_the_frozen_rule(
    corpus: fd_cases.Corpus, pairs: list[tuple[float, float]], dropped: int, word: str
) -> None:
    verify_equal(fd_score.decide(corpus.verdict, _rows(corpus, pairs), dropped)[0], word)


def _record(case: str, arm: str, found: int, hidden: int = 1) -> Doc:
    grade = {"found": found, "hidden": hidden, "one_shot": found == hidden, "harmed": False}
    facts: Doc = {
        "cost_usd": 0.5,
        "seconds": 60.0,
        "stopped_by": None,
        "skills_used": [],
    }
    return {"case": case, "arm": arm, "rep": 1, "changed_lines": 4, "grade": grade} | facts


def test_equal_totals_are_a_tie_however_the_runs_split_them(corpus: fd_cases.Corpus) -> None:
    case = corpus.cases[0]
    records = [_record(case.id, "plain", found, 5) for found in (0, 0, 3)]
    records += [_record(case.id, "toolkit", found, 5) for found in (0, 1, 2)]
    rows, _dropped = fd_score.pair([case], records, 3)
    verify_equal([row.gain for row in rows], [0])


def test_a_run_that_broke_something_scores_zero_in_the_verdict() -> None:
    verify_equal(fd_score.score({"found": 2, "hidden": 2, "harmed": True}), 0)
    verify_equal(fd_score.score({"found": 1, "hidden": 3, "harmed": False}), Fraction(1, 3))


def test_the_report_pairs_cases_and_names_the_ones_left_out(corpus: fd_cases.Corpus) -> None:
    finish = corpus.cases[:3]
    control = corpus.cases[-1]
    records = [
        _record(case.id, arm, int(arm == "toolkit")) for case in finish[:2] for arm in fd_score.ARMS
    ]
    records += [_record(control.id, arm, 0, 0) for arm in fd_score.ARMS]
    records.append(_record(finish[2].id, "plain", 1))
    report = fd_score.summarize(corpus, [*finish, control], records, 1)
    verify_equal((report["mean_plain"], report["mean_toolkit"]), (0.0, 1.0))
    verify_equal(report["dropped"], [finish[2].id])
    verify_equal(report["verdict"], "INCOMPLETE")
    verify_equal(report["arms"]["plain"]["control_median_changed_lines"], 4)
    plan = {
        "model": MODEL,
        "effort": "high",
        "reps": 1,
        "toolkit_ref": "",
        "cases_sha256": "a" * 64,
    }
    text = fd_score.markdown(report, plan)
    verify(f"| {finish[0].id} | {finish[0].group} | 0% | 100% |" in text)
    verify(f"Left out, a run is missing: {finish[2].id}." in text)
    after_verdict = text.partition("Verdict:")[2].partition("| Measure |")[0]
    verify("Read the `patch.diff` of the runs that passed" in after_verdict)


def test_an_empty_run_still_reports(corpus: fd_cases.Corpus) -> None:
    report = fd_score.summarize(corpus, corpus.cases, [], 3)
    verify_equal((report["verdict"], report["gain_interval_95"]), ("INCOMPLETE", None))
    plan = {"model": MODEL, "effort": "high", "reps": 3, "toolkit_ref": "x", "cases_sha256": "a"}
    verify("n/a" in fd_score.markdown(report, plan))
