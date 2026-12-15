"""Host budget gate for scripts/skill_description_budget.py (ADR-131 Amendment 2026-12-14)."""

from __future__ import annotations

import json
import sys
from pathlib import Path, PurePosixPath

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import skill_description_budget as budget

from scripts import skill_description_budget_host as host_listing
from scripts.skill_description_budget_host_config import HostBudget
from tests.test_skill_description_budget import (
    _REPO,
    _ROOT_CLAUDE,
    _ROOT_COPILOT,
    _ROOT_SRC_CLAUDE,
    _write_skill,
)

_ALPHA_LISTING = 93 + len("alpha") + 10  # 108
_COPILOT_HOST_BUDGET = 15000
_LIVE_BUDGET_FILE = _REPO / "scripts" / "skill_description_budget.json"


def _expect_equal(actual, expected, label):
    if actual != expected:
        pytest.fail(f"{label}: expected {expected!r}, found {actual!r}", pytrace=False)


def _expect_true(value, label):
    if not value:
        pytest.fail(f"{label}: expected a true value, found {value!r}", pytrace=False)


def _expect_false(value, label):
    if value:
        pytest.fail(f"{label}: expected a false value, found {value!r}", pytrace=False)


def _expect_in(container, *needles):
    missing = [needle for needle in needles if needle not in container]
    _expect_equal(missing, [], f"entries missing from {container!r}")


def _expect_output(code, text, exit_code, needles=(), absent=()):
    missing = [needle for needle in needles if needle not in text]
    found = [item for item in absent if item in text]
    _expect_equal((code, missing, found), (exit_code, [], []), f"exit, missing, unwanted: {text!r}")


def _run_gate(capsys, path, *extra):
    code = budget.main(["--budget-file", str(path), *extra])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _host(chars: int, **overrides) -> dict:
    base = {"host": "copilot-cli", "state": "INFERRED", "source": "test source", "chars": chars}
    return {**base, "date": "2026-11-28", "gate_roots": [_ROOT_COPILOT], **overrides}


def _write_budget(tmp_path: Path, roots: dict, hosts: list[dict]) -> Path:
    path = tmp_path / "budget.json"
    path.write_text(json.dumps({"roots": roots, "host_budgets": hosts}), encoding="utf-8")
    return path


# Fake repo: one skill 'alpha' (108 listing chars) in the Copilot root. Returns the budget file.
def _gated_repo(tmp_path: Path, monkeypatch, hosts: list[dict], root_entry: dict | None = None):
    monkeypatch.setattr(budget, "_REPO_ROOT", tmp_path)
    _write_skill(tmp_path / _ROOT_COPILOT, "alpha", "x" * 10)
    entry = {"max_total_chars": 10, **(root_entry or {})}
    return _write_budget(tmp_path, {_ROOT_COPILOT: entry}, hosts)


@pytest.mark.parametrize("state", ["INFERRED", "MEASURED"])
def test_listing_exactly_at_the_host_budget_passes(tmp_path, monkeypatch, capsys, state):
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING, state=state)])
    code, out, _ = _run_gate(capsys, path)
    line = (
        f"host budget gate [{state}] copilot-cli {_ALPHA_LISTING}: "
        f"listing {_ALPHA_LISTING} chars, 0 spare; 1 of 1 skills keep a full entry"
    )
    _expect_output(code, out, budget.EXIT_OK, needles=[line])


def test_listing_one_char_over_the_host_budget_fails_with_no_ceiling_set(
    tmp_path, monkeypatch, capsys
):
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING - 1)])
    code, _, err = _run_gate(capsys, path)
    gate_line = (
        f"host budget gate [INFERRED] copilot-cli {_ALPHA_LISTING - 1}: "
        f"listing {_ALPHA_LISTING} chars, over by 1; 0 of 1 skills keep a full entry"
    )
    needles = [
        f"[OVER BUDGET] {_ROOT_COPILOT}",
        gate_line,
        f"fit model: {budget.FIT_MODEL}",
        "Cut 1 listing chars from this tree",
        f"Largest entries: alpha ({_ALPHA_LISTING}).",
        "Never change `chars`, `state`, or `gate_roots`",
    ]
    _expect_output(code, err, budget.EXIT_OVER_BUDGET, needles=needles)


