"""Tests for the finish-the-draft runner, scorer, and command line. No model and no network."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from evals.finish_the_draft import (
    fd_assets,
    fd_cases,
    fd_cli,
    fd_corpus,
    fd_grade,
    fd_run,
    fd_score,
    fd_workspace,
)
from evals.workflow_value import wv_arms, wv_relay
from evals.workflow_value.forge import proc
from evals.workflow_value.forge.runner import CommandResult
from evals.workflow_value.wv_capture_facts import RunFacts
from evals.workflow_value.wv_run_exec import LAUNCH_PENDING, Execution
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require_equal

MODEL = "claude-sonnet-5-5"
DONE = Execution(0, timed_out=False, seconds=1.0)
CAP = 3.0


@pytest.fixture
def corpus() -> fd_cases.Corpus:
    """Load the committed corpus."""
    return fd_cases.load(fd_cli.CASES)


@pytest.fixture
def setup(corpus: fd_cases.Corpus, tmp_path: Path) -> fd_run.Setup:
    """Make the setup of a small run with room for three capped cells."""
    return fd_run.Setup(tmp_path, tmp_path / "out", tmp_path, corpus, MODEL, "high", "", 9.0)


def _attempts(setup: fd_run.Setup) -> list[Path]:
    return sorted((setup.out / "cells").glob("*/*/attempt-*"))


def _fake_attempt(void: str | None, cost: float | None) -> Any:
    def attempt(_setup: fd_run.Setup, cell: fd_run.Cell, folder: Path) -> dict[str, Any]:
        folder.mkdir(parents=True)
        (folder / fd_run.PATCH).write_text("", encoding="utf-8")
        record = {"case": cell.case.id, "arm": cell.arm, "rep": cell.rep}
        record |= {"void": void, "cost_usd": cost, "seconds": 1.0}
        fd_run.write_json(folder / fd_run.RECORD, record)
        return record

    return attempt


def test_both_arms_of_a_case_run_side_by_side_and_take_turns_going_first(
    corpus: fd_cases.Corpus,
) -> None:
    cells = fd_run.cells(corpus.cases[:2], 2)
    require_equal(len(cells), 8)
    first = [cells[i].arm for i in range(0, 8, 2)]
    require_equal(first, ["plain", "toolkit", "toolkit", "plain"])
    assert all(
        a.case == b.case and a.arm != b.arm for a, b in zip(cells[::2], cells[1::2], strict=True)
    )


@pytest.mark.parametrize(
    ("arm", "facts", "ended", "reason"),
    [
        ("plain", {"listed_toolkit_skills": 0, "completed": True}, DONE, None),
        ("toolkit", {"listed_toolkit_skills": 65, "completed": True}, DONE, None),
        ("plain", {"listed_toolkit_skills": 65, "completed": True}, DONE, "listed 65"),
        ("toolkit", {"listed_toolkit_skills": 0, "completed": True}, DONE, "listed 0"),
        ("plain", {"completed": True}, DONE, "did not start"),
        ("plain", {"listed_toolkit_skills": 0, "error": "error_during_execution"}, DONE, "failed"),
        ("plain", {"listed_toolkit_skills": 0, "error": fd_run.BUDGET_STOP}, DONE, None),
        ("plain", {"listed_toolkit_skills": 0}, DONE._replace(code=None, timed_out=True), None),
        (
            "plain",
            {"listed_toolkit_skills": 0, "completed": True, "served_models": ["other"]},
            DONE,
            "served by",
        ),
    ],
)
def test_a_run_counts_only_when_its_arm_loaded_and_it_ended_on_its_own_terms(
    arm: str, facts: dict[str, Any], ended: Execution, reason: str | None
) -> None:
    got = fd_run.void_reason(arm, MODEL, RunFacts("claude", **facts), ended)
    assert (got is None) if reason is None else (got is not None and reason in got)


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
        assert ready.relay is not None
        wv_relay.discard(ready.relay)
        argv[arm] = ready.argv
    at = argv["plain"].index("--setting-sources")
    require_equal(argv["plain"][at + 1], "")
    require_equal(argv["plain"][argv["plain"].index("--max-budget-usd") + 1], "3.0")
    extra = argv["toolkit"].index("--plugin-dir")
    require_equal(argv["toolkit"][:extra] + argv["toolkit"][extra + 2 :], argv["plain"])


def test_the_ceiling_holds_a_full_cap_for_each_cell(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fd_run, "attempt", _fake_attempt(None, CAP))
    reason = fd_run.drive(setup, fd_run.cells(setup.corpus.cases[:3], 1), workers=2)
    assert reason is not None
    assert "ceiling" in reason
    require_equal(len(_attempts(setup)), 3)
    require_equal(fd_run.spent(setup.out, CAP), 9.0)


def test_a_streak_of_void_runs_stops_the_run(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fd_run, "attempt", _fake_attempt("no answer", 0.0))
    reason = fd_run.drive(setup, fd_run.cells(setup.corpus.cases[:5], 1), workers=1)
    assert reason is not None
    assert "3 void runs in a row" in reason
    require_equal(len(_attempts(setup)), 3)
    require_equal(fd_run.read_records(setup.out), [])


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
        require_equal(seconds, setup.corpus.settings["run_seconds"])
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
    require_equal({key: record[key] for key in want}, want)
    require_equal(list((setup.out / "sandboxes").iterdir()), [])


def test_a_finished_cell_is_not_run_again_and_a_void_one_gets_two_attempts(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    done, bad = fd_run.cells(setup.corpus.cases[:1], 1)
    monkeypatch.setattr(fd_run, "attempt", _fake_attempt(None, 0.1))
    fd_run.run_cell(setup, done)
    monkeypatch.setattr(fd_run, "attempt", _fake_attempt("no answer", 0.0))
    fd_run.run_cell(setup, bad)
    require_equal(fd_run.pending(setup, [done, bad]), [bad])
    fd_run.run_cell(setup, bad)
    require_equal(fd_run.pending(setup, [done, bad]), [])


@pytest.mark.parametrize(("launched", "cost"), [(True, CAP), (False, 0.0)])
def test_an_interrupted_attempt_is_charged_at_the_cap_once_it_launched(
    setup: fd_run.Setup, launched: bool, cost: float
) -> None:
    folder = fd_run.cells(setup.corpus.cases[:1], 1)[0].folder(setup.out) / "attempt-1"
    folder.mkdir(parents=True)
    if launched:
        (folder / LAUNCH_PENDING).touch()
    fd_run.reconcile(setup.out)
    require_equal(fd_run.spent(setup.out, CAP), cost)


@pytest.mark.parametrize(("launched", "cost"), [(True, None), (False, 0.0)])
def test_a_setup_failure_is_a_void_record(
    setup: fd_run.Setup, monkeypatch: pytest.MonkeyPatch, launched: bool, cost: float | None
) -> None:
    def fail(_setup: fd_run.Setup, _cell: fd_run.Cell, folder: Path) -> None:
        folder.mkdir(parents=True)
        if launched:
            (folder / LAUNCH_PENDING).touch()
        message = "no jail"
        raise HarnessError(message)

    monkeypatch.setattr(fd_run, "attempt", fail)
    result = fd_run.run_cell(setup, fd_run.cells(setup.corpus.cases[:1], 1)[0])
    require_equal((result["void"], result["cost_usd"]), ("setup: no jail", cost))


@pytest.mark.parametrize(("code", "ready"), [(0, True), (1, False)])
def test_the_test_environment_is_built_once_and_leaves_the_project_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int, ready: bool
) -> None:
    calls: list[list[str]] = []

    def run(argv: list[str], *_: Any, **__: Any) -> CommandResult:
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
    require_equal(fd_assets.test_env(tmp_path, "abc", tmp_path), first)
    require_equal(len(calls), 1)
    assert "--no-install-project" in calls[0]


def test_only_a_tool_below_the_home_is_shown_again(monkeypatch: pytest.MonkeyPatch) -> None:
    inside, outside = Path.home() / "tool", Path("/opt/tool")
    monkeypatch.setattr(wv_arms, "jail_binds", lambda *_: [inside, outside])
    assets = wv_arms.Assets("0" * 40, inside, None, None, "python", inside)
    require_equal(fd_assets.binds(assets, "base"), [inside])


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
    require_equal(fd_score.sign_test(wins, losses), p)


def _rows(corpus: fd_cases.Corpus, pairs: list[tuple[float, float]]) -> list[fd_score.Row]:
    return [fd_score.Row(case, *pair) for case, pair in zip(corpus.cases, pairs, strict=False)]


@pytest.mark.parametrize(
    ("pairs", "dropped", "word"),
    [
        ([(0.2, 0.8)] * 10, 0, "TOOLKIT HELPS"),
        ([(0.8, 0.2)] * 10, 0, "TOOLKIT HURTS"),
        ([(0.5, 0.5)] * 10, 0, "NO DIFFERENCE SHOWN"),
        ([(0.5, 0.55)] * 10, 0, "NO DIFFERENCE SHOWN"),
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
    require_equal(fd_score.decide(corpus.verdict, _rows(corpus, pairs), dropped)[0], word)


def _record(case: str, arm: str, score: float) -> dict[str, Any]:
    grade = {"score": score, "one_shot": score == 1.0, "harmed": False}
    facts: dict[str, Any] = {
        "cost_usd": 0.5,
        "seconds": 60.0,
        "stopped_by": None,
        "skills_used": [],
    }
    return {"case": case, "arm": arm, "rep": 1, "changed_lines": 4, "grade": grade} | facts


def test_the_report_pairs_cases_and_names_the_ones_left_out(corpus: fd_cases.Corpus) -> None:
    finish = corpus.cases[:3]
    control = corpus.cases[-1]
    records = [
        _record(case.id, arm, arm == "toolkit") for case in finish[:2] for arm in fd_score.ARMS
    ]
    records += [_record(control.id, arm, 1.0) for arm in fd_score.ARMS]
    records.append(_record(finish[2].id, "plain", 1.0))
    report = fd_score.summarize(corpus, [*finish, control], records, 1)
    require_equal((report["mean_plain"], report["mean_toolkit"]), (0.0, 1.0))
    require_equal(report["dropped"], [finish[2].id])
    require_equal(report["verdict"], "INCOMPLETE")
    require_equal(report["arms"]["plain"]["control_median_changed_lines"], 4)
    plan = {
        "model": MODEL,
        "effort": "high",
        "reps": 1,
        "toolkit_ref": "",
        "cases_sha256": "a" * 64,
    }
    text = fd_score.markdown(report, plan)
    assert f"| {finish[0].id} | {finish[0].group} | 0% | 100% |" in text
    assert f"Left out, a run is missing: {finish[2].id}." in text


def test_an_empty_run_still_reports(corpus: fd_cases.Corpus) -> None:
    report = fd_score.summarize(corpus, corpus.cases, [], 3)
    require_equal((report["verdict"], report["gain_interval_95"]), ("INCOMPLETE", None))
    plan = {"model": MODEL, "effort": "high", "reps": 3, "toolkit_ref": "x", "cases_sha256": "a"}
    assert "n/a" in fd_score.markdown(report, plan)


@pytest.fixture
def local(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give the command line a provider, every commit, and every tool."""
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "token")
    monkeypatch.setattr(fd_cases, "missing", lambda *_: [])
    monkeypatch.setattr(wv_arms, "check_hidden", lambda *_: None)
    monkeypatch.setattr(shutil, "which", lambda name: name)
    monkeypatch.setattr(fd_cli, "run_here", lambda *_: "2.1.355 (Claude Code)")


