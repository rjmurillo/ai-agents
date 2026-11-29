"""Claude Code listing fit (scripts/skill_description_budget_claude.py) through the budget gate."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import skill_description_budget as budget  # noqa: E402

from scripts import skill_description_budget_cap as cap_check  # noqa: E402
from scripts import skill_description_budget_claude as claude_listing  # noqa: E402
from tests.test_skill_description_budget import _ROOT_COPILOT, _ROOT_SRC_CLAUDE  # noqa: E402
from tests.test_skill_description_budget_cap import _LIVE_BUDGET, _repo, _run, _text  # noqa: E402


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
    assert f"Check before you push: `{cap_check.LOCAL_COMMAND}`" in err
    assert "Never change `enforce`, `margin_chars`" in err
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

    fit = claude_listing.claude_code_fit(skills, listing)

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

    fit = claude_listing.claude_code_fit(list(reversed(skills)), listing)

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
    # Loosening knobs. Lowering the margin or raising the cap needs a new measured reading.
    assert listing.margin_chars >= 3000
    assert listing.listing_cap_chars <= 30000
