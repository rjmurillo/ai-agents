# taste-lint: ignore file-size, one test module per module under test, here main of wv_probes.
"""Tests for `main`, `new_folder`, and `chain_prompt` of evals/workflow_value/wv_probes.py.

The probes run on stubs, so no model call happens.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import (
    wv_arms,
    wv_assets,
    wv_attempts,
    wv_capture,
    wv_fixture,
    wv_freeze,
    wv_probes,
    wv_relay,
    wv_run,
)
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc


@pytest.fixture(autouse=True)
def _provider_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # probe_once reads the provider endpoint from the environment (wv_arms.provider).
    # Set a fake one so these tests give the same result with or without a real one.
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-key")


PROBE_CFG: Doc = {
    "arm_commit": "c0ffee",
    "lean_digest": "digest-1",
    "timeout_s": 5,
    "breaker_voids": 5,
    "harnesses": {"claude": {"model": "m", "effort": "high", "arms": ["base", "toolkit", "aa"]}},
}


def test_chain_prompt_uses_the_plugin_name_of_the_assets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wv_assets, "PLUGIN", "other-plugin")
    verify_equal(wv_probes.chain_prompt("ship", {}), "/other-plugin:ship")
    verify_equal(
        wv_probes.chain_prompt("build", {"plan": {"request": "x"}}), "/other-plugin:build x"
    )


def test_new_folder_never_reuses_an_existing_folder(tmp_path: Path) -> None:
    (tmp_path / "overhead-a").mkdir()
    (tmp_path / "overhead-a" / "stream.jsonl").write_text("old", encoding="utf-8")
    first = wv_probes.new_folder(tmp_path, "overhead-a")
    second = wv_probes.new_folder(tmp_path, "overhead-a")
    verify_equal((first.name, second.name), ("overhead-a-2", "overhead-a-3"))
    verify_equal((tmp_path / "overhead-a" / "stream.jsonl").read_text(encoding="utf-8"), "old")
    verify_equal(wv_probes.new_folder(tmp_path, "fresh").name, "fresh")


class Calls:
    """What the patched setup of `wv_probes.main` saw."""

    def __init__(self) -> None:
        self.hidden: list[Path] = []
        self.built: Doc = {}
        self.bound: list[list[str]] = []


def _patch_setup(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Calls:
    calls = Calls()
    assets = wv_arms.Assets("c0", tmp_path, None, None, "/opt/py", tmp_path)

    def build(_repo: Path, commit: str, cache: Path, **kwargs: str | None) -> wv_arms.Assets:
        calls.built = {"commit": commit, "cache": cache, **kwargs}
        return assets

    monkeypatch.setattr(wv_arms, "check_hidden", calls.hidden.extend)
    monkeypatch.setattr(wv_arms, "provider", lambda: None)
    monkeypatch.setattr(wv_arms, "build_assets", build)
    monkeypatch.setattr(wv_relay, "endpoint_errors", list)

    def bind_errors(_assets: wv_arms.Assets, arms: list[str]) -> list[str]:
        calls.bound.append(arms)
        return []

    monkeypatch.setattr(wv_attempts, "bind_errors", bind_errors)
    return calls


def _argv(tmp_path: Path, out: Path, cache: Path) -> list[str]:
    protocol = tmp_path / "protocol.json"
    protocol.write_text(json.dumps(PROBE_CFG), encoding="utf-8")
    return [
        "overhead",
        "--protocol",
        str(protocol),
        "--out",
        str(out),
        "--cache",
        str(cache),
        "--reps",
        "1",
        "--workers",
        "1",
    ]


def _fake_probe(fail: dict[str, Exception]) -> Callable[..., Doc]:
    def probe(job: wv_probes.Probe, cfg: Doc, _assets: wv_arms.Assets, out: Path) -> Doc:
        if job.arm in fail:
            raise fail[job.arm]
        folder = wv_probes.new_folder(out, job.label)
        row: Doc = {
            "label": job.label,
            "arm": job.arm,
            "prompt_tokens": 7,
            "protocol": wv_freeze.fields_digest(cfg),
        }
        (folder / "row.json").write_text(json.dumps(row), encoding="utf-8")
        return row

    return probe


def test_main_checks_resolved_paths_and_passes_the_lean_digest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _patch_setup(monkeypatch, tmp_path)
    monkeypatch.setattr(wv_probes, "probe_once", _fake_probe({}))
    out = tmp_path / "x" / ".." / "out"
    verify_equal(wv_probes.main(_argv(tmp_path, out, tmp_path / "cache")), 0)
    verify_equal(calls.hidden[1:], [(tmp_path / "out").resolve(), (tmp_path / "cache").resolve()])
    verify_equal(calls.built["lean_digest"], "digest-1")
    verify_equal(calls.built["cache"], (tmp_path / "cache").resolve())


def test_main_refuses_a_path_the_jail_does_not_hide(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_setup(monkeypatch, tmp_path)

    def refuse(_paths: list[Path]) -> None:
        msg = "not under the hidden home"
        raise HarnessError(msg)

    monkeypatch.setattr(wv_arms, "check_hidden", refuse)
    verify_equal(wv_probes.main(_argv(tmp_path, tmp_path / "out", tmp_path / "cache")), 2)
    verify_equal((tmp_path / "out").exists(), expected=False)


def test_main_binds_every_arm_of_the_jobs_once_before_the_first_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _patch_setup(monkeypatch, tmp_path)
    monkeypatch.setattr(wv_probes, "probe_once", _fake_probe({}))
    verify_equal(wv_probes.main(_argv(tmp_path, tmp_path / "out", tmp_path / "cache")), 0)
    verify_equal(calls.bound, [["base", "toolkit"]])


def test_main_refuses_an_endpoint_the_relay_cannot_carry_before_it_builds_anything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real_check = wv_relay.endpoint_errors
    calls = _patch_setup(monkeypatch, tmp_path)
    monkeypatch.setattr(wv_relay, "endpoint_errors", real_check)
    monkeypatch.setenv(wv_relay.ENDPOINT_ENV, "https://example.test")
    verify_equal(wv_probes.main(_argv(tmp_path, tmp_path / "out", tmp_path / "cache")), 2)
    err = capsys.readouterr().err
    verify(err.startswith("error: "), err)
    verify("https" in err, err)
    verify_equal((tmp_path / "out").exists(), expected=False)
    verify_equal((calls.built, calls.bound), ({}, []))


def test_main_refuses_an_arm_that_cannot_bind_before_the_first_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch_setup(monkeypatch, tmp_path)
    monkeypatch.setattr(wv_attempts, "bind_errors", lambda _a, _arms: ["arm toolkit: bad bind"])
    monkeypatch.setattr(wv_probes, "probe_once", lambda *_a: pytest.fail("a probe started"))
    verify_equal(wv_probes.main(_argv(tmp_path, tmp_path / "out", tmp_path / "cache")), 2)
    verify_equal(capsys.readouterr().err, "error: arm toolkit: bad bind\n")
    verify_equal((tmp_path / "out").exists(), expected=False)


def test_main_writes_an_error_row_and_runs_the_other_probes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_setup(monkeypatch, tmp_path)
    for error in (HarnessError("h"), OSError("o"), ValueError("v"), KeyError("k")):
        out = tmp_path / type(error).__name__
        monkeypatch.setattr(wv_probes, "probe_once", _fake_probe({"toolkit": error}))
        verify_equal(wv_probes.main(_argv(tmp_path, out, tmp_path / "cache")), 1)
        rows = [
            json.loads(line)
            for line in (out / "overhead.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        by_arm = {row["arm"]: row for row in rows}
        verify_equal(sorted(by_arm), ["base", "toolkit"])
        verify("error" in by_arm["toolkit"], by_arm["toolkit"])
        verify(type(error).__name__ in by_arm["toolkit"]["error"], by_arm["toolkit"])
        verify_equal(by_arm["base"]["prompt_tokens"], 7)


def test_each_export_holds_only_the_labels_of_its_own_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_setup(monkeypatch, tmp_path)
    monkeypatch.setattr(wv_probes, "probe_once", _fake_probe({}))
    out = tmp_path / "out"
    argv = _argv(tmp_path, out, tmp_path / "cache")
    for cmd in ("overhead", "chain"):
        verify_equal(wv_probes.main([cmd, *argv[1:]]), 0)
    cfg = PROBE_CFG
    expected = {
        "overhead": {job.label for job in wv_probes.overhead_jobs(cfg, 1)},
        "chain": {job.label for job in wv_probes.chain_jobs(1)},
    }
    for cmd, labels in expected.items():
        lines = (out / f"{cmd}.jsonl").read_text(encoding="utf-8").splitlines()
        verify_equal({json.loads(line)["label"] for line in lines}, labels)
        verify_equal(len(lines), len(labels))


@pytest.mark.usefixtures("launch_folders_in_tmp_path")
def test_probe_once_takes_a_new_folder_when_the_label_folder_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def materialize(_fixture: Doc, _variant: str, root: Path) -> wv_fixture.Sandbox:
        (root / "work").mkdir(parents=True)
        return wv_fixture.Sandbox(
            root, root / "work", root / "r.git", root / "s", "c" * 40, "d" * 40
        )

    def execute(
        _launch: wv_arms.Launch, _cwd: Path, _timeout: float, folder: Path
    ) -> tuple[int, bool, float]:
        (folder / "stream.jsonl").write_text("", encoding="utf-8")
        return 0, False, 1.0

    monkeypatch.setattr(wv_fixture, "materialize", materialize)
    monkeypatch.setattr(wv_fixture, "ssh_command", lambda _root: "ssh")
    monkeypatch.setattr(wv_arms, "write_gh_launcher", lambda _root, _python: None)
    monkeypatch.setattr(wv_arms, "launch", lambda *_args: wv_arms.Launch(["cli"], {}, None, "/p"))
    monkeypatch.setattr(wv_arms, "jail_binds", lambda _assets, _arm: [])
    monkeypatch.setattr(wv_arms, "jail", lambda inner, _root, _binds: inner)
    monkeypatch.setattr(wv_run, "execute", execute)
    monkeypatch.setattr(wv_run, "arm_asserts", lambda *_args: {})
    facts = wv_capture.RunFacts(harness="claude", model_events=1)
    monkeypatch.setattr(wv_probes, "read_run_facts", lambda _harness, _folder: facts)
    old = tmp_path / "out" / "probe-a"
    old.mkdir(parents=True)
    (old / "keep.txt").write_text("old", encoding="utf-8")
    job = wv_probes.Probe("claude", "base", "probe-a", "p", {"name": "m"}, "review")
    assets = wv_arms.Assets("c0", tmp_path, None, None, "/opt/py", tmp_path)
    row = wv_probes.probe_once(job, PROBE_CFG, assets, tmp_path / "out")
    verify_equal(row["folder"], "probe-a-2")
    verify_equal((old / "keep.txt").read_text(encoding="utf-8"), "old")
    verify_equal((tmp_path / "out" / "probe-a-2" / "row.json").is_file(), expected=True)


def _seed_row(out: Path, label: str, protocol: str | None) -> None:
    (out / label).mkdir(parents=True)
    row: Doc = {"label": label, "arm": "base", "prompt_tokens": 99}
    if protocol:
        row["protocol"] = protocol
    (out / label / "row.json").write_text(json.dumps(row), encoding="utf-8")


def _run_seeded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, protocol: str | None
) -> tuple[list[str], list[Doc]]:
    _patch_setup(monkeypatch, tmp_path)
    out, ran = tmp_path / "out", []
    _seed_row(out, "overhead-claude-base-r1", protocol)
    inner = _fake_probe({})

    def probe(job: wv_probes.Probe, cfg: Doc, assets: wv_arms.Assets, folder: Path) -> Doc:
        ran.append(job.label)
        return inner(job, cfg, assets, folder)

    monkeypatch.setattr(wv_probes, "probe_once", probe)
    verify_equal(wv_probes.main(_argv(tmp_path, out, tmp_path / "cache")), 0)
    lines = (out / "overhead.jsonl").read_text(encoding="utf-8").splitlines()
    return ran, [json.loads(line) for line in lines if "base" in line]


def test_main_runs_again_a_label_whose_stored_row_has_another_protocol_or_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, protocol in (("other", "another-digest"), ("none", None)):
        ran, rows = _run_seeded(tmp_path / name, monkeypatch, protocol)
        verify("overhead-claude-base-r1" in ran, f"{name}: {ran}")
        verify_equal([row["prompt_tokens"] for row in rows], [7])
        verify_equal(rows[0]["protocol"], wv_freeze.fields_digest(PROBE_CFG))
        verify((tmp_path / name / "out" / "overhead-claude-base-r1-2" / "row.json").is_file())


def test_main_keeps_a_stored_row_with_the_same_protocol(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran, rows = _run_seeded(tmp_path, monkeypatch, wv_freeze.fields_digest(PROBE_CFG))
    verify("overhead-claude-base-r1" not in ran, str(ran))
    verify_equal([row["prompt_tokens"] for row in rows], [99])
