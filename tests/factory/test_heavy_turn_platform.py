"""The heavy turn on a host without POSIX file locks. The Windows job runs this suite too."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import pytest

from scripts.factory import heavy_turn
from tests.lib.expectations import expect_equal, expect_in

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.windows_path
def test_windows_gets_a_clear_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    expect_equal(heavy_turn.main(["--lock", str(tmp_path / "turn.lock"), "--", "true"]), 2)
    expect_in("needs a POSIX host", capsys.readouterr().err)
