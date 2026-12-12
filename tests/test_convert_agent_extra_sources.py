"""Tests for the post-archive source directory of scripts/eval/convert_agent_scenarios.py."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from tests.test_convert_agent_scenarios import (
    MAPPED_FILES,
    _expect,
    conv,
    make_repo,
    row,
)

if TYPE_CHECKING:
    from pathlib import Path


def _write_extra(repo: Path, agent: str, rows: list[dict[str, str | int | list[str]]]) -> None:
    directory = repo / conv.EXTRA_DIR
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{agent}.json").write_text(json.dumps({"scenarios": rows}), encoding="utf-8")


def test_a_post_archive_source_converts_and_checks_clean(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    _write_extra(repo, "analyst", [row("X1"), row("X2")])
    cases, rows, failures = conv.convert_all(repo)
    _expect(failures, [], "failures")
    _expect(len(cases), MAPPED_FILES + 2, "case count")
    _expect(rows[-1], (f"{conv.EXTRA_DIR}/analyst.json", "analyst", 2, 2), "extra row")
    out = tmp_path / "o"
    _expect(conv.main(["--repo-root", str(repo), "--out", str(out)]), conv.EXIT_OK, "write")
    _expect(
        conv.main(["--repo-root", str(repo), "--out", str(out), "--check"]), conv.EXIT_OK, "check"
    )


def test_check_fails_when_a_post_archive_case_loses_its_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    _write_extra(repo, "analyst", [row("X1")])
    out = tmp_path / "o"
    conv.main(["--repo-root", str(repo), "--out", str(out)])
    (repo / conv.EXTRA_DIR / "analyst.json").unlink()
    capsys.readouterr()
    code = conv.main(["--repo-root", str(repo), "--out", str(out), "--check"])
    _expect(code, conv.EXIT_FAILURE, "exit code")
    if "extra: analyst/verdict-X1/prompt.md" not in capsys.readouterr().out:
        pytest.fail("--check did not name the case whose source was removed")


def test_a_post_archive_id_that_repeats_an_archived_id_is_a_duplicate(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    _write_extra(repo, "analyst", [row("analyst")])
    failures = conv.convert_all(repo)[2]
    if not any("duplicate case analyst/verdict-analyst" in f for f in failures):
        pytest.fail(f"no duplicate-case failure in {failures!r}")


def test_a_post_archive_source_for_an_unknown_agent_is_a_config_error(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    _write_extra(repo, "ghost", [row("X1")])
    code = conv.main(["--repo-root", str(repo), "--out", str(tmp_path / "o")])
    _expect(code, conv.EXIT_CONFIG, "exit code")
