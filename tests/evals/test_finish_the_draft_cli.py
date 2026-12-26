"""Tests for the finish-the-draft command line. No model and no network."""

from __future__ import annotations

import json
import shutil
from typing import TYPE_CHECKING

import pytest

from evals.finish_the_draft import fd_assets, fd_cases, fd_cli, fd_corpus, fd_grade, fd_run
from evals.workflow_value import wv_arms
from tests.evals.finish_the_draft_support import fake_attempt
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc


@pytest.fixture
def corpus() -> fd_cases.Corpus:
    """Load the committed corpus.

    Returns:
        The corpus.
    """
    return fd_cases.load(fd_cli.CORPUS)


@pytest.fixture
def local(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give the command line a provider, every commit, and every tool."""
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "token")
    monkeypatch.setattr(fd_cases, "missing", lambda *_: [])
    monkeypatch.setattr(wv_arms, "check_hidden", lambda *_: None)
    monkeypatch.setattr(shutil, "which", lambda name: name)
    monkeypatch.setattr(fd_cli, "run_here", lambda *_: "2.1.355 (Claude Code)")
    monkeypatch.setattr(fd_assets, "build", lambda *_: None)


def _run_args(tmp_path: Path, *extra: str) -> list[str]:
    paths = ["--out", str(tmp_path / "out"), "--cache", str(tmp_path)]
    return ["run", *paths, "--ceiling-usd", "9", "--case", "pr-7517", *extra]


def _stamp(tmp_path: Path, corpus: fd_cases.Corpus) -> None:
    fd_run.write_json(tmp_path / fd_cli.STAMP, {"cases_sha256": corpus.sha256})


def test_a_run_with_no_provider_stops_before_anything_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    verify_equal(fd_cli.main(_run_args(tmp_path)), fd_cli.EXIT_AUTH)


@pytest.mark.usefixtures("local")
def test_a_run_needs_a_validated_corpus_and_keeps_its_plan(
    tmp_path: Path,
    corpus: fd_cases.Corpus,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    verify_equal(fd_cli.main(_run_args(tmp_path)), fd_cli.EXIT_CONFIG)
    verify("run the validate command first" in capsys.readouterr().err)
    _stamp(tmp_path, corpus)
    monkeypatch.setattr(fd_run, "attempt", fake_attempt(None, 0.25))
    verify_equal(fd_cli.main(_run_args(tmp_path, "--reps", "1")), fd_cli.EXIT_OK)
    verify("spent $0.50" in capsys.readouterr().out)
    verify_equal(fd_cli.main(_run_args(tmp_path, "--reps", "2")), fd_cli.EXIT_CONFIG)
    verify("started with another reps" in capsys.readouterr().err)


@pytest.mark.usefixtures("local")
def test_a_stopped_run_exits_one(
    tmp_path: Path, corpus: fd_cases.Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stamp(tmp_path, corpus)
    monkeypatch.setattr(fd_run, "attempt", fake_attempt("no answer", 0.0))
    verify_equal(fd_cli.main(_run_args(tmp_path)), fd_cli.EXIT_LOGIC)


@pytest.mark.usefixtures("local")
def test_a_pinned_toolkit_is_built_once_before_the_first_run(
    tmp_path: Path, corpus: fd_cases.Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stamp(tmp_path, corpus)
    steps: list[str] = []
    monkeypatch.setattr(fd_cases, "git", lambda *_: "f" * 40)
    monkeypatch.setattr(fd_assets, "build", lambda _repo, commit, *_: steps.append(commit))
    monkeypatch.setattr(fd_run, "drive", lambda *_: steps.append("drive"))
    kept = next(case.id for case in corpus.cases if not case.ships)
    argv = _run_args(tmp_path, "--toolkit-ref", "main", "--case", kept)
    verify_equal(fd_cli.main(argv), fd_cli.EXIT_OK)
    verify_equal(steps, ["f" * 40, "drive"])


@pytest.mark.usefixtures("local")
def test_an_interrupted_run_has_its_own_exit_code(
    tmp_path: Path, corpus: fd_cases.Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupt(*_: Path) -> None:
        raise KeyboardInterrupt

    _stamp(tmp_path, corpus)
    monkeypatch.setattr(fd_run, "drive", interrupt)
    verify_equal(fd_cli.main(_run_args(tmp_path)), fd_cli.EXIT_INTERRUPTED)


@pytest.mark.usefixtures("local")
def test_a_run_needs_no_ceiling(
    tmp_path: Path, corpus: fd_cases.Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stamp(tmp_path, corpus)
    monkeypatch.setattr(fd_run, "attempt", fake_attempt(None, 1000.0))
    argv = _run_args(tmp_path, "--reps", "1")
    at = argv.index("--ceiling-usd")
    verify_equal(fd_cli.main(argv[:at] + argv[at + 2 :]), fd_cli.EXIT_OK)


@pytest.mark.parametrize("ceiling", ["nan", "inf", "0", "-5", "many"])
def test_a_ceiling_that_would_not_limit_is_refused(tmp_path: Path, ceiling: str) -> None:
    argv = ["run", "--out", str(tmp_path), f"--ceiling-usd={ceiling}"]
    with pytest.raises(SystemExit) as stop:
        fd_cli.main(argv)
    verify_equal(stop.value.code, fd_cli.EXIT_CONFIG)


def test_relative_folders_become_absolute(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    args = fd_cli.parser().parse_args(["score", "--out", "runs", "--cache", "cache"])
    here = tmp_path.resolve()
    verify_equal((args.out, args.cache), (here / "runs", here / "cache"))


@pytest.mark.usefixtures("local")
def test_score_grades_each_run_once_and_writes_the_report(
    tmp_path: Path, corpus: fd_cases.Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stamp(tmp_path, corpus)
    monkeypatch.setattr(fd_run, "attempt", fake_attempt(None, 0.25))
    verify_equal(fd_cli.main(_run_args(tmp_path, "--reps", "1")), fd_cli.EXIT_OK)
    graded: list[str] = []

    def grade(_bench: None, case: fd_cases.Case, _patch: Path, _scratch: Path) -> Doc:
        graded.append(case.id)
        return {"found": 1, "hidden": 2, "one_shot": False, "harmed": False}

    monkeypatch.setattr(fd_assets, "build", lambda *_: None)
    monkeypatch.setattr(fd_grade, "grade", grade)
    argv = ["score", "--out", str(tmp_path / "out"), "--cache", str(tmp_path)]
    verify_equal([fd_cli.main(argv), fd_cli.main(argv)], [0, 0])
    verify_equal(graded, ["pr-7517", "pr-7517"])
    report = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    verify_equal(report["verdict"], "NO DIFFERENCE SHOWN")
    verify((tmp_path / "out" / "REPORT.md").is_file())


@pytest.mark.usefixtures("local")
@pytest.mark.parametrize("plan", [None, {"cases_sha256": "other", "cases": [], "reps": 1}])
def test_score_refuses_a_folder_with_no_plan_or_another_corpus(
    tmp_path: Path, plan: Doc | None
) -> None:
    if plan:
        fd_run.write_json(tmp_path / fd_cli.PLAN, plan)
    verify_equal(fd_cli.main(["score", "--out", str(tmp_path)]), fd_cli.EXIT_CONFIG)


@pytest.mark.usefixtures("local")
@pytest.mark.parametrize(("problem", "code", "stamped"), [([], 0, True), (["pr-1: bad"], 1, False)])
def test_validate_stamps_only_a_sound_corpus(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    problem: list[str],
    code: int,
    stamped: bool,
) -> None:
    monkeypatch.setattr(fd_assets, "build", lambda *_: None)
    monkeypatch.setattr(fd_corpus, "both", lambda *_: ({}, {}))
    monkeypatch.setattr(fd_corpus, "problems", lambda *_: problem)
    argv = ["validate", "--cache", str(tmp_path)]
    verify_equal(fd_cli.main([*argv, "--case", "pr-7517"]), code)
    verify(not (tmp_path / fd_cli.STAMP).exists(), "a partial check stamped the corpus")
    verify_equal(fd_cli.main(argv), code)
    verify_equal((tmp_path / fd_cli.STAMP).exists(), stamped)


@pytest.mark.usefixtures("local")
def test_plan_prints_the_most_a_run_can_cost_and_a_pinned_toolkit_drops_shipped_cases(
    capsys: pytest.CaptureFixture[str], corpus: fd_cases.Corpus
) -> None:
    verify_equal(fd_cli.main(["plan"]), fd_cli.EXIT_OK)
    verify("39 cases, 234 runs, at most $3.00 a run and $702.00 in all" in capsys.readouterr().out)
    verify_equal(fd_cli.main(["plan", "--toolkit-ref", "HEAD"]), fd_cli.EXIT_OK)
    left = sum(not case.ships for case in corpus.cases)
    verify(f"{left} cases" in capsys.readouterr().out)


def test_an_unknown_case_or_a_missing_commit_is_a_config_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    verify_equal(fd_cli.main(["plan", "--case", "pr-0"]), fd_cli.EXIT_CONFIG)
    monkeypatch.setattr(fd_cases, "missing", lambda *_: ["a"])
    verify_equal(fd_cli.main(["plan"]), fd_cli.EXIT_CONFIG)
    verify("run the fetch command first" in capsys.readouterr().err)


@pytest.mark.parametrize(("left", "code"), [([], 0), (["b"], 3)])
def test_fetch_asks_for_the_pull_request_refs(
    monkeypatch: pytest.MonkeyPatch, corpus: fd_cases.Corpus, left: list[str], code: int
) -> None:
    answers = iter([[corpus.cases[0].fix], left])
    asked: list[list[str]] = []
    monkeypatch.setattr(fd_cases, "missing", lambda *_: next(answers))
    monkeypatch.setattr(fd_cli, "run_here", asked.append)
    verify_equal(fd_cli.main(["fetch"]), code)
    verify_equal(asked[0][-1], f"refs/pull/{corpus.cases[0].pr}/head")


def test_a_folder_the_jail_would_show_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(fd_cases, "missing", lambda *_: [])
    verify_equal(fd_cli.main(["validate", "--cache", str(tmp_path)]), fd_cli.EXIT_CONFIG)
