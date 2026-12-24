"""Description cap ratchet (scripts/skill_description_budget_cap.py) through the budget gate."""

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


def _run(path: Path, *args: str) -> int:
    return budget.main(["--budget-file", str(path), *args])


# --- fingerprint ---------------------------------------------------------------


def test_fingerprint_is_stable_and_text_sensitive():
    assert cap_check.fingerprint("same text") == cap_check.fingerprint("same text")
    assert cap_check.fingerprint("same text") != cap_check.fingerprint("same text.")
    assert len(cap_check.fingerprint("x")) == 16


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
    assert cap_check.LOCAL_COMMAND in err
    assert "Never add to `description_cap.grandfathered`" in err


def test_grandfathered_description_passes_while_its_text_is_unchanged(
    tmp_path, monkeypatch, capsys
):
    old = _text(300)
    path = _repo(
        tmp_path,
        monkeypatch,
        {"alpha": old},
        grandfathered={"alpha": cap_check.fingerprint(old)},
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
        grandfathered={"alpha": cap_check.fingerprint(_text(300))},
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
        grandfathered={"alpha": cap_check.fingerprint(_text(300, "x"))},
    )

    assert _run(path) == budget.EXIT_OVER_BUDGET


def test_grandfathered_description_cut_to_the_cap_passes_with_a_note(tmp_path, monkeypatch, capsys):
    path = _repo(
        tmp_path,
        monkeypatch,
        {"alpha": _text(_CAP)},
        grandfathered={"alpha": cap_check.fingerprint(_text(300)), "gone": "0123456789abcdef"},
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
        grandfathered={"alpha": cap_check.fingerprint(a), "beta": cap_check.fingerprint(b)},
        ceiling=1,
    )

    assert _run(path) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    assert "2 over-cap description(s) is 1 above the ceiling of 1" in err
    assert "The ceiling only goes down." in err


def test_over_ceiling_with_no_named_description_says_what_to_cut(tmp_path, monkeypatch, capsys):
    """A grandfathered skill copied into a root raises that root's count, names nothing."""
    a = _text(300, "a")
    path = _repo(
        tmp_path,
        monkeypatch,
        {"alpha": a},
        grandfathered={"alpha": cap_check.fingerprint(a)},
        ceiling=0,
    )

    assert _run(path) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    assert "1 over-cap description(s) is 1 above the ceiling of 0" in err
    assert "Cut 1 of this root's other over-cap descriptions to 200 chars or fewer." in err
    assert "each named description" not in err
    assert "templates/skills/<name>.SKILL.md.tmpl" in err


def test_long_violation_list_is_cut_so_the_fix_stays_in_view(tmp_path, monkeypatch, capsys):
    skills = {f"skill-{i:02d}": _text(_CAP + 1) for i in range(13)}
    path = _repo(tmp_path, monkeypatch, skills)

    assert _run(path) == budget.EXIT_OVER_BUDGET
    lines = capsys.readouterr().err.splitlines()
    assert "  13 description(s) over the 200-char cap are new or edited:" in lines
    assert sum(line.startswith("    skill-") for line in lines) == 10
    assert "    and 3 more: add `--output-format json` for the full list" in lines
    assert any("1. Cut all 13 new or edited descriptions to 200 chars" in line for line in lines)
    assert any("raise a ceiling, or raise `max_chars`" in line for line in lines)
    assert len(lines) < 25

    assert _run(path, "--output-format", "json") == budget.EXIT_OVER_BUDGET
    (entry,) = json.loads(capsys.readouterr().out)
    assert len(entry["description_cap"]["violations"]) == 13


def test_named_violation_plus_a_ceiling_overrun_asks_for_both_cuts(tmp_path, monkeypatch, capsys):
    old = _text(300, "a")
    path = _repo(
        tmp_path,
        monkeypatch,
        {"alpha": old, "beta": _text(300, "b")},
        grandfathered={"alpha": cap_check.fingerprint(old)},
        ceiling=0,
    )

    assert _run(path) == budget.EXIT_OVER_BUDGET
    err = capsys.readouterr().err
    assert "beta: 300 chars, 100 over (new: not in the grandfather map)" in err
    assert "2 over-cap description(s) is 2 above the ceiling of 0" in err
    assert (
        "1. Cut each named description and 1 of this root's other over-cap descriptions "
        "to 200 chars or fewer."
    ) in err


