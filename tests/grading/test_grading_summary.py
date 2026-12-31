"""What the grader prints and writes for the people who read a grade."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from scripts.grading import __main__ as cli
from scripts.grading import rulings, run
from scripts.recheck.tools import Done
from tests.grading.conftest import GATE_FILE, NEVER, TEST_FILE, graded
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from tests.recheck.small_repo import Repo


def test_the_summary_names_the_tests_that_the_head_removed(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    names = "test_a_change_runs, test_no_change_does_not_run, test_each_name_runs"
    repo.commit({TEST_FILE: "def test_nothing():\n    pass\n"})

    expect_equal(cli.main(["--base", "main"]), 0)

    shown = capsys.readouterr().out
    expect(f"no longer has in {TEST_FILE}: {names}\n" in shown, shown)


def test_the_record_file_holds_no_token_and_stays_valid(
    repo: Repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The token is at the end, next to the closing quote that a later redaction would take.
    stopped = Done(9, "", "ValueError: password=hunter2supersecret")
    monkeypatch.setattr(run, "run_process", lambda *_, **__: stopped)
    repo.commit({TEST_FILE: "def test_nothing():\n    pass\n"})
    path = tmp_path / "record.json"

    cli.main(["--base", "main", "--record", str(path)])

    record = json.loads(path.read_text(encoding="utf-8"))
    shown = [facts["output"] for facts in record["runs"].values()]
    expect(shown and all("password=" in text for text in shown), str(shown))
    expect("hunter2" not in str(shown), str(shown))


def test_each_dispute_gets_its_ruling_before_the_work_ends(repo: Repo) -> None:
    repo.commit({TEST_FILE: "", GATE_FILE: NEVER})
    record = graded(repo)
    record["disputes_used"] = rulings.MAX_DISPUTES

    shown = cli.explain(record)

    wait, stop = shown.find("If one of them has no ruling"), shown.find("a rejection of each one")
    expect(0 < wait < stop < shown.find("Stop, and abandon the work"), shown)


def test_an_open_dispute_comes_before_a_new_one(repo: Repo) -> None:
    repo.commit({TEST_FILE: "", GATE_FILE: NEVER})
    record = graded(repo)
    warning = "do not post a new one"
    expect(warning not in cli.explain(record), "the first dispute has nothing to wait for")
    record["disputes_used"] = 1

    shown = cli.explain(record)

    expect(0 < shown.find(warning) < shown.find("post this comment"), shown)
