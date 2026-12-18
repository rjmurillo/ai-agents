"""Test that a rerun with the same `--out` resumes: the README says so, this proves it.

No model: `execute` is a stand-in. The first start is cut off in the second slot, as an
interrupt would. The second start must keep the finished attempt byte for byte, must run
only the missing slot, and must write into the same folder.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from evals.workflow_value import wv_run
from tests.evals import workflow_value_run_rules_support as support
from tests.evals.workflow_value_run_rules_support import patch_start, run_argv, write_protocol
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from evals.workflow_value.wv_types import Json


run_env = support.run_env


def _records(out: Path) -> dict[str, bytes]:
    return {p.parent.name: p.read_bytes() for p in sorted(out.glob("*/record.json"))}


def test_a_rerun_with_the_same_out_runs_only_the_missing_slot(
    run_env: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    out: Path = run_env["out"]
    started: list[str] = []
    stop_at = {"slot": "claude-base-mini-t-r2"}
    inner = wv_run.execute

    def execute(
        launch: Json, cwd: Path, timeout: float, folder: Path
    ) -> tuple[int | None, bool, float]:
        started.append(folder.name)
        if folder.name.startswith(stop_at["slot"]):
            raise KeyboardInterrupt
        return inner(launch, cwd, timeout, folder)

    monkeypatch.setattr(wv_run, "execute", execute)
    patch_start(monkeypatch)
    argv = [*run_argv(run_env, write_protocol(run_env)), "--reps", "2"]

    verify_equal(wv_run.main(argv), wv_run.INTERRUPTED)
    first = _records(out)
    verify_equal(sorted(first), ["claude-base-mini-t-r1-a1"])
    verify_equal(started, ["claude-base-mini-t-r1-a1", "claude-base-mini-t-r2-a1"])

    stop_at["slot"] = "never"
    started.clear()
    verify_equal(wv_run.main(argv), 0)
    second = _records(out)
    verify_equal(started, ["claude-base-mini-t-r2-a2"])
    verify_equal(second["claude-base-mini-t-r1-a1"], first["claude-base-mini-t-r1-a1"])
    verify_equal(sorted(second), ["claude-base-mini-t-r1-a1", "claude-base-mini-t-r2-a2"])
    saved = json.loads(second["claude-base-mini-t-r2-a2"])
    verify_equal((saved["rep"], saved["attempt"], saved["void"]), (2, 2, None))
    verify(not (out / "claude-base-mini-t-r1-a2").exists())


def test_a_rerun_of_a_finished_run_starts_no_attempt(
    run_env: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[str] = []
    inner = wv_run.execute

    def execute(
        launch: Json, cwd: Path, timeout: float, folder: Path
    ) -> tuple[int | None, bool, float]:
        started.append(folder.name)
        return inner(launch, cwd, timeout, folder)

    monkeypatch.setattr(wv_run, "execute", execute)
    patch_start(monkeypatch)
    argv = run_argv(run_env, write_protocol(run_env))
    verify_equal(wv_run.main(argv), 0)
    before = _records(run_env["out"])
    started.clear()
    verify_equal(wv_run.main(argv), 0)
    verify_equal(started, [])
    verify_equal(_records(run_env["out"]), before)
