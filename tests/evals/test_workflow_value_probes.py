"""Tests for evals/workflow_value/wv_probes.py. No test starts a model or a jail."""

from __future__ import annotations

import json
import subprocess
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms, wv_capture, wv_fixture, wv_freeze, wv_probes, wv_run
from evals.workflow_value.forge import proc
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json

CFG: Doc = {
    "timeout_s": 600,
    "probe_timeout_s": 1800,
    "harnesses": {"claude": {"model": "m1", "effort": "high", "arms": ["base"], "expect": {}}},
}
SCORED_LIMIT, PROBE_LIMIT, EXIT_CODE, SECONDS = 600.0, 1800.0, 3, 12.5
DIGEST = wv_freeze.fields_digest(CFG)
BACKSTOP = int(PROBE_LIMIT) + proc.GRACE_SECONDS + proc.BACKSTOP_SECONDS


def test_probe_limit_prefers_the_probe_setting() -> None:
    verify_equal(wv_probes.probe_limit(CFG), PROBE_LIMIT)
    verify_equal(wv_probes.probe_limit({"timeout_s": 600}), SCORED_LIMIT)
    verify_equal(wv_probes.probe_limit({"timeout_s": 600, "probe_timeout_s": None}), SCORED_LIMIT)


def _stub_run(
    monkeypatch: pytest.MonkeyPatch, seen: Doc, model_events: int, *, timed_out: bool = False
) -> wv_probes.Probe:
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
        return EXIT_CODE, timed_out, SECONDS

    monkeypatch.setattr(wv_fixture, "materialize", materialize)
    monkeypatch.setattr(wv_fixture, "ssh_command", lambda _root: "ssh-line")
    monkeypatch.setattr(wv_arms, "write_gh_launcher", lambda _root, _python: None)
    monkeypatch.setattr(wv_arms, "launch", launch)
    monkeypatch.setattr(wv_arms, "jail_binds", lambda _assets, _arm: [])
    monkeypatch.setattr(wv_arms, "jail", lambda inner, _root, _binds: inner)
    monkeypatch.setattr(wv_run, "execute", execute)
    monkeypatch.setattr(wv_run, "arm_asserts", lambda *_args: {"ok": True})
    facts = wv_capture.RunFacts(harness="claude", model_events=model_events)
    monkeypatch.setattr(wv_probes, "_facts", lambda _harness, _folder: facts)
    return wv_probes.Probe(
        "claude", "base", "chain-ship-base-r1", "/x:ship", {"name": "mini"}, "review"
    )


def test_probe_once_runs_with_the_probe_limit_and_writes_its_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: Doc = {}
    job = _stub_run(monkeypatch, seen, 1)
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
    verify_equal(row["protocol"], DIGEST)
    verify_equal((tmp_path / "out" / job.label / "row.json").is_file(), expected=True)


def test_probe_once_raises_and_writes_no_row_when_the_run_has_no_model_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = _stub_run(monkeypatch, {}, 0)
    assets = wv_arms.Assets("c0", tmp_path, None, None, "/opt/py", tmp_path)
    with pytest.raises(HarnessError) as caught:
        wv_probes.probe_once(job, CFG, assets, tmp_path / "out")
    verify(job.label in str(caught.value))
    verify(f"exit code {EXIT_CODE}" in str(caught.value))
    verify("did not time out" in str(caught.value), str(caught.value))
    verify(
        f"attempt folder {tmp_path / 'out' / job.label})" in str(caught.value), str(caught.value)
    )
    verify_equal(list((tmp_path / "out").rglob("row.json")), [])
    verify_equal(wv_probes.stored_rows(tmp_path / "out", DIGEST), {})


def test_the_error_of_a_run_with_no_model_event_says_when_the_run_timed_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = _stub_run(monkeypatch, {}, 0, timed_out=True)
    assets = wv_arms.Assets("c0", tmp_path, None, None, "/opt/py", tmp_path)
    with pytest.raises(HarnessError) as caught:
        wv_probes.probe_once(job, CFG, assets, tmp_path / "out")
    message = str(caught.value)
    verify(f"exit code {EXIT_CODE}, timed out, attempt folder " in message, message)
    verify("did not time out" not in message, message)


def test_the_error_row_names_the_attempt_folder_of_a_second_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = _stub_run(monkeypatch, {}, 0)
    assets = wv_arms.Assets("c0", tmp_path, None, None, "/opt/py", tmp_path)
    (tmp_path / "out" / job.label).mkdir(parents=True)
    row = wv_probes.probe_safe(job, CFG, assets, tmp_path / "out")
    verify(f"attempt folder {tmp_path / 'out' / (job.label + '-2')})" in row["error"], row["error"])