def test_root_the_host_does_not_gate_may_pass_over_the_host_budget(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(budget, "_REPO_ROOT", tmp_path)
    _write_skill(tmp_path / _ROOT_COPILOT, "alpha", "x" * 10)
    _write_skill(tmp_path / _ROOT_SRC_CLAUDE, "alpha", "x" * 200)
    roots = {_ROOT_COPILOT: {"max_total_chars": 10}, _ROOT_SRC_CLAUDE: {"max_total_chars": 200}}
    path = _write_budget(tmp_path, roots, [_host(_ALPHA_LISTING)])
    code, out, _ = _run_gate(capsys, path, "--output-format", "json")
    by_root = {entry["root"]: entry for entry in json.loads(out)}
    src_claude = by_root[_ROOT_SRC_CLAUDE]
    first_fit = src_claude["host_fit"][0]
    copilot_gate = by_root[_ROOT_COPILOT]["host_budget_gate"]
    _expect_equal(code, budget.EXIT_OK, "exit code")
    _expect_true(src_claude["listing_chars"] > _ALPHA_LISTING, "ungated root is over the budget")
    _expect_false("host_budget_gate" in src_claude, "ungated root has a gate entry")
    _expect_equal(first_fit["fit_count"], 0, "ungated root fit_count")
    _expect_true(copilot_gate["passed"], "gated root passed")


def test_gate_counts_full_entries_under_the_fit_model(tmp_path, monkeypatch, capsys):
    # Listing sizes: a=104, b=294, c=104. Budget 501 holds a and b; c is the first miss.
    monkeypatch.setattr(budget, "_REPO_ROOT", tmp_path)
    for name, chars in (("a", 10), ("b", 200), ("c", 10)):
        _write_skill(tmp_path / _ROOT_COPILOT, name, "x" * chars)
    path = _write_budget(tmp_path, {_ROOT_COPILOT: {"max_total_chars": 220}}, [_host(501)])
    code, _, err = _run_gate(capsys, path)
    needles = [
        "listing 502 chars, over by 1; 2 of 3 skills keep a full entry",
        "Largest entries: b (294), a (104), c (104).",
    ]
    _expect_output(code, err, budget.EXIT_OVER_BUDGET, needles=needles)


class _SkippingListing:
    """Stand-in for a fill order that skips one entry inside the budget (name order cannot)."""

    skills = (
        budget.SkillDescription(name="a", chars=1),
        budget.SkillDescription(name="b", chars=1),
    )
    count = 2
    listing_chars = 190
    skills_without_description = 0
    undescribed = ()
    fits = 1

    def fit_count(self, budget_chars):
        return min(self.fits, budget_chars)


def test_a_skill_without_a_full_entry_fails_the_gate_inside_the_budget():
    """The full-entry check gates on its own, for a fill model that can miss inside the budget."""
    gating = HostBudget(
        "copilot-cli", 1000, "INFERRED", "test source", "2026-11-28", (_ROOT_COPILOT,)
    )
    gate = host_listing.host_gate(_ROOT_COPILOT, _SkippingListing(), [gating])
    _expect_false(gate is None, "host_gate returned None")
    _expect_true(gate.within_budget, "within_budget")
    _expect_false(gate.all_fit, "all_fit")
    _expect_false(gate.passed, "passed")
    _expect_in(host_listing.gate_lines(gate)[0], "810 spare; 1 of 2 skills keep a full entry")
    _expect_in(
        "\n".join(host_listing.gate_lines(gate)),
        "1 skill(s) lose a full entry under the fit model.",
        "ADR-131 Decision 2 governs both",
    )


def test_json_reports_a_failed_host_budget_gate(tmp_path, monkeypatch, capsys):
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING - 1)])
    _write_skill(tmp_path / _ROOT_COPILOT, "nodesc", None)
    code, out, _ = _run_gate(capsys, path, "--output-format", "json")
    (entry,) = json.loads(out)
    _expect_equal(code, budget.EXIT_OVER_BUDGET, "exit code")
    _expect_true(entry["within_listing_ceiling"], "within_listing_ceiling (no ratchet set)")
    expected_gate = {
        "host": "copilot-cli",
        "chars": _ALPHA_LISTING - 1,
        "state": "INFERRED",
        "source": "test source",
        "date": "2026-11-28",
        "listing_chars": _ALPHA_LISTING,
        "over_chars": 1,
        "within_budget": False,
        "fit_count": 0,
        "skills": 1,
        "all_fit": False,
        "skills_without_description": 1,
        "undescribed": ["nodesc"],
        "largest": [["alpha", _ALPHA_LISTING]],
        "passed": False,
        "fit_model": budget.FIT_MODEL,
    }
    _expect_equal(entry["host_budget_gate"], expected_gate, "host_budget_gate")


