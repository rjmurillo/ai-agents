"""Host budget gate for scripts/skill_description_budget.py (ADR-131 Amendment 2026-12-14)."""

from __future__ import annotations

import json
import sys
from pathlib import Path, PurePosixPath

import pytest
import yaml

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import skill_description_budget as budget  # noqa: E402

from scripts import skill_description_budget_host as host_listing  # noqa: E402
from scripts.skill_description_budget_config import HostBudget  # noqa: E402
from tests.test_skill_description_budget import (  # noqa: E402
    _REPO,
    _ROOT_CLAUDE,
    _ROOT_COPILOT,
    _ROOT_SRC_CLAUDE,
    _write_skill,
)

_ALPHA_LISTING = 93 + len("alpha") + 10  # 108
_LIVE_BUDGET_FILE = _REPO / "scripts" / "skill_description_budget.json"


def _host(chars: int, **overrides) -> dict:
    entry = {
        "host": "copilot-cli",
        "chars": chars,
        "state": "INFERRED",
        "source": "test source",
        "date": "2026-11-28",
        "gate_roots": [_ROOT_COPILOT],
    }
    entry.update(overrides)
    return entry


def _gated_repo(tmp_path: Path, monkeypatch, hosts: list[dict], root_entry: dict | None = None):
    """Fake repo: one skill 'alpha' (108 listing chars) in the Copilot root."""
    monkeypatch.setattr(budget, "_REPO_ROOT", tmp_path)
    _write_skill(tmp_path / _ROOT_COPILOT, "alpha", "x" * 10)
    entry = {"max_total_chars": 10, **(root_entry or {})}
    path = tmp_path / "budget.json"
    path.write_text(
        json.dumps({"roots": {_ROOT_COPILOT: entry}, "host_budgets": hosts}), encoding="utf-8"
    )
    return path


@pytest.mark.parametrize("state", ["INFERRED", "MEASURED"])
def test_listing_exactly_at_the_host_budget_passes(tmp_path, monkeypatch, capsys, state):
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING, state=state)])

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_OK
    out = capsys.readouterr().out
    assert (
        f"host budget gate [{state}] copilot-cli {_ALPHA_LISTING}: "
        f"listing {_ALPHA_LISTING} chars, 0 spare; 1 of 1 skills keep a full entry"
    ) in out


def test_listing_one_char_over_the_host_budget_fails_with_no_ceiling_set(
    tmp_path, monkeypatch, capsys
):
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING - 1)])

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    assert f"[OVER BUDGET] {_ROOT_COPILOT}" in err
    assert (
        f"host budget gate [INFERRED] copilot-cli {_ALPHA_LISTING - 1}: "
        f"listing {_ALPHA_LISTING} chars, over by 1; 0 of 1 skills keep a full entry"
    ) in err
    assert f"fit model: {budget.FIT_MODEL}" in err
    assert "Cut 1 listing chars from this tree" in err
    assert f"Largest entries: alpha ({_ALPHA_LISTING})." in err
    assert "Never change `chars`, `state`, or `gate_roots`" in err


def test_ceiling_above_the_host_budget_is_a_config_error(tmp_path, monkeypatch, capsys):
    """The measured-plus-1 ratchet shape cannot admit a listing over the budget."""
    path = _gated_repo(
        tmp_path,
        monkeypatch,
        [_host(_ALPHA_LISTING - 1)],
        {"max_listing_chars": _ALPHA_LISTING + 1},
    )

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_CONFIG
    err = capsys.readouterr().err
    assert f"'max_listing_chars' {_ALPHA_LISTING + 1}" in err
    assert f"above the copilot-cli budget of {_ALPHA_LISTING - 1} chars" in err


def test_ceiling_equal_to_the_host_budget_is_accepted(tmp_path, monkeypatch):
    path = _gated_repo(
        tmp_path, monkeypatch, [_host(_ALPHA_LISTING)], {"max_listing_chars": _ALPHA_LISTING}
    )

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_OK


def test_ratchet_under_the_host_budget_still_fails_the_run(tmp_path, monkeypatch, capsys):
    """The gate does not replace the tighter ratchet: both lines hold."""
    path = _gated_repo(
        tmp_path, monkeypatch, [_host(200)], {"max_listing_chars": _ALPHA_LISTING - 1}
    )

    code = budget.main(["--budget-file", str(path), "--output-format", "json"])
    (entry,) = json.loads(capsys.readouterr().out)
    assert code == budget.EXIT_OVER_BUDGET
    assert entry["within_listing_ceiling"] is False
    assert entry["host_budget_gate"]["passed"] is True


