"""Per-agent ceilings in instruction_bytes: one subagent spawn's agent file."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.validation import instruction_bytes as ib
from scripts.validation.instruction_budget_constants import AGENT_CEILINGS_BYTES
from scripts.validation.instruction_bytes_agents import (
    AGENTS_DIR,
    AgentEntry,
    agent_breaches,
    measure_agents,
)
from tests.require_support import require, require_equal
from tests.validation._instruction_bytes_helpers import FIXTURE, build_repo, write

_REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    build_repo(tmp_path)
    monkeypatch.setattr(ib, "FIXTURES", (FIXTURE,))
    monkeypatch.setattr(ib, "FIXTURE_CEILINGS_BYTES", {"T1": 1_000_000})
    monkeypatch.setattr(ib, "AGENT_CEILINGS_BYTES", {"scout": 100})
    return tmp_path


def _entry(size: int, ceiling: int | None) -> AgentEntry:
    return AgentEntry(bytes=size, ceiling_bytes=ceiling, spawn_bytes=size)


def test_measure_reports_bytes_ceiling_and_spawn_bytes(tmp_path: Path) -> None:
    size = write(tmp_path, f"{AGENTS_DIR}/scout.md", "x" * 40)
    agents = measure_agents(tmp_path, {"scout": 50}, always_on_bytes=7)
    require_equal(agents, {"scout": {"bytes": size, "ceiling_bytes": 50, "spawn_bytes": 47}})


def test_measure_gives_an_agent_with_no_ceiling_none(tmp_path: Path) -> None:
    write(tmp_path, f"{AGENTS_DIR}/scout.md", "x")
    require_equal(measure_agents(tmp_path, {}, 0)["scout"]["ceiling_bytes"], None)


def test_measure_counts_only_markdown_files(tmp_path: Path) -> None:
    write(tmp_path, f"{AGENTS_DIR}/scout.md", "x")
    write(tmp_path, f"{AGENTS_DIR}/notes.txt", "x")
    require_equal(sorted(measure_agents(tmp_path, {}, 0)), ["scout"])


def test_measure_of_a_missing_directory_is_empty(tmp_path: Path) -> None:
    require_equal(measure_agents(tmp_path, {"scout": 1}, 0), {})


def test_breach_names_the_agent_and_the_bytes_over() -> None:
    require_equal(
        agent_breaches({"scout": _entry(130, 100)}, {"scout": 100}),
        ["scout: 130 bytes exceeds ceiling 100 by 30 bytes"],
    )


def test_breach_treats_the_ceiling_as_inclusive() -> None:
    require_equal(agent_breaches({"scout": _entry(100, 100)}, {"scout": 100}), [])


def test_breach_names_an_agent_without_a_ceiling() -> None:
    require_equal(
        agent_breaches({"scout": _entry(1, None)}, {}),
        ["scout: no ceiling in AGENT_CEILINGS_BYTES"],
    )


def test_breach_names_a_ceiling_for_a_removed_agent() -> None:
    require_equal(
        agent_breaches({"scout": _entry(1, 5)}, {"scout": 5, "gone": 5}),
        [f"gone: ceiling names no file in {AGENTS_DIR}"],
    )


def test_breach_names_no_stale_ceiling_when_nothing_was_measured() -> None:
    require_equal(agent_breaches({}, {"scout": 5}), [])


def test_cli_fails_an_oversize_agent_in_ci_mode(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, f"{AGENTS_DIR}/scout.md", "x" * 101)
    require_equal(ib.main(["--path", str(repo), "--ci"]), 1)
    out = capsys.readouterr().out
    require("FAIL: agent ceiling exceeded" in out, out)
    require("scout: 101 bytes exceeds ceiling 100 by 1 bytes" in out, out)


def test_cli_only_reports_an_oversize_agent_outside_ci_mode(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CI", raising=False)
    write(repo, f"{AGENTS_DIR}/scout.md", "x" * 101)
    require_equal(ib.main(["--path", str(repo)]), 0)
    require("FAIL: agent ceiling exceeded" in capsys.readouterr().out)


def test_cli_passes_an_agent_at_its_ceiling_in_ci_mode(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, f"{AGENTS_DIR}/scout.md", "x" * 100)
    require_equal(ib.main(["--path", str(repo), "--ci", "--format", "json"]), 0)
    report = json.loads(capsys.readouterr().out)
    require_equal(report["agent_breaches"], [])
    require_equal(report["agents"]["scout"]["bytes"], 100)


def test_cli_records_a_missing_agent_directory_as_a_finding(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    require_equal(ib.main(["--path", str(repo), "--ci", "--format", "json"]), 0)
    report = json.loads(capsys.readouterr().out)
    require(f"no agent files under {AGENTS_DIR}; no agent measured" in report["findings"])


def test_every_shipped_agent_has_a_ceiling_and_fits_it() -> None:
    agents = measure_agents(_REPO_ROOT, AGENT_CEILINGS_BYTES, 0)
    require(agents, f"no agent files under {AGENTS_DIR}")
    breaches = agent_breaches(agents, AGENT_CEILINGS_BYTES)
    require(not breaches, "; ".join(breaches))