def test_skill_without_a_parseable_description_fails_a_gated_root(tmp_path, monkeypatch, capsys):
    """A broken frontmatter block must not make a gated listing look smaller."""
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING)])
    _write_skill(tmp_path / _ROOT_COPILOT, "nodesc", None)
    code, _, err = _run_gate(capsys, path)
    needles = [
        "0 spare; 1 of 1 skills keep a full entry",
        "1 skill(s) have no parseable description (nodesc): the gate cannot measure",
    ]
    _expect_output(code, err, budget.EXIT_OVER_BUDGET, needles=needles, absent=["How to fix:"])


def test_unparseable_description_and_overrun_are_both_reported(tmp_path, monkeypatch, capsys):
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING - 1)])
    _write_skill(tmp_path / _ROOT_COPILOT, "nodesc", None)
    code, _, err = _run_gate(capsys, path)
    needles = [
        "over by 1; 0 of 1 skills keep a full entry",
        "1 skill(s) have no parseable description (nodesc)",
        "How to fix:",
        "Cut 1 listing chars from this tree",
    ]
    _expect_output(code, err, budget.EXIT_OVER_BUDGET, needles=needles)


def test_skill_without_a_parseable_description_passes_an_ungated_root(tmp_path, monkeypatch):
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING, gate_roots=[])])
    _write_skill(tmp_path / _ROOT_COPILOT, "nodesc", None)
    _expect_equal(budget.main(["--budget-file", str(path)]), budget.EXIT_OK, "exit code")


def test_measure_corpus_names_every_skill_it_counts_as_undescribed(tmp_path):
    root = tmp_path / _ROOT_COPILOT
    _write_skill(root, "alpha", "x" * 10)
    _write_skill(root, "nodesc", None)
    report = budget.measure_corpus(root)
    _expect_equal(report.skills_without_description, 1, "skills_without_description")
    _expect_equal(report.undescribed, ("nodesc",), "undescribed")


def test_ci_path_filter_covers_every_budget_module_and_test():
    """A change to the gate code alone must still run the CI budget step."""
    workflow_file = _REPO / ".github" / "workflows" / "skill-passive-compliance.yml"
    workflow = yaml.safe_load(workflow_file.read_text(encoding="utf-8"))
    steps = [step for job in workflow["jobs"].values() for step in job.get("steps") or ()]
    filters = [s for s in steps if s.get("uses", "").startswith("dorny/paths-filter@")]
    patterns = [
        pattern
        for step in filters
        for pattern in yaml.safe_load(step["with"]["filters"]).get("validator") or ()
    ]
    files = [
        *sorted((_REPO / "scripts").glob("skill_description_budget*.py")),
        *sorted((_REPO / "tests").glob("test_skill_description_budget*.py")),
    ]
    rels = [f.relative_to(_REPO).as_posix() for f in files]
    _expect_in(
        rels,
        "scripts/skill_description_budget_host.py",
        "tests/test_skill_description_budget_host.py",
    )
    # `PurePosixPath.match` keeps `*` inside one path segment, as the CI filter does.
    uncovered = [
        rel for rel in rels if not any(PurePosixPath(rel).match(pattern) for pattern in patterns)
    ]
    _expect_equal(uncovered, [], "files the CI path filter does not cover")


def test_live_config_gates_only_the_copilot_root_at_the_inferred_budget():
    """Removing the binding removes the gate, so the live file is pinned here."""
    config = budget.load_budget_config(_LIVE_BUDGET_FILE)
    gating = {(h.host, h.chars, h.state, h.gate_roots) for h in config.host_budgets if h.gate_roots}
    expected = {("copilot-cli", _COPILOT_HOST_BUDGET, "INFERRED", (_ROOT_COPILOT,))}
    _expect_equal(gating, expected, "gating host budgets")
    ceiling = config.roots[_ROOT_COPILOT].max_listing_chars
    _expect_false(ceiling is None, "Copilot root max_listing_chars is None")
    _expect_true(ceiling <= _COPILOT_HOST_BUDGET, f"ceiling {ceiling} within the host budget")


def test_live_copilot_root_keeps_every_full_entry_within_the_budget():
    config = budget.load_budget_config(_LIVE_BUDGET_FILE)
    report = budget.measure_corpus(_REPO / _ROOT_COPILOT)
    gate = host_listing.host_gate(_ROOT_COPILOT, report, config.host_budgets)
    _expect_false(gate is None, "host_gate returned None")
    _expect_true(gate.passed, "\n".join(host_listing.gate_lines(gate)))
    _expect_equal(gate.fitted, report.count, "fitted skills")
    _expect_equal(gate.unmeasured, 0, "unmeasured skills")
    for other_root in (_ROOT_SRC_CLAUDE, _ROOT_CLAUDE):
        _expect_equal(
            host_listing.host_gate(other_root, report, config.host_budgets), None, other_root
        )
