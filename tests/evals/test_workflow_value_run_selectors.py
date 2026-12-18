"""Tests that `wv_run.py` refuses an unknown `--harness` and that a dry run checks the plan.

An unknown harness name gave a bare `KeyError` from `plan_slots`. A dry run
printed a plan with a slot named two times and exited 0.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_run
from tests.evals.test_workflow_value_run_plan_errors import FIXTURE, TRACK, _argv
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Json

CFG = json.loads((wv_run.HERE / "protocol.json").read_text(encoding="utf-8"))
KNOWN = sorted(CFG["harnesses"])


def test_an_unknown_harness_gives_one_error_line_and_exit_2(tmp_path: Path, capsys: Json) -> None:
    code = wv_run.main(_argv(tmp_path / "out", harness=["bogus"]))
    err = capsys.readouterr().err.splitlines()
    verify_equal(code, 2)
    verify_equal(len(err), 1)
    verify(err[0].startswith("error: --harness bogus:"), err[0])
    verify(all(name in err[0] for name in KNOWN), err[0])
    verify(not (tmp_path / "out").exists())


def test_an_unknown_harness_among_known_ones_is_refused_as_well(
    tmp_path: Path, capsys: Json
) -> None:
    code = wv_run.main(_argv(tmp_path / "out", harness=[KNOWN[0], "bogus", "worse"]))
    err = capsys.readouterr().err.splitlines()
    verify_equal(code, 2)
    verify_equal(len(err), 1)
    verify("bogus, worse" in err[0], err[0])


def test_an_unknown_harness_is_refused_in_a_dry_run_too(tmp_path: Path, capsys: Json) -> None:
    code = wv_run.main([*_argv(tmp_path / "out", harness=["bogus"]), "--dry-run"])
    verify_equal(code, 2)
    verify(capsys.readouterr().err.startswith("error: --harness bogus:"))


def test_a_known_harness_still_plans(tmp_path: Path, capsys: Json) -> None:
    code = wv_run.main([*_argv(tmp_path / "out", harness=[KNOWN[0]]), "--dry-run"])
    verify_equal(code, 0)
    verify(capsys.readouterr().out.endswith("1 slots\n"))


@pytest.mark.parametrize(
    ("selector", "flag"),
    [
        ({"harness": ["claude", "claude"]}, "harness"),
        ({"fixtures": [FIXTURE, FIXTURE]}, "fixtures"),
        ({"tracks": [TRACK, TRACK]}, "tracks"),
        ({"reps": ["0"]}, "reps"),
    ],
)
def test_a_dry_run_refuses_a_plan_that_a_real_run_refuses(
    selector: dict[str, list[str]], flag: str, tmp_path: Path, capsys: Json
) -> None:
    code = wv_run.main([*_argv(tmp_path / "out", **selector), "--dry-run"])
    seen = capsys.readouterr()
    verify_equal(code, 2)
    verify(seen.err.startswith("error: "), f"{flag}: {seen.err!r}")
    verify("slots" not in seen.out, seen.out)


ARMS = sorted({arm for harness in CFG["harnesses"].values() for arm in harness["arms"]})


def test_an_unknown_arm_gives_one_error_line_and_exit_2(tmp_path: Path, capsys: Json) -> None:
    code = wv_run.main(_argv(tmp_path / "out", arms=["bsae"]))
    err = capsys.readouterr().err.splitlines()
    verify_equal(code, 2)
    verify_equal(len(err), 1)
    verify(err[0].startswith("error: --arms bsae: not an arm of the protocol"), err[0])
    verify(all(name in err[0] for name in ARMS), err[0])
    verify(not (tmp_path / "out").exists())


def test_an_unknown_arm_among_known_ones_is_refused_in_a_dry_run(
    tmp_path: Path, capsys: Json
) -> None:
    code = wv_run.main([*_argv(tmp_path / "out", arms=["base", "bogus"]), "--dry-run"])
    verify_equal(code, 2)
    verify("--arms bogus:" in capsys.readouterr().err)


def test_an_unknown_harness_and_an_unknown_arm_give_two_lines(tmp_path: Path, capsys: Json) -> None:
    code = wv_run.main(_argv(tmp_path / "out", harness=["bogus"], arms=["bogus"]))
    err = capsys.readouterr().err.splitlines()
    verify_equal(code, 2)
    verify(err[0].startswith("error: --harness bogus:"), err[0])
    verify(err[1].startswith("error: --arms bogus:"), err[1])


def test_an_arm_of_one_harness_is_known_for_the_protocol(tmp_path: Path, capsys: Json) -> None:
    code = wv_run.main([*_argv(tmp_path / "out", harness=["claude"], arms=["lean"]), "--dry-run"])
    verify_equal(code, 0)
    verify(capsys.readouterr().out.endswith("1 slots\n"))
