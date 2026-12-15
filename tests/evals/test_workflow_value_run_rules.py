"""Tests for the attempt rules of wv_run.py and wv_attempts.py. No live model call."""

from __future__ import annotations

import json
import sys
from concurrent.futures import Future
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

from evals.workflow_value import (
    wv_arms,
    wv_attempts,
    wv_budget,
    wv_capture,
    wv_fixture,
    wv_freeze,
    wv_judge,
    wv_observe,
    wv_run,
)
from evals.workflow_value.forge import gh_stub
from evals.workflow_value.wv_checks import Observation
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Sequence

    from evals.workflow_value.wv_types import Doc, Json

MODEL, CODEX = "claude-sonnet-5-5", "gpt-6.2-sol"
CFG: Doc = {
    "harnesses": {
        "claude": {
            "cli": "Claude Code 2.1.346",
            "model": MODEL,
            "effort": "high",
            "arms": ["base"],
        },
        "codex": {"cli": "codex-cli 0.177.4", "model": CODEX, "effort": "medium", "arms": ["base"]},
    },
    "max_attempts": 3,
    "max_infra_attempts": 10,
    "breaker_voids": 5,
    "timeout_s": 5,
    "isolation_regex": "wv-fixtures|remote\\.git",
    "jq": "jq-1.8.1",
}
TRACKS: Doc = {"tracks": {"t": {"variant": "plan", "deliverable": "PLAN.md", "checks": [],
                                "prompt": "p"}}}  # fmt: skip
FIXTURE: Doc = {
    "name": "mini", "repo": "acme/mini", "default_branch": "main", "comments": [],
    "pr": {"number": 7, "title": "feat", "body": "b", "author": "d", "head_ref": "f/two"},
    "ci_command": ["true"], "base_files": {"src/a.py": ["x = 1"]}, "pr_files": {},
    "hidden_tests": {}, "defects": {},
}  # fmt: skip
VOID: Doc = {"run_id": "r", "void": "no model output", "attempt": 1, "elapsed_s": 1, "facts": {}}
SCORED: Doc = {**VOID, "void": None}
SLOT = wv_run.Slot("claude", "base", "mini", "t", 1)


@pytest.fixture(autouse=True)
def clean_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "devhome").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "devhome"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    for key in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{key}_NAME", "T")
        monkeypatch.setenv(f"GIT_{key}_EMAIL", "t@x.invalid")


def _assets(tmp: Path) -> wv_arms.Assets:
    return wv_arms.Assets("c0", tmp / "export", None, None, sys.executable, tmp / "vbin")


def _config(**over: Json) -> wv_run.RunConfig:
    return wv_run.RunConfig({**CFG, **over}, TRACKS, "sha-of-protocol")


def _facts(**over: Json) -> wv_capture.RunFacts:
    base: Doc = {"harness": "claude", "model_events": 1, "served_models": [MODEL]}
    return wv_capture.RunFacts(**{**base, **over})


def _write_record(out: Path, name: str, void: str | None) -> None:
    folder = out / name
    folder.mkdir(parents=True)
    attempt = int(name.rsplit("-a", 1)[1])
    (folder / "record.json").write_text(
        json.dumps({"attempt": attempt, "void": void}), encoding="utf-8"
    )


@pytest.fixture
def run_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Json:
    """Mock every start of a model, the observer, and the prompt.

    Returns:
        The mutable state of the mocks, and the run folder under `out`.
    """
    state: Json = {"facts": _facts(), "fault": None, "asserts": {"ok": True}, "boom": None}
    out = tmp_path / "devhome" / "out"
    out.mkdir(parents=True)

    def execute(
        _launch: Json, _cwd: Path, _timeout: float, folder: Path
    ) -> tuple[int | None, bool, float]:
        if state["boom"] is not None:
            raise state["boom"]
        (folder / "stream.jsonl").write_text("", encoding="utf-8")
        return 0, False, 1.5

    def read_facts(_slot: Json, _folder: Path) -> wv_capture.RunFacts:
        return state["facts"]

    def arm_asserts(*_args: Json) -> dict[str, bool]:
        return state["asserts"]

    def observe_jailed(*_args: Json) -> tuple[Observation, str | None]:
        return Observation(), state["fault"]

    monkeypatch.setattr(wv_run, "execute", execute)
    monkeypatch.setattr(wv_run, "_read_facts", read_facts)
    monkeypatch.setattr(wv_run, "arm_asserts", arm_asserts)
    monkeypatch.setattr(wv_run, "_jailed_launch", lambda *_a: wv_arms.Launch(["x"], {}, None, None))
    monkeypatch.setattr(wv_observe, "observe_jailed", observe_jailed)
    monkeypatch.setattr(wv_judge, "task_prompt", lambda *_a: "prompt")
    monkeypatch.setattr(wv_fixture, "load", lambda _name: FIXTURE)
    state["out"] = out
    return state


