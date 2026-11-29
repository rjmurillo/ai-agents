"""Description cap and Claude Code listing fit for scripts/skill_description_budget.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import skill_description_budget as budget  # noqa: E402

from scripts import skill_description_budget_guard as guard  # noqa: E402
from tests.test_skill_description_budget import (  # noqa: E402
    _REPO,
    _ROOT_CLAUDE,
    _ROOT_COPILOT,
    _ROOT_SRC_CLAUDE,
    _write_skill,
)

_CAP = 200
_LIVE_BUDGET = _REPO / "scripts" / "skill_description_budget.json"


def _text(chars: int, fill: str = "x") -> str:
    return fill * chars


def _repo(
    tmp_path: Path,
    monkeypatch,
    skills: dict[str, str],
    *,
    grandfathered: dict[str, str] | None = None,
    ceiling: int | None = None,
    listing: dict | None = None,
    roots: tuple[str, ...] = (_ROOT_SRC_CLAUDE,),
) -> Path:
    """Fake repo: the same skills in every root, a 200-char cap, and a roomy total budget."""
    monkeypatch.setattr(budget, "_REPO_ROOT", tmp_path)
    for root in roots:
        for name, description in skills.items():
            _write_skill(tmp_path / root, name, description)
    limits: dict = {"max_total_chars": 100_000}
    if ceiling is not None:
        limits["max_over_cap_descriptions"] = ceiling
    data: dict = {
        "roots": {root: dict(limits) for root in roots},
        "description_cap": {"max_chars": _CAP, "grandfathered": grandfathered or {}},
    }
    if listing is not None:
        data["claude_code_listing"] = listing
    path = tmp_path / "budget.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _listing(**overrides) -> dict:
    """A Claude Code listing entry whose plugin budget is 100 chars, no margin."""
    entry = {
        "root": _ROOT_SRC_CLAUDE,
        "version": "9.9.9",
        "state": "MEASURED",
        "source": "test reading",
        "date": "2026-11-29",
        "listing_cap_chars": 150,
        "other_listing_chars": 50,
        "entry_overhead_chars": 21,
        "margin_chars": 0,
        "enforce": True,
    }
    entry.update(overrides)
    return entry


def _run(path: Path, *args: str) -> int:
    return budget.main(["--budget-file", str(path), *args])


# --- fingerprint ---------------------------------------------------------------


def test_fingerprint_is_stable_and_text_sensitive():
    assert guard.fingerprint("same text") == guard.fingerprint("same text")
    assert guard.fingerprint("same text") != guard.fingerprint("same text.")
    assert len(guard.fingerprint("x")) == 16


# --- description cap -----------------------------------------------------------


def test_new_description_exactly_at_the_cap_passes(tmp_path, monkeypatch, capsys):
    path = _repo(tmp_path, monkeypatch, {"alpha": _text(_CAP)})

    assert _run(path) == budget.EXIT_OK
    assert "description cap 200: 0 over cap" in capsys.readouterr().out


def test_new_description_one_over_the_cap_fails_and_says_how_to_fix(tmp_path, monkeypatch, capsys):
    path = _repo(tmp_path, monkeypatch, {"alpha": _text(_CAP + 1), "beta": _text(10)})

    assert _run(path) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    assert "1 description(s) over the 200-char cap are new or edited" in err
    assert "alpha: 201 chars, 1 over (new: not in the grandfather map)" in err
    assert "beta:" not in err
    assert "How to fix:" in err
    assert "templates/skills/<name>.SKILL.md.tmpl" in err
    assert "uv run python build/scripts/build_all.py" in err
    assert guard.LOCAL_COMMAND in err
    assert "Never add to `description_cap.grandfathered`" in err


def test_grandfathered_description_passes_while_its_text_is_unchanged(
    tmp_path, monkeypatch, capsys
):
    old = _text(300)
    path = _repo(
        tmp_path,
        monkeypatch,
        {"alpha": old},
        grandfathered={"alpha": guard.fingerprint(old)},
        ceiling=1,
    )

    assert _run(path) == budget.EXIT_OK
    out = capsys.readouterr().out
    assert "description cap 200: 1 over cap (grandfathered), ceiling 1" in out
    assert "note:" not in out


def test_edited_grandfathered_description_still_over_the_cap_fails(tmp_path, monkeypatch, capsys):
    path = _repo(
        tmp_path,
        monkeypatch,
        {"alpha": _text(250, "y")},
        grandfathered={"alpha": guard.fingerprint(_text(300))},
        ceiling=1,
    )

    assert _run(path) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    assert (
        "alpha: 250 chars, 50 over (edited: the text differs from the grandfathered description)"
        in err
    )


def test_same_length_edit_of_a_grandfathered_description_fails(tmp_path, monkeypatch):
    """Identity is the text, not the length: a reworded over-cap description is an edit."""
    path = _repo(
        tmp_path,
        monkeypatch,
        {"alpha": _text(300, "y")},
        grandfathered={"alpha": guard.fingerprint(_text(300, "x"))},
    )

    assert _run(path) == budget.EXIT_OVER_BUDGET


def test_grandfathered_description_cut_to_the_cap_passes_with_a_note(tmp_path, monkeypatch, capsys):
    path = _repo(
        tmp_path,
        monkeypatch,
        {"alpha": _text(_CAP)},
        grandfathered={"alpha": guard.fingerprint(_text(300)), "gone": "0123456789abcdef"},
        ceiling=2,
    )

    assert _run(path) == budget.EXIT_OK
    out = capsys.readouterr().out
    assert "note: 2 grandfather entr(ies) no longer needed" in out
    assert "alpha, gone" in out
    assert "--tighten" in out


def test_over_cap_count_above_the_ceiling_fails(tmp_path, monkeypatch, capsys):
    a, b = _text(300, "a"), _text(300, "b")
    path = _repo(
        tmp_path,
        monkeypatch,
        {"alpha": a, "beta": b},
        grandfathered={"alpha": guard.fingerprint(a), "beta": guard.fingerprint(b)},
        ceiling=1,
    )

    assert _run(path) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    assert "2 over-cap description(s) is 1 above the ceiling of 1" in err
    assert "The ceiling only goes down." in err


def test_over_cap_count_equal_to_the_ceiling_passes(tmp_path, monkeypatch):
    a = _text(300, "a")
    path = _repo(
        tmp_path,
        monkeypatch,
        {"alpha": a},
        grandfathered={"alpha": guard.fingerprint(a)},
        ceiling=1,
    )

    assert _run(path) == budget.EXIT_OK


def test_cap_violation_fails_every_root_that_holds_the_skill(tmp_path, monkeypatch, capsys):
    path = _repo(
        tmp_path,
        monkeypatch,
        {"alpha": _text(_CAP + 5)},
        roots=(_ROOT_CLAUDE, _ROOT_SRC_CLAUDE, _ROOT_COPILOT),
    )

    assert _run(path) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    for root in (_ROOT_CLAUDE, _ROOT_SRC_CLAUDE, _ROOT_COPILOT):
        assert f"[OVER BUDGET] {root}" in err


def test_cap_json_output_names_each_violation(tmp_path, monkeypatch, capsys):
    path = _repo(tmp_path, monkeypatch, {"alpha": _text(_CAP + 3)}, ceiling=5)

    code = _run(path, "--output-format", "json")
    (entry,) = json.loads(capsys.readouterr().out)
    assert code == budget.EXIT_OVER_BUDGET
    assert entry["description_cap"] == {
        "max_chars": 200,
        "over_cap": 1,
        "max_over_cap_descriptions": 5,
        "within_cap": False,
        "violations": [{"name": "alpha", "chars": 203, "over_by": 3, "reason": "new"}],
    }


def test_budget_file_without_a_cap_reports_no_cap_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(budget, "_REPO_ROOT", tmp_path)
    _write_skill(tmp_path / _ROOT_SRC_CLAUDE, "alpha", _text(_CAP + 50))
    path = tmp_path / "budget.json"
    path.write_text(
        json.dumps({"roots": {_ROOT_SRC_CLAUDE: {"max_total_chars": 1000}}}), encoding="utf-8"
    )

    assert _run(path) == budget.EXIT_OK
    assert "description cap" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "cap",
    [
        [],
        {},
        {"max_chars": 0},
        {"max_chars": True},
        {"max_chars": 200, "grandfathered": []},
        {"max_chars": 200, "grandfathered": {"alpha": 7}},
        {"max_chars": 200, "grandfathered": {"alpha": " "}},
    ],
)
def test_bad_description_cap_shape_is_config_error(tmp_path, monkeypatch, capsys, cap):
    path = _repo(tmp_path, monkeypatch, {"alpha": _text(10)})
    data = json.loads(path.read_text(encoding="utf-8"))
    data["description_cap"] = cap
    path.write_text(json.dumps(data), encoding="utf-8")

    assert _run(path) == budget.EXIT_CONFIG
    assert "description_cap" in capsys.readouterr().err


@pytest.mark.parametrize("ceiling", [-1, True, "3", 1.5])
def test_bad_over_cap_ceiling_is_config_error(tmp_path, monkeypatch, capsys, ceiling):
    path = _repo(tmp_path, monkeypatch, {"alpha": _text(10)})
    data = json.loads(path.read_text(encoding="utf-8"))
    data["roots"][_ROOT_SRC_CLAUDE]["max_over_cap_descriptions"] = ceiling
    path.write_text(json.dumps(data), encoding="utf-8")

    assert _run(path) == budget.EXIT_CONFIG
    assert "max_over_cap_descriptions" in capsys.readouterr().err


# --- --tighten ----------------------------------------------------------------


def test_tighten_drops_spent_entries_and_lowers_the_ceiling(tmp_path, monkeypatch, capsys):
    keep = _text(300, "k")
    path = _repo(
        tmp_path,
        monkeypatch,
        {"alpha": _text(_CAP), "keep": keep},
        grandfathered={
            "alpha": guard.fingerprint(_text(300)),
            "gone": "0123456789abcdef",
            "keep": guard.fingerprint(keep),
        },
        ceiling=3,
    )

    assert _run(path, "--tighten") == budget.EXIT_OK
    assert "removed 2 grandfather entr(ies)" in capsys.readouterr().out
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["description_cap"]["grandfathered"] == {"keep": guard.fingerprint(keep)}
    assert data["roots"][_ROOT_SRC_CLAUDE]["max_over_cap_descriptions"] == 1
    assert path.read_text(encoding="utf-8").endswith("}\n")
    assert _run(path) == budget.EXIT_OK
    assert "note:" not in capsys.readouterr().out


def test_tighten_never_raises_a_ceiling_or_adds_one(tmp_path, monkeypatch):
    keep = _text(300, "k")
    path = _repo(
        tmp_path, monkeypatch, {"keep": keep}, grandfathered={"keep": guard.fingerprint(keep)}
    )

    assert _run(path, "--tighten") == budget.EXIT_OK
    data = json.loads(path.read_text(encoding="utf-8"))
    assert "max_over_cap_descriptions" not in data["roots"][_ROOT_SRC_CLAUDE]
    assert data["description_cap"]["grandfathered"] == {"keep": guard.fingerprint(keep)}


def test_tighten_refuses_a_tree_that_fails_the_cap(tmp_path, monkeypatch, capsys):
    path = _repo(tmp_path, monkeypatch, {"alpha": _text(_CAP + 1)})
    before = path.read_text(encoding="utf-8")

    assert _run(path, "--tighten") == budget.EXIT_OVER_BUDGET
    assert "needs every root to pass the description cap" in capsys.readouterr().err
    assert path.read_text(encoding="utf-8") == before


def test_tighten_needs_a_budget_file_with_a_cap(tmp_path, monkeypatch, capsys):
    assert budget.main(["--root", str(tmp_path), "--tighten"]) == budget.EXIT_CONFIG
    assert "--tighten needs --budget-file" in capsys.readouterr().err

    monkeypatch.setattr(budget, "_REPO_ROOT", tmp_path)
    _write_skill(tmp_path / _ROOT_SRC_CLAUDE, "alpha", _text(10))
    path = tmp_path / "budget.json"
    path.write_text(
        json.dumps({"roots": {_ROOT_SRC_CLAUDE: {"max_total_chars": 1000}}}), encoding="utf-8"
    )
    assert _run(path, "--tighten") == budget.EXIT_CONFIG
    assert "needs a 'description_cap'" in capsys.readouterr().err


# --- Claude Code listing -------------------------------------------------------

# One entry costs 21 + len(name) + len(description). Two skills named "aa" and
# "bb" with 27-char descriptions cost 2 * (21 + 2 + 27) = 100: exactly the budget.


def test_listing_exactly_at_the_budget_passes(tmp_path, monkeypatch, capsys):
    path = _repo(tmp_path, monkeypatch, {"aa": _text(27), "bb": _text(27)}, listing=_listing())

    assert _run(path) == budget.EXIT_OK
    out = capsys.readouterr().out
    assert "claude-code 9.9.9 [MEASURED 2026-11-29, gate]" in out
    assert "listing needs 100 chars, budget 100 (cap 150 - other entries 50 - margin 0)" in out
    assert "all 2 descriptions fit, 0 chars spare" in out


def test_listing_one_char_over_fails_and_names_the_dropped_skill(tmp_path, monkeypatch, capsys):
    path = _repo(tmp_path, monkeypatch, {"aa": _text(27), "bb": _text(28)}, listing=_listing())

    assert _run(path) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    assert f"[OVER BUDGET] {_ROOT_SRC_CLAUDE}" in err
    assert "over budget by 1 chars" in err
    assert "1 of 2 descriptions delivered; 1 dropped to a bare name" in err
    assert "\n    bb\n" in err
    assert "How to fix:" in err
    assert "1. Cut 1 chars of description text from this tree. Largest: bb (28), aa (27)." in err
    assert "templates/skills/<name>.SKILL.md.tmpl" in err
    assert "uv run python build/scripts/build_all.py" in err
    assert f"Check before you push: `{guard.LOCAL_COMMAND}`" in err
    assert "evals/skill-description-routing" in err


def test_listing_inside_the_margin_fails_without_a_dropped_name(tmp_path, monkeypatch, capsys):
    """Everything still fits under the measured cap, but the margin is spent: still a failure."""
    path = _repo(
        tmp_path,
        monkeypatch,
        {"aa": _text(27), "bb": _text(27)},
        listing=_listing(margin_chars=10),
    )

    assert _run(path) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    assert "budget 90 (cap 150 - other entries 50 - margin 10)" in err
    assert "over budget by 10 chars" in err
    assert "all 2 descriptions still fit under the measured cap" in err
    assert "10-char margin for other plugins and built-in growth is spent" in err


def test_listing_report_only_never_fails(tmp_path, monkeypatch, capsys):
    path = _repo(
        tmp_path,
        monkeypatch,
        {"aa": _text(27), "bb": _text(60)},
        listing=_listing(enforce=False),
    )

    assert _run(path) == budget.EXIT_OK
    out = capsys.readouterr().out
    assert "[MEASURED 2026-11-29, report only]" in out
    assert "over budget by 33 chars; 1 of 2 descriptions delivered, 1 dropped" in out
    assert "from bb on" in out
    assert "How to fix:" not in out


def test_listing_charges_every_name_before_any_description(tmp_path, monkeypatch):
    """A running sum of full entries would deliver two descriptions here. Claude Code
    keeps all three names first, which leaves room for none."""
    skills = [budget.SkillDescription(name=n, chars=10) for n in ("a", "b", "c")]
    listing = budget.load_budget_config(
        _repo(tmp_path, monkeypatch, {"a": _text(10)}, listing=_listing(listing_cap_chars=120))
    ).claude_code_listing
    assert listing is not None and listing.plugin_chars_at_cap == 70

    fit = guard.claude_code_fit(skills, listing)

    assert fit.needed_chars == 3 * (21 + 1 + 10)
    assert fit.delivered == 0
    assert fit.dropped == ("a", "b", "c")


def test_listing_fill_stops_at_the_first_miss_in_name_order(tmp_path, monkeypatch):
    skills = [
        budget.SkillDescription(name="a", chars=10),
        budget.SkillDescription(name="b", chars=40),
        budget.SkillDescription(name="c", chars=1),
    ]
    listing = budget.load_budget_config(
        _repo(tmp_path, monkeypatch, {"a": _text(10)}, listing=_listing(listing_cap_chars=125))
    ).claude_code_listing
    assert listing is not None

    fit = guard.claude_code_fit(list(reversed(skills)), listing)

    assert fit.dropped == ("b", "c")
    assert fit.delivered == 1


def test_listing_applies_only_to_its_root(tmp_path, monkeypatch, capsys):
    path = _repo(
        tmp_path,
        monkeypatch,
        {"aa": _text(27), "bb": _text(60)},
        listing=_listing(),
        roots=(_ROOT_SRC_CLAUDE, _ROOT_COPILOT),
    )

    code = _run(path, "--output-format", "json")
    by_root = {entry["root"]: entry for entry in json.loads(capsys.readouterr().out)}
    assert code == budget.EXIT_OVER_BUDGET
    assert "claude_code_listing" not in by_root[_ROOT_COPILOT]
    fit = by_root[_ROOT_SRC_CLAUDE]["claude_code_listing"]
    assert fit["within_budget"] is False
    assert fit["over_chars"] == 33
    assert fit["budget_chars"] == 100
    assert fit["needed_chars"] == 133
    assert fit["delivered"] == 1
    assert fit["dropped"] == ["bb"]
    assert fit["version"] == "9.9.9"
    assert fit["enforce"] is True


@pytest.mark.parametrize(
    "overrides",
    [
        {"root": "no/such/root"},
        {"root": ""},
        {"version": ""},
        {"state": 5},
        {"source": " "},
        {"date": "29 Nov 2026"},
        {"date": "2026-13-01"},
        {"listing_cap_chars": 0},
        {"other_listing_chars": "50"},
        {"entry_overhead_chars": True},
        {"margin_chars": -1},
        {"enforce": "yes"},
        {"margin_chars": 100},
        {"other_listing_chars": 150},
    ],
)
def test_bad_claude_code_listing_is_config_error(tmp_path, monkeypatch, capsys, overrides):
    path = _repo(tmp_path, monkeypatch, {"aa": _text(10)}, listing=_listing(**overrides))

    assert _run(path) == budget.EXIT_CONFIG
    assert "claude_code_listing" in capsys.readouterr().err


def test_claude_code_listing_must_be_an_object(tmp_path, monkeypatch, capsys):
    path = _repo(tmp_path, monkeypatch, {"aa": _text(10)})
    data = json.loads(path.read_text(encoding="utf-8"))
    data["claude_code_listing"] = ["not", "an", "object"]
    path.write_text(json.dumps(data), encoding="utf-8")

    assert _run(path) == budget.EXIT_CONFIG
    assert "claude_code_listing must be an object" in capsys.readouterr().err


@pytest.mark.parametrize("missing", sorted(_listing()))
def test_claude_code_listing_needs_every_key(tmp_path, monkeypatch, capsys, missing):
    entry = _listing()
    del entry[missing]
    path = _repo(tmp_path, monkeypatch, {"aa": _text(10)}, listing=entry)

    assert _run(path) == budget.EXIT_CONFIG
    assert missing in capsys.readouterr().err


# --- the checked-in budget file ------------------------------------------------


def test_live_budget_file_records_the_cap_and_the_claude_code_budget():
    config = budget.load_budget_config(_LIVE_BUDGET)

    assert config.description_cap is not None
    assert config.description_cap.max_chars == 200
    assert all(b.max_over_cap_descriptions is not None for b in config.roots.values())
    listing = config.claude_code_listing
    assert listing is not None
    assert listing.root == _ROOT_SRC_CLAUDE
    assert listing.state == "MEASURED"
    assert listing.version and listing.date and listing.source
    assert listing.entry_overhead_chars == 21
    assert 0 < listing.margin_chars < listing.plugin_chars_at_cap


def test_live_tree_passes_the_cap_with_only_known_grandfather_entries():
    """A spent entry (skill deleted, or cut to the cap) is a note, not a failure, so a
    PR that removes or shortens a skill does not have to edit the budget file."""
    config = budget.load_budget_config(_LIVE_BUDGET)
    assert config.description_cap is not None
    results = [
        guard.check_description_cap(
            budget.measure_corpus(_REPO / root).skills,
            config.description_cap,
            limits.max_over_cap_descriptions,
        )
        for root, limits in config.roots.items()
    ]

    assert all(result.passed for result in results)
    in_use = set().union(*(result.grandfathered_in_use for result in results))
    assert in_use <= set(config.description_cap.grandfathered)
