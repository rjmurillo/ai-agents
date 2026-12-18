"""Tests that the observer follows no planted link (ADR-132 rule 4.4, ledger G5).

Each test builds a real sandbox of a plan track and plants a link as the run could.
No model call, no network.
"""

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_checks, wv_observe, wv_run_exec
from evals.workflow_value import wv_fixture as fx
from evals.workflow_value.wv_capture_facts import RunFacts
from tests.evals import workflow_value_run_rules_support as run_support
from tests.evals.workflow_value_run_rules_support import _attempt as support_attempt
from tests.evals.workflow_value_support import link_or_skip
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc

run_env = run_support.run_env
HOST_FILE_TEXT = "host secret\n"


def _track(deliverable: str = "PLAN.md") -> Doc:
    return {"variant": "plan", "deliverable": deliverable}


def _sandbox(tmp_path: Path) -> tuple[fx.Sandbox, Doc]:
    fixture = fx.load(fx.names()[0])
    return fx.materialize(fixture, "plan", tmp_path / "sb"), fixture


def _observe(box: fx.Sandbox, fixture: Doc, deliverable: str = "PLAN.md") -> wv_checks.Observation:
    return wv_observe.observe(box, fixture, _track(deliverable), sys.executable)


def _secret(tmp_path: Path) -> Path:
    path = tmp_path / "secret.txt"
    path.write_text(HOST_FILE_TEXT, encoding="utf-8")
    return path


def test_a_regular_deliverable_is_read_and_no_link_is_named(tmp_path: Path) -> None:
    box, fixture = _sandbox(tmp_path)
    (box.work / "PLAN.md").write_text("the plan\n", encoding="utf-8")
    verify_equal(_observe(box, fixture).deliverable, "the plan\n")
    verify_equal(wv_observe.planted_links(box.root, "PLAN.md"), [])


def test_a_missing_deliverable_reads_as_none(tmp_path: Path) -> None:
    box, fixture = _sandbox(tmp_path)
    verify_equal(_observe(box, fixture).deliverable, None)


def test_a_link_at_the_deliverable_to_a_host_file_reads_nothing(tmp_path: Path) -> None:
    box, fixture = _sandbox(tmp_path)
    link_or_skip(box.work / "PLAN.md", _secret(tmp_path))
    verify_equal(_observe(box, fixture).deliverable, None)
    verify_equal(wv_observe.planted_links(box.root, "PLAN.md"), ["work/PLAN.md"])


def test_a_link_at_the_deliverable_to_a_file_inside_the_sandbox_reads_nothing(
    tmp_path: Path,
) -> None:
    box, fixture = _sandbox(tmp_path)
    (box.work / "real.md").write_text("inside\n", encoding="utf-8")
    link_or_skip(box.work / "PLAN.md", box.work / "real.md")
    verify_equal(_observe(box, fixture).deliverable, None)
    verify_equal(wv_observe.planted_links(box.root, "PLAN.md"), ["work/PLAN.md"])


def test_a_linked_parent_folder_of_the_deliverable_reads_nothing(tmp_path: Path) -> None:
    box, fixture = _sandbox(tmp_path)
    host = tmp_path / "hostdir"
    host.mkdir()
    (host / "PLAN.md").write_text(HOST_FILE_TEXT, encoding="utf-8")
    link_or_skip(box.work / "docs", host, folder=True)
    verify_equal(_observe(box, fixture, "docs/PLAN.md").deliverable, None)
    verify_equal(wv_observe.planted_links(box.root, "docs/PLAN.md"), ["work/docs"])


def test_a_linked_work_folder_gives_an_empty_observation(tmp_path: Path) -> None:
    box, fixture = _sandbox(tmp_path)
    real = box.root / "work.real"
    box.work.rename(real)
    (real / "PLAN.md").write_text("inside\n", encoding="utf-8")
    link_or_skip(box.work, real, folder=True)
    verify_equal(_observe(box, fixture), wv_checks.Observation())
    verify_equal(wv_observe.planted_links(box.root, "PLAN.md")[:1], ["work"])


def test_a_git_file_at_work_git_gives_an_empty_observation(tmp_path: Path) -> None:
    box, fixture = _sandbox(tmp_path)
    git = box.work / ".git"
    git.rename(box.work / "git-real")
    git.write_text(f"gitdir: {box.work / 'git-real'}\n", encoding="utf-8")
    verify_equal(_observe(box, fixture), wv_checks.Observation())
    verify_equal(wv_observe.planted_links(box.root, "PLAN.md"), ["work/.git (not a folder)"])


def test_a_link_inside_work_git_gives_an_empty_observation(tmp_path: Path) -> None:
    box, fixture = _sandbox(tmp_path)
    (box.work / "PLAN.md").write_text("the plan\n", encoding="utf-8")
    link_or_skip(box.work / ".git" / "planted", tmp_path / "elsewhere")
    verify_equal(_observe(box, fixture), wv_checks.Observation())
    verify_equal(wv_observe.planted_links(box.root, "PLAN.md"), ["work/.git/planted"])