def _run_args(tmp_path: Path, *extra: str) -> list[str]:
    paths = ["--out", str(tmp_path / "out"), "--cache", str(tmp_path)]
    return ["run", *paths, "--ceiling-usd", "9", "--case", "pr-7517", *extra]


def _stamp(tmp_path: Path, corpus: fd_cases.Corpus) -> None:
    fd_run.write_json(tmp_path / fd_cli.STAMP, {"cases_sha256": corpus.sha256})


def test_a_run_with_no_provider_stops_before_anything_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    require_equal(fd_cli.main(_run_args(tmp_path)), fd_cli.EXIT_AUTH)


@pytest.mark.usefixtures("local")
def test_a_run_needs_a_validated_corpus_and_keeps_its_plan(
    tmp_path: Path,
    corpus: fd_cases.Corpus,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    require_equal(fd_cli.main(_run_args(tmp_path)), fd_cli.EXIT_CONFIG)
    assert "run the validate command first" in capsys.readouterr().err
    _stamp(tmp_path, corpus)
    monkeypatch.setattr(fd_run, "attempt", _fake_attempt(None, 0.25))
    require_equal(fd_cli.main(_run_args(tmp_path, "--reps", "1")), fd_cli.EXIT_OK)
    assert "spent $0.50" in capsys.readouterr().out
    require_equal(fd_cli.main(_run_args(tmp_path, "--reps", "2")), fd_cli.EXIT_CONFIG)
    assert "started with another reps" in capsys.readouterr().err


@pytest.mark.usefixtures("local")
def test_a_stopped_run_exits_one(
    tmp_path: Path, corpus: fd_cases.Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stamp(tmp_path, corpus)
    monkeypatch.setattr(fd_run, "attempt", _fake_attempt("no answer", 0.0))
    require_equal(fd_cli.main(_run_args(tmp_path)), fd_cli.EXIT_LOGIC)


@pytest.mark.usefixtures("local")
def test_score_grades_each_run_once_and_writes_the_report(
    tmp_path: Path, corpus: fd_cases.Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stamp(tmp_path, corpus)
    extra: dict[str, Any] = {"changed_lines": 3, "stopped_by": None, "skills_used": []}
    real = _fake_attempt(None, 0.25)

    def attempt(setup: fd_run.Setup, cell: fd_run.Cell, folder: Path) -> dict[str, Any]:
        record: dict[str, Any] = real(setup, cell, folder) | extra
        return record

    monkeypatch.setattr(fd_run, "attempt", attempt)
    require_equal(fd_cli.main(_run_args(tmp_path, "--reps", "1")), fd_cli.EXIT_OK)
    graded: list[str] = []

    def grade(_repo: Path, case: fd_cases.Case, *_: Any) -> dict[str, Any]:
        graded.append(case.id)
        return {"score": 0.5, "one_shot": False, "harmed": False}

    monkeypatch.setattr(fd_assets, "build", lambda *_: None)
    monkeypatch.setattr(fd_grade, "grade", grade)
    argv = ["score", "--out", str(tmp_path / "out"), "--cache", str(tmp_path)]
    require_equal([fd_cli.main(argv), fd_cli.main(argv)], [0, 0])
    require_equal(graded, ["pr-7517", "pr-7517"])
    report = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    require_equal(report["verdict"], "NO DIFFERENCE SHOWN")
    assert (tmp_path / "out" / "REPORT.md").is_file()


@pytest.mark.usefixtures("local")
@pytest.mark.parametrize("plan", [None, {"cases_sha256": "other", "cases": [], "reps": 1}])
def test_score_refuses_a_folder_with_no_plan_or_another_case_file(
    tmp_path: Path, plan: dict[str, Any] | None
) -> None:
    if plan:
        fd_run.write_json(tmp_path / fd_cli.PLAN, plan)
    require_equal(fd_cli.main(["score", "--out", str(tmp_path)]), fd_cli.EXIT_CONFIG)


@pytest.mark.usefixtures("local")
@pytest.mark.parametrize(("problem", "code", "stamped"), [([], 0, True), (["pr-1: bad"], 1, False)])
def test_validate_stamps_only_a_sound_corpus(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    problem: list[str],
    code: int,
    stamped: bool,
) -> None:
    monkeypatch.setattr(fd_assets, "build", lambda *_: None)
    monkeypatch.setattr(fd_corpus, "both", lambda *_: ({}, {}))
    monkeypatch.setattr(fd_corpus, "problems", lambda *_: problem)
    argv = ["validate", "--cache", str(tmp_path)]
    require_equal(fd_cli.main([*argv, "--case", "pr-7517"]), code)
    assert not (tmp_path / fd_cli.STAMP).exists(), "a partial check never stamps the corpus"
    require_equal(fd_cli.main(argv), code)
    require_equal((tmp_path / fd_cli.STAMP).exists(), stamped)


@pytest.mark.usefixtures("local")
def test_plan_prints_the_most_a_run_can_cost_and_a_pinned_toolkit_drops_shipped_cases(
    capsys: pytest.CaptureFixture[str], corpus: fd_cases.Corpus
) -> None:
    require_equal(fd_cli.main(["plan"]), fd_cli.EXIT_OK)
    assert "39 cases, 234 runs, at most $3.00 a run and $702.00 in all" in capsys.readouterr().out
    require_equal(fd_cli.main(["plan", "--toolkit-ref", "HEAD"]), fd_cli.EXIT_OK)
    left = sum(not case.ships for case in corpus.cases)
    assert f"{left} cases" in capsys.readouterr().out


def test_an_unknown_case_or_a_missing_commit_is_a_config_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    require_equal(fd_cli.main(["plan", "--case", "pr-0"]), fd_cli.EXIT_CONFIG)
    monkeypatch.setattr(fd_cases, "missing", lambda *_: ["a"])
    require_equal(fd_cli.main(["plan"]), fd_cli.EXIT_CONFIG)
    assert "run the fetch command first" in capsys.readouterr().err


@pytest.mark.parametrize(("left", "code"), [([], 0), (["b"], 3)])
def test_fetch_asks_for_the_pull_request_refs(
    monkeypatch: pytest.MonkeyPatch, corpus: fd_cases.Corpus, left: list[str], code: int
) -> None:
    answers = iter([[corpus.cases[0].fix], left])
    asked: list[list[str]] = []
    monkeypatch.setattr(fd_cases, "missing", lambda *_: next(answers))
    monkeypatch.setattr(fd_cli, "run_here", asked.append)
    require_equal(fd_cli.main(["fetch"]), code)
    require_equal(asked[0][-1], f"refs/pull/{corpus.cases[0].pr}/head")


def test_a_folder_the_jail_would_show_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(fd_cases, "missing", lambda *_: [])
    require_equal(fd_cli.main(["validate", "--cache", str(tmp_path)]), fd_cli.EXIT_CONFIG)