def test_root_the_host_does_not_gate_may_pass_over_the_host_budget(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(budget, "_REPO_ROOT", tmp_path)
    _write_skill(tmp_path / _ROOT_COPILOT, "alpha", "x" * 10)
    _write_skill(tmp_path / _ROOT_SRC_CLAUDE, "alpha", "x" * 200)
    path = tmp_path / "budget.json"
    path.write_text(
        json.dumps(
            {
                "roots": {
                    _ROOT_COPILOT: {"max_total_chars": 10},
                    _ROOT_SRC_CLAUDE: {"max_total_chars": 200},
                },
                "host_budgets": [_host(_ALPHA_LISTING)],
            }
        ),
        encoding="utf-8",
    )

    code = budget.main(["--budget-file", str(path), "--output-format", "json"])
    by_root = {entry["root"]: entry for entry in json.loads(capsys.readouterr().out)}
    assert code == budget.EXIT_OK
    assert by_root[_ROOT_SRC_CLAUDE]["listing_chars"] > _ALPHA_LISTING
    assert "host_budget_gate" not in by_root[_ROOT_SRC_CLAUDE]
    assert by_root[_ROOT_SRC_CLAUDE]["host_fit"][0]["fit_count"] == 0
    assert by_root[_ROOT_COPILOT]["host_budget_gate"]["passed"] is True


def test_disputed_budget_cannot_gate(tmp_path, monkeypatch, capsys):
    path = _gated_repo(tmp_path, monkeypatch, [_host(30000, state="DISPUTED")])

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_CONFIG
    assert "is DISPUTED: only a MEASURED or INFERRED budget may gate" in capsys.readouterr().err


def test_disputed_budget_without_gate_roots_still_reports(tmp_path, monkeypatch, capsys):
    hosts = [_host(_ALPHA_LISTING), _host(30000, state="DISPUTED", gate_roots=[])]
    path = _gated_repo(tmp_path, monkeypatch, hosts)

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_OK
    out = capsys.readouterr().out
    assert "fit [DISPUTED] copilot-cli 30000: 1 of 1 skills keep a full entry" in out
    assert out.count("host budget gate [") == 1


@pytest.mark.parametrize(
    "gate_roots",
    [_ROOT_COPILOT, [5], [None], [_ROOT_COPILOT, _ROOT_COPILOT], ["no/such/root"], [_ROOT_CLAUDE]],
)
def test_bad_gate_roots_is_a_config_error(tmp_path, monkeypatch, capsys, gate_roots):
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING, gate_roots=gate_roots)])

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_CONFIG
    assert "gate_roots" in capsys.readouterr().err


def test_root_gated_by_two_budgets_is_a_config_error(tmp_path, monkeypatch, capsys):
    hosts = [_host(_ALPHA_LISTING), _host(_ALPHA_LISTING + 50, state="MEASURED")]
    path = _gated_repo(tmp_path, monkeypatch, hosts)

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_CONFIG
    assert f"gates root {_ROOT_COPILOT!r} twice" in capsys.readouterr().err


def test_gate_counts_full_entries_under_the_fit_model(tmp_path, monkeypatch, capsys):
    # Listing sizes: a=104, b=294, c=104. Budget 501 holds a and b; c is the first miss.
    monkeypatch.setattr(budget, "_REPO_ROOT", tmp_path)
    for name, chars in (("a", 10), ("b", 200), ("c", 10)):
        _write_skill(tmp_path / _ROOT_COPILOT, name, "x" * chars)
    path = tmp_path / "budget.json"
    path.write_text(
        json.dumps(
            {"roots": {_ROOT_COPILOT: {"max_total_chars": 220}}, "host_budgets": [_host(501)]}
        ),
        encoding="utf-8",
    )

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    assert "listing 502 chars, over by 1; 2 of 3 skills keep a full entry" in err
    assert "Largest entries: b (294), a (104), c (104)." in err


class _SkippingListing:
    """Stand-in for a measured fill order that skips one entry inside the budget.

    The name-order model cannot do this: there the char check and the full-entry
    check fail together. The gate must still fail when a later model can.
    """

    skills = (
        budget.SkillDescription(name="a", chars=1),
        budget.SkillDescription(name="b", chars=1),
    )
    count = 2
    listing_chars = 190
    skills_without_description = 0
    undescribed = ()

    def fit_count(self, budget_chars: int) -> int:
        return 1


def test_a_skill_without_a_full_entry_fails_the_gate_inside_the_budget():
    """The full-entry check gates on its own, for a fill model that can miss inside the budget."""
    gating = HostBudget(
        host="copilot-cli",
        chars=1000,
        state="INFERRED",
        source="test source",
        date="2026-11-28",
        gate_roots=(_ROOT_COPILOT,),
    )

    gate = host_listing.host_gate(_ROOT_COPILOT, _SkippingListing(), [gating])

    assert gate is not None
    assert gate.within_budget is True
    assert gate.all_fit is False
    assert gate.passed is False
    lines = host_listing.gate_lines(gate)
    assert "810 spare; 1 of 2 skills keep a full entry" in lines[0]
    fix = "\n".join(lines)
    assert "1 skill(s) lose a full entry under the fit model." in fix
    assert "ADR-131 Decision 2 governs both" in fix


