"""Gate strictness for the host legs of ``plugin-cli-smoke.yml`` that the tier matrix names.

Covers the four legs that have no test module of their own: ``smoke-copilot``,
``smoke-claude-plugin``, ``smoke-hermes``, and ``smoke-grok``. Each test reads
the selector from the leg's own pytest step, so the count it checks is the count
that step collects.
"""

from __future__ import annotations

import json
import shlex

import pytest
import yaml

from tests.lib.cli_smoke_workflow import (
    GROK_PIN,
    HERMES_YAML,
    SEMVER,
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
GIT_SHA_LENGTH = 40
SHA256_HEX_LENGTH = 64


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


def test_copilot_install_skips_lifecycle_scripts() -> None:
    """Edge: the Copilot leg runs no npm lifecycle script, as the Pi leg does."""
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    step = _step_by_name(workflow["jobs"]["smoke-copilot"], "Install pinned Copilot CLI")
    expect("npm ci --ignore-scripts" in step["run"], "the Copilot install runs lifecycle scripts")


def test_copilot_leg_selects_only_the_zero_token_test() -> None:
    """Negative: the `copilot` marker also selects prompt tests, so the leg names one test."""
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    job = workflow["jobs"]["smoke-copilot"]
    run = _step_by_name(job, "Run real-CLI plugin-load smoke (copilot)")["run"]
    expect("-k test_copilot_plugin_loads_expected_skills" in run, "the leg names no single test")
    expect("-m " not in run, "the leg selects by marker")


def test_hermes_leg_checks_out_the_commit_hermes_yaml_pins() -> None:
    """Conformance: the workflow ref equals `hermesCommit`, the commit the guard is measured at."""
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    step = _step_by_name(
        workflow["jobs"]["smoke-hermes"], "Checkout hermes-agent at the pinned commit"
    )
    stanza = yaml.safe_load(HERMES_YAML.read_text(encoding="utf-8"))["artifacts"]["skills"]

    expect_equal(step["with"]["repository"], "NousResearch/hermes-agent")
    expect_equal(step["with"]["ref"], stanza["hermesCommit"])
    expect_equal(len(step["with"]["ref"]), GIT_SHA_LENGTH)
    expect_equal(str(step["with"]["persist-credentials"]), "False")


def test_hermes_install_uses_the_hermes_lockfile() -> None:
    """Edge: `uv sync --frozen` installs the locked versions, never a fresh resolve."""
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    step = _step_by_name(workflow["jobs"]["smoke-hermes"], "Install pinned Hermes")
    expect_equal(step["working-directory"], "hermes-agent")
    expect(step["run"].strip().startswith("uv sync --frozen"), "Hermes does not sync frozen")


def test_grok_leg_installs_through_the_hash_checked_installer() -> None:
    """Positive: the Grok binary reaches PATH only through the installer that checks its hash."""
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    step = _step_by_name(workflow["jobs"]["smoke-grok"], "Install pinned Grok CLI")
    installer = 'python -I scripts/ci/install_pinned_grok.py --dest "$BIN_DIR"'
    expect(installer in step["run"], "the Grok step skips the hash-checked installer")
    expect('echo "$BIN_DIR" >> "$GITHUB_PATH"' in step["run"], "the Grok step skips GITHUB_PATH")
    expect("curl" not in step["run"], "the Grok step downloads with curl")


def test_grok_pin_names_one_exact_version_and_a_hash() -> None:
    """Positive: the pin file holds an exact version and a SHA-256 for the runner platform."""
    pin = json.loads(GROK_PIN.read_text(encoding="utf-8"))
    expect(bool(SEMVER.fullmatch(pin["version"])), f"{pin['version']} is not exact")
    expect_equal(len(pin["sha256"]["linux-x86_64"]), SHA256_HEX_LENGTH)
