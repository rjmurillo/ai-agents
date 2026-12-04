"""Shared helpers of the `evals/agents/run.py --mechanism-probe` tests.

`test_agent_cases_probe.py` covers staging, the flag, and the paid pass.
`test_agent_cases_probe_guard.py` covers which probe results become an aggregate and how
`trust probe` scores it. No helper calls the host.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

REPO = Path(__file__).resolve().parents[1]


def load(name: str, relative: str) -> ModuleType:
    """A fresh module object for *relative*, so each test can patch its own copy.

    Returns:
        The executed module.

    Raises:
        ImportError: The file has no import spec.
    """
    found = importlib.util.spec_from_file_location(name, REPO / relative)
    if not (found and found.loader):
        raise ImportError(relative)
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


run = load("agent_cases_probe", "evals/agents/run.py")
CASES = ("verdict-S1", "verdict-S2", "verdict-S3")
HOST_FIXTURE = REPO / "tests/fixtures/agent_trust/agents-trust-1.result.json"


def record_owner_reads(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str | None, bool]]:
    """Record each owner-read check and give the read. Refusals are tested on their own.

    Returns:
        The recorded `(agent, trust)` calls.
    """
    calls: list[tuple[str | None, bool]] = []

    def given(make_repo: Path, agent: str | None, *, trust: bool) -> str:
        calls.append((agent, trust))
        return ""

    monkeypatch.setattr(run, "owner_read_refusal", given)
    return calls


def make_repo(tmp_path: Path, settings: str | None = None) -> Path:
    repo = tmp_path / "repo"
    manifest = repo / "src/claude/.claude-plugin/plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("{}", encoding="utf-8")
    if settings is not None:
        (repo / "src/claude/settings.json").write_text(settings, encoding="utf-8")
    for agent in ("qa", "critic"):
        (repo / f"src/claude/agents/{agent}.md").parent.mkdir(parents=True, exist_ok=True)
        (repo / f"src/claude/agents/{agent}.md").write_text(f"{agent} agent", encoding="utf-8")
    for case in CASES:
        case_dir = repo / "evals/agents/qa" / case
        (case_dir / "graders").mkdir(parents=True)
        (case_dir / "prompt.md").write_text("p", encoding="utf-8")
        (case_dir / "graders/g.md").write_text("g", encoding="utf-8")
    return repo


def settings(root: Path) -> dict[str, int | str]:
    return json.loads((root / "settings.json").read_text(encoding="utf-8"))


def argv(tmp_path: Path, *head: str, dry_run: bool = False) -> list[str]:
    cost = ["--max-cost-usd", "1.00", "--judge-model", "haiku", "--stage", "0", "--kind", "trust"]
    return [*head, "--out", str(tmp_path / "work"), *cost, *(["--dry-run"] if dry_run else [])]


def write_trace(directory: Path, name: str) -> str:
    directory.mkdir(parents=True, exist_ok=True)
    lines = [
        {"message": {"role": "assistant", "content": [{"type": "tool_use"}]}},
        {"message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}},
    ]
    path = directory / f"{name}.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return str(path)


def host_result(out: Path, flags: list[bool], *, traces: bool = True) -> dict:
    """A host result for the qa cases: every case gets one with-arm run per pass flag.

    Returns:
        The host result object.
    """
    cases = []
    for case in CASES:
        runs = []
        for i, flag in enumerate(flags):
            grader = {"name": "rx", "passed": flag, "weight": 1, "scored": True}
            trace = write_trace(out / "traces", f"{case}-{i}") if traces else None
            runs.append({"graders": [grader], "score": float(flag), "tracePath": trace})
        cases.append(
            {
                "name": f"qa.{case}",
                "graders": [{"name": "rx", "type": "regex"}],
                "arms": {"with": runs},
            }
        )
    # The identity fields of the recorded host result, which `parse_aggregate` checks.
    head = json.loads(HOST_FIXTURE.read_text(encoding="utf-8"))
    keys = ("schemaVersion", "claudeVersion", "startedAt", "partial")
    return {**{k: head[k] for k in keys}, "cases": cases}


def paid_probe(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    result: dict | None,
    *,
    code: int = 0,
    probe: bool = True,
) -> tuple[int, list[list[str]]]:
    """Run a paid `--mechanism-probe` pass with the host replaced by a stub.

    Returns:
        The wrapper exit code and the host commands.
    """
    monkeypatch.setattr(run, "REPO", make_repo(tmp_path))
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: float | bool) -> SimpleNamespace:
        calls.append(list(cmd))
        if result is not None:
            out = Path(cmd[cmd.index("--output-dir") + 1])
            (out / "result.json").write_text(json.dumps(result), encoding="utf-8")
        return SimpleNamespace(returncode=code, stdout="", stderr="")

    runner = load("skills_run_probe_stub", "evals/skills/run.py")
    monkeypatch.setattr(runner, "subprocess", SimpleNamespace(run=fake_run))
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    head = ("--agent", "qa", "--mechanism-probe") if probe else ("--agent", "qa")
    exit_code = run.main(argv(tmp_path, *head))
    return exit_code, calls


def ledger(tmp_path: Path) -> list[dict]:
    text = (tmp_path / "repo/evals/agents/ledger.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]
