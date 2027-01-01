"""Bind pre_pr's gate list to every validator a pull-request workflow runs (issue #5676).

Issue #5670 found four ``Validate Vendor Portability`` validators with no
``pre_pr.py`` gate and PR #5673 bound that one workflow. This test binds the
rest. Both sides are derived, never hand-listed:

- Workflow side: every ``.github/workflows/*.yml`` that runs on a pull request,
  scanned for ``scripts/validation/`` invocations with help text dropped
  (``workflow_validator_inventory.workflow_validators``).
- pre_pr side: every gate in ``_SEQUENCE`` executed with the process spawners
  replaced by recorders (``workflow_validator_inventory.observe_gates``). A name
  in a comment, a docstring, or an import nothing calls leaves no trace.

A validator a workflow runs must be run by a gate, or appear in ``EXEMPT`` with
the reason a local gate cannot or should not run it. Adding a validator to a
workflow fails ``test_the_gate_sweep_matches_the_workflows`` until one of those is
true.

Negative controls, each verified to fail before shipping:

- Add a validator step to any pull-request workflow with no gate: the subtest
  "every workflow validator is gated or exempt" fails.
- Delete a gate from ``_SEQUENCE``: the same subtest fails, naming the validator.
- Leave an ``EXEMPT`` entry after its validator gains a gate or leaves the
  workflows: the subtest "exemptions are not stale" fails.
- Switch the model-pin gate to ``--mode enforce`` without removing its
  ``WARN_ONLY`` row: the subtest "warn-only rows match what runs" fails.
- Make ``validate_unused_arguments`` return True unconditionally:
  ``test_the_unused_arguments_gate_fails_on_a_failing_fixture`` fails.
"""

from __future__ import annotations

import argparse
import io
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
_WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"

# Import the pre-PR runner modules the way production imports them: add
# ``scripts/validation`` to ``sys.path`` and import by bare name (issue #2223).
# Never restored; see test_pre_pr_model_pin_wiring.py for why.
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_duplicate_code
import pre_pr
import pre_pr_sequence
import workflow_validator_inventory as inventory

from tests.lib.expectations import expect_equal

# Validators a pull-request workflow runs that no pre_pr gate runs, with the
# reason. One place, so a reader can see every gap and why it is allowed.
EXEMPT: dict[str, str] = {
    "pre_pr": (
        "is the gate runner itself. The pytest.yml pre-pr-gates job runs it with "
        "--ci-owner to run the gates the pre-push hook defers to CI (ADR-135)."
    ),
    "secret_scan": (
        "runs in the pre-commit hook over the staged change. The pytest.yml hook-replay job "
        "scans every pushed commit, which a whole-tree gate cannot do."
    ),
    "assert_smoke_ran": (
        "reads the JUnit report that the cli-e2e job writes. No local gate writes one."
    ),
    "explain_dispatch_closure": (
        "posts a pull request comment about a result that verify_dispatch_closure.py "
        "already decided. It needs a pull request and a write token, and it judges no file."
    ),
    "assert_smoke_ran": (
        "Reads the JUnit report a CI smoke leg writes after running a real CLI "
        "with credentials. A local pre_pr run has no report to read. The "
        "lefthook plugin-load-e2e and hook-anchoring-e2e pre-push jobs run the "
        "smoke itself (REQ-047)."
    ),
    "smoke_result": (
        "Reads the needs.<job>.result values of the CLI smoke workflow, which "
        "exist only inside a workflow run. No local equivalent."
    ),
    "assert_trusted_smoke_context": (
        "Decides from the GitHub event name, repository, head repository, and "
        "ref, which exist only inside a workflow run. No local equivalent."
    ),
    "cli_smoke_paths": (
        "CI path filter over github.event.pull_request base and head SHAs. "
        "The same glob tuples feed the lefthook pre-push gates, and "
        "tests/validation/test_cli_smoke_paths.py fails when lefthook.yml "
        "differs from them (REQ-047 AC10)."
    ),
    "check_zero_collection_tests": (
        "CI runs zero-collection-guard unconditionally in pytest.yml and blocks "
        "Run Python Tests; ADR-104 (2026-11-26 amendment) retired local pre-push "
        "pytest collection because one whole-tree collection costs ~34s warm on "
        "48 cores and pre-pr-validation has a 240s budget."
    ),
    "report_rule_activation_states": (
        "Report writer, not a check. It only emits a JSON artifact for CI upload "
        "and has no pass or fail result of its own. The ratchet over the same "
        "inventory, check_rule_activation_coverage, is gated by pre_pr."
    ),
    "run_install_parity_ci": (
        "Thin CI wrapper that fetches the base ref and calls "
        "build/scripts/validate_install_parity.py, which pre_pr runs through "
        "checks_plugin. The wrapper adds nothing a local run can use."
    ),
    "run_plugin_version_bump_ci": (
        "Thin CI wrapper that fetches the base ref and calls "
        "build/scripts/validate_plugin_version_bump.py, which pre_pr runs "
        "through checks_plugin. The wrapper adds nothing a local run can use."
    ),
    "check_host_tier_matrix": (
        "CI runs it on every pull request to main in "
        "validate-host-tier-matrix.yml, and the pytest legs run it on the real "
        "tree through tests/validation/test_check_host_tier_matrix_cli.py. A "
        "pre_pr row is deferred: the row needs an import at the top of "
        "pre_pr_sequence.py, and that import shifts every later line, the "
        "lines after the end of _SEQUENCE included. ADR-078, ADR-131, REQ-022, "
        "and REQ-024 cite lines of that file by number, and an ADR edit needs "
        "the adr-review process."
    ),
}

