"""Tests for evals/workflow_value/wv_replicate.py and its tables."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_replicate
from evals.workflow_value.wv_replicate_tables import changed_sentence
from tests.evals.workflow_value_replicate_support import (
    FREEZE,
    FREEZE_2,
    frozen_protocol,
    make_run,
    rows_of,
    run_argv,
    task_hashes,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

MAX_LINES = 300

if TYPE_CHECKING:
    from pathlib import Path


def _render(first: list, second: list, notes: dict[str, str] | None = None) -> str:
    runs = [make_run("run 1", first), make_run("run 2", second, "b" * 40)]
    return wv_replicate.render(runs, "run 2", notes or {}, [["run 1", "run-1/report.md"]])


def _row_of(text: str, start: str) -> list[str]:
    line = next(line for line in text.splitlines() if line.startswith(start))
    return [cell.strip() for cell in line.strip("|").split("|")]


def test_the_same_rows_in_both_runs_give_equal_ratios_and_no_change() -> None:
    text = _render(rows_of(), rows_of())
    cells = _row_of(text, "| claude | t1 |")
    verify_equal(cells[2:4], cells[4:6])
    verify_equal(cells[6], "no")
    verify("Tracks: 0 of 2 verdicts changed (toolkit 2, lean 0)." in text, text)


def test_a_changed_verdict_is_named_in_the_sentence_and_the_table() -> None:
    text = _render(rows_of(toolkit=500), rows_of(toolkit=1000))
    cells = _row_of(text, "| claude | t1 |")
    verify_equal(cells[3], "wins")
    verify_equal(cells[5], "ties")
    verify_equal(cells[6], "yes: wins to ties")
    verify(
        "Tracks: 2 of 2 verdicts changed (toolkit 2, lean 0): "
        "claude t1 toolkit (wins to ties), codex" in text,
        text,
    )


def test_a_cell_with_no_reading_says_so_in_both_columns() -> None:
    text = _render(rows_of(codex_toolkit_accepted=False), rows_of(codex_toolkit_accepted=False))
    cells = _row_of(text, "| codex | t1 |")
    verify_equal(cells[2:], ["no reading", "no reading", "no reading", "no reading", "no reading"])
    verify("Tracks: 0 of 1 verdicts changed (toolkit 1, lean 0)." in text, text)


def test_a_reading_that_one_run_lacks_counts_as_a_change() -> None:
    text = _render(rows_of(), rows_of(codex_toolkit_accepted=False))
    verify_equal(_row_of(text, "| codex | t1 |")[6], "yes: wins to no reading")


def test_the_sentence_carries_the_commit_of_each_run_and_the_summary_date() -> None:
    sentence = changed_sentence(
        [make_run("run 1", rows_of()), make_run("run 2", rows_of(), "b" * 40)]
    )
    verify(f"(at {FREEZE[:10]}, 2026-12-15) (at bbbbbbbbbb, 2026-12-15)" in sentence, sentence)


def test_the_summary_shows_the_record_and_the_prior_run_and_the_links() -> None:
    text = _render(rows_of(), rows_of(), {"summary": "SUMMARY", "limits": "LIMITS"})
    verify("- run 1: freeze commit a1b2c3d4e5, 6 rows, prior run." in text, text)
    verify("- run 2: freeze commit bbbbbbbbbb, 6 rows, run of record." in text, text)
    verify(text.index("SUMMARY") < text.index("## Replication by track") < text.index("LIMITS"))
    verify(text.rstrip().endswith("- [run 1](run-1/report.md)"), text[-200:])


def test_each_run_keeps_its_own_ratio() -> None:
    first, second = rows_of(toolkit=500), rows_of(toolkit=1000)
    text = _render(first, second)
    verify("| claude | t1 | 0.500 | wins | 1.000 | ties |" in text, text)


@pytest.mark.parametrize("bad", ["a|b|c", "a||c|d", "a|b|c|d|e"])
def test_a_run_spec_with_the_wrong_fields_is_refused(bad: str) -> None:
    with pytest.raises(ValueError, match="needs 4 fields"):
        wv_replicate.split_spec(bad, 4, "--run")


def test_different_protocol_fields_give_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = run_argv(
        tmp_path, {**frozen_protocol(), "title": "another experiment"}, tmp_path / "x.md"
    )
    verify_equal(wv_replicate.main(argv), 2)
    verify("the protocols differ in their fields" in capsys.readouterr().err)
    verify(not (tmp_path / "x.md").exists(), "no file for runs that differ")


def test_a_different_frozen_task_file_gives_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    second = {
        **frozen_protocol(),
        "frozen": {"files": {**task_hashes(), "evals/workflow_value/tasks.json": "0" * 64}},
    }
    verify_equal(wv_replicate.main(run_argv(tmp_path, second, tmp_path / "x.md")), 2)
    err = capsys.readouterr().err
    verify("run 'run 2'" in err and "evals/workflow_value/tasks.json" in err, err)


def test_the_frozen_block_may_differ(tmp_path: Path) -> None:
    second = {**frozen_protocol(), "frozen": {"digest": "other", "files": task_hashes()}}
    verify_equal(wv_replicate.main(run_argv(tmp_path, second, tmp_path / "x.md")), 0)


def test_an_incomplete_frozen_run_gets_no_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = tmp_path / "rows.jsonl"
    rows.write_text("", encoding="utf-8")
    argv = run_argv(tmp_path, frozen_protocol(), tmp_path / "x.md")
    argv[1] = f"run 1|{rows}|{tmp_path / 'first.json'}|{FREEZE}"
    verify_equal(wv_replicate.main(argv), 2)
    verify("is not complete" in capsys.readouterr().err)


def test_the_record_must_be_one_of_the_labels(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = run_argv(tmp_path, frozen_protocol(), tmp_path / "x.md")
    argv[argv.index("--record") + 1] = "run 3"
    verify_equal(wv_replicate.main(argv), 2)
    verify("--record one of them" in capsys.readouterr().err)


def test_the_cli_writes_the_file_for_run_1_as_both_runs(tmp_path: Path) -> None:
    out = tmp_path / "deep" / "report.md"
    argv = [*run_argv(tmp_path, frozen_protocol(), out), "--link", "run 1|run-1/report.md"]
    verify_equal(wv_replicate.main(argv), 0)
    text = out.read_text(encoding="utf-8")
    verify("Tracks: 0 of 15 verdicts changed (toolkit 10, lean 5)." in text, text[-600:])
    verify(len(text.splitlines()) <= MAX_LINES, f"{len(text.splitlines())} lines")
    verify("- [run 1](run-1/report.md)" in text)


def test_the_same_protocol_with_two_freeze_commits_is_comparable(tmp_path: Path) -> None:
    out = tmp_path / "x.md"
    verify_equal(wv_replicate.main(run_argv(tmp_path, frozen_protocol(), out)), 0)
    text = out.read_text(encoding="utf-8")
    verify(f"- run 1: freeze commit {FREEZE[:10]}," in text, text[:400])
    verify(f"- run 2: freeze commit {FREEZE_2[:10]}," in text, text[:400])


def _error_lines(capsys: pytest.CaptureFixture[str]) -> list[str]:
    return capsys.readouterr().err.strip().splitlines()


@pytest.mark.parametrize("flag", ["--tasks", "--splits"])
def test_a_missing_task_or_splits_file_gives_one_error_line_and_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flag: str
) -> None:
    argv = [*run_argv(tmp_path, frozen_protocol(), tmp_path / "x.md"), flag, str(tmp_path / "no")]
    verify_equal(wv_replicate.main(argv), 2)
    lines = _error_lines(capsys)
    verify_equal(len(lines), 1)
    verify(lines[0].startswith("error: "), lines[0])


@pytest.mark.parametrize("position", [1, 2])
def test_a_missing_rows_or_protocol_file_gives_one_error_line_and_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], position: int
) -> None:
    argv = run_argv(tmp_path, frozen_protocol(), tmp_path / "x.md")
    parts = argv[1].split("|")
    parts[position] = str(tmp_path / "no")
    argv[1] = "|".join(parts)
    verify_equal(wv_replicate.main(argv), 2)
    lines = _error_lines(capsys)
    verify_equal(len(lines), 1)
    verify(lines[0].startswith("error: "), lines[0])
    verify(not (tmp_path / "x.md").exists())


def test_a_notes_folder_that_does_not_exist_gives_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = [
        *run_argv(tmp_path, frozen_protocol(), tmp_path / "x.md"),
        "--notes",
        str(tmp_path / "n"),
    ]
    verify_equal(wv_replicate.main(argv), 2)
    verify("error: --notes folder does not exist" in "".join(_error_lines(capsys)))
    verify(not (tmp_path / "x.md").exists())


def test_a_notes_folder_adds_its_summary(tmp_path: Path) -> None:
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "summary.md").write_text("SUMMARY TEXT", encoding="utf-8")
    argv = [
        *run_argv(tmp_path, frozen_protocol(), tmp_path / "x.md"),
        "--notes",
        str(tmp_path / "notes"),
    ]
    verify_equal(wv_replicate.main(argv), 0)
    verify("SUMMARY TEXT" in (tmp_path / "x.md").read_text(encoding="utf-8"))
