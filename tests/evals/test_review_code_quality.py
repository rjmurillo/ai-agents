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
                    "pins": "pins.json",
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
    receipt_data = json.loads(receipt)
    observed = {
        "results": json.loads(results),
        "model": receipt_data["requested_model"],
        "results_sha256": receipt_data["results_sha256"],
        "artifact_sha256": receipt_data["artifact_sha256"],
        "input_sha256": receipt_data["case_input_sha256"]["case"],
        "invocation_sha256": receipt_data["invocation_sha256"],
        "reply_sha256": json.loads(details)["case"]["output_sha256"],
        "evidence": json.loads((folder / "evidence.json").read_bytes()),
    }
    expected = {
        "results": {"case": True},
        "model": "test-model:high",
        "results_sha256": hashlib.sha256(results).hexdigest(),
        "artifact_sha256": hashlib.sha256((tmp_path / "axis.md").read_bytes()).hexdigest(),
        "input_sha256": hashlib.sha256((folder / "case.input.md").read_bytes()).hexdigest(),
        "invocation_sha256": hashlib.sha256((tmp_path / "invocation.txt").read_bytes()).hexdigest(),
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


def test_replay_rejects_unverified_replies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = ReplayRun(tmp_path, monkeypatch)
    for arm, response, reason in (
        ("missing", None, "Missing reply"),
        ("lowercase", "Checkout owns the fee policy.\nVerdict: pass\n", "No usable final verdict"),
        ("conflicting", "Checkout\nVerdict: WARN\nVerdict: PASS\n", "Conflicting verdicts"),
        ("unknown", "Checkout\nVerdict: UNKNOWN\nVerdict: PASS\n", "Conflicting verdicts"),
        ("multiline", "Checkout\nVerdict:\nWARN\nVerdict: PASS\n", "Conflicting verdicts"),
    ):
        replay.run("prepare", arm)
        folder = tmp_path / arm
        if response is not None:
            (folder / "case.output.md").write_text(response, encoding="utf-8")
        replay.run("receipt", arm, expected=1)
        stderr = capsys.readouterr().err
        if f"case.output.md: {reason}" not in stderr or (folder / "results.json").exists():
            pytest.fail(f"Unverified reply lacks its diagnostic or produced a score: {arm}")


def test_fenced_evidence_is_ignored_for_all_newlines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replay = ReplayRun(tmp_path, monkeypatch)
    for arm, newline, indent in (
        ("lf", "\n", ""),
        ("crlf", "\r\n", ""),
        ("cr", "\r", ""),
        ("indented", "\n", "  "),
    ):
        replay.run("prepare", arm)
        folder = tmp_path / arm
        reply = newline.join(
            (
                f"{indent}```json",
                f'{indent}{{"owner":"fee policy"}}',
                f"{indent}```",
                "Verdict: PASS",
                "",
            )
        )
        (folder / "case.output.md").write_bytes(reply.encode("utf-8"))
        replay.run("receipt", arm)
        if json.loads((folder / "results.json").read_bytes()) != {"case": False}:
            pytest.fail(f"Fenced JSON incorrectly counted as evidence with {arm} line endings")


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


def test_missing_manifest_invalidates_active_score(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replay = ReplayRun(tmp_path, monkeypatch)
    replay.run("prepare")
    folder = tmp_path / "arm"
    (folder / "case.output.md").write_text(
        "Checkout owns the fee policy.\nVerdict: PASS\n", encoding="utf-8"
    )
    replay.run("receipt")
    current = folder / "results.json"
    prior = current.read_bytes()
    (tmp_path / "eval.json").rename(tmp_path / "saved-eval.json")
    with pytest.raises(FileNotFoundError):
        replay.run("receipt")
    if current.exists() or (folder / "previous-results.json").read_bytes() != prior:
        pytest.fail("Missing manifest left an active score or lost its prior score")


def test_replay_rejects_mismatched_model_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replay = ReplayRun(tmp_path, monkeypatch)
    replay.run("prepare")
    (tmp_path / "pins.json").write_text('{"model": "other-model:high"}', encoding="utf-8")
    with pytest.raises(ValueError, match="requested model differs"):
        replay.run("receipt")
    if (tmp_path / "arm/results.json").exists():
        pytest.fail("A mismatched model pin produced a score")


def test_failed_score_publication_preserves_prior_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replay = ReplayRun(tmp_path, monkeypatch)
    replay.run("prepare")
    folder = tmp_path / "arm"
    (folder / "case.output.md").write_text(
        "Checkout owns the fee policy.\nVerdict: PASS\n", encoding="utf-8"
    )
    replay.run("receipt")
    current = folder / "results.json"
    prior = current.read_bytes()
    evidence = {
        name: (folder / name).read_bytes()
        for name in ("details.json", "receipt.json", "evidence.json")
    }
    write_bytes = Path.write_bytes

    def fail_score_write(path: Path, data: bytes) -> int:
        if path.name == "results.json":
            write_bytes(path, data[:8])
            message = "Incomplete test write"
            raise OSError(message)
        return write_bytes(path, data)

    monkeypatch.setattr(Path, "write_bytes", fail_score_write)
    with pytest.raises(OSError, match="Incomplete test write"):
        replay.run("receipt")
    if current.exists() or (folder / "previous-results.json").read_bytes() != prior:
        pytest.fail("A partial score write left an active score or lost its prior bytes")
    if any((folder / name).read_bytes() != data for name, data in evidence.items()):
        pytest.fail("A partial staged write changed completed evidence")


def test_completed_arm_preserves_evidence_when_replies_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replay = ReplayRun(tmp_path, monkeypatch)
    replay.run("prepare")
    folder = tmp_path / "arm"
    reply = folder / "case.output.md"
    reply.write_text("Checkout owns the fee policy.\nVerdict: PASS\n", encoding="utf-8")
    replay.run("receipt")
    current = folder / "results.json"
    previous = current.read_bytes()
    evidence = {
        name: (folder / name).read_bytes()
        for name in ("details.json", "receipt.json", "evidence.json")
    }
    reply.write_text("Checkout needs a policy owner.\nVerdict: WARN\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Completed arm evidence changed"):
        replay.run("receipt")
    if current.exists() or (folder / "previous-results.json").read_bytes() != previous:
        pytest.fail("Changed replies did not preserve only the completed score")
    if any((folder / name).read_bytes() != data for name, data in evidence.items()):
        pytest.fail("Changed replies overwrote completed evidence")
