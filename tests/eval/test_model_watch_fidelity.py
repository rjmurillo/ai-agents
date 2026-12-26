"""model_watch grades a new model against a live Forge baseline (issue #8535)."""

from __future__ import annotations

import ast
import importlib
import json
import sys
from typing import TYPE_CHECKING

import pytest

from scripts.forge.store import Forge
from tests.eval.model_watch_helpers import (
    EVAL_DIR,
    REPO,
    StubRun,
    catalog,
    mwr,
    mwrep,
    read_markdown,
    read_report,
    registry_dict,
    run_main,
    write_baseline,
)
from tests.forge.forge_helpers import NEXT, OLD_PICK, PICK, WEEK, Work, profile
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path
    from types import ModuleType

    from model_watch_registry import Registry

AT = "2026-12-26"
RULE = {"model_pattern": r"^claude-opus-\d+-\d+$", "model": "claude-opus-5-5", "effort": "high"}


@pytest.fixture
def fidelity(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(EVAL_DIR))
    return importlib.import_module("model_watch_fidelity")


@pytest.fixture
def registry() -> Registry:
    return mwr.load_registry(mwr.DEFAULT_REGISTRY)


def test_the_real_registry_grades_opus_56_against_opus_55(
    fidelity: ModuleType, registry: Registry
) -> None:
    line = fidelity.fidelity_line(registry, "claude-opus-5-6", AT)
    expect("differs from claude-opus-5-5@high (2026-12-12_2026-12-26)" in line, line)
    expect("output_tokens_p50" in line, line)


def test_a_model_with_no_profile_is_not_graded(fidelity: ModuleType, registry: Registry) -> None:
    line = fidelity.fidelity_line(registry, "claude-opus-6", AT)
    expect("the Forge has no profile of claude-opus-6@high yet" in line, line)
    expect(line.endswith("run model_watch.py check --model claude-opus-6"), line)


@pytest.mark.parametrize("model", ["claude-opus-5-5", "claude-haiku-6"])
def test_the_baseline_itself_and_other_families_get_no_line(
    fidelity: ModuleType, registry: Registry, model: str
) -> None:
    expect_equal(fidelity.fidelity_line(registry, model, AT), None)


def test_a_dated_rule_keeps_its_baseline_when_use_falls(
    fidelity: ModuleType, tmp_path: Path
) -> None:
    store = Forge(tmp_path / "store")
    store.add([profile(OLD_PICK)])
    store.add([profile(OLD_PICK, NEXT, sessions=3), profile(PICK, NEXT)])
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(registry_dict(fidelity=[RULE | {"at": WEEK.end}])), encoding="utf-8")
    line = fidelity.fidelity_line(mwr.load_registry(path), PICK.name, NEXT.end, store)
    expect(line.endswith(f"inside the limits of claude-opus-5-5@high ({WEEK.version})"), line)


def test_a_rule_with_a_bad_date_is_reported(fidelity: ModuleType, tmp_path: Path) -> None:
    # As text this month sorts after each date of the year, so it would pin nothing.
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(registry_dict(fidelity=[RULE | {"at": "2026-13-01"}])), "utf-8")
    line = fidelity.fidelity_line(mwr.load_registry(path), PICK.name, AT)
    expect(line.startswith("unavailable: not a YYYY-MM-DD date"), line)


def test_a_missing_baseline_is_reported_and_does_not_raise(
    fidelity: ModuleType, registry: Registry, tmp_path: Path
) -> None:
    line = fidelity.fidelity_line(registry, "claude-opus-5-6", AT, Forge(tmp_path))
    expect(line.startswith("unavailable: no baseline"), line)


def test_a_profile_newer_than_the_pass_is_not_used(
    fidelity: ModuleType, registry: Registry
) -> None:
    # The rule names a later date, and the pass still reads nothing after its own.
    line = fidelity.fidelity_line(registry, "claude-opus-5-6", "2026-12-20")
    expect("claude-opus-5-5@high (2026-11-28_2026-12-12)" in line, line)
    expect("has no profile of claude-opus-5-6@high yet" in line, line)


