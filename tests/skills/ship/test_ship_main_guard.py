"""In-process run of each ship script as ``__main__``, so the suite measures the guard line."""

from __future__ import annotations

import runpy
import sys

import pytest

from tests.require_support import require, require_equal
from tests.skills.ship.ship_helpers import SCRIPTS


@pytest.mark.parametrize("script", ["ship_detect.py", "ship_preflight.py", "ship_pr.py"])
def test_main_guard_ends_on_the_stop_line_in_process(script, monkeypatch, capsys):
    """Run each script as ``__main__`` here, so the guard line is measured by the suite."""
    monkeypatch.setattr(sys, "argv", [script, "--bogus", "--output-format", "human"])
    with pytest.raises(SystemExit) as stop:
        runpy.run_path(str(SCRIPTS / script), run_name="__main__")
    require_equal(stop.value.code, 2)
    last = capsys.readouterr().out.splitlines()[-1]
    require(last.startswith("STOP: bad-arguments"), script)