# Validators pre_pr runs in a weaker mode than CI, by design. Each row is
# (flag CI passes, flag pre_pr passes, reason). The row is checked against both
# sides, so it cannot outlive the difference it records.
WARN_ONLY: dict[str, tuple[str, str, str]] = {
    "check_model_pins": (
        "--mode enforce",
        "--mode warn",
        "ADR-080 wires the local gate in warn mode by design and enforces in CI. "
        "Warn mode exits 0 on a violation, so a new unjustified model pin clears "
        "pre_pr and fails Validate PR.",
    ),
}

_MIN_REASON_LENGTH = 40

# The sweep runs every gate once. It took 111 s of the default 120 s on a busy host.
pytestmark = pytest.mark.timeout(300)


@pytest.fixture(scope="module")
def workflow_map() -> dict[str, set[str]]:
    return inventory.workflow_validators(_WORKFLOWS_DIR)


# Runs every gate once. Only one test may use this: see ``_SWEEP_CHECKS``.
@pytest.fixture(scope="module")
def observed() -> inventory.Observed:
    gates = [(gate.name, gate.run) for gate in pre_pr_sequence._SEQUENCE]
    args = pre_pr.build_parser().parse_args([])
    with (
        redirect_stdout(io.StringIO()),
        redirect_stderr(io.StringIO()),
        pytest.MonkeyPatch.context() as patch,  # a gate skips itself under CI
    ):
        patch.delenv("CI", raising=False)
        patch.delenv("GITHUB_ACTIONS", raising=False)
        return inventory.observe_gates(gates, REPO_ROOT, args, _VALIDATION_DIR)


def uncovered(
    workflow_map: dict[str, set[str]],
    observed: inventory.Observed,
    exempt: dict[str, str],
) -> dict[str, set[str]]:
    """Validators a workflow runs that no gate ran and no exemption covers."""
    return {
        name: workflows
        for name, workflows in workflow_map.items()
        if name not in observed.by_validator and name not in exempt
    }


def _check_every_validator_is_gated_or_exempt(
    workflow_map: dict[str, set[str]], observed: inventory.Observed
) -> None:
    missing = uncovered(workflow_map, observed, EXEMPT)
    detail = "; ".join(f"{name} ({', '.join(sorted(wf))})" for name, wf in sorted(missing.items()))
    assert not missing, (
        f"Pull-request workflows run validators no pre_pr gate runs: {detail}. Add a gate "
        "in scripts/validation/checks_ci_parity.py and a row in pre_pr_sequence._SEQUENCE, "
        "or add an EXEMPT entry with the reason."
    )


def test_the_workflow_scan_finds_the_known_validators(workflow_map: dict[str, set[str]]) -> None:
    """A scan that finds nothing would pass the sweep checks for the wrong reason."""
    for known in ("agent_registry", "check_python3_entrypoints", "hook_contracts"):
        assert known in workflow_map


