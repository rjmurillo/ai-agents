"""model_watch grades a new model against a live Forge baseline (issue #8535)."""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
from typing import TYPE_CHECKING

import pytest

from scripts.forge.store import Forge
from tests.eval.model_watch_helpers import EVAL_DIR, REPO, mwr, mwrep

if TYPE_CHECKING:
    from pathlib import Path
    from types import ModuleType

AT = "2026-12-26"


@pytest.fixture
def fidelity(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(EVAL_DIR))
    return importlib.import_module("model_watch_fidelity")


def test_the_real_registry_grades_opus_56_against_opus_55(fidelity: ModuleType) -> None:
    registry = mwr.load_registry(mwr.DEFAULT_REGISTRY)
    line = fidelity.fidelity_line(registry, "claude-opus-5-6", AT)
    assert "differs from claude-opus-5-5@high (2026-12-12_2026-12-26)" in line
    assert "output_tokens_p50" in line


def test_a_model_with_no_profile_is_not_graded(fidelity: ModuleType) -> None:
    registry = mwr.load_registry(mwr.DEFAULT_REGISTRY)
    line = fidelity.fidelity_line(registry, "claude-opus-6", AT)
    assert line.endswith("the Forge has no profile of claude-opus-6@high yet")


@pytest.mark.parametrize("model", ["claude-opus-5-5", "claude-haiku-6"])
def test_the_baseline_itself_and_other_families_get_no_line(
    fidelity: ModuleType, model: str
) -> None:
    registry = mwr.load_registry(mwr.DEFAULT_REGISTRY)
    assert fidelity.fidelity_line(registry, model, AT) is None


def test_a_missing_baseline_is_reported_and_does_not_raise(
    fidelity: ModuleType, tmp_path: Path
) -> None:
    registry = mwr.load_registry(mwr.DEFAULT_REGISTRY)
    line = fidelity.fidelity_line(registry, "claude-opus-5-6", AT, Forge(tmp_path))
    assert line.startswith("unavailable: no baseline")


def test_a_profile_newer_than_the_pass_is_not_used(fidelity: ModuleType) -> None:
    registry = mwr.load_registry(mwr.DEFAULT_REGISTRY)
    line = fidelity.fidelity_line(registry, "claude-opus-5-6", "2026-12-20")
    assert "has no profile of claude-opus-5-6@high yet" in line


def test_equal_behavior_is_reported_as_equal(fidelity: ModuleType) -> None:
    rule = mwr.FidelityRule(re.compile("claude-opus-5-6"), "claude-opus-5-6", "high")
    registry = mwr.load_registry(mwr.DEFAULT_REGISTRY)._replace(fidelity=(rule,))
    store = Forge(fidelity.DEFAULT_STORE)
    assert "behaves like" in fidelity._compare(rule, "claude-opus-5-6", AT, store)
    assert fidelity.fidelity_line(registry, "claude-opus-5-6", AT) is None


def test_the_line_reaches_the_rendered_report() -> None:
    entry = {
        "provider": "anthropic",
        "model": "claude-opus-6",
        "name": "x",
        "release_date": "2026-12-26",
        "issue": "none",
        "corpora": [],
        "fidelity": "claude-opus-6@high behaves like it",
    }
    assert "Recorded behavior: claude-opus-6@high behaves like it" in mwrep.render_model(entry)
    del entry["fidelity"]
    assert "Recorded behavior" not in mwrep.render_model(entry)


def test_a_bad_rule_is_a_config_error() -> None:
    with pytest.raises(mwr.WatchError, match="does not compile"):
        mwr._parse_fidelity({"model_pattern": "(", "model": "m", "effort": "high"}, 0)
    with pytest.raises(mwr.WatchError, match="effort"):
        mwr._parse_fidelity({"model_pattern": "x", "model": "m"}, 0)


def test_the_check_runs_without_third_party_packages() -> None:
    # The workflow runs a bare interpreter. ``-S`` hides site-packages here.
    code = "import sys; sys.path.insert(0, sys.argv[1]); import model_watch_check"
    done = subprocess.run(
        [sys.executable, "-S", "-c", code, str(EVAL_DIR)],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
