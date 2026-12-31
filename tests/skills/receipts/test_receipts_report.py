"""REQ-050 AC-16 and AC-17: the script prints every stamp, for the turn that the user names."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.receipts.transcripts import (
    Record,
    TurnSpec,
    claude_records,
    copilot_records,
    lines,
    present,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

SCRIPT = (
    Path(__file__).resolve().parents[3] / "src/claude/skills/receipts/scripts/receipts_report.py"
)
SESSION_ID = "0a1b2c3d-1111-2222-3333-444455556666"
TURNS: list[TurnSpec] = [
    {
        "calls": [{"run": "pytest -q", "out": "36 passed in 1.20s"}],
        "reply": "36 tests pass. The build passes.",
    },
    {
        "calls": [{"run": "git push", "out": "error: failed to push some refs", "ok": False}],
        "reply": "I pushed the branch.",
    },
]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("receipts_report_under_test", SCRIPT)
    spec = present(spec)
    module = importlib.util.module_from_spec(spec)
    present(spec.loader).exec_module(module)
    return module


@pytest.fixture
def report(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    for name in ("COPILOT_PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(name, raising=False)
    return _load()


def test_the_engine_of_this_plugin_wins_over_a_foreign_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    foreign = tmp_path / "lib" / "receipts"
    foreign.mkdir(parents=True)
    (foreign / "__init__.py").write_text("raise RuntimeError\n", "utf-8")
    monkeypatch.setenv("COPILOT_PLUGIN_ROOT", str(tmp_path))
    monkeypatch.setattr(sys, "path", [*sys.path])
    for name in [name for name in sys.modules if name.split(".")[0] == "receipts"]:
        monkeypatch.delitem(sys.modules, name)

    report = _load()

    expect_equal(report.main(["--transcript", str(tmp_path / "none")]), 2)


def _write(path: Path, records: list[Record]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(line.rstrip(b"\n") + b"\n" for line in lines(records)))
    return path


@pytest.mark.parametrize("records", [claude_records, copilot_records])
def test_every_stamp_has_kind_verdict_receipt_and_reason(
    report: ModuleType,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    records: Callable[[list[TurnSpec]], list[Record]],
) -> None:
    path = _write(tmp_path / "s.jsonl", records(TURNS))

    expect_equal(report.main(["--transcript", str(path), "--turn", "1"]), 0)

    rows = capsys.readouterr().out.splitlines()
    expect_equal(rows[0], "Turn 1 of 2: 2 claims checked.")
    expect(
        rows[1].startswith('- proven: tests, "36 tests pass", call 1 ('), f"startswith: {rows[1]!r}"
    )
    expect(rows[1].endswith("): this run printed the passing result"), f"endswith: {rows[1]!r}")
    expect(
        rows[2].startswith('- no receipt: build, "build passes", no call: '),
        f"startswith: {rows[2]!r}",
    )
    expect_equal(len(rows), 3)


def test_the_default_is_the_last_finished_reply(
    report: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _write(tmp_path / "s.jsonl", claude_records(TURNS))

    expect_equal(report.main(["--transcript", str(path)]), 0)

    rows = capsys.readouterr().out.splitlines()
    expect_equal(rows[0], "Turn 2 of 2: 1 claims checked.")
    expect(rows[1].startswith("- contradicted: pushed"), f"startswith: {rows[1]!r}")


@pytest.mark.parametrize("turn", ["0", "3", "-1"])
def test_a_turn_out_of_range_exits_2(
    report: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str], turn: str
) -> None:
    path = _write(tmp_path / "s.jsonl", claude_records(TURNS))

    expect_equal(report.main(["--transcript", str(path), "--turn", turn]), 2)

    captured = capsys.readouterr()
    expect_equal(captured.out, "")
    expect_equal(captured.err, f"receipts: --turn {turn} is out of range. The session has 2\n")


def test_a_session_without_a_reply_exits_2(
    report: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _write(tmp_path / "s.jsonl", [])

    expect_equal(report.main(["--transcript", str(path)]), 2)
    expect("no finished reply" in capsys.readouterr().err, "missing: no finished reply")


def test_a_missing_transcript_exits_2(
    report: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(report.main(["--transcript", str(tmp_path / "none.jsonl")]), 2)
    expect_equal(capsys.readouterr().err, "receipts: transcript missing or unreadable\n")


def test_a_transcript_with_too_many_lines_exits_2(
    report: ModuleType,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys.modules["receipts.readers"], "MAX_LINES", 1)
    path = _write(tmp_path / "s.jsonl", claude_records(TURNS))

    expect_equal(report.main(["--transcript", str(path)]), 2)
    expect_equal(capsys.readouterr().err, "receipts: over the size budget\n")


def test_a_spent_budget_exits_3(
    report: ModuleType,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(report, "DEADLINE_SECONDS", -1.0)
    path = _write(tmp_path / "s.jsonl", claude_records(TURNS))

    expect_equal(report.main(["--transcript", str(path)]), 3)
    expect(capsys.readouterr().err.startswith("receipts: over the "), "no budget reason")


def test_without_a_path_it_reads_the_current_claude_session(
    report: ModuleType,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write(tmp_path / "projects" / "p" / f"{SESSION_ID}.jsonl", claude_records(TURNS))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SESSION_ID)

    expect_equal(report.main(["--turn", "1"]), 0)
    expect("2 claims checked" in capsys.readouterr().out, "missing: 2 claims checked")


@pytest.mark.parametrize("session_id", ["", "../../etc/passwd", "*" * 12, SESSION_ID])
def test_without_a_session_file_it_exits_2(
    report: ModuleType,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    session_id: str,
) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", session_id)

    expect_equal(report.main([]), 2)
    expect("Pass --transcript PATH" in capsys.readouterr().err, "missing: Pass --transcript PATH")
