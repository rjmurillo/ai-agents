"""Gate strictness for the host legs of ``plugin-cli-smoke.yml`` that the tier matrix names.

Covers the four legs that have no test module of their own: ``smoke-copilot``,
``smoke-claude-plugin``, ``smoke-hermes``, and ``smoke-grok``. Each test reads
the selector from the leg's own pytest step, so the count it checks is the count
that step collects.
"""

from __future__ import annotations

import shlex

import pytest
import yaml

from tests.lib.cli_smoke_workflow import (
    WORKFLOW,
    _collected_ids,
    _expected_count,
    _run_commands,
    _step_by_name,
)
from tests.lib.expectations import expect, expect_equal
from tests.validation.host_tier_matrix_helpers import leg_credential_violations

# job id -> name of the step that runs assert_smoke_ran.py
GATE_STEP = {
    "smoke-copilot": "Assert the Copilot plugin-load smoke actually ran",
    "smoke-claude-plugin": "Assert the skill and agent discovery smoke actually ran",
    "smoke-hermes": "Assert the Hermes pack smoke actually ran",
    "smoke-grok": "Assert the Grok plugin smoke actually ran",
}
LEGS = sorted(GATE_STEP)


@pytest.fixture(scope="module")
def jobs():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]


def _option_values(argv: list[str], option: str) -> list[str]:
    return [argv[i + 1] for i, arg in enumerate(argv) if arg == option]


def _pytest_argv(job) -> list[str]:
    """Find the one step command that runs pytest on an e2e file.

    Returns:
        The argv of that command.
    """
    commands = [
        argv
        for step in job["steps"]
        if "run" in step
        for argv in _run_commands(step)
        if "pytest" in argv and any(arg.startswith("tests/e2e/") for arg in argv)
    ]
    expect(len(commands) == 1, f"expected one pytest command, got {commands}")
    return commands[0]


def _selected_ids(job) -> list[str]:
    argv = _pytest_argv(job)
    test_file = next(arg for arg in argv if arg.startswith("tests/e2e/"))
    selectors = [option for option in ("-m", "-k") if option in argv]
    expect(len(selectors) == 1, f"expected one selector in {argv}")
    return _collected_ids(test_file, selectors[0], argv[argv.index(selectors[0]) + 1])


@pytest.mark.parametrize("leg", LEGS)
def test_expected_count_matches_what_the_leg_selects(jobs, leg: str) -> None:
    """Positive: the count the asserter demands is the count the pytest step collects."""
    gate = _step_by_name(jobs[leg], GATE_STEP[leg])

    selected = _selected_ids(jobs[leg])

    expect(bool(selected), f"{leg} selects no test")
    expect_equal(_expected_count(gate), len(selected))


@pytest.mark.parametrize("leg", LEGS)
def test_every_required_pass_names_a_selected_test(jobs, leg: str) -> None:
    """Negative: a `--require-pass` name that no selected test carries would never match."""
    gate = _step_by_name(jobs[leg], GATE_STEP[leg])
    required = _option_values(_run_commands(gate)[0], "--require-pass")
    selected = _selected_ids(jobs[leg])

    expect(bool(required), f"{leg} has no --require-pass")
    for name in required:
        expect(any(name in test_id for test_id in selected), f"{name} not in {selected}")
    for test_id in selected:
        expect(any(name in test_id for name in required), f"{test_id} is not required")


@pytest.mark.parametrize("leg", LEGS)
def test_gate_runs_after_a_failed_smoke_and_accepts_no_skip(jobs, leg: str) -> None:
    """Edge: the asserter runs when pytest fails, and no skip marker excuses a skipped test."""
    gate = _step_by_name(jobs[leg], GATE_STEP[leg])
    argv = _run_commands(gate)[0]

    expect_equal(gate["if"], "always()")
    expect("continue-on-error" not in gate, "the gate step may not continue on error")
    expect("continue-on-error" not in jobs[leg], f"{leg} may not continue on error")
    expect("--allow-skip-marker" not in argv, "the gate accepts a skip marker")
    expect(
        "trusted-base/scripts/validation/assert_smoke_ran.py" in argv,
        "the gate does not run the trusted asserter",
    )


@pytest.mark.parametrize("leg", LEGS)
def test_leg_opts_in_to_the_real_cli(jobs, leg: str) -> None:
    """Edge: without RUN_CLI_E2E=1 every smoke test skips, so the job must set it."""
    expect_equal(str(jobs[leg]["env"]["RUN_CLI_E2E"]), "1")


@pytest.mark.parametrize("leg", LEGS)
def test_leg_reads_no_secret_and_has_no_environment(jobs, leg: str) -> None:
    """Negative: a host leg makes no model call, so the tier gate finds it credential-free."""
    expect_equal(leg_credential_violations(leg, jobs[leg]), [])


@pytest.mark.parametrize("leg", LEGS)
def test_leg_saves_no_uv_cache(jobs, leg: str) -> None:
    """Negative: a leg that runs vendor code must not save a cache another job restores."""
    setup_uv = [
        step
        for step in jobs[leg]["steps"]
        if str(step.get("uses", "")).startswith("astral-sh/setup-uv@")
    ]
    expect(len(setup_uv) == 1, f"{leg} must have one setup-uv step")
    expect_equal(str(setup_uv[0]["with"]["enable-cache"]), "False")


def test_copilot_and_grok_legs_select_one_test_by_name(jobs) -> None:
    """Negative: the `copilot` marker also selects prompt tests, so these legs never use `-m`."""
    for leg in ("smoke-copilot", "smoke-grok"):
        argv = _pytest_argv(jobs[leg])
        expect("-m" not in argv, shlex.join(argv))
        expect_equal(len(_selected_ids(jobs[leg])), 1)