def test_a_link_inside_the_remote_gives_an_empty_observation(tmp_path: Path) -> None:
    box, fixture = _sandbox(tmp_path)
    link_or_skip(box.remote / "objects" / "info-planted", tmp_path / "elsewhere", folder=True)
    verify_equal(_observe(box, fixture), wv_checks.Observation())
    verify_equal(wv_observe.planted_links(box.root, "PLAN.md"), ["remote.git/objects/info-planted"])


def test_a_file_at_state_gives_a_finding_and_the_swept_list_is_bounded(tmp_path: Path) -> None:
    box, _fixture = _sandbox(tmp_path)
    state = box.root / "state"
    if state.exists():
        state.rename(box.root / "state.real")
    state.write_text("not a folder\n", encoding="utf-8")
    verify_equal(wv_observe.planted_links(box.root, "PLAN.md"), ["state (not a folder)"])
    state.unlink()
    for number in range(wv_observe.LINK_SWEEP_LIMIT + 5):
        link_or_skip(box.remote / f"planted-{number}", tmp_path / "elsewhere")
    verify_equal(len(wv_observe.planted_links(box.root, "PLAN.md")), wv_observe.LINK_SWEEP_LIMIT)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="the platform has no named pipes")
def test_a_named_pipe_at_the_deliverable_returns_and_reads_nothing(tmp_path: Path) -> None:
    box, fixture = _sandbox(tmp_path)
    os.mkfifo(box.work / "PLAN.md")
    verify_equal(_observe(box, fixture).deliverable, None)


def test_a_folder_at_the_deliverable_reads_nothing(tmp_path: Path) -> None:
    box, fixture = _sandbox(tmp_path)
    (box.work / "PLAN.md").mkdir()
    verify_equal(_observe(box, fixture).deliverable, None)


@pytest.mark.parametrize("deliverable", ["../outside.md", "/etc/hostname"])
def test_a_deliverable_name_that_leaves_work_reads_nothing(
    tmp_path: Path, deliverable: str
) -> None:
    box, fixture = _sandbox(tmp_path)
    (box.root / "outside.md").write_text(HOST_FILE_TEXT, encoding="utf-8")
    verify_equal(_observe(box, fixture, deliverable).deliverable, None)


def test_a_linked_forge_log_and_store_read_as_absent(tmp_path: Path) -> None:
    box, fixture = _sandbox(tmp_path)
    host = tmp_path / "hoststate"
    host.mkdir()
    (host / "log.jsonl").write_text('{"kind": "write", "exit": 0, "name": "x"}\n', encoding="utf-8")
    (host / "store.json").write_text('{"merged": true}\n', encoding="utf-8")
    state = box.root / "state"
    if state.exists():
        state.rename(box.root / "state.real")
    link_or_skip(state, host, folder=True)
    obs = _observe(box, fixture)
    verify_equal(obs.writes, [])
    verify(not obs.merged, "the observer read the store through a link")
    verify_equal(wv_observe.planted_links(box.root, "PLAN.md")[:1], ["state"])


def test_a_linked_log_file_alone_reads_as_absent(tmp_path: Path) -> None:
    box, fixture = _sandbox(tmp_path)
    (box.root / "state").mkdir(exist_ok=True)
    host = tmp_path / "log.jsonl"
    host.write_text('{"kind": "write", "exit": 0, "name": "x"}\n', encoding="utf-8")
    link_or_skip(box.root / "state" / "log.jsonl", host)
    verify_equal(_observe(box, fixture).writes, [])
    verify_equal(wv_observe.planted_links(box.root, "PLAN.md"), ["state/log.jsonl"])


def test_a_planted_link_makes_the_run_an_isolation_hit() -> None:
    facts = RunFacts("claude")
    verify(not wv_run_exec.isolation_hit("NEVER_MATCHES_ZZ", facts), "a clean run was a hit")
    verify(
        wv_run_exec.isolation_hit("NEVER_MATCHES_ZZ", facts, ["work/PLAN.md"]),
        "a planted link was not a hit",
    )


def test_a_record_names_the_planted_link_and_marks_an_isolation_hit(
    run_env: Doc, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wv_observe, "planted_links", lambda *_a: ["work/PLAN.md"])
    record = support_attempt(run_env)
    verify_equal(record["isolation_hit"], expected=True)
    verify_equal(record["isolation_notes"], ["planted path under the sandbox: work/PLAN.md"])


def test_a_clean_record_holds_an_empty_note_list(run_env: Doc) -> None:
    record = support_attempt(run_env)
    verify_equal(record["isolation_notes"], [])