def _check_the_sweep_observes_gates_run(
    _workflow_map: dict[str, set[str]], observed: inventory.Observed
) -> None:
    assert "check_vendor_portability" in observed.by_validator
    assert len(observed.by_validator) > 20


def _check_every_gate_runs_without_an_exception(
    _workflow_map: dict[str, set[str]], observed: inventory.Observed
) -> None:
    """The runner tests stub every gate, so this sweep is what catches a broken one (#7859)."""
    expect_equal((observed.errors, observed.failed), ({}, set()))


def _check_exemptions_are_not_stale(
    workflow_map: dict[str, set[str]], observed: inventory.Observed
) -> None:
    for name in EXEMPT:
        assert name in workflow_map, f"{name} is exempt but no pull-request workflow runs it"
        assert name not in observed.by_validator, (
            f"{name} is exempt but a pre_pr gate now runs it; delete the exemption"
        )


def test_every_exemption_and_warn_only_row_states_a_reason() -> None:
    reasons = [*EXEMPT.values(), *(row[2] for row in WARN_ONLY.values())]
    assert all(len(reason) >= _MIN_REASON_LENGTH for reason in reasons)


def _check_warn_only_rows_match_what_runs(
    _workflow_map: dict[str, set[str]], observed: inventory.Observed
) -> None:
    commands = inventory.workflow_commands(_WORKFLOWS_DIR)
    for name, (ci_flag, local_flag, _reason) in WARN_ONLY.items():
        ci = [cmd for _wf, cmd in commands if name in inventory.validator_names(cmd)]
        assert ci, f"{name}: no pull-request workflow runs it"
        assert any(ci_flag in cmd for cmd in ci), f"{name}: CI no longer passes {ci_flag}"
        local = observed.argv.get(name, [])
        assert local, f"{name}: no pre_pr gate runs it"
        assert all(local_flag in argv for argv in local), (
            f"{name}: pre_pr no longer passes {local_flag}; delete the WARN_ONLY row"
        )


_SWEEP_CHECKS = (
    ("every workflow validator is gated or exempt", _check_every_validator_is_gated_or_exempt),
    ("the sweep observes gates run", _check_the_sweep_observes_gates_run),
    ("every gate runs without an exception", _check_every_gate_runs_without_an_exception),
    ("exemptions are not stale", _check_exemptions_are_not_stale),
    ("warn-only rows match what runs", _check_warn_only_rows_match_what_runs),
)


def test_the_gate_sweep_matches_the_workflows(
    subtests: pytest.Subtests,
    request: pytest.FixtureRequest,
    workflow_map: dict[str, set[str]],
    observed: inventory.Observed,
) -> None:
    """One test, so one gate sweep per run (issue #8602).

    Each check was a test of its own. xdist gave them to up to four workers, and each
    worker ran the whole sweep again. The module then cost one to four sweeps by
    chance, which the duration trend gate on main reported as a regression.
    """
    for label, check in _SWEEP_CHECKS:
        with subtests.test(label):
            check(workflow_map, observed)
    with subtests.test("no other test uses the sweep"):
        users = {
            item.name
            for item in request.session.items
            if isinstance(item, pytest.Function)
            and item.path == request.path
            and "observed" in item.fixturenames
        }
        expect_equal(users, {request.node.name})


def test_uncovered_reports_a_validator_with_neither_gate_nor_exemption() -> None:
    seen = inventory.Observed(by_validator={"gated": {"Some Gate"}})
    mapping = {"gated": {"a.yml"}, "orphan": {"b.yml"}, "exempt": {"c.yml"}}
    assert uncovered(mapping, seen, {"exempt": "reason"}) == {"orphan": {"b.yml"}}


# --- scanner unit tests ------------------------------------------------------


# --- recorder unit tests -----------------------------------------------------


def _fake_validation_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "scripts" / "validation"
    directory.mkdir(parents=True)
    (directory / "called_validator.py").write_text("def run():\n    return 0\n", encoding="utf-8")
    (directory / "imported_only.py").write_text("def run():\n    return 0\n", encoding="utf-8")
    (directory / "docstring_only.py").write_text(
        '"""Only a docstring names this validator."""\n', encoding="utf-8"
    )
    return directory


