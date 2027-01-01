"""The heavy turn on a host without POSIX file locks. This suite also runs on Windows."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from scripts.factory import heavy_turn
from tests.lib.expectations import expect_equal, expect_in

if TYPE_CHECKING:
    import pytest


def test_windows_gets_a_clear_refusal(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    expect_equal(heavy_turn.main(["--", "true"]), 2)
    expect_in("needs a POSIX host", capsys.readouterr().err)