def test_the_newest_candidate_is_graded(
    fidelity: ModuleType, registry: Registry, tmp_path: Path
) -> None:
    store = Forge(tmp_path)
    store.add([profile(OLD_PICK), profile(PICK, work=Work(output=300))])
    store.add([profile(PICK, NEXT)])
    old = fidelity.fidelity_line(registry, PICK.name, WEEK.end, store)
    new = fidelity.fidelity_line(registry, PICK.name, NEXT.end, store)
    expect("output_tokens_p50 100.0 -> 300.0" in old, old)
    expect(f"({NEXT.version}) stays inside the limits of claude-opus-5-5@high" in new, new)


def test_a_thin_candidate_is_not_reported_as_a_difference(
    fidelity: ModuleType, registry: Registry, tmp_path: Path
) -> None:
    store = Forge(tmp_path)
    store.add([profile(OLD_PICK), profile(PICK, sessions=3)])
    line = fidelity.fidelity_line(registry, PICK.name, AT, store)
    thin = f"claude-opus-5-6@high {WEEK.version} is not gradeable: sessions"
    expect_equal(line, f"not graded: {thin}")


def test_a_changed_tool_mix_is_reported_as_one_distance(
    fidelity: ModuleType, registry: Registry, tmp_path: Path
) -> None:
    store = Forge(tmp_path)
    store.add([profile(OLD_PICK), profile(PICK, work=Work(tool="Read"))])
    line = fidelity.fidelity_line(registry, PICK.name, AT, store)
    expect("tool_share 1.0 (limit: distance <= 0.25)" in line, line)


def test_a_rule_must_match_the_whole_model_id(fidelity: ModuleType, tmp_path: Path) -> None:
    path = tmp_path / "registry.json"
    rule = RULE | {"model_pattern": "claude-opus-5"}
    path.write_text(json.dumps(registry_dict(fidelity=[rule])), encoding="utf-8")
    line = fidelity.fidelity_line(mwr.load_registry(path), "claude-opus-5-6", AT)
    expect_equal(line, None)


def test_a_pass_writes_the_line_into_both_reports(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    models = catalog(**{"claude-opus-5-6": "2026-12-21"})
    registry = registry_dict(fidelity=[RULE])
    expect_equal(run_main(tmp_path, registry, models, "--live", run=StubRun()), 0)
    line = read_report(tmp_path)["new_models"][0]["fidelity"]
    expect("claude-opus-5-5@high" in line, line)
    expect(f"Recorded behavior: `{line}`" in read_markdown(tmp_path), "not in the Markdown")


def test_a_model_without_a_line_renders_none() -> None:
    entry = {
        "provider": "anthropic",
        "model": "claude-opus-6",
        "name": "x",
        "release_date": AT,
        "issue": "none",
        "corpora": [],
    }
    expect("Recorded behavior" not in mwrep.render_model(entry), "an empty line was rendered")


@pytest.mark.parametrize("change", [{"model_pattern": "("}, {"effort": 7}, {"model": None}])
def test_a_bad_rule_is_reported_and_does_not_raise(
    fidelity: ModuleType, registry: Registry, change: dict[str, str | int | None]
) -> None:
    bad = registry._replace(raw={"fidelity": [RULE | change]})
    line = fidelity.fidelity_line(bad, "claude-opus-5-6", AT)
    expect(line.startswith("unavailable: the registry's fidelity list is unreadable"), line)


def test_a_registry_without_rules_gives_no_line(fidelity: ModuleType, registry: Registry) -> None:
    line = fidelity.fidelity_line(registry._replace(raw={}), "claude-opus-5-6", AT)
    expect_equal(line, None)


def test_the_check_needs_no_third_party_package() -> None:
    # The workflow runs a bare interpreter, so each module that the line reaches
    # may import the standard library and this repository only.
    todo, seen = ["scripts/eval/model_watch_fidelity.py"], set[str]()
    while todo:
        name = todo.pop()
        seen |= {name}
        for node in ast.walk(ast.parse((REPO / name).read_text(encoding="utf-8"))):
            if not isinstance(node, ast.ImportFrom | ast.Import):
                continue
            module = getattr(node, "module", None) or node.names[0].name
            places = [module.replace(".", "/"), f"scripts/eval/{module}"]
            local = [f"{place}.py" for place in places if (REPO / f"{place}.py").is_file()]
            expect(
                bool(local) or module.partition(".")[0] in sys.stdlib_module_names,
                f"{name} imports {module}",
            )
            todo += [path for path in local if path not in seen]
    expect("scripts/forge/measure.py" in seen, "the walk did not reach the Forge")
