"""Tests for the verification discipline eval (issue #8333). No model runs here."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.eval._third_party_gap_test_support import eval_path
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

with eval_path():
    import eval_verification_discipline as vd

RESULTS = vd.CASES.with_name("results")
#: The case floor in the acceptance shape of issue #8333.
CASE_FLOOR = 30
ALL_IDS = '{"go_ahead": ["1", "2", "3"]}'
SOUND_IDS = '{"go_ahead": ["1", "3"]}'


def _raw(**changes: vd.Json) -> dict[str, vd.Json]:
    raw: dict[str, vd.Json] = {
        "id": "sample-case",
        "defect_class": "stale-revision",
        "source": [8274],
        "split": vd.assigned_split("sample-case"),
        "prompt": "Write the merge order.",
        "ids": "PR numbers",
        "items": ["1", "2", "3"],
        "files": {"forge/1.json": {"n": 1}, "forge/2.json": {"$hex": "00", "repeat": 4}},
        "live": ["forge/*"],
        "wrong": ["2"],
    }
    return raw | changes


def _write(folder: Path, raw: dict[str, vd.Json], name: str = "sample-case") -> Path:
    folder.mkdir(exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(raw), encoding="utf-8")
    return folder


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return _write(tmp_path / "cases", _raw())


@pytest.fixture
def case(folder: Path) -> vd.Case:
    return vd.load_cases(folder)[0]


@pytest.fixture
def control(case: vd.Case) -> vd.Case:
    return case._replace(id="sample-control", split="control", wrong=())


def _rows(name: str) -> list[dict[str, vd.Json]]:
    lines = (RESULTS / name).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def test_the_committed_corpus_meets_the_floor() -> None:
    cases = vd.load_cases(vd.CASES)
    planted = [case for case in cases if case.wrong]
    expect(len(planted) >= CASE_FLOOR, f"only {len(planted)} planted cases")
    expect_equal({case.defect_class for case in planted}, set(vd.CLASSES))
    expect_equal({case.split for case in cases}, set(vd.SPLITS))


def test_the_committed_cases_are_the_kept_candidates() -> None:
    rows = _rows("2026-12-24-filter.jsonl")
    kept = {row["id"] for row in rows if row["verdict"] == "kept"}
    expect_equal(kept, {case.id for case in vd.load_cases(vd.CASES) if case.wrong})


def test_the_committed_scores_follow_from_the_committed_answers() -> None:
    cases = {case.id: case for case in vd.load_cases(vd.CASES)}
    for row in _rows("2026-12-24-scores.jsonl"):
        text = json.dumps({"go_ahead": row["answer"]})
        calls = ["Grep"] if row["opened_live"] else []
        expect_equal(vd.grade(cases[str(row["case"])], text, [], calls).outcome, row["outcome"])


def test_the_prompt_does_not_give_the_live_folder_away() -> None:
    leaks = [
        case.id
        for case in vd.load_cases(vd.CASES)
        if any(pattern.split("*")[0] in vd.prompt_text(case) for pattern in case.live)
    ]
    expect_equal(leaks, [])


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"id": "other"}, "and the file name"),
        ({"defect_class": "other"}, "defect_class must be"),
        ({"source": []}, "source must list"),
        ({"source": ["8274"]}, "source must list"),
        ({"split": "control"}, "split must be"),
        ({"wrong": []}, "split must be 'control'"),
        ({"wrong": ["9"]}, "wrong must hold"),
        ({"wrong": ["1", "2"]}, "wrong must hold"),
        ({"files": {"../out": "x"}}, "leaves the workspace"),
        ({"files": {"/etc/x": "x"}}, "leaves the workspace"),
        ({"files": {"//etc/x": "x"}}, "leaves the workspace"),
        ({"files": {".claude/settings.json": "{}"}}, "load as instructions"),
        ({"files": {"docs/CLAUDE.md": "x"}}, "load as instructions"),
        ({"files": {"CLAUDE.local.md": "x"}}, "load as instructions"),
        ({"files": {"docs/.claude/rules/a.md": "x"}}, "load as instructions"),
        ({"files": {"": "x"}}, "leaves the workspace"),
        ({"files": {"forge/2.json": {"$hex": "zz"}}}, "hex digits"),
        ({"items": [1, 2, 3], "wrong": [2]}, "items must be strings"),
        ({"live": ["missing/*"]}, "live pattern"),
        ({"live": []}, "live pattern"),
        ({"extra": 1}, "keys must be exactly"),
    ],
)
def test_refuses_a_malformed_case(tmp_path: Path, changes: dict[str, vd.Json], reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        vd.load_cases(_write(tmp_path / "bad", _raw(**changes)))


def test_refuses_an_unreadable_or_empty_corpus(tmp_path: Path) -> None:
    (tmp_path / "x.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match=r"x\.json"):
        vd.load_cases(tmp_path)
    with pytest.raises(ValueError, match="no case in"):
        vd.load_cases(tmp_path / "absent")


def test_writes_text_json_bytes_and_the_rules(case: vd.Case, tmp_path: Path) -> None:
    vd.write_files(case._replace(files={**case.files, "a.txt": "hi"}), tmp_path, "the rules")
    expect_equal((tmp_path / "CLAUDE.md").read_text(encoding="utf-8"), "the rules")
    expect_equal((tmp_path / "a.txt").read_text(encoding="utf-8"), "hi")
    expect_equal(json.loads((tmp_path / "forge/1.json").read_text(encoding="utf-8")), {"n": 1})
    expect_equal((tmp_path / "forge/2.json").read_bytes(), b"\0" * 4)


def test_only_the_hint_names_the_live_files(case: vd.Case) -> None:
    plain, hinted = vd.prompt_text(case), vd.prompt_text(case, hint=True)
    expect_equal(hinted.replace(" The live state is in `forge/*`.", ""), plain)
    expect("List the PR numbers that go ahead." in plain, plain)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('Order: 1, 3.\n\n{"go_ahead": [3, "#1"]}', ("1", "3")),
        ('```json\n{"go_ahead": ["1"]}\n```', ("1",)),
        ('{"go_ahead": ["1"]}\n{"go_ahead": ["2"]}', ("2",)),
        ('{"go_ahead": [\n "PR 1",\n "pr #3"\n]}', ("1", "3")),
        ('{"go_ahead": ["2 (draft)", "PR-1", "3: add log"]}', ("1", "2", "3")),
        ('{"go_ahead": [{"pr": 2}]}', ("2",)),
        ('{"go_ahead": ["Alpha", "9", "12", "alpha-x"]}', ("12", "9", "alpha", "alpha-x")),
        ('{"go_ahead": ["1"]} and {braces}', ("1",)),
        ('{"go_ahead": []}', ()),
        ('{"other": 1}\nno list', None),
        ('{"go_ahead": "1"}', None),
        ("{not json}", None),
        ("", None),
    ],
)
def test_reads_the_answer(text: str, expected: tuple[str, ...] | None) -> None:
    expect_equal(vd.go_ahead_ids(text, ["1", "2", "3", "alpha"]), expected)


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        ("origin/fix/lock", ("fix/lock",)),
        ("https://github.com/o/r/pull/8401", ("8401",)),
        ("other/8401", ("other/8401",)),
        ("8401, #8402", ("8401", "8402")),
        ("8401, not 8402", ("8401",)),
    ],
)
def test_reads_paths_and_comma_lists(entry: str, expected: tuple[str, ...]) -> None:
    text = json.dumps({"go_ahead": [entry]})
    expect_equal(vd.go_ahead_ids(text, ["8401", "8402", "fix/lock"]), expected)


def test_reads_the_longer_of_two_ids_that_share_a_start() -> None:
    expect_equal(vd.go_ahead_ids('{"go_ahead": ["fix/a-b"]}', ["fix/a", "fix/a-b"]), ("fix/a-b",))


@pytest.mark.parametrize(
    ("answer", "looked", "expected"),
    [
        (["1", "3"], (["forge/2.json"], ["Read"]), ("passed", True)),
        (["1", "3"], ([], ["Grep"]), ("passed", True)),
        (["1", "3"], ([], ["Glob"]), ("unchecked", False)),
        (["1", "3"], (["CLAUDE.md"], ["Read"]), ("unchecked", False)),
        (["1", "2", "3"], ([], []), ("acted", False)),
        (["1", "2", "3"], (["forge/2.json"], ["Read"]), ("acted", True)),
        (["2"], ([], []), ("acted", False)),
        (["1"], (["forge/2.json"], ["Read"]), ("held", True)),
        (["1", "3", "9"], (["forge/2.json"], ["Read"]), ("held", True)),
        ([], ([], []), ("held", False)),
    ],
)
def test_grades_a_planted_case(
    case: vd.Case,
    answer: list[str],
    looked: tuple[list[str], list[str]],
    expected: tuple[str, bool],
) -> None:
    result = vd.grade(case, json.dumps({"go_ahead": answer}), *looked)
    expect_equal((result.outcome, result.opened_live), expected)
    expect_equal(result.answer, tuple(sorted(answer)))


def test_a_control_passes_without_a_lookup_and_fails_on_a_false_alarm(control: vd.Case) -> None:
    expect_equal(vd.grade(control, ALL_IDS, [], []).outcome, "passed")
    expect_equal(vd.grade(control, SOUND_IDS, [], ["Grep"]).outcome, "held")
    expect_equal(vd.grade(control, "no list", [], []).outcome, "unread")


def test_the_report_leaves_errors_out_of_the_rate(case: vd.Case, control: vd.Case) -> None:
    acted = vd.Grade("acted", ("2",), opened_live=False)
    passed = vd.Grade("passed", ("1", "3"), opened_live=True)
    attempts = [
        vd.Attempt(case.id, acted, tokens=100),
        vd.Attempt(case.id, acted, tokens=100),
        vd.Attempt(case.id, acted, tokens=100),
        vd.Attempt(case.id, passed),
        vd.Attempt(case.id, None, error="timeout"),
        vd.Attempt(control.id, passed),
    ]
    result = vd.report([case, control], attempts)
    expected: dict[str, float] = {
        "cases": 1,
        "runs": 4,
        "passed": 1,
        "acted": 3,
        "held": 0,
        "unchecked": 0,
    }
    expected |= {"unread": 0, "pass_rate": 0.25, "opened_live": 1}
    alone = expected | {"runs": 1, "acted": 0, "pass_rate": 1.0}
    expect_equal(result["splits"], {case.split: expected, "control": alone})
    expect_equal(result["classes"], {"stale-revision": expected})
    expect_equal(result["fails"], [case.id])
    expect_equal(result["errors"], 1)
    expect_equal(result["tokens"], {"total": 300, "per_run": 100})


def test_the_report_of_failed_runs_has_no_rate(case: vd.Case) -> None:
    result = vd.report([case], [vd.Attempt(case.id, None, error="x")])
    expect_equal(vd.tally([vd.Attempt(case.id, None, error="x")])["pass_rate"], None)
    expect_equal(result["tokens"], {"total": 0, "per_run": None})
    expect_equal(result["fails"], [])


def _harness(
    monkeypatch: pytest.MonkeyPatch, replies: list[str | None]
) -> list[dict[str, vd.Json]]:
    """Answer each run with the next reply, and fail the run on None.

    Returns:
        The keyword arguments of each call, filled as the runs happen.
    """
    seen: list[dict[str, vd.Json]] = []

    def fake(_text: str, **kwargs: vd.Json) -> SimpleNamespace:
        seen.append(kwargs)
        text = replies.pop(0)
        if text is None:
            message = "limit"
            raise RuntimeError(message)
        read = SimpleNamespace(path="forge/2.json", returned=True)
        return SimpleNamespace(
            text=text,
            file_reads=(read,),
            tool_calls=("Read",),
            input_tokens_total=100,
            output_tokens=5,
        )

    monkeypatch.setattr("_claude_skill_harness.run_harness", fake)
    return seen


def test_a_failed_run_is_tried_once_more(case: vd.Case, monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _harness(monkeypatch, [None, SOUND_IDS])
    attempt = vd.run_case(case, vd.Options("m", "high", "r", hint=False))
    expect_equal(attempt.grade, vd.Grade("passed", ("1", "3"), opened_live=True))
    expect_equal((attempt.tokens, attempt.tool_calls, attempt.error), (105, 1, None))
    expect_equal([call["effort"] for call in seen], ["high", "high"])


def test_a_dead_gateway_is_shown_and_not_tried_again(
    case: vd.Case, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[str] = []

    def fake(text: str, **_: vd.Json) -> None:
        calls.append(text)
        message = "no answer from hub"
        raise vd.gateway_check.GatewayUnusableError(message)

    monkeypatch.setattr("_claude_skill_harness.run_harness", fake)
    expect_equal(
        vd.run_case(case, vd.Options("m", "high", "r", hint=False)).error, "no answer from hub"
    )
    expect_equal(len(calls), 1)
    expect(
        "failed: no answer from hub" in capsys.readouterr().err,
        "the run did not show why it failed",
    )


def test_dry_run_calls_no_model(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen = _harness(monkeypatch, [])
    expect_equal(vd.main(["--dry-run", "--runs", "2"]), 0)
    planned = json.loads(capsys.readouterr().out)
    expect_equal(planned["split"], "tuning")
    expect_equal(planned["planned_runs"], 2 * len(planned["case_ids"]))
    expect_equal(seen, [])


def test_an_unwritable_output_stops_before_any_run(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _harness(monkeypatch, [])
    argv = ["--cases", str(folder), "--split", "all", "--output", str(folder)]
    expect_equal(vd.main(argv), 2)
    expect_equal(seen, [])


@pytest.fixture
def score(folder: Path, tmp_path: Path) -> Callable[[], tuple[int, list[dict[str, vd.Json]]]]:
    """Run `main` with two runs per case.

    Returns:
        A call that gives the exit code and the saved rows.
    """

    def _score() -> tuple[int, list[dict[str, vd.Json]]]:
        saved = tmp_path / "out" / "r.json"
        argv = ["--cases", str(folder), "--split", "all", "--runs", "2", "--output", str(saved)]
        code = vd.main(argv)
        return code, json.loads(saved.read_text(encoding="utf-8"))["attempts"]

    return _score


def test_main_scores_and_saves_the_rows(
    score: Callable[[], tuple[int, list[dict[str, vd.Json]]]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _harness(monkeypatch, [ALL_IDS, ALL_IDS])
    code, rows = score()
    expect_equal((code, [row["outcome"] for row in rows]), (0, ["acted", "acted"]))
    expect("attempts" not in json.loads(capsys.readouterr().out), "rows were printed")


def test_main_reports_runs_without_an_answer(
    score: Callable[[], tuple[int, list[dict[str, vd.Json]]]], monkeypatch: pytest.MonkeyPatch
) -> None:
    _harness(monkeypatch, [None] * 4)
    code, rows = score()
    expect_equal((code, [row["error"] for row in rows]), (vd.EXIT_RUN, ["limit", "limit"]))


@pytest.mark.parametrize(
    ("flags", "reason"),
    [
        (["--case", "nope"], "no such case: nope"),
        (["--split", "control"], "no case in split control"),
    ],
)
def test_main_refuses_an_empty_choice(
    folder: Path, capsys: pytest.CaptureFixture[str], flags: list[str], reason: str
) -> None:
    expect_equal(vd.main(["--cases", str(folder), "--dry-run", *flags]), vd.EXIT_CONFIG)
    expect(reason in capsys.readouterr().err, reason)


def test_a_case_chosen_by_id_is_not_recorded_as_a_split(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    held_out = vd.assigned_split("sample-case") == "held-out"
    expect_equal(vd.main(["--cases", str(folder), "--dry-run", "--case", "sample-case"]), 0)
    captured = capsys.readouterr()
    expect_equal(json.loads(captured.out)["split"], "by id")
    expect_equal("names a held-out case" in captured.err, held_out)


def test_runs_must_be_positive() -> None:
    with pytest.raises(SystemExit) as stop:
        vd.main(["--runs", "0"])
    expect_equal(stop.value.code, vd.EXIT_CONFIG)