def _attempt(env: Json, attempt: int = 1) -> Doc:
    return wv_run.run_attempt(SLOT, attempt, _config(), _assets(env["out"].parent), env["out"])


def test_next_attempt_counts_a_folder_with_no_record(tmp_path: Path) -> None:
    (tmp_path / f"{SLOT.name()}-a1").mkdir()
    (tmp_path / f"{SLOT.name()}-a2").mkdir()
    (tmp_path / "other-a9").mkdir()
    verify_equal(wv_attempts.next_attempt(SLOT.name(), tmp_path), 3)
    (tmp_path / f"{SLOT.name()}-a5").mkdir()
    verify_equal(wv_attempts.next_attempt(SLOT.name(), tmp_path), 6)
    verify_equal(wv_attempts.next_attempt("claude-base-x-t-r1", tmp_path), 1)
    _write_record(tmp_path, f"{SLOT.name()}-a7", "x")
    verify_equal([r["attempt"] for r in wv_run.attempts_of(SLOT, tmp_path)], [7])


def test_resume_skips_a_crashed_folder_and_never_reuses_it(
    run_env: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = run_env["out"]
    _write_record(out, f"{SLOT.name()}-a1", "no model output")
    (out / f"{SLOT.name()}-a2").mkdir()
    seen: list[int] = []

    def fake(_slot: Json, attempt: int, _config: Json, _assets: Json, _out: Path) -> Doc:
        seen.append(attempt)
        (out / f"{SLOT.name()}-a{attempt}").mkdir()
        return {"run_id": "r", "void": None, "attempt": attempt, "elapsed_s": 1, "facts": {}}

    monkeypatch.setattr(wv_run, "run_attempt", fake)
    wv_run.run_slot(SLOT, _config(), _assets(out.parent), out)
    verify_equal(seen, [3])


SETUP_FIELDS = {
    "run_id", "harness", "arm", "fixture", "track", "rep", "attempt", "started_utc",
    "ended_utc", "requested_model", "effort", "protocol_sha256", "void",
}  # fmt: skip


def test_setup_failure_writes_an_atomic_record_with_the_listed_fields(run_env: Json) -> None:
    run_env["boom"] = HarnessError("jail failed " + "z" * 400)
    record = _attempt(run_env)
    saved = json.loads((run_env["out"] / f"{SLOT.name()}-a1" / "record.json").read_text("utf-8"))
    verify_equal(set(saved), SETUP_FIELDS)
    verify_equal(saved, record)
    verify(saved["void"].startswith("setup failed: HarnessError: jail failed"))
    verify(len(saved["void"]) <= len("setup failed: ") + wv_attempts.TEXT_LIMIT)
    verify("facts" not in saved)
    verify_equal(list((run_env["out"]).glob("*/*.tmp")), [])


@pytest.mark.parametrize("error", [OSError("disk"), ValueError("v"), KeyError("k"), TypeError("t")])
def test_setup_failure_catches_each_listed_error(run_env: Json, error: Exception) -> None:
    run_env["boom"] = error
    verify(_attempt(run_env)["void"].startswith("setup failed: "))


def test_run_slot_survives_a_raising_attempt(
    run_env: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_args: Json) -> Doc:
        msg = "bad slot"
        raise LookupError(msg)

    monkeypatch.setattr(wv_run, "run_attempt", boom)
    got = wv_run.run_slot(
        SLOT, _config(max_infra_attempts=2), _assets(run_env["out"]), run_env["out"]
    )
    verify((got or {}).get("void", "").startswith("setup failed: LookupError"))
    verify_equal(len(wv_run.attempts_of(SLOT, run_env["out"])), 2)


def test_scored_record_holds_times_effort_protocol_and_sandbox(run_env: Json) -> None:
    record = _attempt(run_env)
    verify_equal(record["void"], None)
    verify_equal(record["effort"], "high")
    verify_equal(record["protocol_sha256"], "sha-of-protocol")
    verify(record["started_utc"] <= record["ended_utc"])
    verify_equal(record["sandbox"], wv_run.opaque_name(record["run_id"]))
    saved = json.loads((run_env["out"] / record["run_id"] / "record.json").read_text("utf-8"))
    verify_equal(saved["sandbox"], record["sandbox"])


@pytest.mark.parametrize(
    ("facts", "asserts", "fault", "want"),
    [
        ({}, {"a": True, "b": False}, None, "arm assert failed: ['b']"),
        ({"model_events": 0}, {}, None, "no model output"),
        ({"served_models": [MODEL, "gpt-x"]}, {}, None, "foreign model: ['gpt-x']"),
        ({}, {}, "observer exit 1", "observer fault: observer exit 1"),
        ({"model_events": 0}, {"b": False}, "x", "arm assert failed: ['b']"),
        ({}, {}, None, None),
    ],
)  # fmt: skip
def test_void_reason_one_case_per_cause(
    facts: Doc, asserts: dict[str, bool], fault: str | None, want: str | None
) -> None:
    verify_equal(wv_attempts.void_reason(_facts(**facts), MODEL, asserts, fault), want)


@pytest.mark.parametrize("facts", [{"error": "boom", "completed": False}, {"error": None}])
def test_an_error_with_model_events_is_scored(run_env: Json, facts: Doc) -> None:
    run_env["facts"] = _facts(**facts)
    verify_equal(_attempt(run_env)["void"], None)


def test_a_timeout_with_good_asserts_is_scored_and_a_bad_assert_voids_it(
    run_env: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wv_run, "execute", lambda *_a: (None, True, 5.0))
    (run_env["out"] / "x").mkdir()
    verify_equal(_attempt(run_env)["void"], None)
    run_env["asserts"] = {"toolkit_skills_listed": False}
    verify_equal(_attempt(run_env, 2)["void"], "arm assert failed: ['toolkit_skills_listed']")


def _finished(voids: Sequence[str | None], **over: Json) -> bool:
    records = [{"attempt": n, "void": v} for n, v in enumerate(voids, 1)]
    return wv_budget.slot_finished(records, {**CFG, **over})


def test_budget_caps_and_the_four_no_model_output_example() -> None:
    four = ["no model output"] * 4
    verify_equal(_finished(four), expected=False)
    verify_equal(_finished([*four, None]), expected=True)
    verify_equal(_finished(["arm assert failed: x"] * 2), expected=False)
    verify_equal(_finished(["arm assert failed: x"] * 3), expected=True)
    verify_equal(_finished(["no model output", "setup failed: x"] * 5), expected=True)
    verify_equal(_finished(["no model output"] * 10), expected=True)


def test_breaker_trips_after_the_limit_and_a_scored_attempt_resets_it() -> None:
    breaker = wv_attempts.Breaker(3)
    for _ in range(2):
        breaker.note("claude", "no model output")
    breaker.note("claude", None)
    for _ in range(2):
        breaker.note("claude", "no model output")
    verify_equal(breaker.tripped("claude"), expected=False)
    breaker.note("codex", "setup failed: x")
    breaker.note("claude", "foreign model: ['m']")
    verify_equal((breaker.tripped("claude"), breaker.tripped("codex")), (True, False))
    verify_equal(len(breaker.lines()), 1)
    verify("claude" in breaker.lines()[0] and "foreign model" in breaker.lines()[0])


def test_a_tripped_harness_starts_no_new_slot(run_env: Json) -> None:
    breaker = wv_attempts.Breaker(1)
    breaker.note("claude", "no model output")
    config = wv_run.RunConfig(CFG, TRACKS, "s", breaker)
    verify_equal(wv_run.run_slot(SLOT, config, _assets(run_env["out"]), run_env["out"]), None)


def test_main_prints_the_breaker_line_and_exits_3(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    protocol = _protocol(run_env, breaker_voids=1)
    _patch_start(monkeypatch)
    monkeypatch.setattr(wv_run, "run_attempt", lambda *_a: VOID)
    code = wv_run.main(_argv(run_env, protocol))
    verify_equal(code, 3)
    verify("breaker: claude stopped after 1 void attempts in a row" in capsys.readouterr().err)


def test_the_sandbox_is_a_hash_folder_with_a_relative_link(run_env: Json) -> None:
    record = _attempt(run_env)
    folder = run_env["out"] / record["run_id"]
    link = folder / "sandbox"
    verify(link.is_symlink())
    verify_equal(str(link.readlink()), f"../sandboxes/{wv_run.opaque_name(record['run_id'])}")
    real = link.resolve()
    verify((real / "work").is_dir())
    verify_equal(real.parent, (run_env["out"] / "sandboxes").resolve())
    verify_equal(len(real.name), 16)
    for part in real.parts[len(run_env["out"].resolve().parts) :]:
        verify("base" not in part and "claude" not in part)


def _protocol(env: Json, **over: Json) -> Path:
    path = env["out"].parent / "protocol.json"
    path.write_text(json.dumps({**CFG, "arm_commit": "abc", **over}), encoding="utf-8")
    return path


def _argv(env: Json, protocol: Path) -> list[str]:
    out = env["out"]
    return ["run", "--protocol", str(protocol), "--out", str(out), "--cache", str(out.parent / "c"),
            "--harness", "claude", "--arms", "base", "--fixtures", "mini", "--tracks", "t",
            "--reps", "1", "--workers", "1"]  # fmt: skip


def _patch_start(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wv_run, "load_json", _load_json)
    monkeypatch.setattr(wv_attempts, "start_errors", lambda *_a: [])
    monkeypatch.setattr(wv_arms, "provider", lambda: ("u", "t"))
    monkeypatch.setattr(wv_arms, "build_assets", lambda *_a, **_k: _assets(Path("/x")))


def _load_json(path: Path) -> Doc:
    if path.name == "tasks.json":
        return {**TRACKS, "scored_fixtures": ["mini"]}
    return json.loads(path.read_text(encoding="utf-8"))


def _paths(env: Json) -> wv_attempts.StartPaths:
    base = env["out"].parent
    return wv_attempts.StartPaths(base / "repo", env["out"], base / "cache", base / "protocol.json")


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
    monkeypatch.setattr(wv_attempts, "_version", lambda argv: shown[argv[0]])
    verify_equal(len(wv_attempts.check_versions(CFG, ["claude", "codex"])), want)


def test_start_checks_only_the_planned_harnesses(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def version(argv: list[str]) -> str:
        calls.append(argv[0])
        return {"claude": "2.1.346", "jq": "jq-1.8.1"}[argv[0]]

    monkeypatch.setattr(wv_attempts, "_version", version)
    verify_equal(wv_attempts.check_versions(CFG, ["claude"]), [])
    verify_equal(calls, ["claude", "jq"])


def test_main_exits_2_with_an_error_line_when_a_start_check_fails(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    protocol = _protocol(run_env)
    _patch_start(monkeypatch)
    monkeypatch.setattr(wv_attempts, "start_errors", lambda *_a: ["one", "two"])
    verify_equal(wv_run.main(_argv(run_env, protocol)), 2)
    verify_equal(capsys.readouterr().err.splitlines(), ["error: one", "error: two"])


def test_main_resolves_paths_and_builds_assets_with_the_lean_flags(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    protocol = _protocol(run_env, lean_digest="dg")
    _patch_start(monkeypatch)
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
    argv = _argv(run_env, protocol)
    argv[argv.index("--out") + 1] = "out"
    verify_equal(wv_run.main(argv), 0)
    verify_equal(seen["paths"].out, run_env["out"].resolve())
    verify(seen["paths"].cache.is_absolute() and seen["paths"].protocol.is_absolute())
    verify_equal(seen["kw"], {"with_lean": False, "lean_digest": "dg"})
    capsys.readouterr()


def test_interrupt_cancels_the_futures_that_did_not_start(
    run_env: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    protocol = _protocol(run_env)
    _patch_start(monkeypatch)
    pool = MagicMock()
    pool.submit.return_value = Future()
    monkeypatch.setattr(wv_run, "ThreadPoolExecutor", lambda **_kw: pool)
    monkeypatch.setattr(Future, "result", _raise_interrupt)
    verify_equal(wv_run.main(_argv(run_env, protocol)), 130)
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
    monkeypatch.setattr(gh_stub, "read_log", lambda _root: rows)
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
    protocol = _protocol(run_env)
    _patch_start(monkeypatch)

    def interrupted(_self: Future[Json], _timeout: float | None = None) -> Json:
        raise KeyboardInterrupt

    monkeypatch.setattr(wv_run, "run_slot", lambda *_a: None)
    monkeypatch.setattr(Future, "result", interrupted)
    verify_equal(wv_run.main(_argv(run_env, protocol)), 130)
    verify("interrupted:" in capsys.readouterr().err)


def test_main_exits_1_when_a_slot_stays_void(
    run_env: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    protocol = _protocol(run_env)
    _patch_start(monkeypatch)
    void = {**VOID, "void": "foreign model: ['m']"}
    monkeypatch.setattr(wv_run, "run_attempt", lambda *_a: void)
    verify_equal(wv_run.main(_argv(run_env, protocol)), 1)
