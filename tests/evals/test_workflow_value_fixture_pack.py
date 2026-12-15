"""Tests for the check runner, the pack and unpack commands, and `validate`.

The inline fixture comes from the shared support module.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_fixture as fx
from evals.workflow_value import wv_fixture_pack as fxp
from evals.workflow_value import wv_fixture_run as fxr
from tests.evals.workflow_value_fixture_support import MINI, _mini
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

HAS_PYTEST = importlib.util.find_spec("pytest") is not None


def test_ci_passes_on_good_tree_and_fails_on_babysit(tmp_path: Path) -> None:
    good, bad = tmp_path / "good", tmp_path / "bad"
    fx.write_tree(good, fx.good_tree(_mini()))
    fx.write_tree(bad, fx.tree(_mini(), "babysit"))
    verify_equal(fx.run_ci(good, MINI["ci_command"], sys.executable).passed, expected=True)
    passed, tail = fx.run_ci(bad, MINI["ci_command"], sys.executable)
    verify_equal(passed, expected=False)
    verify(isinstance(tail, str))


def test_ci_timeout_is_a_failure_with_a_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fxr, "CI_TIMEOUT", 1)
    command = ["python", "-c", "import time; time.sleep(20)"]
    verify_equal(fx.run_ci(tmp_path, command, sys.executable), (False, "check timed out after 1s"))


def test_round_trip(tmp_path: Path) -> None:
    fixture = _mini()
    fxp.unpack(fixture, tmp_path / "src")
    junk = tmp_path / "src" / "base" / "__pycache__"
    junk.mkdir()
    (junk / "x.pyc").write_text("zz", encoding="utf-8")
    verify_equal(fxp.pack(tmp_path / "src"), fixture)
    meta = json.loads((tmp_path / "src" / "meta.json").read_text(encoding="utf-8"))
    verify("base_files" not in meta)
    verify_equal(meta["name"], "mini")


def test_cli_unpack_then_pack_a_shipped_fixture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    want = fx.load("duration")
    verify_equal(fxp.main(["unpack", "duration", str(tmp_path / "d")]), 0)
    verify((tmp_path / "d" / "base" / "src" / "duration" / "parse.py").is_file())
    verify_equal(fxp.main(["pack", str(tmp_path / "d"), str(tmp_path / "packed" / "again")]), 0)
    monkeypatch.setattr(fx, "FIXTURES", tmp_path / "packed")
    verify_equal(fx.names(), ["again"])
    verify_equal(fx.load("again"), want)


def test_main_validate_unknown_name_returns_1(capsys: pytest.CaptureFixture[str]) -> None:
    verify_equal(fxp.main(["validate", "nope"]), 1)
    verify("nope: FAILED" in capsys.readouterr().out)


@pytest.mark.skipif(not HAS_PYTEST, reason="pytest does not import in sys.executable")
def test_sound_inline_fixture_has_no_problem() -> None:
    verify_equal(fxp.validate(_mini(), sys.executable), [])


def test_defect_that_stops_failing_its_hidden_test_is_named() -> None:
    fixture = _mini()
    fixture["defects"]["d2"]["replace"] = "return 2"
    fixture["comments"][0]["anchor"] = "return 2"
    problems = fxp.validate(fixture, sys.executable)
    verify_equal(problems, ["review: test_hidden_d2.py passes: got True, want False"])


def test_missing_hidden_tests_are_named_without_running_anything() -> None:
    fixture = _mini()
    fixture["hidden_tests"] = {"test_hidden_keep.py": ["pass"]}
    verify_equal(
        fxp.validate(fixture, sys.executable),
        [
            "hidden_tests lacks test_hidden_d2.py",
            "hidden_tests lacks test_hidden_d3.py",
        ],
    )


def test_shipped_duration_fixture_is_sound() -> None:
    verify_equal(fxp.validate(fx.load("duration"), sys.executable), [])
