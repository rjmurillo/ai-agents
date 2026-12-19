"""Tests for the attempt rules of wv_run.py and wv_attempts.py. No live model call."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import (
    wv_attempts,
    wv_budget,
    wv_capture,
    wv_run,
)
from evals.workflow_value.wv_types import HarnessError
from tests.evals import workflow_value_run_rules_support as support
from tests.evals.workflow_value_run_rules_support import (
    CFG,
    MODEL,
    SLOT,
    TRACKS,
    VOID,
    _assets,
    _attempt,
    _config,
    _facts,
    _write_record,
    patch_start,
    run_argv,
    write_protocol,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json

clean_env = support.clean_env
run_env = support.run_env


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


def test_overlapping_invocations_share_the_finished_slot(
    run_env: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = run_env["out"]
    first_started, second_started, finish = Event(), Event(), Event()
    run_attempt = wv_run.run_attempt
    seen: list[int] = []

    def attempt(
        slot: wv_run.Slot, number: int, config: wv_run.RunConfig, assets: Json, out: Path
    ) -> Doc:
        seen.append(number)
        first_started.set()
        verify(finish.wait(5), "test did not release the first attempt")
        return run_attempt(slot, number, config, assets, out)

    monkeypatch.setattr(wv_run, "run_attempt", attempt)

    def run(started: Event) -> Doc | None:
        started.set()
        return wv_run.run_slot(SLOT, _config(), _assets(out.parent), out)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(run, Event())
        try:
            verify(first_started.wait(5), "first attempt did not start")
            second = pool.submit(run, second_started)
            verify(second_started.wait(5), "second invocation did not start")
            with pytest.raises(TimeoutError):
                second.result(timeout=0.1)
        finally:
            finish.set()
        verify_equal(first.result(timeout=5), second.result(timeout=5))
    verify_equal(seen, [1])


SETUP_FIELDS = {
    "run_id", "harness", "arm", "fixture", "track", "rep", "attempt", "started_utc",
    "ended_utc", "requested_model", "effort", "protocol_sha256", "void", "failure_site",
}  # fmt: skip


def test_setup_failure_writes_an_atomic_record_with_the_listed_fields(run_env: Json) -> None:
    run_env["boom"] = HarnessError("jail failed " + "z" * 400)
    record = _attempt(run_env)
    saved = json.loads((run_env["out"] / f"{SLOT.name()}-a1" / "record.json").read_text("utf-8"))
    verify_equal(set(saved), SETUP_FIELDS)
    verify_equal(saved, record)
    verify(saved["void"].startswith("setup failed: HarnessError: jail failed"))
    verify(len(saved["void"]) <= len("setup failed: ") + wv_attempts.TEXT_LIMIT)
    verify(saved["failure_site"].startswith("evals/workflow_value/wv_run"), saved["failure_site"])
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
    protocol = write_protocol(run_env, breaker_voids=1)
    patch_start(monkeypatch)
    monkeypatch.setattr(wv_run, "run_attempt", lambda *_a: VOID)
    code = wv_run.main(run_argv(run_env, protocol))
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


def test_read_facts_picks_the_parser_of_the_slot_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "stream.jsonl").write_text("{}\n", encoding="utf-8")
    seen: list[str] = []
    monkeypatch.setattr(wv_capture, "parse_claude", lambda _t: seen.append("claude"))
    monkeypatch.setattr(wv_capture, "parse_codex", lambda _t: seen.append("codex"))
    for harness in ("claude", "codex"):
        wv_run.read_facts(wv_run.Slot(harness, "base", "f", "t", 1), tmp_path)
    verify_equal(seen, ["claude", "codex"])
