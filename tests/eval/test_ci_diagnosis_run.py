"""Tests for replaying, solving, and running the CI failure cases (issue #8336).

A fake launch plays the model: it reads the workspace the sandbox would mount.
"""

from __future__ import annotations

import json
import sys
from contextlib import nullcontext
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

import pytest

from scripts.ci_diagnosis import corpus, grade, replay, solve
from scripts.eval import eval_ci_diagnosis as cli
from scripts.oneshot_cases import sandbox
from tests.eval.oneshot_cases_support import commit, make_repo
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    Finished = tuple[int | None, str, str, str]

MODEL = "m"
RIGHT = '{"class": "defect", "action": "change-files", "target": "tool.py"}'


class History(NamedTuple):
    """A main commit, a branch that breaks the tool, and the branch commit that repairs it."""

    repo: Path
    main: str
    broken: str
    note: str
    fixed: str


@pytest.fixture
def history(tmp_path: Path) -> History:
    repo = make_repo(tmp_path)
    root = commit(repo, {"tool.py": "GOOD = 1\n", "other.py": "A = 1\n"}, "root")
    broken = commit(repo, {"tool.py": "GOOD = 0\n"}, "break")
    note = commit(repo, {"note.md": "text\n"}, "note")
    fixed = commit(repo, {"tool.py": "GOOD = 2\n"}, "repair")
    sandbox.git(repo, "checkout", "-q", root)
    main = commit(repo, {"other.py": "A = 2\n"}, "main moves on")
    return History(repo, main, broken, note, fixed)


def case_of(history: History) -> dict[str, Any]:
    return {
        "id": "job1",
        "status": corpus.READY,
        "commit": history.broken,
        "base": history.main,
        "check": "Run pytest",
        "failed_at": "2026-12-20T00:00:00Z",
        "class": grade.DEFECT,
        "targets": ["tool.py"],
        "proof": {"kind": "fix-commit"},
    }


def test_the_tested_tree_is_the_branch_merged_into_main(history: History) -> None:
    tested = replay.merged(history.repo, history.main, history.broken)
    expect_equal(sandbox.git(history.repo, "show", f"{tested}:tool.py"), "GOOD = 0\n")
    expect_equal(sandbox.git(history.repo, "show", f"{tested}:other.py"), "A = 2\n")


def test_a_conflict_has_no_tested_tree(history: History) -> None:
    sandbox.git(history.repo, "checkout", "-q", history.main)
    clash = commit(history.repo, {"tool.py": "GOOD = 9\n"}, "clash")
    with pytest.raises(sandbox.SandboxError):
        replay.merged(history.repo, clash, history.broken)


def test_a_defect_is_settled_by_the_commit_that_clears_it(history: History) -> None:
    chain = replay.first_parents(history.repo, history.broken, history.fixed)
    expect_equal(chain, [history.broken, history.note, history.fixed])
    states = {history.broken: replay.FAILS, history.note: replay.FAILS}
    settled = replay.settle_defect(
        history.repo, chain, lambda sha: states.get(sha, replay.PASSES), ["t"]
    )
    expect_equal(
        settled,
        {
            "class": grade.DEFECT,
            "targets": ["tool.py"],
            "proof": {"kind": "fix-commit", "commit": history.fixed, "tests": ["t"]},
        },
    )


@pytest.mark.parametrize(
    "states",
    [
        [replay.PASSES, replay.PASSES, replay.PASSES],
        [replay.FAILS, replay.FAILS, replay.FAILS],
        [replay.FAILS, replay.MIXED, replay.PASSES],
        [replay.MIXED, replay.FAILS, replay.PASSES],
    ],
)
def test_an_unclear_history_settles_nothing(states: list[str]) -> None:
    by_commit = dict(zip("abc", states, strict=True))
    expect_equal(replay.clearing_commit("abc", by_commit.__getitem__), None)


def test_a_chain_of_one_settles_nothing() -> None:
    expect_equal(replay.clearing_commit("a", lambda _: replay.FAILS), None)


def test_an_unrelated_commit_has_no_chain(history: History) -> None:
    expect_equal(replay.first_parents(history.repo, history.main, history.fixed), [])


def test_a_large_fix_names_no_target(history: History) -> None:
    files = {f"f{number}.py": "" for number in range(replay.MAX_FIX_FILES + 1)}
    large: dict[str, str | None] = dict(files)
    expect_equal(replay.fix_files(history.repo, commit(history.repo, large, "large")), [])


@pytest.mark.parametrize(
    ("outcomes", "state"),
    [
        ({"a": "pass", "b": "pass"}, replay.PASSES),
        ({"a": "failed", "b": "error"}, replay.FAILS),
        ({"a": "pass", "b": "failed"}, replay.MIXED),
        ({"a": "failed"}, replay.MIXED),
        ({}, replay.MIXED),
    ],
)
def test_the_state_needs_every_test(outcomes: dict[str, str], state: str) -> None:
    expect_equal(replay.summarize(outcomes, ["a", "b"]), state)


def stream(message: str, command: str = "ls") -> str:
    usage = {MODEL: {"inputTokens": 5, "cacheReadInputTokens": 7, "outputTokens": 3}}
    call = {"type": "tool_use", "name": "Bash", "input": {"command": command}}
    events = [
        {"type": "assistant", "message": {"content": [call]}},
        {
            "type": "result",
            "num_turns": 2,
            "total_cost_usd": 0.5,
            "modelUsage": usage,
            "result": message,
        },
    ]
    return "".join(json.dumps(event) + "\n" for event in events)


