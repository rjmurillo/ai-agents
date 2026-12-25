"""Structure checks for the minimal-implementation ladder eval scenarios.

Issue #5397 requires evals that separate legitimate minimalism from negligent
omission. These checks do not call a model and never gate on LLM judgment.
They read the converted case tree `evals/agents/code-reviewer/`, pass the rows
through the eval runner's own validator, and assert the three cases exist with
distinct expected verdicts, so the control cannot be deleted or collapsed into
a reject-only set unnoticed.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

from tests.agent_cases import load_agent_cases

_REPO_ROOT = Path(__file__).resolve().parents[2]
_RUNNER = _REPO_ROOT / "scripts" / "eval" / "eval-prompt-change.py"
_AGENT = "code-reviewer"

_REUSE, _OMISSION, _CONTROL = "CR18", "CR19", "CR20"


def _load_runner() -> ModuleType:
    # The runner imports sibling modules (for example `_anthropic_api`) by flat
    # name, so the eval directory is on sys.path only while the import runs.
    saved = list(sys.path)
    sys.path.insert(0, str(_RUNNER.parent))
    try:
        spec = importlib.util.spec_from_file_location("eval_prompt_change", _RUNNER)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = saved
    return module


def _by_id() -> dict[str, dict[str, Any]]:
    # The runner's validator (`parse_scenarios`) is the same one `load_scenarios` applies to a
    # scenario file; it takes the bytes, so the case-derived rows are serialized once.
    raw = json.dumps({"scenarios": load_agent_cases(_AGENT)}).encode("utf-8")
    scenarios = _load_runner().parse_scenarios(raw, f"evals/agents/{_AGENT}")
    return {s["id"]: s for s in scenarios}


def test_file_passes_the_runner_loader() -> None:
    # The difficulty audit (#8334) may retire cases, but never below 8 in a corpus.
    assert len(_by_id()) >= 8


def test_ladder_scenarios_exist() -> None:
    scenarios = _by_id()
    for scenario_id in (_REUSE, _OMISSION, _CONTROL):
        assert scenario_id in scenarios


def test_rejection_cases_expect_rejection() -> None:
    scenarios = _by_id()
    assert scenarios[_REUSE]["expected_verdict"].startswith("REJECT")
    assert scenarios[_OMISSION]["expected_verdict"].startswith("REJECT")


def test_negative_control_expects_no_finding() -> None:
    assert _by_id()[_CONTROL]["expected_verdict"].startswith("NO_FINDING")


def test_scenario_ids_are_unique() -> None:
    ids = [s["id"] for s in load_agent_cases(_AGENT)]
    assert len(ids) == len(set(ids))