def test_probe_safe_returns_an_error_row_when_the_run_has_no_model_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = _stub_run(monkeypatch, {}, 0)
    assets = wv_arms.Assets("c0", tmp_path, None, None, "/opt/py", tmp_path)
    row = wv_probes.probe_safe(job, CFG, assets, tmp_path / "out")
    verify_equal(row["label"], job.label)
    verify(str(row["error"]).startswith("HarnessError: "))
    verify_equal(list((tmp_path / "out").rglob("row.json")), [])


def test_probe_safe_returns_an_error_row_when_the_backstop_limit_stops_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = _stub_run(monkeypatch, {}, 1)

    def execute(*_args: Json, **_kwargs: Json) -> tuple[int, bool, float]:
        raise subprocess.TimeoutExpired(["cli"], BACKSTOP)

    monkeypatch.setattr(wv_run, "execute", execute)
    assets = wv_arms.Assets("c0", tmp_path, None, None, "/opt/py", tmp_path)
    row = wv_probes.probe_safe(job, CFG, assets, tmp_path / "out")
    verify_equal(row["label"], job.label)
    verify(str(row["error"]).startswith("TimeoutExpired: "), str(row["error"]))
    verify_equal(list((tmp_path / "out").rglob("row.json")), [])


def test_stored_rows_reads_the_row_of_a_rerun_folder_once_per_label(tmp_path: Path) -> None:
    for folder, tokens, protocol in (
        ("chain-ship-base-r1", 1, "old"),
        ("chain-ship-base-r1-2", 5, DIGEST),
        ("chain-ship-lean-r1", 7, DIGEST),
    ):
        (tmp_path / folder).mkdir()
        row = {"label": folder.removesuffix("-2"), "tokens": tokens, "protocol": protocol}
        (tmp_path / folder / "row.json").write_text(json.dumps(row), encoding="utf-8")
    rows = wv_probes.stored_rows(tmp_path, DIGEST)
    verify_equal(sorted(rows), ["chain-ship-base-r1", "chain-ship-lean-r1"])
    verify_equal(rows["chain-ship-base-r1"]["tokens"], 5)
    verify_equal(wv_probes.stored_rows(tmp_path / "none", DIGEST), {})


def _row_file(folder: Path, label: str, protocol: str | None = DIGEST) -> None:
    folder.mkdir(parents=True)
    row = {"label": label} | ({"protocol": protocol} if protocol else {})
    (folder / "row.json").write_text(json.dumps(row), encoding="utf-8")


def test_stored_rows_skips_a_damaged_row_file_and_returns_the_others(tmp_path: Path) -> None:
    _row_file(tmp_path / "good", "good")
    (tmp_path / "cut").mkdir()
    (tmp_path / "cut" / "row.json").write_text('{"label": "cu', encoding="utf-8")
    (tmp_path / "nolabel").mkdir()
    (tmp_path / "nolabel" / "row.json").write_text("{}", encoding="utf-8")
    (tmp_path / "list").mkdir()
    (tmp_path / "list" / "row.json").write_text("[1]", encoding="utf-8")
    _row_file(tmp_path / "other", "other", "another-digest")
    _row_file(tmp_path / "bare", "bare", None)
    good = {"label": "good", "protocol": DIGEST}
    verify_equal(wv_probes.stored_rows(tmp_path, DIGEST), {"good": good})


def test_main_does_not_run_again_a_label_whose_row_is_in_a_numbered_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    protocol = tmp_path / "protocol.json"
    cfg = {**CFG, "arm_commit": "c0"}
    protocol.write_text(json.dumps(cfg), encoding="utf-8")
    label = "overhead-claude-base-r1"
    out = tmp_path / "out"
    (out / label).mkdir(parents=True)
    _row_file(out / f"{label}-2", label, wv_freeze.fields_digest(cfg))
    ran: list[str] = []

    def probe_safe(job: wv_probes.Probe, *_rest: Json) -> Doc:
        ran.append(job.label)
        return {"label": job.label}

    monkeypatch.setattr(wv_arms, "check_hidden", lambda _paths: None)
    monkeypatch.setattr(wv_arms, "provider", lambda: None)
    monkeypatch.setattr(wv_arms, "build_assets", lambda *_a, **_k: None)
    monkeypatch.setattr(wv_probes, "probe_safe", probe_safe)
    args = ["overhead", "--protocol", str(protocol), "--out", str(out), "--cache", str(tmp_path)]
    verify_equal(wv_probes.main([*args, "--reps", "1"]), 0)
    verify_equal(ran, [])
    lines = (out / "overhead.jsonl").read_text(encoding="utf-8").splitlines()
    verify_equal([json.loads(line)["label"] for line in lines], [label])
    verify(len(lines) == 1)
