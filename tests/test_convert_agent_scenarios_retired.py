"""Tests for the retired-case list of scripts/eval/convert_agent_scenarios.py (issue #8334)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from tests.test_convert_agent_scenarios import (
    MAPPED_FILES,
    _expect,
    _expect_absent,
    _expect_in,
    conv,
    make_repo,
    row,
    write_source,
)

if TYPE_CHECKING:
    from pathlib import Path


def retire(repo: Path, body: str) -> None:
    path = repo / conv.RETIRED_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def test_a_retired_case_is_not_converted_but_its_source_row_still_counts(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    write_source(repo, "critic-scenarios.json", [row("S1"), row("S2")])
    retire(repo, json.dumps({"retired": [{"case": "critic/verdict-S1"}]}))
    cases, rows, failures = conv.convert_all(repo)
    _expect(failures, [], "failures")
    _expect([c.rel_dir for c in cases if c.skill == "critic"], ["critic/verdict-S2"], "active")
    _expect(sum(r[3] for r in rows), MAPPED_FILES + 1, "converted source rows")


def test_a_retired_case_left_on_disk_fails_the_check(tmp_path: Path) -> None:
    repo, out = make_repo(tmp_path), tmp_path / "out"
    write_source(repo, "critic-scenarios.json", [row("S1"), row("S2")])
    argv = ["--repo-root", str(repo), "--out", str(out)]
    _expect(conv.main(argv), conv.EXIT_OK, "write exit")
    retire(repo, json.dumps({"retired": [{"case": "critic/verdict-S1"}]}))
    _expect(conv.main([*argv, "--check"]), conv.EXIT_FAILURE, "check exit")


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (json.dumps({"retired": [{"case": "critic/verdict-GONE"}]}), "no source for critic"),
        ("not json", "cannot read"),
        (json.dumps({"rows": []}), "cannot read"),
        (json.dumps({"retired": [{"id": "S1"}]}), "cannot read"),
        (json.dumps({"retired": ["critic/verdict-S1"]}), "cannot read"),
    ],
)
def test_a_bad_retired_file_fails_closed_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], body: str, message: str
) -> None:
    repo = make_repo(tmp_path)
    retire(repo, body)
    out = tmp_path / "out"
    code = conv.main(["--repo-root", str(repo), "--out", str(out)])
    _expect(code, conv.EXIT_FAILURE, "exit code")
    _expect_in(message, capsys.readouterr().err, "stderr")
    _expect_absent(out)


@pytest.mark.parametrize(
    ("agent", "case"),
    [("security", "S1"), *(("code-reviewer", c) for c in ("CR2", "CR9", "CR17"))],
)
def test_a_security_case_never_retires(tmp_path: Path, agent: str, case: str) -> None:
    repo = make_repo(tmp_path)
    write_source(repo, f"{agent}-scenarios.json", [row(case), row("X2")])
    retire(repo, json.dumps({"retired": [{"case": f"{agent}/verdict-{case}"}]}))
    _, _, failures = conv.convert_all(repo)
    _expect(len(failures), 1, "failures")
    _expect_in(f"never retires: {agent}/verdict-{case}", failures[0], "failure")
