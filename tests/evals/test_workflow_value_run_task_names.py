"""Tests that a run plan refuses an unknown `--fixtures` or `--tracks` name.

`--fixtures nosuch --tracks nope --reps 1 --dry-run` planned 7 slots and exited 0.
`wv_run.main` must pass its task table to `dry_run` and `_start` (see handoff-D.md).
"""

from __future__ import annotations

import argparse
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_attempts, wv_run, wv_run_start
from evals.workflow_value.wv_run_plan import Slot
from tests.evals.test_workflow_value_run_plan_errors import FIXTURE, TASKS, TRACK
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Json


def _args(**selectors: list[str] | int | None) -> argparse.Namespace:
    chosen: dict[str, list[str] | int | None] = {"reps": None, "fixtures": None, "tracks": None}
    return argparse.Namespace(**{**chosen, **selectors})


def _slots() -> list[Slot]:
    return [Slot("claude", "base", "nosuch", "nope", 1)]


def test_a_dry_run_refuses_the_reported_plan_with_exit_2(capsys: Json) -> None:
    args = _args(fixtures=["nosuch"], tracks=["nope"])
    code = wv_run_start.dry_run(args, _slots(), TASKS)
    seen = capsys.readouterr()
    verify_equal(code, 2)
    lines = seen.err.splitlines()
    verify_equal(len(lines), 2)
    verify(lines[0].startswith("error: --fixtures nosuch: "), lines[0])
    verify(lines[1].startswith("error: --tracks nope: "), lines[1])
    verify_equal(seen.out, "")


def test_a_dry_run_and_a_real_run_through_main_refuse_the_reported_plan(
    tmp_path: Path, capsys: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The end-to-end case: `wv_run.main` hands its task table to both paths."""
    monkeypatch.setattr(wv_attempts, "start_errors", lambda *_a: pytest.fail("start check ran"))
    for extra in (["--dry-run"], []):
        argv = ["run", "--out", str(tmp_path / "out"), "--fixtures", "nosuch"]
        argv += ["--tracks", "nope", "--reps", "1", *extra]
        verify_equal(wv_run.main(argv), 2)
        seen = capsys.readouterr()
        verify("error: --fixtures nosuch: " in seen.err, seen.err)
        verify("error: --tracks nope: " in seen.err, seen.err)
        verify_equal(seen.out, "")
    verify(not (tmp_path / "out").exists())


def test_a_real_start_refuses_the_same_plan_before_any_start_check(
    capsys: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*_a: Json, **_k: Json) -> Json:
        message = "start check ran"
        raise AssertionError(message)

    monkeypatch.setattr(wv_attempts, "start_errors", forbidden)
    monkeypatch.setattr(wv_run_start, "_build", forbidden)
    args = _args(fixtures=["nosuch"], out=None, cache=None, protocol=None)
    verify(wv_run_start._start(args, {}, _slots(), TASKS) is None)
    verify(capsys.readouterr().err.startswith("error: --fixtures nosuch: "))


def test_the_message_names_every_registered_value() -> None:
    errors = wv_run_start.plan_errors(_args(fixtures=["x", "y"], tracks=["t"]), [], TASKS)
    verify_equal(len(errors), 2)
    verify("x, y" in errors[0] and all(f in errors[0] for f in TASKS["scored_fixtures"]), errors[0])
    verify(all(t in errors[1] for t in TASKS["tracks"]), errors[1])


def test_a_known_pilot_and_scored_fixture_and_every_track_pass() -> None:
    names = [*TASKS["scored_fixtures"], *TASKS["pilot_fixtures"]]
    verify_equal(
        wv_run_start.plan_errors(_args(fixtures=names, tracks=sorted(TASKS["tracks"])), [], TASKS),
        [],
    )


@pytest.mark.parametrize("empty", [None, []])
def test_no_selector_means_no_name_error(empty: list[str] | None) -> None:
    verify_equal(wv_run_start.plan_errors(_args(fixtures=empty, tracks=empty), [], TASKS), [])


def test_one_unknown_value_among_known_ones_is_listed_alone() -> None:
    errors = wv_run_start.plan_errors(
        _args(fixtures=[FIXTURE, "nosuch"], tracks=[TRACK]), [], TASKS
    )
    verify_equal(len(errors), 1)
    verify(errors[0].startswith("--fixtures nosuch: "), errors[0])


def test_a_given_task_table_overrides_the_shipped_one() -> None:
    tasks = {"scored_fixtures": ["only"], "tracks": {"t": {}}}
    verify_equal(wv_run_start.plan_errors(_args(fixtures=["only"], tracks=["t"]), [], tasks), [])
    bad = wv_run_start.plan_errors(_args(fixtures=[FIXTURE]), [], tasks)
    verify(bool(bad) and bad[0].startswith(f"--fixtures {FIXTURE}: "), str(bad))