def test_over_cap_count_equal_to_the_ceiling_passes(tmp_path, monkeypatch):
    a = _text(300, "a")
    path = _repo(
        tmp_path,
        monkeypatch,
        {"alpha": a},
        grandfathered={"alpha": cap_check.fingerprint(a)},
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
            "alpha": cap_check.fingerprint(_text(300)),
            "gone": "0123456789abcdef",
            "keep": cap_check.fingerprint(keep),
        },
        ceiling=3,
    )

    assert _run(path, "--tighten") == budget.EXIT_OK
    assert "removed 2 grandfather entr(ies)" in capsys.readouterr().out
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["description_cap"]["grandfathered"] == {"keep": cap_check.fingerprint(keep)}
    assert data["roots"][_ROOT_SRC_CLAUDE]["max_over_cap_descriptions"] == 1
    assert path.read_text(encoding="utf-8").endswith("}\n")
    assert _run(path) == budget.EXIT_OK
    assert "note:" not in capsys.readouterr().out


def test_tighten_never_raises_a_ceiling_or_adds_one(tmp_path, monkeypatch):
    keep = _text(300, "k")
    path = _repo(
        tmp_path, monkeypatch, {"keep": keep}, grandfathered={"keep": cap_check.fingerprint(keep)}
    )

    assert _run(path, "--tighten") == budget.EXIT_OK
    data = json.loads(path.read_text(encoding="utf-8"))
    assert "max_over_cap_descriptions" not in data["roots"][_ROOT_SRC_CLAUDE]
    assert data["description_cap"]["grandfathered"] == {"keep": cap_check.fingerprint(keep)}


def test_tighten_keeps_an_entry_that_only_one_root_still_needs(tmp_path, monkeypatch):
    both, local = _text(300, "b"), _text(300, "l")
    path = _repo(
        tmp_path,
        monkeypatch,
        {"both": both},
        grandfathered={
            "both": cap_check.fingerprint(both),
            "gone": "0123456789abcdef",
            "local": cap_check.fingerprint(local),
        },
        ceiling=5,
        roots=(_ROOT_CLAUDE, _ROOT_SRC_CLAUDE),
    )
    _write_skill(tmp_path / _ROOT_CLAUDE, "local", local)

    assert _run(path, "--tighten") == budget.EXIT_OK
    data = json.loads(path.read_text(encoding="utf-8"))
    assert sorted(data["description_cap"]["grandfathered"]) == ["both", "local"]
    assert data["roots"][_ROOT_CLAUDE]["max_over_cap_descriptions"] == 2
    assert data["roots"][_ROOT_SRC_CLAUDE]["max_over_cap_descriptions"] == 1
    assert _run(path) == budget.EXIT_OK


def test_tighten_accepts_a_cap_with_no_grandfather_map(tmp_path, monkeypatch):
    path = _repo(tmp_path, monkeypatch, {"alpha": _text(10)}, ceiling=4)
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["description_cap"]["grandfathered"]
    path.write_text(json.dumps(data), encoding="utf-8")

    assert _run(path, "--tighten") == budget.EXIT_OK
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["roots"][_ROOT_SRC_CLAUDE]["max_over_cap_descriptions"] == 0
    assert "grandfathered" not in after["description_cap"]


def test_tighten_refuses_a_tree_that_fails_the_cap(tmp_path, monkeypatch, capsys):
    path = _repo(tmp_path, monkeypatch, {"alpha": _text(_CAP + 1)})
    before = path.read_text(encoding="utf-8")

    assert _run(path, "--tighten") == budget.EXIT_OVER_BUDGET
    assert "--tighten needs every root to pass" in capsys.readouterr().err
    assert path.read_text(encoding="utf-8") == before


