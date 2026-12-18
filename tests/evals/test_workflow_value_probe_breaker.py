"""Tests that the probe pool stops a harness after a run of failed probes.

The scored run has `wv_attempts.Breaker`. Without it, a provider that hangs makes every
probe wait for `probe_timeout_s`. The probes run on stubs, so no model call happens.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from evals.workflow_value import wv_probes
from tests.evals.test_workflow_value_probes_main import PROBE_CFG, _patch_setup
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from evals.workflow_value.wv_types import Doc

LIMIT = 2
JOBS = 6


def _argv(tmp_path: Path, out: Path, *, voids: int) -> list[str]:
    protocol = tmp_path / "protocol.json"
    protocol.write_text(json.dumps({**PROBE_CFG, "breaker_voids": voids}), encoding="utf-8")
    return [
        "overhead",
        "--protocol", str(protocol),
        "--out", str(out),
        "--cache", str(tmp_path / "cache"),
        "--reps", "3",
        "--workers", "1",
    ]  # fmt: skip


def test_the_pool_skips_the_probes_of_a_harness_after_the_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch_setup(monkeypatch, tmp_path)
    started: list[str] = []

    def fail(job: wv_probes.Probe, *_rest: object) -> Doc:
        started.append(job.label)
        msg = "no model event"
        raise OSError(msg)

    monkeypatch.setattr(wv_probes, "probe_once", fail)
    out = tmp_path / "out"
    verify_equal(wv_probes.main(_argv(tmp_path, out, voids=LIMIT)), 1)
    verify_equal(len(started), LIMIT)
    rows = [
        json.loads(line)
        for line in (out / "overhead.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    skipped = [row for row in rows if str(row["error"]).startswith("skipped: ")]
    verify_equal(len(rows), JOBS)
    verify_equal(len(skipped), JOBS - LIMIT)
    err = capsys.readouterr().err
    verify("breaker: claude stopped after 2 void attempts in a row" in err, err)


def test_a_scored_probe_resets_the_count(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_setup(monkeypatch, tmp_path)
    started: list[str] = []

    def alternate(job: wv_probes.Probe, *_rest: object) -> Doc:
        started.append(job.label)
        if len(started) % 2 == 0:
            msg = "no model event"
            raise OSError(msg)
        return {"label": job.label, "arm": job.arm, "prompt_tokens": 1}

    monkeypatch.setattr(wv_probes, "probe_once", alternate)
    wv_probes.main(_argv(tmp_path, tmp_path / "out", voids=LIMIT))
    verify_equal(len(started), JOBS)


def test_a_limit_of_zero_never_stops_the_pool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_setup(monkeypatch, tmp_path)
    started: list[str] = []

    def fail(job: wv_probes.Probe, *_rest: object) -> Doc:
        started.append(job.label)
        msg = "no model event"
        raise OSError(msg)

    monkeypatch.setattr(wv_probes, "probe_once", fail)
    wv_probes.main(_argv(tmp_path, tmp_path / "out", voids=0))
    verify_equal(len(started), JOBS)
