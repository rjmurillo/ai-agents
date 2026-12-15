"""Tests for evals/workflow_value/wv_probes.py. No test starts a model or a jail."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from evals.workflow_value import wv_arms, wv_fixture, wv_probes, wv_run
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from evals.workflow_value.wv_types import Doc

CFG: Doc = {
    "timeout_s": 600,
    "probe_timeout_s": 1800,
    "harnesses": {"claude": {"model": "m1", "effort": "high", "arms": ["base"], "expect": {}}},
}
SCORED_LIMIT, PROBE_LIMIT, EXIT_CODE, SECONDS = 600.0, 1800.0, 3, 12.5


def test_probe_limit_prefers_the_probe_setting() -> None:
    verify_equal(wv_probes.probe_limit(CFG), PROBE_LIMIT)
    verify_equal(wv_probes.probe_limit({"timeout_s": 600}), SCORED_LIMIT)
    verify_equal(wv_probes.probe_limit({"timeout_s": 600, "probe_timeout_s": None}), SCORED_LIMIT)


def test_probe_once_runs_with_the_probe_limit_and_writes_its_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: Doc = {}

    def materialize(_fixture: Doc, variant: str, root: Path) -> wv_fixture.Sandbox:
        (root / "work").mkdir(parents=True)
        seen["variant"] = variant
        state = root / "state"
        return wv_fixture.Sandbox(
            root, root / "work", root / "remote.git", state, "c" * 40, "d" * 40
        )

    def launch(harness: str, spec: wv_arms.RunSpec, _root: Path, _assets: Doc) -> wv_arms.Launch:
        seen["spec"] = (harness, spec.arm, spec.model, spec.effort, spec.prompt)
        return wv_arms.Launch(["cli"], {}, None, "/plugin")

    def execute(
        _launch: wv_arms.Launch, cwd: Path, timeout: float, folder: Path
    ) -> tuple[int, bool, float]:
        seen["limit"], seen["cwd"] = timeout, cwd.name
        (folder / "stream.jsonl").write_text("", encoding="utf-8")
        return EXIT_CODE, False, SECONDS

    monkeypatch.setattr(wv_fixture, "materialize", materialize)
    monkeypatch.setattr(wv_fixture, "ssh_command", lambda _root: "ssh-line")
    monkeypatch.setattr(wv_arms, "write_gh_launcher", lambda _root, _python: None)
    monkeypatch.setattr(wv_arms, "launch", launch)
    monkeypatch.setattr(wv_arms, "jail_binds", lambda _assets, _arm: [])
    monkeypatch.setattr(wv_arms, "jail", lambda inner, _root, _binds: inner)
    monkeypatch.setattr(wv_run, "execute", execute)
    monkeypatch.setattr(wv_run, "arm_asserts", lambda *_args: {"ok": True})
    job = wv_probes.Probe(
        "claude", "base", "chain-ship-base-r1", "/x:ship", {"name": "mini"}, "review"
    )
    assets = wv_arms.Assets("c0", tmp_path, None, None, "/opt/py", tmp_path)

    row = wv_probes.probe_once(job, CFG, assets, tmp_path / "out")

    verify_equal(seen["limit"], PROBE_LIMIT)
    verify_equal((seen["variant"], seen["cwd"]), ("review", "work"))
    verify_equal(seen["spec"], ("claude", "base", "m1", "high", "/x:ship"))
    kept = {key: row[key] for key in ("label", "exit_code", "timed_out", "elapsed_s", "tokens")}
    verify_equal(
        kept,
        {
            "label": "chain-ship-base-r1",
            "exit_code": EXIT_CODE,
            "timed_out": False,
            "elapsed_s": SECONDS,
            "tokens": None,
        },
    )
    verify_equal((row["prompt_tokens"], row["asserts"]), (None, {"ok": True}))
    verify_equal((tmp_path / "out" / job.label / "row.json").is_file(), expected=True)


def test_stored_rows_reads_the_row_of_a_rerun_folder_once_per_label(tmp_path: Path) -> None:
    (tmp_path / "chain-ship-base-r1").mkdir()
    for folder, tokens in (("chain-ship-base-r1-2", 5), ("chain-ship-lean-r1", 7)):
        (tmp_path / folder).mkdir()
        row = {"label": folder.removesuffix("-2"), "tokens": tokens}
        (tmp_path / folder / "row.json").write_text(json.dumps(row), encoding="utf-8")
    rows = wv_probes.stored_rows(tmp_path)
    verify_equal(sorted(rows), ["chain-ship-base-r1", "chain-ship-lean-r1"])
    verify_equal(rows["chain-ship-base-r1"]["tokens"], 5)
    verify_equal(wv_probes.stored_rows(tmp_path / "none"), {})
