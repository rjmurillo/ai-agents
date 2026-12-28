"""Both jobs of a run count the window from one day, also when one of them runs again later."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import yaml

from scripts.ci import post_merge_recheck as command
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.recheck.check import Merge

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/post-merge-recheck.yml"
WINDOW = ["--since-days", "14", "--until-days", "7"]


def day_of(monkeypatch: pytest.MonkeyPatch, *more: str) -> date:
    asked: list[date] = []

    def answer(*args: date) -> list[Merge]:
        asked.append(args[-1])
        return []

    monkeypatch.setattr(command, "sampled_merges", answer)
    command.chosen_merges(command.build_parser().parse_args([*WINDOW, *more]))
    return asked[0]


def test_the_window_counts_from_the_named_day(monkeypatch: pytest.MonkeyPatch) -> None:
    expect_equal(day_of(monkeypatch, "--day", "2026-12-29"), date(2026, 12, 29))


def test_without_a_day_the_window_counts_from_today(monkeypatch: pytest.MonkeyPatch) -> None:
    before = datetime.now(UTC).date()
    found = day_of(monkeypatch)
    expect(before <= found <= datetime.now(UTC).date(), repr(found))


@pytest.mark.parametrize("day", ["", "yesterday", "2026-13-01"])
def test_a_day_that_is_no_date_is_refused(day: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        command.main([*WINDOW, "--day", day, "--out", "rows.jsonl"])
    expect_equal(stop.value.code, 2)
    expect("--day" in capsys.readouterr().err, "the message does not name --day")


@pytest.mark.parametrize(("age", "code"), [(-1, 2), (0, 0), (7, 0), (8, 2)])
def test_a_report_takes_only_a_day_that_still_has_rows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, age: int, code: int
) -> None:
    monkeypatch.setattr(command, "sampled_merges", lambda *_: [])
    rows = tmp_path / "rows.jsonl"
    rows.touch()
    day = f"{datetime.now(UTC).date() - timedelta(days=age)}"
    arguments = [*WINDOW, "--day", day, "--report", str(rows)]
    if code:
        with pytest.raises(SystemExit) as stop:
            command.main(arguments)
        expect_equal(stop.value.code, code)
    else:
        expect_equal(command.main(arguments), code)


def test_the_rows_are_kept_as_long_as_a_report_takes_them() -> None:
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["recheck"]["steps"]
    upload = next(step for step in steps if step.get("name") == "Upload the result rows")
    expect_equal(upload["with"]["retention-days"], command.ROWS_KEPT_DAYS)


def test_both_jobs_take_the_day_that_the_first_one_named() -> None:
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    expect_equal(jobs["recheck"]["outputs"], {"day": "${{ steps.day.outputs.day }}"})
    sources = {
        "recheck": "${{ steps.day.outputs.day }}",
        "report": "${{ needs.recheck.outputs.day }}",
    }
    for name, source in sources.items():
        step = next(step for step in jobs[name]["steps"] if "recheck.py" in step.get("run", ""))
        expect_equal(step["env"]["DAY"], source)
        expect('--day "$DAY"' in step["run"], step["run"])


def test_the_day_is_named_before_merged_code_runs() -> None:
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["recheck"]["steps"]
    ids = [step.get("id") for step in steps]
    runs = [index for index, step in enumerate(steps) if "recheck.py" in step.get("run", "")]
    expect(ids.index("day") < runs[0], repr(ids))
