"""Regression tests for the refactor ownership eval replay CLI."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

from evals.review_code_quality.grade import main


class ReplayRun:
    def __init__(self, work_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self._work_dir = work_dir
        self._monkeypatch = monkeypatch
        self._manifest = work_dir / "eval.json"
        self._manifest.write_text(
            json.dumps(
                {
                    "splits": {"train": ["case"], "sel": []},
                    "tasks": {
                        "case": {
                            "prompt": "CONTEXT_MODE: full\nReview the policy extraction.",
                            "decision": {"options": ["PASS", "WARN"], "expected": ["PASS"]},
                            "checks": {"owner": "fee policy"},
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        self._artifact = work_dir / "axis.md"
        self._artifact.write_text("Review axis prompt\n", encoding="utf-8")

    def run(self, action: str, arm: str = "arm", *, expected: int = 0) -> None:
        args = [
            "grade",
            action,
            arm,
            "--work-dir",
            str(self._work_dir),
            "--eval",
            str(self._manifest),
        ]
        if action == "prepare":
            args.extend(["--artifact", str(self._artifact), "--model", "test-model:high"])
        self._monkeypatch.setattr(sys, "argv", args)
        status = main()
        if status != expected:
            pytest.fail(f"Replay {action} for {arm} returned {status}, expected {expected}")


def test_replay_links_production_verdict_and_reply_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replay = ReplayRun(tmp_path, monkeypatch)
    replay.run("prepare")
    folder = tmp_path / "arm"
    output = folder / "case.output.md"
    reply = b"Checkout owns the fee policy.\r\nVerdict: PASS\r\n"
    output.write_bytes(reply)
    replay.run("receipt")

    results = (folder / "results.json").read_bytes()
    details = (folder / "details.json").read_bytes()
    receipt = (folder / "receipt.json").read_bytes()
    observed = {
        "results": json.loads(results),
        "model": json.loads(receipt)["requested_model"],
        "reply_sha256": json.loads(details)["case"]["output_sha256"],
        "evidence": json.loads((folder / "evidence.json").read_bytes()),
    }
    expected = {
        "results": {"case": True},
        "model": "test-model:high",
        "reply_sha256": hashlib.sha256(reply).hexdigest(),
        "evidence": {
            "score_receipt_sha256": hashlib.sha256(receipt).hexdigest(),
            "details_sha256": hashlib.sha256(details).hexdigest(),
        },
    }
    if observed != expected or (folder / "case.author.md").read_bytes() != reply:
        pytest.fail(f"Receipt or raw reply archive mismatch: {observed}")

    output.write_text("Verdict: pass\n", encoding="utf-8")
    replay.run("receipt", expected=1)
    if (folder / "results.json").exists():
        pytest.fail("Failed receipt left an active score for the gate")
    prior = {"previous-results.json": results, "receipt.json": receipt, "details.json": details}
    for name, data in prior.items():
        if (folder / name).read_bytes() != data:
            pytest.fail(f"Failed receipt changed historical evidence: {name}")


def test_replay_rejects_unverified_replies(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    replay = ReplayRun(tmp_path, monkeypatch)
    for arm, response in (
        ("missing", None),
        ("lowercase", "Checkout owns the fee policy.\nVerdict: pass\n"),
        ("conflicting", "Checkout owns the fee policy.\nVerdict: WARN\nVerdict: PASS\n"),
    ):
        replay.run("prepare", arm)
        folder = tmp_path / arm
        if response is not None:
            (folder / "case.output.md").write_text(response, encoding="utf-8")
        replay.run("receipt", arm, expected=1)
        if (folder / "results.json").exists():
            pytest.fail(f"Unverified reply produced a score: {arm}")


def test_replay_rejects_changed_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    replay = ReplayRun(tmp_path, monkeypatch)
    for arm, path, error in (
        ("manifest", "eval.json", "Eval manifest changed"),
        ("input", "input/case.input.md", "Input bytes changed"),
        ("invocation", "invocation.txt", "Invocation template changed"),
    ):
        replay.run("prepare", arm)
        target = tmp_path / path
        original = target.read_bytes()
        try:
            target.write_bytes(original + b"\n")
            with pytest.raises(ValueError, match=error):
                replay.run("receipt", arm)
        finally:
            target.write_bytes(original)
        if (tmp_path / arm / "receipt.json").exists():
            pytest.fail(f"Changed replay input produced a receipt: {path}")


def test_prepare_leaves_existing_arm_intact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replay = ReplayRun(tmp_path, monkeypatch)
    replay.run("prepare")
    path = tmp_path / "arm/inputs.json"
    original = path.read_bytes()
    with pytest.raises(FileExistsError):
        replay.run("prepare")
    if path.read_bytes() != original:
        pytest.fail("Reusing an arm changed its first preparation")