def test_tighten_refuses_a_tree_that_fails_another_budget(tmp_path, monkeypatch, capsys):
    """The cap passes here; the aggregate char ceiling does not."""
    path = _repo(tmp_path, monkeypatch, {"alpha": _text(50)}, ceiling=3)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["roots"][_ROOT_SRC_CLAUDE]["max_total_chars"] = 10
    path.write_text(json.dumps(data), encoding="utf-8")
    before = path.read_text(encoding="utf-8")

    assert _run(path, "--tighten") == budget.EXIT_OVER_BUDGET
    assert "--tighten needs every root to pass" in capsys.readouterr().err
    assert path.read_text(encoding="utf-8") == before


def test_tighten_refuses_a_checkout_where_a_skill_link_is_a_plain_file(
    tmp_path, monkeypatch, capsys
):
    """With core.symlinks off a linked skill is a plain file, so the root measures short."""
    keep = _text(300, "k")
    path = _repo(
        tmp_path,
        monkeypatch,
        {"keep": keep},
        grandfathered={"keep": cap_check.fingerprint(keep)},
        ceiling=5,
    )
    (tmp_path / _ROOT_SRC_CLAUDE / "linked").write_text("../../elsewhere/linked", encoding="utf-8")
    before = path.read_text(encoding="utf-8")

    assert _run(path, "--tighten") == budget.EXIT_CONFIG
    err = capsys.readouterr().err
    assert "--tighten needs skill links checked out" in err and "linked" in err
    assert path.read_text(encoding="utf-8") == before
    assert _run(path) == budget.EXIT_OK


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


# The ratchet's starting point, measured 2026-11-29. These bounds only move down:
# lower them when `--tighten` lowers the budget file. Raising one, or the cap,
# lets descriptions grow back, so that edit needs the owner's approval. The owner
# approved one over-cap text, for `pr`, on 2026-12-24; each root ships that skill.
_MAX_GRANDFATHERED = 1
_MAX_OVER_CAP = {_ROOT_CLAUDE: 1, _ROOT_SRC_CLAUDE: 1, _ROOT_COPILOT: 1}


def test_live_ratchet_has_not_grown():
    config = budget.load_budget_config(_LIVE_BUDGET)

    assert config.description_cap is not None
    assert config.description_cap.max_chars == _CAP
    assert len(config.description_cap.grandfathered) <= _MAX_GRANDFATHERED
    assert set(config.roots) == set(_MAX_OVER_CAP)
    for root, limits in config.roots.items():
        assert limits.max_over_cap_descriptions is not None, root
        assert limits.max_over_cap_descriptions <= _MAX_OVER_CAP[root], root


def test_live_tree_passes_the_cap():
    """A spent entry (skill deleted, or cut to the cap) is a note, not a failure, so a
    PR that removes or shortens a skill does not have to edit the budget file."""
    config = budget.load_budget_config(_LIVE_BUDGET)
    assert config.description_cap is not None
    results = [
        cap_check.check_description_cap(
            budget.measure_corpus(_REPO / root).skills,
            config.description_cap,
            limits.max_over_cap_descriptions,
        )
        for root, limits in config.roots.items()
    ]

    assert all(result.passed for result in results)


def test_live_budget_excepts_only_the_approved_pr_text() -> None:
    """The owner approved one over-cap text on 2026-12-24; another skill or text must fail."""
    cap = cap_check.parse_description_cap(
        json.loads(_LIVE_BUDGET.read_text(encoding="utf-8"))["description_cap"]
    )
    template = (_REPO / "templates/skills/pr.SKILL.md.tmpl").read_text(encoding="utf-8")
    line = next(row for row in template.splitlines() if row.startswith("description: "))
    description = json.loads(line.removeprefix("description: "))

    assert cap.max_chars == _CAP
    assert cap.grandfathered == {"pr": "19bc18ece7b7775d"}
    assert cap_check.fingerprint(description) == cap.grandfathered["pr"]
