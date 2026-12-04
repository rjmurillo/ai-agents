"""`evals/agents/run.py` exits 3 and logs the ceiling when the host result file is unusable."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.test_agent_cases_run import (
    _READ_RESULT,
    HOST_FAILURE,
    _argv,
    _load,
    _repo,
    _trust_result,
    run,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    "payload", [b"not json", b'{"cases": "\xff"}', b'{"cases": ["x"]}', b"[]"], ids=str
)
@pytest.mark.parametrize("head", [("--trust",), ("--agent", "qa")], ids=["trust", "agent"])
def test_an_unusable_host_result_exits_3_and_logs_the_ceiling_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, head: tuple[str, ...], payload: bytes
) -> None:
    """A result that is not UTF-8, not JSON, or of the wrong shape is an external failure."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "owner_read_refusal", lambda *_args, **_kwargs: "")
    runner = _load("skills_run_unusable_result", "evals/skills/run.py")

    def fake_host(_cmd: list[str], out: Path, _label: str) -> tuple[SimpleNamespace, None]:
        (out / "result.json").write_bytes(payload)
        return SimpleNamespace(returncode=0, stdout="", stderr=""), None

    monkeypatch.setattr(runner, "_run_host", fake_host)
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    code = run.main([a for a in _argv(tmp_path, *head) if a != "--dry-run"])
    lines = (tmp_path / "repo/evals/agents/ledger.jsonl").read_text(encoding="utf-8").splitlines()
    if code != run.EXIT_EXTERNAL or len(lines) != 1:
        pytest.fail(f"exit {code} with {len(lines)} ledger lines, expected exit 3 and one line")
    entry = json.loads(lines[0])
    if entry["cost_usd"] != pytest.approx(1.0) or not entry["partial"]:
        pytest.fail(f"the ledger line did not log the ceiling as partial: {entry}")
    if entry["partial_reason"] != "unusable result file":
        pytest.fail(f"the ledger line does not say why the pass failed: {entry}")


def test_a_null_suite_is_a_usable_result(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`"suite": null` passes the reader, so the ledger write must not read a field of it."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "owner_read_refusal", lambda *_args, **_kwargs: "")
    runner = _load("skills_run_null_suite", "evals/skills/run.py")

    def fake_host(_cmd: list[str], out: Path, _label: str) -> tuple[SimpleNamespace, None]:
        (out / "result.json").write_text('{"suite": null, "cases": []}', encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr=""), None

    monkeypatch.setattr(runner, "_run_host", fake_host)
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    run.main([a for a in _argv(tmp_path, "--agent", "qa") if a != "--dry-run"])
    lines = (tmp_path / "repo/evals/agents/ledger.jsonl").read_text(encoding="utf-8").splitlines()
    entry = json.loads(lines[0]) if len(lines) == 1 else {}
    if len(lines) != 1 or entry["ablation"] is not None or entry["partial_reason"] is not None:
        pytest.fail(f"a null suite did not give one ledger line with no ablation: {lines}")


def test_trust_exit_without_a_result_file_is_a_host_failure(tmp_path: Path) -> None:
    code = run.trust_exit(tmp_path / "result.json", read_result=_READ_RESULT)
    if code != HOST_FAILURE:
        pytest.fail(f"exit {code}, expected {HOST_FAILURE}")


@pytest.mark.parametrize("change", [{"suite": 5}, {"costUsd": "x"}], ids=str)
def test_trust_exit_refuses_a_result_the_ledger_records_as_unusable(
    tmp_path: Path, change: dict[str, int | str]
) -> None:
    """The healthy trust result with one field the runner reader refuses exits 3, not 0."""
    path = tmp_path / "result.json"
    path.write_text(json.dumps({**json.loads(_trust_result()), **change}), encoding="utf-8")
    code = run.trust_exit(path, read_result=_READ_RESULT)
    if code != HOST_FAILURE:
        pytest.fail(f"exit {code}, expected {HOST_FAILURE}")
