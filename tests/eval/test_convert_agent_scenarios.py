"""Tests for scripts/eval/convert_agent_scenarios.py (agent corpus, plugin eval migration)."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "scripts" / "eval"))
_SPEC = importlib.util.spec_from_file_location(
    "convert_agent_scenarios", _REPO / "scripts" / "eval" / "convert_agent_scenarios.py"
)
assert _SPEC is not None and _SPEC.loader is not None
conv = importlib.util.module_from_spec(_SPEC)
sys.modules["convert_agent_scenarios"] = conv
_SPEC.loader.exec_module(conv)

PER_AGENT = {
    "analyst": 4, "architect": 5, "code-reviewer": 20, "code-simplifier": 2, "critic": 8,
    "implementer": 16, "orchestrator": 32, "pr-test-analyzer": 2, "qa": 15, "security": 11,
    "silent-failure-hunter": 3,
}  # fmt: skip

# Written out, not read from the converter: a change to the map must change this table too.
EXPECTED_SOURCES = {
    "analyst-scenarios.json": "analyst",
    "architect-scenarios.json": "architect",
    "code-reviewer-scenarios.json": "code-reviewer",
    "code-simplifier-scenarios.json": "code-simplifier",
    "critic-scenarios.json": "critic",
    "implementer-scenarios.json": "implementer",
    "orchestrator-scenarios.json": "orchestrator",
    "pr-test-analyzer-scenarios.json": "pr-test-analyzer",
    "qa-scenarios.json": "qa",
    "security-scenarios.json": "security",
    "silent-failure-hunter-scenarios.json": "silent-failure-hunter",
    "qa-approval-parity-scenarios.json": "qa",
    "qa-target-repo-verification-scenarios.json": "qa",
    "security-target-repo-verification-scenarios.json": "security",
}


def test_the_source_map_is_pinned() -> None:
    assert conv.SOURCES == EXPECTED_SOURCES


def row(sid: str = "S1", **over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": sid,
        "desc": "d",
        "input": "i",
        "rationale": "r",
        "verdict_options": ["A", "B"],
        "expected_verdict": "A",
    }
    return {**base, **over}


def make_repo(tmp_path: Path) -> Path:
    """A fake repo: each mapped source holds one scenario, each agent has a prompt file."""
    repo = tmp_path / "repo"
    (repo / "tests/evals").mkdir(parents=True)
    (repo / "src/claude/agents").mkdir(parents=True)
    for name, agent in conv.SOURCES.items():
        write_source(repo, name, [row(name.split("-scenarios")[0])])
        (repo / "src/claude/agents" / f"{agent}.md").write_text("x", encoding="utf-8")
    return repo


def write_source(repo: Path, name: str, rows: list[dict[str, Any]]) -> None:
    body = json.dumps({"scenarios": rows})
    (repo / "tests/evals" / name).write_text(body, encoding="utf-8")


def tree(path: Path) -> list[str]:
    return sorted(p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file())


def test_reconcile_totals_and_per_agent_counts() -> None:
    cases, rows, failures = conv.convert_all(_REPO)
    assert failures == []
    assert len(rows) == 14
    assert sum(r[2] for r in rows) == 118
    assert sum(r[3] for r in rows) == 118
    counts: dict[str, int] = {}
    for case in cases:
        counts[case.skill] = counts.get(case.skill, 0) + 1
    assert counts == PER_AGENT
    assert conv.reconcile(rows).splitlines()[-1].startswith("TOTAL (14 files)")


def test_case_ids_keep_the_verdict_prefix(tmp_path: Path) -> None:
    cases, _, _ = conv.convert_all(make_repo(tmp_path))
    assert all(c.case_id.startswith("verdict-") for c in cases)
    assert all(c.rel_dir == f"{c.skill}/{c.case_id}" for c in cases)


def test_unknown_scenario_key_fails_closed_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    write_source(repo, "analyst-scenarios.json", [row("S1"), row("S2", surprise=1)])
    out = tmp_path / "out"
    code = conv.main(["--repo-root", str(repo), "--out", str(out)])
    assert code == conv.EXIT_FAILURE
    assert "unknown verdict keys" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (json.dumps({"scenarios": [], "x": 1}), "unknown file keys ['x']"),
        ("not json", "cannot read"),
        (json.dumps({"rows": []}), "expected an object with a 'scenarios' list"),
    ],
)
def test_a_bad_mapped_source_fails_closed_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], body: str, message: str
) -> None:
    repo = make_repo(tmp_path)
    (repo / "tests/evals/analyst-scenarios.json").write_text(body, encoding="utf-8")
    out = tmp_path / "out"
    assert conv.main(["--repo-root", str(repo), "--out", str(out)]) == conv.EXIT_FAILURE
    err = capsys.readouterr().err
    assert "analyst-scenarios.json" in err and message in err
    assert not out.exists()


def test_every_failure_is_printed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = make_repo(tmp_path)
    write_source(repo, "analyst-scenarios.json", [row("S1", x=1)])
    write_source(repo, "critic-scenarios.json", [row("S1", y=1)])
    assert conv.main(["--repo-root", str(repo), "--out", str(tmp_path / "o")]) == 1
    err = capsys.readouterr().err
    assert "analyst-scenarios.json" in err and "critic-scenarios.json" in err


def test_duplicate_case_id_inside_one_agent_fails(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    write_source(repo, "qa-scenarios.json", [row("S1")])
    write_source(repo, "qa-approval-parity-scenarios.json", [row("S1")])
    _, _, failures = conv.convert_all(repo)
    assert any("duplicate case qa/verdict-S1" in f for f in failures)
    assert conv.main(["--repo-root", str(repo), "--out", str(tmp_path / "o")]) == 1
    assert not (tmp_path / "o").exists()


def test_same_id_in_two_agents_is_not_a_duplicate(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    write_source(repo, "analyst-scenarios.json", [row("S1")])
    write_source(repo, "critic-scenarios.json", [row("S1")])
    assert conv.convert_all(repo)[2] == []


def test_missing_source_file_is_a_config_error(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    (repo / "tests/evals/qa-scenarios.json").unlink()
    assert conv.main(["--repo-root", str(repo), "--out", str(tmp_path / "o")]) == conv.EXIT_CONFIG


def test_missing_agent_file_is_a_config_error(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    (repo / "src/claude/agents/critic.md").unlink()
    assert conv.main(["--repo-root", str(repo), "--out", str(tmp_path / "o")]) == conv.EXIT_CONFIG


def test_a_file_outside_the_map_is_never_read(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    (repo / "tests/evals/other-team-scenarios.json").write_text("not json", encoding="utf-8")
    cases, _, failures = conv.convert_all(repo)
    assert failures == [] and len(cases) == 14


def test_write_then_check_round_trips_and_ignores_non_case_entries(tmp_path: Path) -> None:
    repo, out = make_repo(tmp_path), tmp_path / "out"
    assert conv.main(["--repo-root", str(repo), "--out", str(out)]) == 0
    (out / "run.py").write_text("x", encoding="utf-8")
    (out / "ledger.jsonl").write_text("{}\n", encoding="utf-8")
    (out / "_trust/cases").mkdir(parents=True)
    (out / "_trust/cases/p.md").write_text("x", encoding="utf-8")
    assert conv.main(["--repo-root", str(repo), "--out", str(out), "--check"]) == 0


def test_dry_run_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo, out = make_repo(tmp_path), tmp_path / "out"
    assert conv.main(["--repo-root", str(repo), "--out", str(out), "--dry-run"]) == 0
    assert "TOTAL (14 files)" in capsys.readouterr().out
    assert not out.exists()


@pytest.fixture
def committed_copy(tmp_path: Path) -> Path:
    out = tmp_path / "agents"
    shutil.copytree(_REPO / "evals/agents", out)
    return out


def check(out: Path) -> int:
    return int(conv.main(["--repo-root", str(_REPO), "--out", str(out), "--check"]))


def test_check_passes_on_the_committed_tree() -> None:
    assert check(_REPO / "evals/agents") == 0


def test_check_fails_on_a_changed_file(
    committed_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = next(committed_copy.glob("qa/verdict-*/prompt.md"))
    target.write_text(target.read_text(encoding="utf-8") + "x\n", encoding="utf-8")
    assert check(committed_copy) == 1
    assert f"changed: qa/{target.parent.name}/prompt.md" in capsys.readouterr().out


def test_check_fails_on_a_missing_file(
    committed_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = next(committed_copy.glob("critic/verdict-*/graders/judge.md"))
    target.unlink()
    assert check(committed_copy) == 1
    assert "missing: critic/" in capsys.readouterr().out


def test_check_fails_on_an_extra_case_directory(
    committed_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (committed_copy / "analyst/verdict-ZZ").mkdir()
    (committed_copy / "analyst/verdict-ZZ/prompt.md").write_text("x", encoding="utf-8")
    assert check(committed_copy) == 1
    assert "extra: analyst/verdict-ZZ/prompt.md" in capsys.readouterr().out


def test_check_fails_on_an_agent_directory_outside_the_map(
    committed_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (committed_copy / "devops/verdict-S1").mkdir(parents=True)
    (committed_copy / "devops/verdict-S1/prompt.md").write_text("x", encoding="utf-8")
    assert check(committed_copy) == 1
    assert "extra: devops/verdict-S1/prompt.md" in capsys.readouterr().out


def test_check_fails_on_a_loose_file_in_an_agent_directory(
    committed_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (committed_copy / "qa/prompt.md").write_text("x", encoding="utf-8")
    assert check(committed_copy) == 1
    assert "extra: qa/prompt.md" in capsys.readouterr().out


def test_check_fails_on_changed_line_endings(
    committed_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = next(committed_copy.glob("qa/verdict-*/prompt.md"))
    target.write_bytes(target.read_bytes().replace(b"\n", b"\r\n"))
    assert check(committed_copy) == 1
    assert f"changed: qa/{target.parent.name}/prompt.md" in capsys.readouterr().out


def test_committed_tree_equals_converter_output() -> None:
    cases, _, _ = conv.convert_all(_REPO)
    expected = conv.expected_files(cases)
    assert conv.drift(expected, conv.disk_files(_REPO / "evals/agents")) == []
    assert len({p.split("/")[0] for p in expected}) == 11
    on_disk = tree(_REPO / "evals/agents")
    assert not [p for p in on_disk if p.endswith(".json") and not p.startswith("_trust")]
