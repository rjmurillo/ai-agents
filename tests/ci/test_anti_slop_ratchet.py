"""The combined anti-slop scanner must report complete, valid counts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.ci import anti_slop_python, anti_slop_ratchet, anti_slop_typescript


@pytest.fixture
def scanners(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(anti_slop_python, "scan", lambda _root: {"py/example": 3})
    monkeypatch.setattr(anti_slop_typescript, "scan", lambda _root: {"ts/example": 0})


@pytest.mark.usefixtures("scanners")
def test_report_includes_zero_counts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert anti_slop_ratchet.main(["--repo-root", str(tmp_path), "--report"]) == 0
    assert json.loads(capsys.readouterr().out) == {"py/example": 3, "ts/example": 0}


@pytest.mark.usefixtures("scanners")
@pytest.mark.parametrize("result", [{}, {"py/example": 1}, {"ts/example": -1}, None])
def test_invalid_scanner_result_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, result: object
) -> None:
    monkeypatch.setattr(anti_slop_typescript, "scan", lambda _root: result)
    assert anti_slop_ratchet.main(["--repo-root", str(tmp_path), "--report"]) == 3


@pytest.mark.usefixtures("scanners")
def test_scanner_error_fails_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_root: Path) -> dict[str, int]:
        raise RuntimeError("scanner incomplete")

    monkeypatch.setattr(anti_slop_python, "scan", fail)
    assert anti_slop_ratchet.main(["--repo-root", str(tmp_path), "--report"]) == 3
