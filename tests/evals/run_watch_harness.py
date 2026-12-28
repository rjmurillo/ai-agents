"""Runner, watcher and records for the `--watch` tests (issue #8322)."""

from __future__ import annotations

import json
import sys
import types
from dataclasses import replace
from importlib.machinery import SourceFileLoader
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO_ROOT / "scripts" / "eval"
_MODULE_NAME = "eval_agent_vs_baseline_watch_under_test"

_path_added = str(EVAL_DIR) not in sys.path
if _path_added:
    sys.path.insert(0, str(EVAL_DIR))
try:
    _loader = SourceFileLoader(_MODULE_NAME, str(EVAL_DIR / "eval-agent-vs-baseline.py"))
    cli_mod = types.ModuleType(_MODULE_NAME)
    cli_mod.__file__ = _loader.path
    sys.modules[_MODULE_NAME] = cli_mod
    _loader.exec_module(cli_mod)
finally:
    if _path_added and str(EVAL_DIR) in sys.path:
        sys.path.remove(str(EVAL_DIR))

watch_mod = cli_mod.run_watch
SONNET = cli_mod.DEFAULT_MODEL
HAIKU = "claude-haiku-4-5"
RUN_ID = "live-1"


def result(outcome: str = "success", *, category: str | None = None, text: str = "IDENTIFY."):
    success = outcome == "success"
    return cli_mod.APICallResult(
        outcome=outcome,
        raw_response=text if success else None,
        tokens_in=1000 if success else 0,
        tokens_out=100 if success else 0,
        latency_ms=1.0,
        error_category=category,
        attempts=2,
    )


class Adapter:
    """Adapter stub that runs a hook before it returns each scripted result."""

    def __init__(self, result_for):
        self._result_for = result_for
        self._calls = 0

    def call_model(self, **_kwargs):
        self._calls += 1
        return self._result_for(self._calls)


def record(**changes):
    base = cli_mod.RunRecord(
        fixture_id="F001",
        variant="agent",
        run_index=0,
        model_id=SONNET,
        prompt_sha="p",
        prompt_ref="r",
        fixture_sha="f",
        raw_response="IDENTIFY.",
        assertions=[
            cli_mod.AssertionResult(
                kind=cli_mod.AssertionKind.VERDICT,
                pattern=None,
                expected_value="IDENTIFY",
                passed=True,
                extracted="IDENTIFY",
            )
        ],
        outcome="success",
        latency_ms=1.0,
        tokens_in=1000,
        tokens_out=100,
        error_category=None,
        attempts=2,
    )
    return replace(base, **changes)


class Harness(NamedTuple):
    monkeypatch: pytest.MonkeyPatch
    capsys: pytest.CaptureFixture[str]
    fixtures: Path
    run_dir: Path
    report: Path

    def produce(self, result_for, *extra: str, run_flag: str = "--run-id") -> int:
        adapter = Adapter(result_for)
        self.monkeypatch.setattr(cli_mod, "AnthropicAPIAdapter", lambda **_: adapter)
        argv = ["--agent", "security", "--fixtures", str(self.fixtures), "--n-runs", "1"]
        return cli_mod.main([*argv, run_flag, RUN_ID, *extra])

    def watch(self, *steps, extra: tuple[str, ...] = ()) -> int:
        """Run the watcher, with one step between polls, then detach.

        Returns:
            The watcher's exit code.
        """
        pending = iter(steps)

        def next_step(seconds):
            if seconds != watch_mod.POLL_SECONDS:
                # A retry waits for a busy file. It does not end a poll.
                return
            step = next(pending, None)
            if step is None:
                raise KeyboardInterrupt
            step()

        with self.monkeypatch.context() as patch:
            patch.setattr("time.sleep", next_step)
            return cli_mod.main(["--agent", "security", "--watch", RUN_ID, *extra])

    def output(self) -> str:
        return self.capsys.readouterr().out

    def rows(self) -> list[list[str]]:
        lines = [line.split() for line in self.output().splitlines()]
        return [line for line in lines if line and line[0].startswith("claude-")]

    def status(self) -> dict:
        return json.loads((self.run_dir / "watch.json").read_text(encoding="utf-8"))


def make_harness(tmp_path, monkeypatch, capsys) -> Harness:
    """Point the runner at an empty repository with one fixture.

    Returns:
        The harness.
    """
    agents_dir = tmp_path / "templates" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "security.shared.md").write_text("security agent prompt", encoding="utf-8")
    spike = tmp_path / "evals" / "security-spike"
    harness = Harness(
        monkeypatch=monkeypatch,
        capsys=capsys,
        fixtures=spike / "fixtures",
        run_dir=spike / "runs" / RUN_ID,
        report=spike / "reports" / RUN_ID / "REPORT.md",
    )
    harness.fixtures.mkdir(parents=True)
    fixture = {
        "schemaVersion": 1,
        "id": "F001",
        "input": "Review this input",
        "provenance": "synthetic",
        "assertions": [{"kind": "verdict", "expected_value": "IDENTIFY"}],
        "tags": ["cwe-22"],
    }
    (harness.fixtures / "F001.json").write_text(json.dumps(fixture), encoding="utf-8")
    monkeypatch.setattr(cli_mod, "REPO_ROOT", tmp_path)
    # Not delenv: that registers no undo for the value `--provider` sets.
    monkeypatch.setenv("EVAL_PROVIDER", "")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-watch-test")
    return harness
