"""Agent description cap and total ratchet (scripts/agent_description_budget.py).

The anti-slop ratchet counts every bare `assert` (S101) across the tree and the
count may not grow, so these tests compare through `_same` and `_has`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TypeVar

import pytest

from scripts import agent_description_budget as budget
from scripts.skill_description_budget_cap import fingerprint

_REPO = Path(__file__).resolve().parents[1]
_LIVE_BUDGET = _REPO / "scripts" / "agent_description_budget.json"
_ROOT = "src/claude/agents"
_CAP = 200
_ROOMY = 10_000
_T = TypeVar("_T")


def _same(actual: _T, expected: _T) -> None:
    if actual != expected:
        pytest.fail(f"expected {expected!r}, got {actual!r}")


def _has(text: str, needle: str) -> None:
    if needle not in text:
        pytest.fail(f"expected {needle!r} in {text!r}")


def _write_agent(root: Path, name: str, description: str | None) -> None:
    root.mkdir(parents=True, exist_ok=True)
    lines = ["---", f"name: {name}"]
    if description is not None:
        lines.append(f"description: {description}")
    lines.extend(["model: sonnet", "---", "body"])
    (root / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# Fake repo with the given agents and a budget file. Returns the budget file path.
def _repo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    agents: dict[str, str | None],
    *,
    total: int,
    grandfathered: dict[str, str] | None = None,
) -> Path:
    monkeypatch.setattr(budget, "_REPO_ROOT", tmp_path)
    for name, description in agents.items():
        _write_agent(tmp_path / _ROOT, name, description)
    cap: dict[str, int | dict[str, str]] = {"max_chars": _CAP}
    if grandfathered is not None:
        cap["grandfathered"] = grandfathered
    path = tmp_path / "agent_budget.json"
    body = {"root": _ROOT, "description_cap": cap, "max_total_chars": total}
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


def test_passes_within_cap_and_total(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 100, "b": "y" * 100}, total=200)
    _same(budget.run_budget_file(path), budget.EXIT_OK)
    _has(capsys.readouterr().out, "[OK]")


def test_description_of_exactly_the_cap_passes(tmp_path, monkeypatch) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * _CAP}, total=_CAP)
    _same(budget.run_budget_file(path), budget.EXIT_OK)


def test_over_cap_description_fails_and_is_named(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 10, "wordy": "y" * (_CAP + 1)}, total=_ROOMY)
    _same(budget.run_budget_file(path), budget.EXIT_OVER_BUDGET)
    err = capsys.readouterr().err
    _has(err, "wordy: 201 chars, 1 over")
    _has(err, "templates/agents/<name>.claude.md.tmpl")


def test_total_over_ceiling_fails(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 100, "b": "y" * 100}, total=199)
    _same(budget.run_budget_file(path), budget.EXIT_OVER_BUDGET)
    _has(capsys.readouterr().err, "1 chars over the ceiling")


def test_a_grandfather_entry_in_the_file_is_a_config_error(tmp_path, monkeypatch, capsys) -> None:
    text = "y" * (_CAP + 1)
    recorded = {"wordy": fingerprint(text)}
    path = _repo(tmp_path, monkeypatch, {"wordy": text}, total=_ROOMY, grandfathered=recorded)
    _same(budget.run_budget_file(path), budget.EXIT_CONFIG)
    _has(capsys.readouterr().err, "nothing is grandfathered")


def test_agent_without_a_description_is_a_config_error(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 50, "bare": None}, total=50)
    _same(budget.run_budget_file(path), budget.EXIT_CONFIG)
    _has(capsys.readouterr().err, "bare.md")


def test_unreadable_frontmatter_is_a_config_error(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 50}, total=50)
    (tmp_path / _ROOT / "broken.md").write_text("no frontmatter here\n", encoding="utf-8")
    _same(budget.run_budget_file(path), budget.EXIT_CONFIG)
    _has(capsys.readouterr().err, "broken.md")


def test_undecodable_agent_file_is_a_config_error(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 50}, total=50)
    (tmp_path / _ROOT / "garbled.md").write_bytes(b"\xff\xfe\xfa")
    _same(budget.run_budget_file(path), budget.EXIT_CONFIG)
    _has(capsys.readouterr().err, "garbled.md")


def test_impossible_yaml_date_is_a_config_error(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 50}, total=50)
    body = "---\nname: dated\ndescription: fine\nreleased: 2023-02-31\n---\nbody\n"
    (tmp_path / _ROOT / "dated.md").write_text(body, encoding="utf-8")
    _same(budget.run_budget_file(path), budget.EXIT_CONFIG)
    _has(capsys.readouterr().err, "dated.md")


def test_agent_without_a_name_is_named_after_its_file(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {}, total=_ROOMY)
    root = tmp_path / _ROOT
    root.mkdir(parents=True)
    body = f"---\ndescription: {'y' * 300}\n---\nbody\n"
    (root / "stemmed.md").write_text(body, encoding="utf-8")
    _same(budget.run_budget_file(path), budget.EXIT_OVER_BUDGET)
    _has(capsys.readouterr().err, "stemmed: 300 chars")


def test_tighten_lowers_the_total_to_the_measured_value(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 100}, total=500)
    _same(budget.run_budget_file(path, tighten=True), budget.EXIT_OK)
    _same(json.loads(path.read_text(encoding="utf-8"))["max_total_chars"], 100)
    _has(capsys.readouterr().out, "max_total_chars is now 100")
    _same(budget.run_budget_file(path), budget.EXIT_OK)


def test_tighten_never_raises_the_total(tmp_path, monkeypatch) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 100}, total=100)
    before = path.read_text(encoding="utf-8")
    _same(budget.run_budget_file(path, tighten=True), budget.EXIT_OK)
    _same(path.read_text(encoding="utf-8"), before)


def test_tighten_refuses_a_failing_tree(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 100, "b": "y" * 100}, total=150)
    before = path.read_text(encoding="utf-8")
    _same(budget.run_budget_file(path, tighten=True), budget.EXIT_OVER_BUDGET)
    _same(path.read_text(encoding="utf-8"), before)
    _has(capsys.readouterr().err, "--tighten needs a passing tree")


def test_more_than_ten_violations_are_summarized(tmp_path, monkeypatch, capsys) -> None:
    agents: dict[str, str | None] = {f"wordy{n:02d}": "y" * (_CAP + 1) for n in range(12)}
    path = _repo(tmp_path, monkeypatch, agents, total=_ROOMY)
    _same(budget.run_budget_file(path), budget.EXIT_OVER_BUDGET)
    _has(capsys.readouterr().err, "and 2 more")


def test_passing_tree_below_the_ceiling_suggests_tightening(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 100}, total=150)
    _same(budget.run_budget_file(path), budget.EXIT_OK)
    _has(capsys.readouterr().out, "Lower it with `--tighten`")


def test_total_over_ceiling_lists_the_largest_descriptions(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"small": "x" * 10, "big": "y" * 150}, total=100)
    _same(budget.run_budget_file(path, top=1), budget.EXIT_OVER_BUDGET)
    err = capsys.readouterr().err
    _has(err, "150 chars  big")
    if "small" in err:
        pytest.fail(f"expected only the largest description in {err!r}")


def test_json_output_reports_totals_and_violations(tmp_path, monkeypatch, capsys) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 10, "wordy": "y" * 300}, total=_ROOMY)
    _same(budget.run_budget_file(path, output_format="json"), budget.EXIT_OVER_BUDGET)
    payload = json.loads(capsys.readouterr().out)
    _same(payload["agents"], 2)
    _same(payload["total_chars"], 310)
    _same([v["name"] for v in payload["description_cap"]["violations"]], ["wordy"])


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
    _same(budget.run_budget_file(path), budget.EXIT_CONFIG)


def test_missing_root_is_a_config_error(tmp_path, monkeypatch) -> None:
    path = _repo(tmp_path, monkeypatch, {}, total=10)
    _same(budget.run_budget_file(path), budget.EXIT_CONFIG)


def test_root_with_no_described_agent_is_a_config_error(tmp_path, monkeypatch) -> None:
    path = _repo(tmp_path, monkeypatch, {"bare": None}, total=10)
    _same(budget.run_budget_file(path), budget.EXIT_CONFIG)


def test_negative_top_is_a_config_error(tmp_path, monkeypatch) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x"}, total=10)
    _same(budget.main(["--budget-file", str(path), "--top", "-1"]), budget.EXIT_CONFIG)


def test_main_runs_the_gate(tmp_path, monkeypatch) -> None:
    path = _repo(tmp_path, monkeypatch, {"a": "x" * 10}, total=10)
    _same(budget.main(["--budget-file", str(path)]), budget.EXIT_OK)


def test_live_agent_descriptions_fit_the_committed_budget(capsys) -> None:
    """CI enforces the real budget file, so a regrown description fails the suite."""
    code = budget.run_budget_file(_LIVE_BUDGET)
    out = capsys.readouterr()
    _same((code, out.err), (budget.EXIT_OK, ""))


# The only file in a mirror tree that is not an agent: VS Code's always-on instructions.
_MIRROR_NON_AGENT_FILES = frozenset({"copilot-instructions.md"})


# Problems in one mirror tree: an agent file the gate cannot measure, or a description over
# the cap. Only the files named in _MIRROR_NON_AGENT_FILES are not agents.
def _mirror_problems(root: Path) -> list[str]:
    agents, unmeasured = budget.measure_agents(root)
    broken = [n for n in unmeasured if n not in _MIRROR_NON_AGENT_FILES]
    problems = [f"{n}: no usable description" for n in broken]
    problems.extend(f"{a.name}: {a.chars} chars" for a in agents if a.chars > _CAP)
    if not agents:
        problems.append(f"no agent descriptions found under {root}")
    return problems


@pytest.mark.parametrize("mirror", ["src/copilot-cli/agents", "src/vs-code-agents"])
def test_mirror_trees_hold_the_same_per_agent_cap(mirror) -> None:
    """The Claude listing is gated; the mirrors come from the same templates."""
    _same(_mirror_problems(_REPO / mirror), [])


def test_mirror_check_fails_on_an_unreadable_agent_file(tmp_path) -> None:
    _write_agent(tmp_path, "good.agent", "x" * 50)
    (tmp_path / "garbled.agent.md").write_bytes(b"\xff\xfe\xfa")
    _same(_mirror_problems(tmp_path), ["garbled.agent.md: no usable description"])


def test_mirror_check_fails_on_an_agent_file_without_a_description(tmp_path) -> None:
    _write_agent(tmp_path, "good.agent", "x" * 50)
    _write_agent(tmp_path, "bare.agent", None)
    _same(_mirror_problems(tmp_path), ["bare.agent.md: no usable description"])


def test_mirror_check_fails_on_an_over_cap_agent(tmp_path) -> None:
    _write_agent(tmp_path, "wordy.agent", "y" * (_CAP + 1))
    _same(_mirror_problems(tmp_path), [f"wordy.agent: {_CAP + 1} chars"])


def test_mirror_check_skips_only_the_named_non_agent_file(tmp_path) -> None:
    _write_agent(tmp_path, "good.agent", "x" * 50)
    (tmp_path / "copilot-instructions.md").write_text("no frontmatter\n", encoding="utf-8")
    (tmp_path / "other-notes.md").write_text("no frontmatter\n", encoding="utf-8")
    _same(_mirror_problems(tmp_path), ["other-notes.md: no usable description"])
