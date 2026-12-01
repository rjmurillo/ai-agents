"""Agent description cap and total ratchet (scripts/agent_description_budget.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import agent_description_budget as budget
from scripts.skill_description_budget_cap import fingerprint

_REPO = Path(__file__).resolve().parents[1]
_LIVE_BUDGET = _REPO / "scripts" / "agent_description_budget.json"
_ROOT = "src/claude/agents"
_CAP = 200


def _write_agent(root: Path, name: str, description: str | None) -> None:
    root.mkdir(parents=True, exist_ok=True)
    lines = ["---", f"name: {name}"]
    if description is not None:
        lines.append(f"description: {description}")
    lines.extend(["model: sonnet", "---", "body"])
    (root / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, agents: dict[str, str | None], *, total: int
) -> Path:
    """Fake repo with the given agents and a budget file; returns the budget file."""
    monkeypatch.setattr(budget, "_REPO_ROOT", tmp_path)
    for name, description in agents.items():
        _write_agent(tmp_path / _ROOT, name, description)
    path = tmp_path / "agent_budget.json"
    path.write_text(
        json.dumps(
            {"root": _ROOT, "description_cap": {"max_chars": _CAP}, "max_total_chars": total}
        ),
        encoding="utf-8",
    )
    return path


def test_passes_within_cap_and_total(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 100, "b": "y" * 100}, total=200)
    assert budget.run_budget_file(path) == budget.EXIT_OK
    assert "[OK]" in capsys.readouterr().out


def test_description_of_exactly_the_cap_passes(tmp_path, monkeypatch) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * _CAP}, total=_CAP)
    assert budget.run_budget_file(path) == budget.EXIT_OK


def test_over_cap_description_fails_and_is_named(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 10, "wordy": "y" * (_CAP + 1)}, total=10_000)
    assert budget.run_budget_file(path) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    assert "wordy: 201 chars, 1 over" in err
    assert "templates/agents/<name>.claude.md.tmpl" in err


def test_total_over_ceiling_fails(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 100, "b": "y" * 100}, total=199)
    assert budget.run_budget_file(path) == budget.EXIT_OVER_BUDGET
    assert "1 chars over the ceiling" in capsys.readouterr().err


def test_a_grandfather_entry_in_the_file_does_not_excuse_an_over_cap_agent(
    tmp_path, monkeypatch
) -> None:
    path = _repo(tmp_path, monkeypatch, {"wordy": "y" * (_CAP + 1)}, total=10_000)
    data = json.loads(path.read_text(encoding="utf-8"))
    recorded = fingerprint("y" * (_CAP + 1))
    data["description_cap"]["grandfathered"] = {"wordy": recorded}
    path.write_text(json.dumps(data), encoding="utf-8")
    assert budget.run_budget_file(path) == budget.EXIT_OVER_BUDGET


def test_agent_without_a_description_is_skipped(tmp_path, monkeypatch) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 50, "bare": None}, total=50)
    assert budget.run_budget_file(path) == budget.EXIT_OK


def test_tighten_lowers_the_total_to_the_measured_value(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 100}, total=500)
    assert budget.run_budget_file(path, tighten=True) == budget.EXIT_OK
    assert json.loads(path.read_text(encoding="utf-8"))["max_total_chars"] == 100
    assert "max_total_chars is now 100" in capsys.readouterr().out
    assert budget.run_budget_file(path) == budget.EXIT_OK


def test_tighten_never_raises_the_total(tmp_path, monkeypatch) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 100}, total=100)
    before = path.read_text(encoding="utf-8")
    assert budget.run_budget_file(path, tighten=True) == budget.EXIT_OK
    assert path.read_text(encoding="utf-8") == before


def test_tighten_refuses_a_failing_tree(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 100, "b": "y" * 100}, total=150)
    before = path.read_text(encoding="utf-8")
    assert budget.run_budget_file(path, tighten=True) == budget.EXIT_OVER_BUDGET
    assert path.read_text(encoding="utf-8") == before
    assert "--tighten needs a passing tree" in capsys.readouterr().err


def test_json_output_reports_totals_and_violations(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 10, "wordy": "y" * 300}, total=10_000)
    assert budget.run_budget_file(path, output_format="json") == budget.EXIT_OVER_BUDGET
    payload = json.loads(capsys.readouterr().out)
    assert payload["agents"] == 2
    assert payload["total_chars"] == 310
    assert payload["description_cap"]["violations"][0]["name"] == "wordy"


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        json.dumps({"description_cap": {"max_chars": 200}, "max_total_chars": 10}),
        json.dumps({"root": _ROOT, "max_total_chars": 10}),
        json.dumps({"root": _ROOT, "description_cap": {"max_chars": 200}}),
        json.dumps({"root": _ROOT, "description_cap": {"max_chars": 0}, "max_total_chars": 10}),
    ],
    ids=["bad-json", "no-root", "no-cap", "no-total", "zero-cap"],
)
def test_bad_budget_file_is_a_config_error(tmp_path, monkeypatch, content) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x"}, total=10)
    path.write_text(content, encoding="utf-8")
    assert budget.run_budget_file(path) == budget.EXIT_CONFIG


def test_missing_root_is_a_config_error(tmp_path, monkeypatch) -> None:
    path = _repo(tmp_path, monkeypatch, {}, total=10)
    assert budget.run_budget_file(path) == budget.EXIT_CONFIG


def test_root_with_no_described_agent_is_a_config_error(tmp_path, monkeypatch) -> None:
    path = _repo(tmp_path, monkeypatch, {"bare": None}, total=10)
    assert budget.run_budget_file(path) == budget.EXIT_CONFIG


def test_negative_top_is_a_config_error(tmp_path, monkeypatch) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x"}, total=10)
    assert budget.main(["--budget-file", str(path), "--top", "-1"]) == budget.EXIT_CONFIG


def test_main_runs_the_gate(tmp_path, monkeypatch) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 10}, total=10)
    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_OK


def test_live_agent_descriptions_fit_the_committed_budget(capsys) -> None:
    """CI enforces the real budget file, so a regrown description fails the suite."""
    code = budget.run_budget_file(_LIVE_BUDGET)
    out = capsys.readouterr()
    assert code == budget.EXIT_OK, out.err + out.out
