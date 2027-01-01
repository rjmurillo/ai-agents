"""Pre-PR gates the pre-push hook defers to CI (ADR-104, amendment 2026-11-27).

``_Gate.ci_owned_by`` names the CI jobs that own a gate. When the hook sets
``AI_AGENTS_PRE_PR_FAST_STAGE_RAN=1`` the gate records a ``policy.ci_owned``
skip instead of running. ADR-104 rule 6 says a deferral is tested on what it
relies on, so this module checks the CI side of the claim:

- positive: each named job exists, has no job-level ``if:``, feeds a
  required context, and sits in a workflow whose triggers carry no ``paths``
  filter; the staleness owner runs ``build_all.py --check``; the
  Count Ratchets owners are exactly the required jobs that run every
  ``checks_ratchet.RATCHETS`` script.
- negative: ``_owner_problems`` reports each failure mode on a fixture
  workflow, and a gate that sets both deferral fields is named.
- edge: a step-level ``if:`` or ``continue-on-error`` (an expression counts)
  does not count as an unconditional run.

The hook-side behavior (which gates skip, and that the skip prints) lives in
``test_pre_pr_sequence_registry.py``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import pre_pr_ci_owner
import pre_pr_sequence

from tests.lib.expectations import expect, expect_equal, expect_in

# Heavy whole-tree gates a CI job owns (ruling 2026-11-27, ADR-135): skipped, with a
# visible [SKIP], when pre_pr runs inside the pre-push hook.
CI_OWNED_GATES = frozenset(
    {
        "ADR Lifecycle Frontmatter (ratchet)",
        "ADR Link Resolution",
        "ADR Supersession Citations (ratchet)",
        "Always-on Corpus Claims",
        "Argument-Hint Frontmatter",
        "Bypass Allowlist",
        "Canonical Citation Check",
        "Closure Manifest (advisory)",
        "Correction Eval Cases",
        "Count Ratchets",
        "Documented Interpreter Portability",
        "Duplicate Test Helper Detection",
        "External Contract Records (external-contract)",
        "Generated Artifact Staleness",
        "Host-Neutral Dispatch",
        "Index Line Endings",
        "Instruction Bytes (per-fixture)",
        "Legacy .agents Write Targets",
        "Markdown Link Resolution",
        "NL Structural Debt Ratchet",
        "Nested Test Detection",
        "Path Normalization",
        "Plugin-Root Interpreter",
        "Push Lock Path Agreement",
        "Python Syntax (compile gate)",
        "Rule ADR Citations (ratchet)",
        "Rule Lossless Fixtures",
        "Shipped Skill Routes",
        "Skill ADR Bindings (ratchet)",
        "Skill Contract Tests",
        "Skill Markdown Exec Portability",
        "Skill Markdown Portability",
        "Skill Memory References",
        "Skill Script Portability",
        "Skill Shell Detection",
        "Stale Script References",
        "Subprocess Encoding Convention",
        "Test Working Tree Writes",
        "Tracked Conflict Markers",
        "Unused Dependency Detection",
        "Vendor Portability",
        "Worktree Recipe Destinations",
    }
)


class TestCiOwnedGates:
    """``ci_owned_by`` names a real, unconditional CI job for every gate that sets it."""

    @staticmethod
    def _owned() -> list[pre_pr_sequence._Gate]:
        return [gate for gate in pre_pr_ci_owner.registered_gates() if gate.ci_owned_by]

    def test_exactly_the_expected_gates_are_ci_owned(self) -> None:
        assert {gate.name for gate in self._owned()} == CI_OWNED_GATES

    @staticmethod
    def _gates_with_both(gates: tuple[pre_pr_sequence._Gate, ...]) -> list[str]:
        return [gate.name for gate in gates if gate.already_run_by and gate.ci_owned_by]

    def test_no_gate_sets_both_deferral_fields(self) -> None:
        assert self._gates_with_both(pre_pr_ci_owner.registered_gates()) == []

    def test_the_both_fields_check_detects_a_violation(self) -> None:
        """Negative control: the same scan must name a gate that sets both fields."""
        bad = pre_pr_sequence._Gate(
            "Bad", lambda _r, _a: True, already_run_by="x", ci_owned_by="y.yml z"
        )
        good = pre_pr_sequence._Gate("Good", lambda _r, _a: True, ci_owned_by="y.yml z")
        assert self._gates_with_both((good, bad)) == ["Bad"]

    @pytest.mark.parametrize("gate_name", sorted(CI_OWNED_GATES))
    def test_every_ci_owned_by_entry_names_a_required_unconditional_job(
        self, gate_name: str
    ) -> None:
        gate = next(g for g in pre_pr_ci_owner.registered_gates() if g.name == gate_name)
        entries = _ci_owned_entries(gate)
        assert entries
        for entry in entries:
            assert _owner_problems(entry, needle=None) == []

    def test_staleness_owner_runs_the_command_the_gate_runs(self) -> None:
        """ADR-104 rule 6: the deferral is tested on what it relies on.

        The gate shells out to ``build_all.py --check``; the CI job it defers to
        must run that same command in an unconditional step of a required job.
        """
        import check_generated_staleness

        gate_scripts = {"/".join(parts) for _label, parts in check_generated_staleness._CHECKS}
        assert gate_scripts == {"build/scripts/build_all.py"}
        gate = next(
            g
            for g in pre_pr_ci_owner.registered_gates()
            if g.name == "Generated Artifact Staleness"
        )
        for entry in _ci_owned_entries(gate):
            assert _owner_problems(entry, needle="build/scripts/build_all.py --check") == []

    def test_count_ratchets_owners_are_exactly_the_jobs_that_run_the_registry(self) -> None:
        """Every RATCHETS script has a required, unconditional CI owner, and the
        ``ci_owned_by`` text names exactly that set of jobs."""
        from checks_ratchet import RATCHETS

        from tests.ci.ratchet_test_helpers import ci_owners_of

        owners: set[str] = set()
        for ratchet in RATCHETS:
            found = ci_owners_of(ratchet.script)
            assert found, f"{ratchet.script} has no required, unconditional CI job"
            owners.update(found)
        gate = next(g for g in pre_pr_ci_owner.registered_gates() if g.name == "Count Ratchets")
        assert set(_ci_owned_entries(gate)) == owners


def _ci_owned_entries(gate: object) -> list[str]:
    return [
        part.strip() for part in str(getattr(gate, "ci_owned_by", "")).split(",") if part.strip()
    ]


def _paths_filter_problems(entry: str, document: dict) -> list[str]:
    """Return one problem per trigger that carries a ``paths`` or ``paths-ignore`` filter."""
    # PyYAML reads the bare key ``on`` as boolean True.
    triggers = document.get(True, document.get("on")) or {}
    if not isinstance(triggers, dict):
        return []
    return [
        f"{entry!r}: the {event} trigger carries a paths filter"
        for event, config in triggers.items()
        if isinstance(config, dict) and ({"paths", "paths-ignore"} & set(config))
    ]


def _owner_problems(entry: str, needle: str | None, workflows_dir: Path | None = None) -> list[str]:
    """Return why ``entry`` (``<workflow>.yml <job-id>``) is not a valid CI owner.

    Valid means: the workflow and job exist, no trigger carries a ``paths`` or
    ``paths-ignore`` filter, the job has no job-level ``if:``,
    neither the job nor the needle's step sets ``continue-on-error``, the job
    or a rollup that needs it is a required context, and, when ``needle`` is
    given, an unconditional step of the job runs it.
    """
    from tests.ci.ratchet_test_helpers import (
        _is_required_job,
        continues_on_error,
        runs_python_command,
    )

    base = workflows_dir or REPO_ROOT / ".github" / "workflows"
    workflow, _, job_id = entry.partition(" ")
    if not workflow.endswith(".yml") or not job_id:
        return [f"{entry!r} is not '<workflow>.yml <job>'"]
    path = base / workflow
    if not path.is_file():
        return [f"{entry!r}: {path} does not exist"]
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    jobs = document["jobs"]
    if job_id not in jobs:
        return [f"{entry!r}: job {job_id!r} not in {workflow}"]
    problems = _paths_filter_problems(entry, document)
    if jobs[job_id].get("if") is not None:
        problems.append(f"{entry!r}: job carries an if:")
    if continues_on_error(jobs[job_id]):
        problems.append(f"{entry!r}: job sets continue-on-error")
    if not _is_required_job(jobs, job_id):
        problems.append(f"{entry!r}: neither the job nor a rollup that needs it is required")
    if needle is not None and not any(
        runs_python_command(step, needle)
        and step.get("if") is None
        and not continues_on_error(step)
        for step in jobs[job_id].get("steps", [])
    ):
        problems.append(f"{entry!r}: no unconditional step runs {needle!r}")
    return problems


def test_the_pre_pr_gates_job_runs_the_rows_that_name_it() -> None:
    """The hook skip and the CI run read the same rows (ADR-135)."""
    owner = pre_pr_sequence.CI_GATES_JOB
    needle = f'scripts/validation/pre_pr.py --ci-owner "{owner}"'
    expect_equal(_owner_problems(owner, needle=needle), [])


def test_the_pre_pr_gates_job_keeps_its_workers() -> None:
    """``--jobs`` counts only with SKIP_AUTOFIX=1, and the setup action sets that
    variable for every later step, over the ``env`` of the job."""
    workflow = yaml.safe_load((REPO_ROOT / ".github/workflows/pytest.yml").read_text("utf-8"))
    job = workflow["jobs"]["pre-pr-gates"]
    expect("needs" not in job, "pre-pr-gates must not wait for another job")
    setup = next(step for step in job["steps"] if "setup-code-env" in step.get("uses", ""))
    expect_equal(setup["with"]["skip-autofix"], "1")
    expect_in("--jobs 4", "\n".join(step.get("run", "") for step in job["steps"]))


def test_line_endings_owner_runs_the_script_the_gate_wraps() -> None:
    gates = pre_pr_ci_owner.registered_gates()
    gate = next(gate for gate in gates if gate.name == "Index Line Endings")
    entries = _ci_owned_entries(gate)
    expect(entries, "Index Line Endings names no CI job")
    for entry in entries:
        needle = "scripts/validation/check_index_line_endings.py"
        expect_equal(_owner_problems(entry, needle=needle), [])


class TestOwnerProblemsNegativeControls:
    """Each failure mode ``_owner_problems`` guards must be reported."""

    _WORKFLOW = (
        "on:\n"
        "  pull_request:\n"
        "    branches: [main]\n"
        "jobs:\n"
        "  good:\n"
        "    name: Run Python Tests\n"
        "    steps:\n"
        "      - run: uv run python build/scripts/build_all.py --check\n"
        "  gated:\n"
        "    name: Run Python Tests\n"
        "    if: github.event_name == 'push'\n"
        "    steps:\n"
        "      - run: uv run python build/scripts/build_all.py --check\n"
        "  optional:\n"
        "    name: Not A Required Context\n"
        "    steps:\n"
        "      - run: uv run python build/scripts/build_all.py --check\n"
        "  stepgated:\n"
        "    name: Run Python Tests\n"
        "    steps:\n"
        "      - run: uv run python build/scripts/build_all.py --check\n"
        "        if: matrix.primary\n"
        "  commentonly:\n"
        "    name: Run Python Tests\n"
        "    steps:\n"
        "      - run: |\n"
        "          # uv run python build/scripts/build_all.py --check\n"
        "  echoonly:\n"
        "    name: Run Python Tests\n"
        "    steps:\n"
        "      - run: echo uv run python build/scripts/build_all.py --check\n"
        "  softjob:\n"
        "    name: Run Python Tests\n"
        "    continue-on-error: true\n"
        "    steps:\n"
        "      - run: uv run python build/scripts/build_all.py --check\n"
        "  softstep:\n"
        "    name: Run Python Tests\n"
        "    steps:\n"
        "      - run: uv run python build/scripts/build_all.py --check\n"
        "        continue-on-error: ${{ github.event_name == 'push' }}\n"
    )

    @pytest.fixture
    def workflows(self, tmp_path: Path) -> Path:
        (tmp_path / "w.yml").write_text(self._WORKFLOW, encoding="utf-8")
        filtered = self._WORKFLOW.replace("    branches: [main]\n", "    paths: ['src/**']\n")
        (tmp_path / "filtered.yml").write_text(filtered, encoding="utf-8")
        (tmp_path / "rollup.yml").write_text(self._ROLLUPS, encoding="utf-8")
        return tmp_path

    # ``inner`` is not a required context itself, so only a rollup can make it one.
    _ROLLUP_INNER = (
        "  inner:\n"
        "    name: Not A Required Context\n"
        "    steps:\n"
        "      - run: uv run python build/scripts/build_all.py --check\n"
    )
    _ROLLUPS = (
        "on:\n"
        "  pull_request:\n"
        "jobs:\n" + _ROLLUP_INNER + "  skipped_on_failure:\n"
        "    name: Run Python Tests\n"
        "    needs: inner\n"
        "    steps:\n"
        '      - run: test "${{ needs.inner.result }}" = success\n'
        "  result_unread:\n"
        "    name: Run Python Tests\n"
        "    needs: [inner]\n"
        "    if: ${{ !cancelled() }}\n"
        "    steps:\n"
        "      - run: echo done\n"
        "  log_only:\n"
        "    name: Run Python Tests\n"
        "    needs: [inner]\n"
        "    if: always()\n"
        "    steps:\n"
        '      - run: echo "${{ needs.inner.result }}"\n'
        "  soft_read:\n"
        "    name: Run Python Tests\n"
        "    needs: [inner]\n"
        "    if: ${{ !cancelled() }}\n"
        "    steps:\n"
        '      - run: test "${{ needs.inner.result }}" = success\n'
        "        continue-on-error: true\n"
        "  gated_read:\n"
        "    name: Run Python Tests\n"
        "    needs: [inner]\n"
        "    if: ${{ !cancelled() }}\n"
        "    steps:\n"
        '      - run: test "${{ needs.inner.result }}" = success\n'
        "        if: github.event_name == 'push'\n"
        "  gated_on_result:\n"
        "    name: Run Python Tests\n"
        "    needs: [inner]\n"
        "    if: ${{ !cancelled() && needs.inner.result == 'success' }}\n"
        "    steps:\n"
        '      - run: test "${{ needs.inner.result }}" = success\n'
    )

    def test_an_always_rollup_reading_every_result_makes_its_need_required(
        self, workflows: Path
    ) -> None:
        """Positive control for the ``always()`` and ``needs.*.result`` forms."""
        good = (
            "on:\n"
            "  pull_request:\n"
            "jobs:\n" + self._ROLLUP_INNER + "  all_results:\n"
            "    name: Run Python Tests\n"
            "    needs: [inner]\n"
            "    if: always()\n"
            "    steps:\n"
            "      - run: test \"${{ contains(needs.*.result, 'failure') }}\" = false\n"
        )
        (workflows / "always_rollup.yml").write_text(good, encoding="utf-8")
        assert _owner_problems("always_rollup.yml inner", None, workflows) == []

    def test_a_valid_owner_has_no_problem(self, workflows: Path) -> None:
        assert _owner_problems("w.yml good", "build/scripts/build_all.py --check", workflows) == []

    def test_an_enforcing_rollup_makes_its_need_required(self, workflows: Path) -> None:
        """Positive control for the rollup path: ``!cancelled()`` plus a result read."""
        good = self._ROLLUPS.replace(
            "      - run: echo done\n", '      - run: test "${{ needs.inner.result }}" = success\n'
        )
        (workflows / "good_rollup.yml").write_text(good, encoding="utf-8")
        assert _owner_problems("good_rollup.yml inner", None, workflows) == []

    @pytest.mark.parametrize(
        ("entry", "needle", "fragment"),
        [
            ("w.yml missing", None, "not in w.yml"),
            ("absent.yml good", None, "does not exist"),
            ("w.yml", None, "is not '<workflow>.yml <job>'"),
            ("w.yml gated", None, "job carries an if:"),
            ("w.yml optional", None, "required"),
            ("w.yml stepgated", "build/scripts/build_all.py --check", "no unconditional step"),
            ("w.yml good", "some_other_script.py", "no unconditional step"),
            ("filtered.yml good", None, "paths filter"),
            ("w.yml commentonly", "build/scripts/build_all.py --check", "no unconditional step"),
            ("w.yml echoonly", "build/scripts/build_all.py --check", "no unconditional step"),
            ("w.yml softjob", None, "continue-on-error"),
            ("w.yml softstep", "build/scripts/build_all.py --check", "no unconditional step"),
            ("rollup.yml inner", None, "required"),
        ],
    )
    def test_each_failure_mode_is_reported(
        self, workflows: Path, entry: str, needle: str | None, fragment: str
    ) -> None:
        problems = _owner_problems(entry, needle, workflows)
        assert any(fragment in problem for problem in problems), problems
