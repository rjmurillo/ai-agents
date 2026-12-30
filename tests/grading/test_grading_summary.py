"""What the grader prints and writes for the people who read a grade."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from scripts.grading import __main__ as cli
from tests.grading.conftest import TEST_FILE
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


def test_the_record_file_holds_no_token(
    repo: Repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The path stands in for a token, because the record holds it for sure.
    monkeypatch.setenv("GH_TOKEN", TEST_FILE)
    repo.commit({TEST_FILE: "def test_nothing():\n    pass\n"})
    path = tmp_path / "record.json"

    cli.main(["--base", "main", "--record", str(path)])

    written = path.read_text(encoding="utf-8")
    expect(TEST_FILE not in written, written)
    expect_equal(json.loads(written)["verdict"], "pass")