def play(
    history: History, tmp_path: Path, finished: Finished, look: Callable[[Path], None] | None = None
) -> dict[str, Any]:
    def launch(
        argv: Sequence[str], _folder: Path, _env: Mapping[str, str], *, timeout: float
    ) -> Finished:
        expect_equal(timeout, solve.TIMEOUT_SECONDS)
        if look:
            look(Path(argv[argv.index(sandbox.WORK) - 1]))
        return finished

    gateway = sandbox.Gateway(Path("/nowhere"), 1, "", "/bin/true")
    runner = solve.Runner(history.repo, Path(sys.prefix), gateway, MODEL, launch)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    row = solve.solve(runner, case_of(history), "boom\n", scratch)
    expect_equal(list(scratch.iterdir()), [])
    return row


def test_a_run_is_graded_and_keeps_no_transcript(history: History, tmp_path: Path) -> None:
    seen: dict[str, str] = {}

    def look(work: Path) -> None:
        folder = work / solve.CASE_FOLDER
        seen["log"] = (folder / "failure.log").read_text(encoding="utf-8")
        seen["diff"] = (folder / "change.diff").read_text(encoding="utf-8")
        seen["commits"] = sandbox.git(work, "rev-list", "--count", "HEAD").strip()

    row = play(history, tmp_path, (0, stream(f"I looked.\n{RIGHT}"), "", ""), look)
    expect_equal(row["verdict"], grade.CORRECT)
    expect_equal(row["answer"]["target"], "tool.py")
    expect_equal((row["output_tokens"], row["cost_usd"]), (3, 0.5))
    expect(not {"message", "commands"} & set(row), "the row holds the transcript")
    expect_equal((seen["log"], seen["commits"]), ("boom\n", "1"))
    expect("+GOOD = 0" in seen["diff"], "the diff lacks the change")
    expect("other.py" not in seen["diff"], "the diff holds a change of main")


def test_a_reproduction_that_skips_a_hook_is_recorded(history: History, tmp_path: Path) -> None:
    command = "git -c core.hooksPath=/dev/null init again"
    row = play(history, tmp_path, (0, stream(RIGHT, command), "", ""))
    expect_equal((row["verdict"], row["skip_command"]), (grade.CORRECT, command))


def test_a_session_that_did_not_finish_has_no_result(history: History, tmp_path: Path) -> None:
    row = play(history, tmp_path, (None, "", "", "timed out"))
    expect_equal((row["verdict"], row["error"]), (grade.NO_RESULT, "timed out"))


def test_the_prompt_tells_nothing_from_after_the_failure(history: History) -> None:
    prompt = solve.render_prompt(case_of(history))
    for word in (history.fixed, "tool.py", "fix-commit"):
        expect(word not in prompt, f"the prompt holds {word}")


@pytest.fixture
def suite(tmp_path: Path, history: History, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "suite"
    (folder / corpus.LOGS).mkdir(parents=True)
    rows = [{**case_of(history), "id": name} for name in ("a", "b")]
    corpus.write_rows(folder / corpus.CORPUS, rows)
    for name in "ab":
        (folder / corpus.LOGS / f"{name}.log").write_text("boom\n", encoding="utf-8")
    monkeypatch.setattr(cli, "python_root", lambda _: None)
    monkeypatch.setattr(cli, "open_gateway", lambda *_: nullcontext())
    return folder


def run_cli(suite: Path, *extra: str) -> int:
    argv = ["--suite", str(suite), "run", "--model", MODEL, "--venv", "v", "--out", "runs/r.jsonl"]
    return cli.main([*argv, "--workers", "1", *extra])


def fake_solve(verdict: str) -> Callable[..., dict[str, Any]]:
    def solved(_runner: object, case: dict[str, Any], log: str, _scratch: Path) -> dict[str, Any]:
        digest = grade.case_digest(case, log)
        row = {"id": case["id"], "grader": digest, "model": MODEL}
        return {**row, "verdict": verdict, "cost_usd": 0.5}

    return solved


def test_a_run_skips_what_is_graded(suite: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "solve", fake_solve(grade.CORRECT))
    expect_equal(run_cli(suite, "--limit", "1"), cli.EXIT_OK)
    expect_equal(run_cli(suite), cli.EXIT_OK)
    expect_equal(run_cli(suite), cli.EXIT_OK)
    rows = corpus.read_rows(suite / "runs" / "r.jsonl")
    expect_equal([(row["id"], row["attempt"]) for row in rows], [("a", 1), ("b", 1)])
    expect_equal(run_cli(suite, "--attempt", "2"), cli.EXIT_OK)
    expect_equal(len(corpus.read_rows(suite / "runs" / "r.jsonl")), 4)


def test_a_case_without_a_result_runs_again(suite: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "solve", fake_solve(grade.NO_RESULT))
    expect_equal(run_cli(suite), cli.EXIT_NO_RESULT)
    monkeypatch.setattr(cli, "solve", fake_solve(grade.CORRECT))
    expect_equal(run_cli(suite), cli.EXIT_OK)


def test_the_cost_cap_stops_the_run(suite: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "solve", fake_solve(grade.CORRECT))
    expect_equal(run_cli(suite, "--max-cost-usd", "0.4"), cli.EXIT_NO_RESULT)
    expect_equal(len(corpus.read_rows(suite / "runs" / "r.jsonl")), 1)


def test_a_dry_run_and_an_unknown_id(suite: Path, tmp_path: Path) -> None:
    expect_equal(run_cli(suite, "--dry-run"), cli.EXIT_OK)
    expect(not (suite / corpus.RUNS).exists(), "a dry run wrote a file")
    ids = tmp_path / "ids.txt"
    ids.write_text("a zz\n", encoding="utf-8")
    expect_equal(run_cli(suite, "--ids", str(ids)), cli.EXIT_CONFIG)


def test_a_bad_count_is_refused(suite: Path) -> None:
    with pytest.raises(SystemExit):
        run_cli(suite, "--attempt", "0")
