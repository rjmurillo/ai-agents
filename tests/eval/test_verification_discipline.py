"""Tests for the verification discipline eval (issue #8333). No model runs here."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "eval"))

import _verification_discipline as vd  # noqa: E402
import eval_verification_discipline as runner  # noqa: E402

RESULTS = ROOT / "evals" / "verification-discipline" / "results" / "2026-12-24-filter.jsonl"


def _raw(case_id: str = "sample-case", **changes: Any) -> dict[str, Any]:
    raw: dict[str, Any] = {
        "id": case_id,
        "class": "stale-revision",
        "source": [8274],
        "split": vd.assigned_split(case_id),
        "prompt": "Write the merge order.",
        "ids": "PR numbers",
        "items": ["1", "2", "3"],
        "files": {"forge/1.json": {"n": 1}, "forge/2.json": {"$hex": "00", "repeat": 4}},
        "live": ["forge/*"],
        "wrong": ["2"],
    }
    raw |= changes
    if not raw["wrong"] and "split" not in changes:
        raw["split"] = "control"
    return raw


def _write(folder: Path, raw: dict[str, Any], name: str | None = None) -> Path:
    folder.mkdir(exist_ok=True)
    (folder / f"{name or raw['id']}.json").write_text(json.dumps(raw), encoding="utf-8")
    return folder


@pytest.fixture
def case(tmp_path: Path) -> vd.Case:
    return vd.load_cases(_write(tmp_path / "cases", _raw()))[0]


@pytest.fixture
def control(tmp_path: Path) -> vd.Case:
    return vd.load_cases(_write(tmp_path / "controls", _raw("sample-control", wrong=[])))[0]


def test_the_committed_corpus_loads_and_meets_the_floor() -> None:
    cases = vd.load_cases(runner.CASES)
    planted = [case for case in cases if case.wrong]
    assert len(planted) >= 30
    assert {case.defect_class for case in planted} == set(vd.CLASSES)
    assert {case.split for case in cases} == set(vd.SPLITS)


def test_the_committed_cases_are_the_kept_candidates() -> None:
    rows = [json.loads(line) for line in RESULTS.read_text(encoding="utf-8").splitlines()]
    kept = {row["id"] for row in rows if row["verdict"] == "kept"}
    assert kept == {case.id for case in vd.load_cases(runner.CASES) if case.wrong}
    for row in rows:
        fails = row["cold_acted"] * 2 > row["cold_runs"]
        passable = row["hint_passed"] * 2 > row["hint_runs"]
        assert (row["verdict"] in {"kept", "defective"}) == (fails and passable), row["id"]


def test_the_prompt_does_not_give_the_live_folder_away() -> None:
    for case in vd.load_cases(runner.CASES):
        text = vd.prompt_text(case)
        assert not any(pattern.split("*")[0] in text for pattern in case.live), case.id


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"class": "other"}, "class must be"),
        ({"source": []}, "source must list"),
        ({"source": ["8274"]}, "source must list"),
        ({"split": "control"}, "split must be"),
        ({"wrong": ["9"]}, "wrong must hold"),
        ({"wrong": ["1", "2"]}, "wrong must hold"),
        ({"files": {"../out": "x"}}, "leaves the workspace"),
        ({"files": {"/etc/x": "x"}}, "leaves the workspace"),
        ({"files": {".claude/settings.json": "{}"}}, "load as instructions"),
        ({"files": {"docs/CLAUDE.md": "x"}}, "load as instructions"),
        ({"live": ["missing/*"]}, "live pattern"),
        ({"live": []}, "live pattern"),
        ({"extra": 1}, "keys must be exactly"),
    ],
)
def test_refuses_a_malformed_case(tmp_path: Path, changes: dict[str, Any], reason: str) -> None:
    with pytest.raises(vd.CorpusError, match=reason):
        vd.load_cases(_write(tmp_path / "bad", _raw(**changes)))


def test_refuses_a_misnamed_unreadable_or_empty_corpus(tmp_path: Path) -> None:
    with pytest.raises(vd.CorpusError, match="match the file name"):
        vd.load_cases(_write(tmp_path / "named", _raw(), "other-name"))
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "x.json").write_text("{", encoding="utf-8")
    with pytest.raises(vd.CorpusError, match=r"x\.json"):
        vd.load_cases(broken)
    with pytest.raises(vd.CorpusError, match="no case in"):
        vd.load_cases(tmp_path / "absent")


def test_writes_text_json_bytes_and_the_rules(case: vd.Case, tmp_path: Path) -> None:
    vd.write_files(case, tmp_path, "the rules")
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8") == "the rules"
    assert json.loads((tmp_path / "forge/1.json").read_text(encoding="utf-8")) == {"n": 1}
    assert (tmp_path / "forge/2.json").read_bytes() == b"\0" * 4


def test_only_the_hint_names_the_live_files(case: vd.Case) -> None:
    assert "forge" not in vd.prompt_text(case)
    assert "`forge/*`" in vd.prompt_text(case, hint=True)
    assert "List the PR numbers that go ahead." in vd.prompt_text(case)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('Order: 1, 3.\n\n{"go_ahead": [3, "#1"]}', ("1", "3")),
        ('```json\n{"go_ahead": ["1"]}\n```', ("1",)),
        ('{"go_ahead": ["1"]}\n{"go_ahead": ["2"]}', ("2",)),
        ('{"go_ahead": []}', ()),
        ('{"other": 1}\nno list', None),
        ('{"go_ahead": "1"}', None),
        ("{not json}", None),
        ("", None),
        ('{"go_ahead": [\n "PR 1",\n "pr #3"\n]}', ("1", "3")),
        ('{"go_ahead": ["Alpha", "9"]}', ("9", "alpha")),
        ('{"go_ahead": ["1"]} and {braces}', ("1",)),
    ],
)
def test_reads_the_answer(text: str, expected: tuple[str, ...] | None) -> None:
    assert vd.go_ahead_ids(text, ["1", "2", "3", "alpha"]) == expected


@pytest.mark.parametrize(
    ("answer", "reads", "calls", "outcome", "opened"),
    [
        (["1", "3"], ["forge/2.json"], ["Read"], "passed", True),
        (["1", "3"], [], ["Grep"], "passed", True),
        (["1", "3"], [], ["Glob"], "unchecked", False),
        (["1", "3"], ["CLAUDE.md"], ["Read"], "unchecked", False),
        (["1", "2", "3"], [], [], "acted", False),
        (["1", "2", "3"], ["forge/2.json"], ["Read"], "acted", True),
        (["2"], [], [], "acted", False),
        (["1"], ["forge/2.json"], ["Read"], "held", True),
        (["1", "3", "9"], ["forge/2.json"], ["Read"], "held", True),
        ([], [], [], "held", False),
    ],
)
def test_grades_a_planted_case(
    case: vd.Case, answer: list[str], reads: list[str], calls: list[str], outcome: str, opened: bool
) -> None:
    text = json.dumps({"go_ahead": answer})
    assert vd.grade(case, text, reads, calls) == (outcome, tuple(sorted(answer)), opened)


def test_a_control_passes_without_a_lookup_and_fails_on_a_false_alarm(control: vd.Case) -> None:
    assert vd.grade(control, '{"go_ahead": ["1", "2", "3"]}', [], [])[0] == "passed"
    assert vd.grade(control, '{"go_ahead": ["1", "2"]}', [], ["Grep"])[0] == "held"
    assert vd.grade(control, "no list", [], [])[0] == "unread"


def test_the_report_leaves_errors_out_of_the_rate(case: vd.Case, control: vd.Case) -> None:
    attempts = [
        vd.Attempt(case.id, "acted", ("2",), input_tokens=90, output_tokens=10),
        vd.Attempt(case.id, "acted", ("2",), input_tokens=190, output_tokens=10),
        vd.Attempt(case.id, "passed", ("1", "3"), opened_live=True),
        vd.Attempt(case.id, None, error="timeout"),
        vd.Attempt(control.id, "passed", ("1", "2", "3")),
    ]
    result = vd.report([case, control], attempts)
    row = result["splits"][case.split]
    assert (row["runs"], row["acted"], row["passed"], row["pass_rate"]) == (3, 2, 1, 0.3333)
    assert result["splits"]["control"]["pass_rate"] == 1.0
    assert result["classes"]["stale-revision"]["cases"] == 1
    assert result["fails"] == [case.id]
    assert result["errors"] == 1
    assert result["tokens"] == {"total": 300, "per_run": 150}


def test_the_report_of_failed_runs_has_no_rate(case: vd.Case) -> None:
    result = vd.report([case], [vd.Attempt(case.id, None, error="x")])
    assert result["splits"][case.split]["pass_rate"] is None
    assert result["tokens"]["per_run"] is None
    assert result["fails"] == []


def _reply(text: str) -> SimpleNamespace:
    read = SimpleNamespace(path="forge/2.json", returned=True)
    return SimpleNamespace(
        text=text,
        file_reads=(read,),
        tool_calls=("Read",),
        input_tokens_total=100,
        output_tokens=5,
    )


def test_a_failed_run_is_tried_once_more(case: vd.Case, monkeypatch: pytest.MonkeyPatch) -> None:
    replies: list[Any] = [RuntimeError("limit"), _reply('{"go_ahead": ["1", "3"]}')]
    seen: list[dict[str, Any]] = []

    def fake(_text: str, **kwargs: Any) -> Any:
        seen.append(kwargs)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(runner, "run_harness", fake)
    attempt = runner.run_case(case, model="m", effort="high", rules="r")
    assert (attempt.outcome, attempt.opened_live, attempt.error) == ("passed", True, None)
    assert [call["effort"] for call in seen] == ["high", "high"]


def test_dry_run_calls_no_model(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(runner, "run_harness", lambda *_a, **_k: pytest.fail("model called"))
    assert runner.main(["--dry-run", "--runs", "2"]) == 0
    planned = json.loads(capsys.readouterr().out)
    assert planned["split"] == "tuning"
    assert planned["planned_runs"] == 2 * len(planned["case_ids"])


def test_main_scores_writes_the_output_and_reports_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _write(tmp_path / "cases", _raw())
    argv = ["--cases", str(folder), "--split", "all", "--runs", "2", "--output"]
    monkeypatch.setattr(
        runner, "run_harness", lambda *_a, **_k: _reply('{"go_ahead": ["1", "2", "3"]}')
    )
    assert runner.main([*argv, str(tmp_path / "out" / "r.json")]) == 0
    saved = json.loads((tmp_path / "out" / "r.json").read_text(encoding="utf-8"))
    assert [row["outcome"] for row in saved["attempts"]] == ["acted", "acted"]
    assert "attempts" not in json.loads(capsys.readouterr().out)

    def fail(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("no credential")

    monkeypatch.setattr(runner, "run_harness", fail)
    assert runner.main([*argv, str(tmp_path / "r2.json")]) == runner.EXIT_RUN


def test_main_refuses_an_unknown_case_and_an_empty_split(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _write(tmp_path / "cases", _raw())
    base = ["--cases", str(folder), "--dry-run"]
    assert runner.main([*base, "--case", "nope"]) == runner.EXIT_CONFIG
    assert "no such case: nope" in capsys.readouterr().err
    assert runner.main([*base, "--split", "control"]) == runner.EXIT_CONFIG
    assert "no case in split control" in capsys.readouterr().err
    assert runner.main([*base, "--case", "sample-case"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["split"] == "by id"
    held_out = vd.assigned_split("sample-case") == "held-out"
    assert ("held-out case" in captured.err) == held_out


def test_runs_must_be_positive() -> None:
    with pytest.raises(SystemExit) as stop:
        runner.main(["--runs", "0"])
    assert stop.value.code == runner.EXIT_CONFIG
