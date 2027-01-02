"""Bind pre_pr's gate list to every job the pre-push hook runs (issue #6426).

CI runs the ``pre_pr.py`` gates, and a contributor can skip a hook. So a pre-push
job that blocks needs a gate that asks the same question, or a stated reason.
Both sides are derived:

- Hook side: every job under ``pre-push`` in ``lefthook.yml``, groups flattened.
- pre_pr side: ``pre_pr_sequence._SEQUENCE``.

Every job must appear in exactly one table below. ``GATED`` names the pre_pr
gate that answers the same question. ``EXEMPT`` states why no gate can or should
run the job inside pre_pr. A new pre-push job fails
``test_every_pre_push_job_is_classified`` until it lands in one of them.

Negative controls, each verified to fail before shipping:

- Add a pre-push job to ``lefthook.yml`` with no row:
  ``test_every_pre_push_job_is_classified`` fails and names the job.
- Delete a gate from ``_SEQUENCE``: ``test_gated_rows_name_a_real_gate`` fails.
- Delete a job from ``lefthook.yml`` and keep its row:
  ``test_every_pre_push_job_is_classified`` fails on the stale row.
- List a job in both tables: ``test_no_job_is_both_gated_and_exempt`` fails.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
_LEFTHOOK = REPO_ROOT / "lefthook.yml"
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"

# Same import discipline as the sibling pre_pr tests (issue #2223): bare-name
# import with ``scripts/validation`` on ``sys.path``, never restored.
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import pre_pr_sequence

_MIN_REASON_LENGTH = 40

# Pre-push job -> the pre_pr gate that runs the same check.
GATED: dict[str, str] = {
    "security-suppression-policy": "Security Suppressions Diff",
    "placeholder-identity": "Placeholder Identity",
    "python-type-check": "Mypy Changed Files (ratchet)",
    "workflow-local-run": "Workflow Local Run",
}

# Pre-push job -> why pre_pr runs nothing for it.
EXEMPT: dict[str, str] = {
    "repo-health": (
        "Probes the shared .git/config for corruption (issue #4698) before any hook "
        "job. It asks about repository state, not about the branch's content, and "
        "pre-commit runs it on every commit."
    ),
    "repair-packed-refs": (
        "Maintenance writer that removes blank records from packed-refs (issue "
        "#2903). It repairs repository state and validates nothing on the branch."
    ),
    "mutation-safety": (
        "Fails the push when a killed mutation run left its marker in the git "
        "directory. The marker is machine state, absent from a clean checkout."
    ),
    "push-ref-staleness": (
        "Compares each pushed ref with the remote through git ls-remote, from the "
        "ref payload git writes to the hook's stdin. No payload exists before a push."
    ),
    "push-ref-policy": (
        "Reads the ref payload for protected-branch, non-fast-forward, shallow "
        "history, and security review marker checks. The marker must sit on the "
        "pushed SHA, and /review commits it after pre_pr runs, so pre_pr cannot "
        "block on it. The Review Marker gate reports it as advisory and Plugin "
        "Version Bump runs the version check."
    ),
    "branch-context-policy": (
        "Compares the branch with today's session log and fails open on every "
        "ambiguous input. Session log creation is discontinued, and pre-commit "
        "runs the same check on every commit."
    ),
    "branch-config-prune-report": (
        "Advisory report on stale branch sections in the shared .git/config, run "
        "through report_advisory_result. It reports machine state, never blocks "
        "the push, and checks nothing on the branch."
    ),
    "additions-advisory": (
        "Advisory size report on branch additions against origin/main. It "
        "warns and does not block the push."
    ),
    "bot-cascade-advisory": (
        "Advisory report that calls gh for the open pull request. It needs a "
        "pull request, which does not exist before the first push."
    ),
}


def _flatten(entry: dict[str, Any]) -> list[dict[str, Any]]:
    group = entry.get("group")
    if not isinstance(group, dict):
        return [entry]
    found: list[dict[str, Any]] = []
    for job in group.get("jobs", []):
        if isinstance(job, dict):
            found.extend(_flatten(job))
    return found


def pre_push_jobs(lefthook: Path = _LEFTHOOK) -> list[str]:
    """Names of every ``pre-push`` job, groups flattened, in file order."""
    config = yaml.safe_load(lefthook.read_text(encoding="utf-8"))
    entries = config["pre-push"]["jobs"]
    return [str(job["name"]) for entry in entries for job in _flatten(entry)]


def unclassified(jobs: list[str], gated: dict[str, str], exempt: dict[str, str]) -> set[str]:
    """Jobs with no row in either table."""
    return set(jobs) - set(gated) - set(exempt)


def stale_rows(jobs: list[str], gated: dict[str, str], exempt: dict[str, str]) -> set[str]:
    """Rows whose job no longer exists in the hook."""
    return (set(gated) | set(exempt)) - set(jobs)


def test_every_pre_push_job_is_classified() -> None:
    jobs = pre_push_jobs()
    missing = unclassified(jobs, GATED, EXEMPT)
    stale = stale_rows(jobs, GATED, EXEMPT)
    assert not missing, (
        f"pre-push jobs with no pre_pr gate and no exemption: {sorted(missing)}. Add a gate "
        "in scripts/validation/checks_ci_parity.py and a row in GATED, or add an EXEMPT "
        "row with the reason."
    )
    assert not stale, f"rows for jobs that left lefthook.yml: {sorted(stale)}"


def test_the_hook_scan_finds_the_known_jobs() -> None:
    """A scan that finds nothing would pass the test above for the wrong reason."""
    jobs = pre_push_jobs()
    assert len(jobs) > 10
    for known in ("push-ref-policy", "python-type-check", "workflow-local-run"):
        assert known in jobs


def test_no_job_is_both_gated_and_exempt() -> None:
    assert not set(GATED) & set(EXEMPT)


def test_gated_rows_name_a_real_gate() -> None:
    gate_names = {gate.name for gate in pre_pr_sequence._SEQUENCE}
    missing = {job: gate for job, gate in GATED.items() if gate not in gate_names}
    assert not missing, f"GATED rows name gates that _SEQUENCE lacks: {missing}"


def test_ci_owned_heavy_jobs_left_the_hook() -> None:
    """Owner rulings 2026-11-27 and 2027-01-01: CI owns these, so no hook job remains."""
    jobs = pre_push_jobs()
    for removed in (
        "count-ratchets",
        "dash-prohibition",
        "hook-anchoring-e2e",
        "import-boundaries",
        "plugin-load-e2e",
        "plugin-scanner",
        "pre-pr-validation",
        "python-lint-advisory",
        "python-unreachable-statements",
        "python-unused-arguments",
        "security-scan",
    ):
        assert removed not in jobs
        assert removed not in GATED
        assert removed not in EXEMPT


def test_every_exemption_states_a_reason() -> None:
    short = {job for job, reason in EXEMPT.items() if len(reason) < _MIN_REASON_LENGTH}
    assert not short, f"exemptions without a stated reason: {sorted(short)}"


class TestClassifierHelpers:
    """The helpers must fail on the gaps the real tables are meant to catch."""

    def test_unclassified_names_a_job_with_no_row(self) -> None:
        assert unclassified(["a", "b", "c"], {"a": "Gate"}, {"b": "reason"}) == {"c"}

    def test_stale_rows_names_a_row_with_no_job(self) -> None:
        assert stale_rows(["a"], {"a": "Gate"}, {"gone": "reason"}) == {"gone"}

    def test_a_fully_classified_hook_reports_no_gap(self) -> None:
        assert unclassified(["a", "b"], {"a": "Gate"}, {"b": "reason"}) == set()

    def test_pre_push_jobs_flattens_nested_groups(self, tmp_path: Path) -> None:
        config = tmp_path / "lefthook.yml"
        config.write_text(
            "pre-push:\n"
            "  jobs:\n"
            "    - name: top\n"
            "    - group:\n"
            "        jobs:\n"
            "          - name: inner\n"
            "          - group:\n"
            "              jobs:\n"
            "                - name: deepest\n",
            encoding="utf-8",
        )
        assert pre_push_jobs(config) == ["top", "inner", "deepest"]

    def test_pre_push_jobs_ignores_other_hooks(self, tmp_path: Path) -> None:
        config = tmp_path / "lefthook.yml"
        config.write_text(
            "pre-commit:\n  jobs:\n    - name: commit-only\n"
            "pre-push:\n  jobs:\n    - name: push-only\n",
            encoding="utf-8",
        )
        assert pre_push_jobs(config) == ["push-only"]


@pytest.mark.parametrize("job", sorted(GATED))
def test_each_gated_job_exists_in_the_hook(job: str) -> None:
    assert job in pre_push_jobs()