def test_json_reports_a_failed_host_budget_gate(tmp_path, monkeypatch, capsys):
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING - 1)])

    code = budget.main(["--budget-file", str(path), "--output-format", "json"])
    (entry,) = json.loads(capsys.readouterr().out)
    assert code == budget.EXIT_OVER_BUDGET
    assert entry["within_listing_ceiling"] is True  # no ratchet set: the gate alone fails the run
    assert entry["host_budget_gate"] == {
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
        "skills_without_description": 0,
        "passed": False,
        "fit_model": budget.FIT_MODEL,
    }


def test_skill_without_a_parseable_description_fails_a_gated_root(tmp_path, monkeypatch, capsys):
    """A broken frontmatter block must not make a gated listing look smaller."""
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING)])
    _write_skill(tmp_path / _ROOT_COPILOT, "nodesc", None)

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    assert "0 spare; 1 of 1 skills keep a full entry" in err
    assert "1 skill(s) have no parseable description (nodesc): the gate cannot measure" in err
    assert "How to fix:" not in err


def test_unparseable_description_and_overrun_are_both_reported(tmp_path, monkeypatch, capsys):
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING - 1)])
    _write_skill(tmp_path / _ROOT_COPILOT, "nodesc", None)

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    assert "over by 1; 0 of 1 skills keep a full entry" in err
    assert "1 skill(s) have no parseable description (nodesc)" in err
    assert "How to fix:" in err
    assert "Cut 1 listing chars from this tree" in err


def test_skill_without_a_parseable_description_passes_an_ungated_root(tmp_path, monkeypatch):
    path = _gated_repo(tmp_path, monkeypatch, [_host(_ALPHA_LISTING, gate_roots=[])])
    _write_skill(tmp_path / _ROOT_COPILOT, "nodesc", None)

    assert budget.main(["--budget-file", str(path)]) == budget.EXIT_OK


def test_ci_path_filter_covers_every_budget_module_and_test():
    """A change to the gate code alone must still run the CI budget step."""
    workflow = yaml.safe_load(
        (_REPO / ".github" / "workflows" / "skill-passive-compliance.yml").read_text(
            encoding="utf-8"
        )
    )
    steps = [step for job in workflow["jobs"].values() for step in job.get("steps", [])]
    filters = [s for s in steps if s.get("uses", "").startswith("dorny/paths-filter@")]
    patterns = [
        pattern
        for step in filters
        for pattern in yaml.safe_load(step["with"]["filters"]).get("validator", [])
    ]
    files = [
        *sorted((_REPO / "scripts").glob("skill_description_budget*.py")),
        *sorted((_REPO / "tests").glob("test_skill_description_budget*.py")),
    ]
    rels = [f.relative_to(_REPO).as_posix() for f in files]

    assert "scripts/skill_description_budget_host.py" in rels
    assert "tests/test_skill_description_budget_host.py" in rels
    # `PurePosixPath.match` keeps `*` inside one path segment, as the CI filter does.
    uncovered = [
        rel for rel in rels if not any(PurePosixPath(rel).match(pattern) for pattern in patterns)
    ]
    assert uncovered == []


def test_live_config_gates_only_the_copilot_root_at_the_inferred_budget():
    """Removing the binding removes the gate, so the live file is pinned here."""
    config = budget.load_budget_config(_LIVE_BUDGET_FILE)

    gating = {(h.host, h.chars, h.state, h.gate_roots) for h in config.host_budgets if h.gate_roots}
    assert gating == {("copilot-cli", 15000, "INFERRED", (_ROOT_COPILOT,))}
    ceiling = config.roots[_ROOT_COPILOT].max_listing_chars
    assert ceiling is not None and ceiling <= 15000


def test_live_copilot_root_keeps_every_full_entry_within_the_budget():
    config = budget.load_budget_config(_LIVE_BUDGET_FILE)
    report = budget.measure_corpus(_REPO / _ROOT_COPILOT)

    gate = host_listing.host_gate(_ROOT_COPILOT, report, config.host_budgets)
    assert gate is not None
    assert gate.passed, host_listing.gate_lines(gate)
    assert gate.fitted == report.count
    assert gate.unmeasured == 0
    assert host_listing.host_gate(_ROOT_SRC_CLAUDE, report, config.host_budgets) is None
    assert host_listing.host_gate(_ROOT_CLAUDE, report, config.host_budgets) is None
