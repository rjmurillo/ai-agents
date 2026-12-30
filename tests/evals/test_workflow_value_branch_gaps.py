"""Tests for error and edge branches of small harness helpers that no other test reaches.

Each test names the branch it closes. No jail, no model, no network.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, NoReturn, cast

import pytest

from evals.workflow_value import (
    wv_arms,
    wv_attempts,
    wv_capture,
    wv_capture_facts,
    wv_forge_server,
    wv_judge,
    wv_observe,
    wv_records,
    wv_relay,
    wv_replicate_tables,
    wv_report_sections,
    wv_rollouts,
    wv_run_launch,
)
from evals.workflow_value.forge import proc
from evals.workflow_value.wv_types import Doc, HarnessError, Json
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value import wv_fixture, wv_report_cells


def _assets(tmp_path: Path) -> wv_arms.Assets:
    return wv_arms.Assets("sha", tmp_path / "export", None, None, sys.executable, tmp_path / "v")


# ------------------------------------------------------------------ wv_arms


def test_an_unknown_claude_arm_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "k")
    spec = wv_arms.RunSpec("nosuch", "m", "low", "P", "ssh")
    with pytest.raises(HarnessError, match="unknown claude arm nosuch"):
        wv_arms.claude_launch(spec, tmp_path, _assets(tmp_path))


def test_an_unknown_codex_arm_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "k")
    spec = wv_arms.RunSpec("nosuch", "m", "low", "P", "ssh")
    with pytest.raises(HarnessError, match="unknown codex arm nosuch"):
        wv_arms.codex_launch(spec, tmp_path, _assets(tmp_path))


def test_a_codex_toolkit_arm_with_an_empty_plugin_cache_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "k")
    monkeypatch.setattr(wv_arms, "_run", lambda *_a, **_k: "")
    monkeypatch.setattr(wv_arms, "jail_binds", lambda *_a: [])
    monkeypatch.setattr(shutil, "which", lambda _n: "/usr/bin/bwrap")
    spec = wv_arms.RunSpec("toolkit", "m", "low", "P", "ssh")
    with pytest.raises(HarnessError, match="codex plugin cache is empty"):
        wv_arms.codex_launch(spec, tmp_path, _assets(tmp_path))


# -------------------------------------------------------------- wv_attempts


def test_a_cli_version_that_cannot_start_reads_as_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_a: Json, **_k: Json) -> None:
        raise FileNotFoundError

    monkeypatch.setattr(proc, "run", refuse)
    verify_equal(wv_attempts.version_text(["nosuch-cli", "--version"]), "")


# --------------------------------------------------------------- wv_capture


def _stream(*events: Doc) -> str:
    return "\n".join(json.dumps(e) for e in events)


def test_a_claude_user_message_without_a_tool_result_adds_no_fact() -> None:
    message = {"content": ["text only", {"type": "text", "text": "hi"}, {"type": "image"}]}
    facts = wv_capture.parse_claude(_stream({"type": "user", "message": message}))
    verify_equal(facts.harness, "claude")
    verify_equal(facts.skill_calls, [])


def test_an_unknown_claude_event_type_is_skipped() -> None:
    facts = wv_capture.parse_claude(_stream({"type": "rate_limit_event"}, {"type": "other"}))
    verify_equal(facts.harness, "claude")


def test_a_reference_file_named_two_times_is_listed_one_time() -> None:
    facts = wv_capture.RunFacts(harness="claude")
    text = "see skills/a/references/x.md and skills/a/references/x.md"
    wv_capture_facts.note_references(facts, text)
    wv_capture_facts.note_references(facts, text)
    verify_equal(len(facts.references), len(set(facts.references)))


# --------------------------------------------------------- wv_observe, wv_records


def test_load_json_refuses_a_file_that_is_not_an_object(tmp_path: Path) -> None:
    path = tmp_path / "x.json"
    path.write_text("[1]", encoding="utf-8")
    with pytest.raises(TypeError, match="top level is not an object"):
        wv_observe.load_json(path)
    path.write_text('{"a": 1}', encoding="utf-8")
    verify_equal(wv_observe.load_json(path), {"a": 1})


def test_load_records_names_a_record_that_is_not_json_and_skips_a_non_object(
    tmp_path: Path,
) -> None:
    (tmp_path / "a-a1").mkdir()
    (tmp_path / "a-a1" / "record.json").write_text("[1, 2]", encoding="utf-8")
    verify_equal(wv_records.load_records(tmp_path), [])
    (tmp_path / "b-a1").mkdir()
    (tmp_path / "b-a1" / "record.json").write_text("{", encoding="utf-8")
    with pytest.raises(
        HarnessError, match=re.escape("b-a1/record.json: record.json is not valid JSON")
    ):
        wv_records.load_records(tmp_path)


# -------------------------------------------------------------- wv_rollouts


def test_a_rollout_that_cannot_be_resolved_is_counted_as_unsafe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sessions = tmp_path / "codex-home" / "sessions"
    sessions.mkdir(parents=True)
    (sessions / "rollout-a.jsonl").write_text("{}", encoding="utf-8")
    real = Path.resolve

    def broken(self: Path, *, strict: bool = False) -> Path:
        if self.name == "rollout-a.jsonl":
            raise OSError
        return real(self, strict=strict)

    monkeypatch.setattr(Path, "resolve", broken)
    found = wv_rollouts.rollout_files(tmp_path)
    verify_equal((found.files, found.unsafe), ([], 1))


@pytest.mark.skipif(sys.platform == "win32", reason="the test makes a symlink")
def test_a_linked_session_folder_is_counted_as_unsafe(tmp_path: Path) -> None:
    sessions = tmp_path / "codex-home" / "sessions"
    sessions.mkdir(parents=True)
    (tmp_path / "elsewhere").mkdir()
    Path(sessions / "link").symlink_to(tmp_path / "elsewhere")
    verify_equal(wv_rollouts.rollout_files(tmp_path).unsafe, 1)


# ------------------------------------------------------------- wv_run_launch


def _record_discards(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record the name of each discarded plan, and still delete its folder.

    Returns:
        The names, in the order of the calls.
    """
    seen: list[str] = []
    drop_relay, drop_forge = wv_relay.discard, wv_forge_server.discard

    def relay(plan: wv_relay.RelayPlan) -> None:
        seen.append("relay")
        drop_relay(plan)

    def forge(plan: wv_forge_server.ForgePlan) -> None:
        seen.append("forge")
        drop_forge(plan)

    monkeypatch.setattr(wv_relay, "discard", relay)
    monkeypatch.setattr(wv_forge_server, "discard", forge)
    return seen


