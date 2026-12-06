"""An `--agent` pass keeps the host scaffold directory, where the run traces are."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.test_agent_cases_run import _argv, _load, _repo, run

if TYPE_CHECKING:
    from pathlib import Path


def capture_host_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> list[list[str]]:
    """Point the wrapper at a fake repo and a host that records each command it gets.

    Returns:
        The list the fake host appends each host command to.
    """
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "owner_read_refusal", lambda *_args, **_kwargs: "")
    runner = _load(name, "evals/skills/run.py")
    commands: list[list[str]] = []

    def fake_host(cmd: list[str], out: Path, _label: str) -> tuple[SimpleNamespace, None]:
        commands.append(cmd)
        (out / "result.json").write_text('{"cases": []}', encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr=""), None

    monkeypatch.setattr(runner, "_run_host", fake_host)
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    return commands


@pytest.mark.parametrize(
    ("head", "tail", "expected"),
    [
        (("--agent", "qa"), (), 1),
        (("--agent", "qa"), ("--", "--runs", "1"), 1),
        (("--agent", "qa"), ("--", "--keep-temp"), 1),
        (("--trust",), (), 0),
        (("--trust",), ("--", "--runs", "1"), 0),
    ],
)
def test_only_an_agent_pass_sends_keep_temp_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    head: tuple[str, ...],
    tail: tuple[str, ...],
    expected: int,
) -> None:
    """The aggregate classes each run from its trace, so the agent pass must keep the traces."""
    commands = capture_host_commands(tmp_path, monkeypatch, "skills_run_keep_temp")
    run.main([a for a in _argv(tmp_path, *head, tail=tail) if a != "--dry-run"])
    if len(commands) != 1 or commands[0].count("--keep-temp") != expected:
        pytest.fail(f"expected {expected} --keep-temp in one host command, got {commands}")
    if "--runs" in tail and commands[0][commands[0].index("--runs") + 1] != "1":
        pytest.fail(f"the operator host flags did not reach the host: {commands[0]}")