def test_recorder_counts_a_call_a_spawn_and_ignores_an_uncalled_import(tmp_path: Path) -> None:
    import importlib
    import subprocess

    directory = _fake_validation_dir(tmp_path)
    sys.path.insert(0, str(directory))
    try:

        def calls(_root: Path, _args: argparse.Namespace) -> None:
            importlib.import_module("called_validator").run()

        def imports(_root: Path, _args: argparse.Namespace) -> None:
            importlib.import_module("imported_only")

        def spawns(_root: Path, _args: argparse.Namespace) -> None:
            subprocess.run(["python3", "scripts/validation/spawned_validator.py"], check=False)

        def mentions(_root: Path, _args: argparse.Namespace) -> None:
            # scripts/validation/docstring_only.py appears only in this comment.
            importlib.import_module("docstring_only")

        seen = inventory.observe_gates(
            [("calls", calls), ("imports", imports), ("spawns", spawns), ("mentions", mentions)],
            tmp_path,
            argparse.Namespace(),
            directory,
        )
    finally:
        sys.path.remove(str(directory))
        for module in ("called_validator", "imported_only", "docstring_only"):
            sys.modules.pop(module, None)

    assert seen.by_validator["called_validator"] == {"calls"}
    assert seen.by_validator["spawned_validator"] == {"spawns"}
    assert "imported_only" not in seen.by_validator
    assert "docstring_only" not in seen.by_validator


def test_recorder_records_a_gate_that_raises_and_keeps_going(tmp_path: Path) -> None:
    def boom(_root: Path, _args: argparse.Namespace) -> None:
        raise SystemExit(2)

    seen = inventory.observe_gates([("boom", boom)], tmp_path, argparse.Namespace(), tmp_path)
    assert seen.errors["boom"].startswith("SystemExit")


# --- per-gate negative controls (acceptance criterion 4) ---------------------

# Gate name -> the text its command carries, for each gate this change added.
_NEW_GATES: dict[str, str] = {
    "Python Duplicate Code Detection": "check_duplicate_code.py",
    "Unused Dependency Detection": "check_unused_dependencies.py",
    "Dependency Version Drift": "check_dependency_drift.py",
    "Agent Registry": "agent_registry.py",
    "Plugin Frontmatter Self-Containment": "check_plugin_frontmatter_self_containment.py",
    "Python3 Entrypoints": "check_python3_entrypoints.py",
    "GitHub Actions SHA Pinning": "sha_pinning.py",
    "ADR Number Uniqueness": "check_adr_uniqueness.py",
    "Agent-Skill Discriminator": "check_agent_skill_discriminator.py",
    "Hook Contracts": "hook_contracts.py",
    "Passive Context Budget": "passive_context_budget",
    "Skillbook Validation": "validate_skillbook.py",
    "Placeholder Identity": "check_placeholder_identity.py",
    "Tracked Conflict Markers": "tracked-conflict-markers",
    "Security Suppressions Diff": "security-suppressions-diff",
    "Memory Placement": "check_memory_placement.py",
    "Skill Rewrite Evidence (ADR-127)": "check_skill_rewrite_evidence.py",
    "Skill Description Budget": "skill_description_budget.py",
    "Agent Description Budget": "agent_description_budget.py",
    "Import Boundaries": "lint_imports_command",
}


def _new_gate_results(monkeypatch: pytest.MonkeyPatch, failing: str) -> dict[str, bool]:
    """Run each new gate with one validator's command forced to exit 1."""
    import checks_ci_parity

    def fake(argv: list[str], **_kwargs: object) -> tuple[int, str, str]:
        return (1 if failing in " ".join(argv) else 0), "", ""

    monkeypatch.setattr(checks_ci_parity, "_run_subprocess", fake)
    monkeypatch.setattr(checks_ci_parity, "_resolve_default_base_ref", lambda _root: "origin/main")
    # Change-triggered gates pass the branch's changed files as arguments. Pin
    # that list so a branch that edits a validator does not put its name into
    # another gate's argv and turn that gate red too.
    monkeypatch.setattr(
        checks_ci_parity,
        "_changed_paths_since_base",
        lambda _root, _label: ["templates/agents/analyst.shared.md"],
    )
    # Without node_modules the duplicate-code gate is BLOCKED before it runs anything.
    monkeypatch.setattr(check_duplicate_code, "resolve_runner", lambda _root: Path("jscpd"))
    gates = {gate.name: gate for gate in pre_pr_sequence._SEQUENCE}
    with redirect_stdout(io.StringIO()):
        return {name: bool(gates[name].run(REPO_ROOT, argparse.Namespace())) for name in _NEW_GATES}