def test_a_launch_that_fails_discards_the_relay_and_the_forge_folders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "bin").mkdir()
    sandbox = SimpleNamespace(root=tmp_path)
    seen = _record_discards(monkeypatch)
    monkeypatch.setattr(wv_arms, "jail_binds", lambda *_a: [])

    def broken(*_a: Json, **_k: Json) -> None:
        msg = "jail refused"
        raise HarnessError(msg)

    monkeypatch.setattr(wv_arms, "jail", broken)

    def build(_url: str) -> tuple[wv_arms.Launch, list[Path]]:
        return cast("wv_arms.Launch", SimpleNamespace(_replace=lambda **_k: None)), []

    with pytest.raises(HarnessError, match="jail refused"):
        wv_run_launch.jail_with_egress(
            "http://127.0.0.1:8319",
            cast("wv_fixture.Sandbox", sandbox),
            _assets(tmp_path),
            build,
        )
    verify_equal(sorted(seen), ["forge", "relay"])


def test_a_launch_that_fails_before_the_forge_plan_discards_only_the_relay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "bin").mkdir()
    sandbox = SimpleNamespace(root=tmp_path)
    seen = _record_discards(monkeypatch)

    def build(_url: str) -> NoReturn:
        msg = "build refused"
        raise HarnessError(msg)

    with pytest.raises(HarnessError, match="build refused"):
        wv_run_launch.jail_with_egress(
            "http://127.0.0.1:8319",
            cast("wv_fixture.Sandbox", sandbox),
            _assets(tmp_path),
            build,
        )
    verify_equal(seen, ["relay"])


# ----------------------------------------------------------------- wv_judge


def test_a_cut_that_lands_before_a_space_keeps_the_hard_cut() -> None:
    limit = wv_judge.MAX_DELIVERABLE_CHARS
    text = "a" * limit + " tail"
    verify_equal(wv_judge.bound_input(text), "a" * limit)


def test_a_cut_inside_a_word_moves_back_to_the_last_space() -> None:
    limit = wv_judge.MAX_DELIVERABLE_CHARS
    text = "a" * (limit - 10) + " " + "b" * 40
    cut = wv_judge.bound_input(text)
    verify_equal(cut, "a" * (limit - 10))


def test_a_cut_inside_a_word_with_no_space_keeps_the_hard_cut() -> None:
    limit = wv_judge.MAX_DELIVERABLE_CHARS
    verify_equal(wv_judge.bound_input("x" * (limit + 50)), "x" * limit)


# ------------------------------------------------------ report and replicate


def test_a_report_without_tag_evidence_has_no_split_sections() -> None:
    evidence = SimpleNamespace(tags=None, harnesses={})
    typed = cast("wv_report_cells.Evidence", evidence)
    verify_equal(wv_report_sections.split_sections([], {}, typed), [])


def test_a_harness_with_no_control_reads_as_no_cell_in_the_aa_row() -> None:
    run = SimpleNamespace(label="run 9", ev=SimpleNamespace(tracks=SimpleNamespace(aa={})))
    row = wv_replicate_tables.aa_row("codex", cast("wv_replicate_tables.Run", run))
    verify_equal(row, ["codex", "run 9", wv_replicate_tables.NO_CELL, "n/a", "n/a"])
