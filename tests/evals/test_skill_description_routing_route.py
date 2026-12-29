"""Serving-model tests for evals/skill-description-routing/route_cli.py and score.py.

A run that another model served must never reach the score: it is an error
row, which reruns. No live calls: stream text is built here.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.lib.expectations import expect, expect_equal

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "skill-description-routing"
SONNET = "claude-sonnet-5-5"
OTHER = "gpt-6.2-sol"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"skill_description_routing_{name}", EVAL_DIR / f"{name}.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def route() -> ModuleType:
    # route_cli.py imports its helpers from <cwd>/scripts/eval.
    before = list(sys.path)
    sys.path.insert(0, str(REPO / "scripts" / "eval"))
    try:
        return _load("route_cli")
    finally:
        sys.path[:] = before


score = _load("score")


def _init(session: str = "s-1") -> dict[str, Any]:
    return {"type": "system", "subtype": "init", "skills": ["a", "b"], "session_id": session}


def _assistant(model: str | None, skill: str | None = None) -> dict[str, Any]:
    content: list[dict[str, Any]] = [{"type": "text", "text": "OK"}]
    if skill:
        content = [{"type": "tool_use", "name": "Skill", "input": {"skill": skill}}]
    message: dict[str, Any] = {"content": content}
    if model is not None:
        message["model"] = model
    return {"type": "assistant", "message": message}


def _result(failed: bool = False) -> dict[str, Any]:
    return {
        "type": "result",
        "subtype": "error_during_execution" if failed else "success",
        "is_error": failed,
        "usage": {"input_tokens": 6, "output_tokens": 80},
        "num_turns": 3,
    }


def _stream(*events: dict[str, Any]) -> str:
    return "\n".join(json.dumps(event) for event in events)


def test_read_stream_records_the_serving_model_and_session(route: ModuleType) -> None:
    facts = route.read_stream(
        _stream(_init("s-9"), _assistant(SONNET, "review"), _assistant(SONNET), _result())
    )

    assert facts["served"] == [SONNET]
    assert facts["session"] == "s-9"
    assert facts["picked"] == ["review"]
    assert facts["listed"] == 2


def test_read_stream_keeps_every_serving_model_in_order(route: ModuleType) -> None:
    facts = route.read_stream(
        _stream(_init(), _assistant(SONNET, "review"), _assistant(OTHER), _result())
    )

    assert facts["served"] == [SONNET, OTHER]


def test_read_stream_without_an_assistant_event_names_no_model(route: ModuleType) -> None:
    facts = route.read_stream(_stream(_init(), _result()))

    assert facts["served"] == []
    assert facts["completed"] is True


def test_read_stream_without_an_init_event_has_no_session(route: ModuleType) -> None:
    facts = route.read_stream(_stream(_assistant(SONNET), _result()))

    assert facts["session"] is None
    assert facts["listed"] is None


def test_read_stream_skips_an_assistant_event_that_names_no_model(route: ModuleType) -> None:
    facts = route.read_stream(_stream(_init(), _assistant(None, "review"), _result()))

    assert facts["served"] == []
    assert facts["picked"] == ["review"]


def test_read_stream_does_not_count_the_cli_error_marker_as_a_model(route: ModuleType) -> None:
    facts = route.read_stream(
        _stream(_init(), _assistant(SONNET, "review"), _assistant(route.SYNTHETIC_MODEL), _result())
    )

    assert facts["served"] == [SONNET]


def test_judge_makes_a_run_only_the_cli_answered_an_error(route: ModuleType) -> None:
    facts = route.read_stream(
        _stream(_init(), _assistant(route.SYNTHETIC_MODEL), _result(failed=True))
    )

    verdict = route.judge(SONNET, "review", facts)

    assert verdict["outcome"] == "error"
    assert "no named model" in str(verdict["error"])


def _facts(route: ModuleType, *events: dict[str, Any]) -> dict[str, Any]:
    facts: dict[str, Any] = route.read_stream(_stream(*events))
    return facts


@pytest.mark.parametrize(
    ("picked", "outcome"),
    [("review", "correct"), ("/review", "correct"), ("test", "wrong"), (None, "none")],
)
def test_judge_scores_a_run_the_requested_model_served(
    route: ModuleType, picked: str | None, outcome: str
) -> None:
    facts = _facts(route, _init(), _assistant(SONNET, picked), _result())

    verdict = route.judge(SONNET, "review", facts)

    assert verdict["outcome"] == outcome
    assert "error" not in verdict


def test_judge_makes_a_correct_pick_by_another_model_an_error(route: ModuleType) -> None:
    facts = _facts(route, _init(), _assistant(OTHER, "review"), _result())

    verdict = route.judge(SONNET, "review", facts)

    assert verdict["outcome"] == "error"
    assert verdict["first"] == "review"
    assert OTHER in str(verdict["error"])
    assert SONNET in str(verdict["error"])


def test_judge_keeps_the_stream_error_of_a_run_another_model_served(route: ModuleType) -> None:
    facts = _facts(route, _init(), _assistant(OTHER), _result(failed=True))

    verdict = route.judge(SONNET, "review", facts)

    assert verdict["outcome"] == "error"
    assert OTHER in str(verdict["error"])
    assert "error_during_execution" in str(verdict["error"])


def test_judge_makes_a_mixed_model_run_an_error(route: ModuleType) -> None:
    facts = _facts(route, _init(), _assistant(SONNET, "review"), _assistant(OTHER), _result())

    assert route.judge(SONNET, "review", facts)["outcome"] == "error"


def test_judge_makes_a_run_that_names_no_model_an_error(route: ModuleType) -> None:
    facts = _facts(route, _init(), _result())

    verdict = route.judge(SONNET, "review", facts)

    assert verdict["outcome"] == "error"
    assert "no named model" in str(verdict["error"])


def test_judge_makes_a_failed_run_with_no_pick_an_error(route: ModuleType) -> None:
    facts = _facts(route, _init(), _assistant(SONNET), _result(failed=True))

    assert route.judge(SONNET, "review", facts)["outcome"] == "error"


def test_judge_keeps_the_pick_of_a_failed_run(route: ModuleType) -> None:
    facts = _facts(route, _init(), _assistant(SONNET, "review"), _result(failed=True))

    assert route.judge(SONNET, "review", facts)["outcome"] == "correct"


def test_an_error_row_is_not_a_finished_run(route: ModuleType, tmp_path: Path) -> None:
    out = tmp_path / "results.jsonl"
    rows = [
        {"model": SONNET, "arm": "before", "id": "q1", "outcome": "correct", "served": [SONNET]},
        {"model": SONNET, "arm": "after", "id": "q1", "outcome": "error", "served": [OTHER]},
    ]
    out.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    assert route.finished_runs(out) == {(SONNET, "before", "q1")}


def test_a_row_written_before_served_existed_is_not_a_finished_run(
    route: ModuleType, tmp_path: Path
) -> None:
    out = tmp_path / "results.jsonl"
    rows = [
        {"model": SONNET, "arm": "before", "id": "q1", "outcome": "correct"},
        {"model": SONNET, "arm": "before", "id": "q2", "outcome": "none", "served": [SONNET]},
    ]
    out.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    assert route.finished_runs(out) == {(SONNET, "before", "q2")}


def test_run_facts_sum_tokens_and_name_the_serving_models() -> None:
    rows = [
        {
            "served": [SONNET],
            "char_budget": 80000,
            "seconds": 6.5,
            "usage": {"input_tokens": 6, "cache_read_input_tokens": 100, "output_tokens": 80},
        },
        {
            "served": [SONNET, OTHER],
            "char_budget": 80000,
            "seconds": 3.0,
            "usage": {"input_tokens": 4, "cache_creation_input_tokens": 50, "output_tokens": 20},
        },
        {"char_budget": None, "outcome": "error"},
    ]

    facts = score.run_facts(rows)

    assert facts["rows"] == 3
    assert facts["served"] == {SONNET: 1, f"{SONNET}, {OTHER}": 1, "not recorded": 1}
    assert facts["char_budget"] == {"80000": 2, "None": 1}
    assert facts["tokens"] == {
        "input_tokens": 10,
        "cache_read_input_tokens": 100,
        "cache_creation_input_tokens": 50,
        "output_tokens": 100,
    }
    assert facts["run_seconds"] == 9.5


def test_run_facts_of_no_rows_are_zero() -> None:
    facts = score.run_facts([])

    assert facts["rows"] == 0
    assert facts["served"] == {}
    assert facts["run_seconds"] == 0


ROW_KEYS = {
    "model",
    "arm",
    "id",
    "skill",
    "kind",
    "char_budget",
    "served",
    "session",
    "picked",
    "listed",
    "usage",
    "completed",
    "error",
    "first",
    "outcome",
    "seconds",
    "transport",
}
QUERY = {"id": "q1", "skill": "review", "kind": "close", "query": "request text"}


class _Provider:
    def __init__(self, **_kwargs: object) -> None:
        pass

    def _resolve_credential(self, _name: str) -> str:
        return "credential"

    def _build_env(self, _profile: Path, _credential: str, *, inherit: bool) -> dict[str, str]:
        return {}


class _Done:
    def __init__(self, stdout: str) -> None:
        self.stdout = stdout


def _run_one(
    route: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, run_cli: Any
) -> dict[str, Any]:
    monkeypatch.setattr(route, "_ClaudeCLIProvider", _Provider)
    monkeypatch.setattr(route, "run_cli", run_cli)
    out = tmp_path / "results.jsonl"
    route.run_one(SONNET, "before", QUERY, {}, out, 5.0, 80000)
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    row: dict[str, Any] = json.loads(lines[0])
    return row


def test_run_one_writes_the_serving_model_and_session_to_the_row(
    route: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stream = _stream(_init("s-7"), _assistant(SONNET, "review"), _result())

    row = _run_one(route, monkeypatch, tmp_path, lambda *_a, **_k: _Done(stream))

    assert row["served"] == [SONNET]
    assert row["session"] == "s-7"
    assert row["outcome"] == "correct"
    assert row["char_budget"] == 80000
    assert set(row) == ROW_KEYS
    assert QUERY["query"] not in json.dumps(row)


def test_run_one_shows_why_a_run_failed(
    route: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def dead_hub(*_args: str | float, **_kwargs: str | float) -> None:
        message = "no answer from hub"
        raise RuntimeError(message)

    row = _run_one(route, monkeypatch, tmp_path, dead_hub)

    expect_equal(row["outcome"], "error")
    shown = capsys.readouterr().err
    expect(f"{QUERY['id']} failed: RuntimeError: no answer from hub" in shown, shown)


def test_run_one_writes_an_error_row_when_another_model_served(
    route: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    stream = _stream(_init("s-8"), _assistant(OTHER, "review"), _result())

    row = _run_one(route, monkeypatch, tmp_path, lambda *_a, **_k: _Done(stream))

    assert row["outcome"] == "error"
    assert row["served"] == [OTHER]
    assert row["session"] == "s-8"
    shown = capsys.readouterr().err
    expect(f"{QUERY['id']} failed: served by" in shown, shown)


def test_run_one_shows_a_run_that_gave_no_result(
    route: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    stream = _stream(_init("s-8"), _assistant(SONNET))

    row = _run_one(route, monkeypatch, tmp_path, lambda *_a, **_k: _Done(stream))

    expect_equal(row["outcome"], "error")
    shown = capsys.readouterr().err
    expect(f"{QUERY['id']} failed: the run did not complete" in shown, shown)


def test_run_one_records_no_serving_model_when_the_cli_fails(
    route: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def boom(*_args: object, **_kwargs: object) -> _Done:
        raise RuntimeError("cli exited 1")

    row = _run_one(route, monkeypatch, tmp_path, boom)

    assert row["outcome"] == "error"
    assert row["served"] == []
    assert row["session"] is None
    assert "RuntimeError" in row["error"]


def test_a_rerun_counts_once_in_the_run_facts(tmp_path: Path) -> None:
    results = tmp_path / "results.jsonl"
    key = {"model": SONNET, "arm": "before", "id": "q1"}
    rows = [
        {**key, "outcome": "error", "served": [OTHER], "seconds": 4.0},
        {**key, "outcome": "correct", "served": [SONNET], "seconds": 6.0},
    ]
    results.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    facts = score.run_facts(list(score.load([str(results)]).values()))

    assert facts["rows"] == 1
    assert facts["served"] == {SONNET: 1}
    assert facts["run_seconds"] == 6.0


def test_score_reads_a_result_file_written_before_served_existed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    legacy = EVAL_DIR / "results" / "full-visibility-claude-sonnet-5-5.jsonl"
    monkeypatch.setattr(sys, "argv", ["score.py", str(EVAL_DIR), str(legacy)])

    assert score.main() == 0

    run = json.loads(capsys.readouterr().out)["models"][SONNET]["run"]
    assert run["served"] == {"not recorded": run["rows"]}
    assert run["rows"] > 0
    assert run["tokens"]["output_tokens"] > 0


def _main(
    route: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stream: str
) -> list[dict[str, Any]]:
    arms = tmp_path / "arms.json"
    queries = tmp_path / "queries.json"
    out = tmp_path / "results.jsonl"
    arms.write_text(json.dumps({"before": {}}), encoding="utf-8")
    queries.write_text(json.dumps([QUERY]), encoding="utf-8")
    flags = ["--arms", str(arms), "--queries", str(queries), "--out", str(out)]
    flags += ["--arm-names", "before", "--models", SONNET]
    monkeypatch.setattr(sys, "argv", ["route_cli.py", *flags])
    monkeypatch.setattr(route, "ambient_instruction_paths", lambda _root: [])
    monkeypatch.setattr(route, "_ClaudeCLIProvider", _Provider)
    monkeypatch.setattr(route, "run_cli", lambda *_a, **_k: _Done(stream))

    assert route.main() == 0

    return [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]


def test_the_next_invocation_reruns_a_run_another_model_served(
    route: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    other = _stream(_init("s-1"), _assistant(OTHER, "review"), _result())
    asked = _stream(_init("s-2"), _assistant(SONNET, "review"), _result())

    first = _main(route, monkeypatch, tmp_path, other)
    second = _main(route, monkeypatch, tmp_path, asked)
    third = _main(route, monkeypatch, tmp_path, asked)

    assert [row["outcome"] for row in first] == ["error"]
    assert [row["outcome"] for row in second] == ["error", "correct"]
    assert [row["session"] for row in second] == ["s-1", "s-2"]
    assert third == second
