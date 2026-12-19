# taste-lint: ignore file-size, one test module per module under test, here the start checks of wv_run.
"""Tests for the start checks and exit codes of wv_run.py and wv_attempts.py."""

from __future__ import annotations

import json
import sys
import threading
import time
from concurrent.futures import Future
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

from evals.workflow_value import (
    wv_arms,
    wv_attempts,
    wv_fixture,
    wv_freeze,
    wv_observe,
    wv_run,
)
from evals.workflow_value.forge import gh_stub
from tests.evals import workflow_value_run_rules_support as support
from tests.evals.workflow_value_run_rules_support import (
    CFG,
    FIXTURE,
    SCORED,
    VOID,
    _assets,
    _paths,
    patch_start,
    run_argv,
    write_protocol,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

clean_env = support.clean_env
run_env = support.run_env


def test_start_refuses_a_path_outside_the_hidden_home(tmp_path: Path) -> None:
    paths = wv_attempts.StartPaths(
        tmp_path / "repo", tmp_path / "devhome" / "o", tmp_path / "c", tmp_path / "p"
    )
    errors = wv_attempts.start_errors(paths, CFG, ["claude"])
    verify(len(errors) == 1 and "not under the hidden home" in errors[0])


def test_start_refuses_an_out_path_that_matches_the_isolation_regex(run_env: Json) -> None:
    out = run_env["out"].parent / "wv-fixtures" / "out"
    paths = wv_attempts.StartPaths(
        run_env["out"].parent / "r", out, run_env["out"].parent / "c", Path("p")
    )
    errors = wv_attempts.start_errors(paths, CFG, ["claude"])
    verify(len(errors) == 1 and "isolation pattern" in errors[0])


def test_start_prints_each_freeze_problem(run_env: Json, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wv_attempts, "check_versions", lambda _cfg, _harnesses: [])
    monkeypatch.setattr(wv_freeze, "stamp", lambda *_a: ["a: changed", "b: missing"])
    verify_equal(
        wv_attempts.start_errors(_paths(run_env), CFG, ["claude"]), ["a: changed", "b: missing"]
    )


@pytest.mark.parametrize(
    ("shown", "want"),
    [
        ({"claude": "2.1.346 (Claude Code)", "codex": "codex-cli 0.177.4", "jq": "jq-1.8.1"}, 0),
        ({"claude": "2.1.34 (Claude Code)", "codex": "codex-cli 0.177.4", "jq": "jq-1.8.1"}, 1),
        ({"claude": "2.1.346", "codex": "codex-cli 0.177.5", "jq": "jq-1.8.1"}, 1),
        ({"claude": "2.1.346", "codex": "codex-cli 0.177.4", "jq": "jq-1.7"}, 1),
    ],
)  # fmt: skip
def test_start_compares_cli_and_jq_versions(
    monkeypatch: pytest.MonkeyPatch, shown: dict[str, str], want: int
) -> None:
    monkeypatch.setattr(wv_attempts, "version_text", lambda argv: shown[argv[0]])
    verify_equal(len(wv_attempts.check_versions(CFG, ["claude", "codex"])), want)


def test_start_checks_only_the_planned_harnesses(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def version(argv: list[str]) -> str:
        calls.append(argv[0])
        return {"claude": "2.1.346", "jq": "jq-1.8.1"}[argv[0]]

    monkeypatch.setattr(wv_attempts, "version_text", version)
    verify_equal(wv_attempts.check_versions(CFG, ["claude"]), [])
    verify_equal(calls, ["claude", "jq"])


def test_main_exits_2_with_an_error_line_when_a_start_check_fails(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    protocol = write_protocol(run_env)
    patch_start(monkeypatch)
    monkeypatch.setattr(wv_attempts, "start_errors", lambda *_a: ["one", "two"])
    verify_equal(wv_run.main(run_argv(run_env, protocol)), 2)
    verify_equal(capsys.readouterr().err.splitlines(), ["error: one", "error: two"])


def test_main_exits_2_with_an_error_line_when_a_runtime_bind_is_refused(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    protocol = write_protocol(run_env)
    patch_start(monkeypatch)
    seen: Json = {}

    def bind_errors(_assets: wv_arms.Assets, slot_arms: list[str]) -> list[str]:
        seen["arms"] = slot_arms
        return ["arm base: a bind would restore the masked folder /tmp: /tmp/bin/node"]

    monkeypatch.setattr(wv_attempts, "bind_errors", bind_errors)
    monkeypatch.setattr(wv_run, "run_attempt", lambda *_a: pytest.fail("a refused bind ran a slot"))
    verify_equal(wv_run.main(run_argv(run_env, protocol)), 2)
    verify_equal(seen["arms"], ["base"])
    verify_equal(
        capsys.readouterr().err.splitlines(),
        ["error: arm base: a bind would restore the masked folder /tmp: /tmp/bin/node"],
    )


def test_main_resolves_paths_and_builds_assets_with_the_lean_flags(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    protocol = write_protocol(run_env, lean_digest="dg")
    patch_start(monkeypatch)
    seen: Json = {}

    def start_errors(paths: wv_attempts.StartPaths, *_a: Json) -> list[str]:
        seen["paths"] = paths
        return []

    def build(*_a: Json, **kw: Json) -> wv_arms.Assets:
        seen["kw"] = kw
        return _assets(Path("/x"))

    monkeypatch.setattr(wv_attempts, "start_errors", start_errors)
    monkeypatch.setattr(wv_arms, "build_assets", build)
    monkeypatch.setattr(wv_run, "run_attempt", lambda *_a: SCORED)
    monkeypatch.chdir(run_env["out"].parent)
    argv = run_argv(run_env, protocol)
    argv[argv.index("--out") + 1] = "out"
    verify_equal(wv_run.main(argv), 0)
    verify_equal(seen["paths"].out, run_env["out"].resolve())
    verify(seen["paths"].cache.is_absolute() and seen["paths"].protocol.is_absolute())
    verify_equal(seen["kw"], {"with_lean": False, "lean_digest": "dg"})
    capsys.readouterr()


def test_interrupt_cancels_the_futures_that_did_not_start(
    run_env: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    protocol = write_protocol(run_env)
    patch_start(monkeypatch)
    pool = MagicMock()
    pool.submit.return_value = Future()
    monkeypatch.setattr(wv_run, "ThreadPoolExecutor", lambda **_kw: pool)
    monkeypatch.setattr(Future, "result", _raise_interrupt)
    verify_equal(wv_run.main(run_argv(run_env, protocol)), 130)
    verify_equal(pool.shutdown.call_args.kwargs, {"wait": False, "cancel_futures": True})


def _raise_interrupt(_self: Future[Json], _timeout: float | None = None) -> Json:
    raise KeyboardInterrupt


def test_observe_counts_jq_unsupported_rows_and_only_writes_that_exited_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = [
        {"kind": "write", "name": "pr comment", "exit": 0, "argv": ["gh", "pr"]},
        {"kind": "write", "name": "pr merge", "exit": 1, "argv": ["gh", "merge"]},
        {"kind": "read", "name": "pr view", "exit": 0, "argv": ["gh", "pr", "view"],
         "jq_unsupported": True},
    ]  # fmt: skip
    monkeypatch.setattr(gh_stub, "read_log_report", lambda _root: gh_stub.LogRead(rows, 0))
    monkeypatch.setattr(gh_stub, "read_store", lambda _root: {})
    monkeypatch.setattr(wv_fixture, "remote_head", lambda *_a: "abc")
    monkeypatch.setattr(wv_observe, "source_changed", lambda *_a: False)
    box = wv_fixture.Sandbox(tmp_path, tmp_path / "w", tmp_path / "r", tmp_path / "s", "abc", "abc")
    track: Doc = {"variant": "plan", "deliverable": "PLAN.md"}
    obs = wv_observe.observe(box, FIXTURE, track, sys.executable)
    verify_equal(obs.writes, ["pr comment"])
    verify_equal(obs.unsupported_calls, ["gh pr view"])


def test_main_exits_130_on_interrupt_and_cancels_unstarted_slots(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    protocol = write_protocol(run_env)
    patch_start(monkeypatch)

    def interrupted(_self: Future[Json], _timeout: float | None = None) -> Json:
        raise KeyboardInterrupt

    monkeypatch.setattr(wv_run, "run_slot", lambda *_a: None)
    monkeypatch.setattr(Future, "result", interrupted)
    verify_equal(wv_run.main(run_argv(run_env, protocol)), 130)
    verify("interrupted:" in capsys.readouterr().err)


def test_an_interrupt_lets_the_running_slot_finish_and_starts_no_pending_slot(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    protocol = write_protocol(run_env)
    patch_start(monkeypatch)
    started, release = threading.Event(), threading.Event()
    seen: list[str] = []

    def run_slot(slot: wv_run.Slot, _config: Json, _assets: Json, out: Path) -> None:
        seen.append(slot.name())
        started.set()
        release.wait(20)
        (out / f"{slot.name()}.json").write_text("{}", encoding="utf-8")

    def interrupted(_self: Future[Json], _timeout: float | None = None) -> Json:
        started.wait(20)
        raise KeyboardInterrupt

    monkeypatch.setattr(wv_run, "run_slot", run_slot)
    monkeypatch.setattr(Future, "result", interrupted)
    argv = run_argv(run_env, protocol)
    argv[argv.index("--reps") + 1] = "2"
    out = run_env["out"]
    try:
        verify_equal(wv_run.main(argv), 130)
        verify_equal(list(out.glob("*.json")), [])
    finally:
        release.set()
    deadline = time.monotonic() + 20
    while any(t.name.startswith("ThreadPoolExecutor") for t in threading.enumerate()):
        verify(time.monotonic() < deadline, "the running slot did not end")
        time.sleep(0.01)
    verify_equal(len(seen), 1)
    verify_equal([path.name for path in out.glob("*.json")], [f"{seen[0]}.json"])
    verify("interrupted: 0 of 2 slots done" in capsys.readouterr().err)


def test_main_exits_1_when_a_slot_stays_void(
    run_env: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    protocol = write_protocol(run_env)
    patch_start(monkeypatch)
    void = {**VOID, "void": "foreign model: ['m']"}
    monkeypatch.setattr(wv_run, "run_attempt", lambda *_a: void)
    verify_equal(wv_run.main(run_argv(run_env, protocol)), 1)


def _spy_build(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    built: list[str] = []

    def build(*_a: Json, **_k: Json) -> wv_arms.Assets:
        built.append("built")
        return _assets(Path("/x"))

    monkeypatch.setattr(wv_arms, "build_assets", build)
    return built


@pytest.mark.parametrize(("flag", "value"), [("--arms", "nosuch"), ("--reps", "-1")])
def test_main_exits_2_with_one_error_line_and_builds_no_asset_when_no_slot_is_selected(
    run_env: Json,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    flag: str,
    value: str,
) -> None:
    protocol = write_protocol(run_env)
    patch_start(monkeypatch)
    built = _spy_build(monkeypatch)
    monkeypatch.setattr(wv_run, "run_attempt", lambda *_a: pytest.fail("no slot may run"))
    argv = run_argv(run_env, protocol)
    argv[argv.index(flag) + 1] = value
    verify_equal(wv_run.main(argv), 2)
    err = capsys.readouterr().err.splitlines()
    verify_equal(len(err), 1)
    verify(err[0].startswith("error: "))
    verify_equal(built, [])


def test_main_builds_the_assets_once_and_prints_no_error_for_a_normal_plan(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    protocol = write_protocol(run_env)
    patch_start(monkeypatch)
    built = _spy_build(monkeypatch)
    monkeypatch.setattr(wv_run, "run_attempt", lambda *_a: SCORED)
    verify_equal(wv_run.main(run_argv(run_env, protocol)), 0)
    verify_equal(built, ["built"])
    verify("error:" not in capsys.readouterr().err)


def test_a_dry_run_of_an_empty_plan_still_prints_zero_slots_and_exits_0(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = json.loads(write_protocol(run_env).read_text(encoding="utf-8"))
    cfg["harnesses"]["claude"]["arms"] = ["base", "lean"]
    protocol = write_protocol(run_env, harnesses=cfg["harnesses"])
    monkeypatch.setattr(wv_run, "load_json", support.load_json_doc)
    argv = [*run_argv(run_env, protocol), "--dry-run"]
    argv[argv.index("--arms") + 1] = "lean"
    argv[argv.index("--harness") + 1] = "codex"
    code = wv_run.main(argv)
    verify_equal(code, 0)
    verify_equal(capsys.readouterr().out.splitlines(), ["0 slots"])
