"""`evals/skills/run.py` refuses any `--publish*` host flag and accepts a ledger path."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "skill_cases_run_guards", REPO / "evals/skills/run.py"
    )
    if not (spec and spec.loader):
        pytest.fail("cannot load evals/skills/run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load()


def _command(extra: list[str]) -> list[str]:
    return run.build_command(
        Path("root"), Path("out"), max_cost=1.0, judge_model="haiku", extra=extra
    )


@pytest.mark.parametrize(
    "flag",
    ["--publish", "--publish-report", "--publish=true", "--publish-report=x", "--publishing"],
)
def test_a_host_argument_that_starts_with_publish_is_refused(flag: str) -> None:
    with pytest.raises(ValueError, match="--publish"):
        _command(["--runs", "1", flag])


@pytest.mark.parametrize("extra", [[], ["--runs", "1"], ["--no-publish"], ["--case", "publish"]])
def test_other_host_arguments_pass_and_the_command_keeps_no_publish(extra: list[str]) -> None:
    command = _command(extra)
    if "--no-publish" not in command:
        pytest.fail(f"--no-publish missing from {command}")
    if command[-len(extra) :] != extra and extra:
        pytest.fail(f"extra arguments {extra} were not forwarded in {command}")


def _stub_host(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(cmd: list[str], **_kwargs: bool | float | str) -> SimpleNamespace:
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    real = run.subprocess
    fake = SimpleNamespace(
        run=fake_run, TimeoutExpired=real.TimeoutExpired, CompletedProcess=real.CompletedProcess
    )
    monkeypatch.setattr(run, "subprocess", fake)


def _argv(tmp_path: Path) -> list[str]:
    cost = ["--max-cost-usd", "1.00", "--judge-model", "haiku"]
    return ["--out", str(tmp_path / "work"), *cost, "--stage", "0", "--kind", "trust"]


def _build(_repo: Path, out: Path, only: list[str] | None = None) -> Path:
    root = out / "root"
    root.mkdir(parents=True)
    return root


def test_a_ledger_argument_receives_the_cost_line_and_the_default_stays_unwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    default = tmp_path / "default.jsonl"
    given = tmp_path / "given.jsonl"
    monkeypatch.setattr(run, "LEDGER", default)
    _stub_host(monkeypatch)
    code, reason = run.run_pass(_argv(tmp_path), build=_build, ledger=given)
    if (code, reason) != (0, None):
        pytest.fail(f"exit {code}, reason {reason!r}, expected 0 and None")
    if default.exists():
        pytest.fail("the default ledger was written although a ledger path was passed")
    lines = given.read_text(encoding="utf-8").splitlines()
    if len(lines) != 1 or json.loads(lines[0])["cumulative_usd"] != pytest.approx(1.0):
        pytest.fail(f"ledger lines {lines}, expected one line with cumulative_usd 1.0")


def test_without_a_ledger_argument_the_module_default_is_read_at_call_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    default = tmp_path / "default.jsonl"
    monkeypatch.setattr(run, "LEDGER", default)
    _stub_host(monkeypatch)
    code, _ = run.run_pass(_argv(tmp_path), build=_build)
    if code != 0 or len(default.read_text(encoding="utf-8").splitlines()) != 1:
        pytest.fail(f"exit {code}; expected one line in the patched default ledger")


def test_the_shipped_default_ledger_is_still_the_skills_ledger() -> None:
    if run.LEDGER != REPO / "evals/skills/ledger.jsonl":
        pytest.fail(f"default ledger {run.LEDGER}, expected evals/skills/ledger.jsonl")