@pytest.mark.parametrize(("gate_name", "token"), sorted(_NEW_GATES.items()))
def test_each_new_gate_goes_red_for_its_own_validator_only(
    gate_name: str, token: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = _new_gate_results(monkeypatch, token)
    assert results[gate_name] is False
    assert [name for name, passed in results.items() if not passed] == [gate_name]


# Gates that run their validator in process, so the subprocess recorder above
# cannot force them red. Each is driven against a fixture repository instead.
_IN_PROCESS_GATES: tuple[str, ...] = ("Unused Argument Detection",)


def _unused_arguments_fixture(root: Path, *, baseline: str) -> Path:
    import subprocess

    (root / "scripts").mkdir()
    (root / "scripts" / "mod.py").write_text("def f(path):\n    return 1\n", encoding="utf-8")
    baseline_path = root / "scripts" / "validation" / "unused_arguments_baseline.txt"
    baseline_path.parent.mkdir(parents=True)
    baseline_path.write_text(baseline, encoding="utf-8")
    # One commit on main gives the gate a base ref; the fixture has no gate
    # script yet, so the growth check takes the first-run path.
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    for argv in (
        ["git", "init", "-q", "-b", "main"],
        ["git", "add", "-A"],
        ["git", *identity, "commit", "-q", "-m", "fixture"],
    ):
        subprocess.run(argv, cwd=root, check=True, capture_output=True)
    return root


@pytest.mark.parametrize(
    ("baseline", "expected"),
    [("", False), ("scripts/mod.py: ARG001 path in f\n", True)],
    ids=["new-finding-fails", "matching-baseline-passes"],
)
def test_the_unused_arguments_gate_fails_on_a_failing_fixture(
    tmp_path: Path, baseline: str, expected: bool
) -> None:
    root = _unused_arguments_fixture(tmp_path, baseline=baseline)
    gates = {gate.name: gate for gate in pre_pr_sequence._SEQUENCE}
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        assert bool(gates["Unused Argument Detection"].run(root, argparse.Namespace())) is expected


def test_new_gates_are_never_skipped_in_quick_mode() -> None:
    gates = {gate.name: gate for gate in pre_pr_sequence._SEQUENCE}
    names = [*_NEW_GATES, *_IN_PROCESS_GATES]
    assert not [name for name in names if gates[name].skip_when_quick]


def test_a_missing_script_skips_where_no_workflows_exist(tmp_path: Path) -> None:
    import checks_ci_parity
    from checks_common import MissingScriptSkip

    with pytest.raises(MissingScriptSkip):
        checks_ci_parity.validate_agent_registry(tmp_path)


def test_a_missing_script_fails_where_workflows_still_run_it(tmp_path: Path) -> None:
    import checks_ci_parity

    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    with redirect_stdout(io.StringIO()) as captured:
        assert checks_ci_parity.validate_agent_registry(tmp_path) is False
    assert "agent_registry.py is missing" in captured.getvalue()


def test_the_discriminator_scores_changed_files_including_untracked_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import checks_ci_parity

    argv: list[list[str]] = []

    def fake(command: list[str], **_kwargs: object) -> tuple[int, str, str]:
        argv.append(command)
        return 0, "", ""

    monkeypatch.setattr(checks_ci_parity, "_run_subprocess", fake)
    monkeypatch.setattr(
        checks_ci_parity,
        "_changed_paths_since_base",
        lambda _root, _label: ["templates/agents/new.md"],
    )
    assert checks_ci_parity.validate_agent_skill_discriminator(REPO_ROOT) is True
    assert "--changed-files" in argv[0]
    assert "templates/agents/new.md" in argv[0]
    assert "--all" not in argv[0]

    argv.clear()
    monkeypatch.setattr(checks_ci_parity, "_changed_paths_since_base", lambda _root, _label: None)
    assert checks_ci_parity.validate_agent_skill_discriminator(REPO_ROOT) is True
    assert "--all" in argv[0]
