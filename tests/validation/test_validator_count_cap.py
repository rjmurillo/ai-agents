"""The validator count has a cap: a new validator needs room made for it.

Workstream W8 of the v0.7.0 gap closure cut pre-push latency by running the
pre-PR gates at the same time. That leaves the work of each gate as it was:
every pre-PR gate and every hook job is still a process, a tree walk, or both,
on each push, and nothing stopped the count from rising. This module is the
rule.

The cap is a ratchet at the measured count. It does not say that the measured
count is the right size. The count is the measure because a diff shows it and a
test reads it with no clock; a cap in seconds fails on a loaded host. It is a
coarse measure: a swap of one validator for a slower one passes here, and only
the per-stage record shows that cost.

How the count is taken, so a later reader counts the same things:

- pre-PR gates: the rows of ``pre_pr_sequence.gates()``, which is the
  ``Total Validations`` figure ``pre_pr.py`` prints.
- lefthook jobs: every named job in ``lefthook.yml``, in every hook and at
  every group depth. Both are counted because a gate moved from the sequence
  into a hook job is still a validator. ``uncounted_jobs`` lists the jobs this
  count cannot see, and the live config must have none.

Each cap equals the count measured when it was set, so there is no room under
it at the start:

- adding a validator fails here until one is removed or merged, or the cap is
  raised in the same change with the reason written next to the new number;
- removing a validator passes. Lower the cap in the same change when the room
  must not be spent later; the test does not force it, because a cap that
  fails on a removal makes the removal harder than the addition it undoes and
  puts two unrelated changes in conflict on one number.

The per-stage cost that the count stands for is recorded in
``.project-toolkit/metrics/gate-latency-w8-stages.md``.

The numbers are literals on purpose. An expectation read back from the module
under test moves with it and cannot fail
(``test_pre_pr_sequence_registry.py`` states the same rule for gate order).

Coverage:

- positive: both live counts are at or under their caps.
- negative: one over the cap is reported, with the count to remove and the
  other action to take.
- edge: a count equal to the cap passes, and so does a count under it; a job
  nested in a group, and a job inside a group inside a group, are counted; an
  unnamed group is not a job.
- outside the count: a job with no name, and an entry of a ``commands`` or
  ``scripts`` map, are not in the count, so each one fails its own test.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

from tests.lib.expectations import expect, expect_equal

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
from typing import TYPE_CHECKING

import pre_pr_sequence

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

#: Pre-PR gates. Measured 137 at 9855c58d7d (2026-12-15), a commit of ``main``
#: that the change that added this cap contains.
PRE_PR_GATE_CAP = 137

#: Named lefthook jobs over all hooks. Measured 77 at 9855c58d7d (2026-12-15):
#: commit-msg 1, pre-merge-commit 2, pre-commit 49, pre-push 25.
LEFTHOOK_JOB_CAP = 77


YamlValue = str | int | float | bool | list["YamlValue"] | dict[str, "YamlValue"] | None


def cap_problem(kind: str, count: int, cap: int) -> str | None:
    """Return why ``count`` breaks ``cap``, or ``None`` when it is at or under the cap.

    Returns:
        An explanation of the excess, or None within the limit.
    """
    if count <= cap:
        return None
    return (
        f"{count} {kind} against a cap of {cap}: remove or merge {count - cap}, "
        "or raise the cap in this change and write the reason next to it"
    )


def each_job(jobs: YamlValue) -> Iterator[dict[str, YamlValue]]:
    """Yield every job of a lefthook ``jobs`` list, at every group depth.

    Yields:
        Jobs in traversal order, including nested group entries.
    """
    if not isinstance(jobs, list):
        return
    for job in jobs:
        if not isinstance(job, dict):
            continue
        yield job
        group = job.get("group")
        if isinstance(group, dict):
            yield from each_job(group.get("jobs"))


def named_jobs(document: Mapping[str, YamlValue]) -> list[str]:
    """Return the name of every job in a lefthook config, at every group depth.

    Returns:
        All names, including duplicate occurrences.
    """
    return [
        str(job["name"])
        for hook in document.values()
        if isinstance(hook, dict)
        for job in each_job(hook.get("jobs"))
        if "name" in job
    ]


def uncounted_jobs(document: Mapping[str, YamlValue]) -> list[str]:
    """Return each job that ``named_jobs`` does not count, with its hook.

    Two shapes run a command and have no ``name`` key: a job in a ``jobs`` list
    with ``run`` or ``script`` and no name, and an entry of a ``commands`` or
    ``scripts`` map, which lefthook also reads.

    Returns:
        Uncounted commands and scripts with their hook names.
    """
    found: list[str] = []
    for hook, body in document.items():
        if not isinstance(body, dict):
            continue
        for job in each_job(body.get("jobs")):
            command = job.get("run") or job.get("script")
            if command and "name" not in job:
                found.append(f"{hook}: a job with no name ({command})")
        for legacy in ("commands", "scripts"):
            entries = body.get(legacy)
            if isinstance(entries, dict):
                found.extend(f"{hook}: {legacy} entry {name}" for name in entries)
    return found


class TestLiveCounts:
    @staticmethod
    def test_pre_pr_gates_are_within_the_cap() -> None:
        count = len(pre_pr_sequence.gates())

        expect(
            cap_problem("pre-PR gates", count, PRE_PR_GATE_CAP) is None,
            'cap_problem("pre-PR gates", count, PRE_PR_GATE_CAP) is None',
        )

    @staticmethod
    def test_lefthook_jobs_are_within_the_cap() -> None:
        document = yaml.safe_load((REPO_ROOT / "lefthook.yml").read_text(encoding="utf-8"))

        expect(
            cap_problem("lefthook jobs", len(named_jobs(document)), LEFTHOOK_JOB_CAP) is None,
            'cap_problem("lefthook jobs", len(named_jobs(document)), LEFTHOOK_JOB_CAP) is None',
        )

    @staticmethod
    def test_no_lefthook_job_is_outside_the_count() -> None:
        document = yaml.safe_load((REPO_ROOT / "lefthook.yml").read_text(encoding="utf-8"))

        expect_equal(uncounted_jobs(document), [])


class TestCapProblem:
    @staticmethod
    def test_a_count_at_the_cap_passes() -> None:
        expect(
            cap_problem("pre-PR gates", 137, 137) is None,
            'cap_problem("pre-PR gates", 137, 137) is None',
        )

    @staticmethod
    def test_one_over_the_cap_is_reported_with_the_action() -> None:
        problem = cap_problem("pre-PR gates", 138, 137)

        if problem is None:
            pytest.fail("Expected a value for problem, got None")
        expect(
            "138 pre-PR gates against a cap of 137" in problem,
            '"138 pre-PR gates against a cap of 137" in problem',
        )
        expect("remove or merge 1" in problem, '"remove or merge 1" in problem')
        expect(
            "raise the cap in this change" in problem, '"raise the cap in this change" in problem'
        )

    @staticmethod
    def test_far_over_the_cap_names_the_count_to_remove() -> None:
        problem = cap_problem("lefthook jobs", 90, 77)

        if problem is None:
            pytest.fail("Expected a value for problem, got None")
        expect("remove or merge 13" in problem, '"remove or merge 13" in problem')

    @staticmethod
    @pytest.mark.parametrize("count", [136, 77, 0])
    def test_a_count_under_the_cap_passes(count: int) -> None:
        expect(
            cap_problem("pre-PR gates", count, 137) is None,
            'cap_problem("pre-PR gates", count, 137) is None',
        )

    @staticmethod
    @pytest.mark.parametrize(("count", "cap"), [(0, 0), (1, 1)])
    def test_small_counts_at_the_cap_pass(count: int, cap: int) -> None:
        expect(cap_problem("jobs", count, cap) is None, 'cap_problem("jobs", count, cap) is None')


class TestNamedJobs:
    @staticmethod
    def test_jobs_in_nested_groups_are_counted() -> None:
        document: dict[str, YamlValue] = {
            "pre-push": {
                "jobs": [
                    {"name": "top"},
                    {
                        "group": {
                            "jobs": [
                                {"name": "inner"},
                                {"group": {"jobs": [{"name": "innermost"}]}},
                            ]
                        }
                    },
                ]
            },
            "pre-commit": {"jobs": [{"name": "other-hook"}]},
        }

        expect_equal(named_jobs(document), ["top", "inner", "innermost", "other-hook"])

    @staticmethod
    def test_a_group_without_a_name_is_not_a_job() -> None:
        document: dict[str, YamlValue] = {"pre-push": {"jobs": [{"group": {"jobs": []}}]}}

        expect_equal(named_jobs(document), [])

    @staticmethod
    def test_settings_that_are_not_hooks_are_ignored() -> None:
        document: dict[str, YamlValue] = {
            "output": ["failure"],
            "min_version": "2.1.10",
            "pre-push": {"piped": True},
        }

        expect_equal(named_jobs(document), [])


class TestUncountedJobs:
    @staticmethod
    def test_a_job_with_a_name_is_counted() -> None:
        document: dict[str, YamlValue] = {"pre-push": {"jobs": [{"name": "lint", "run": "ruff"}]}}

        expect_equal(uncounted_jobs(document), [])

    @staticmethod
    def test_a_job_with_no_name_is_reported_with_its_hook() -> None:
        document: dict[str, YamlValue] = {
            "pre-push": {"jobs": [{"name": "lint", "run": "ruff"}, {"run": "new-validator"}]}
        }

        expect_equal(uncounted_jobs(document), ["pre-push: a job with no name (new-validator)"])

    @staticmethod
    def test_a_script_job_with_no_name_in_a_group_is_reported() -> None:
        document: dict[str, YamlValue] = {
            "pre-commit": {"jobs": [{"group": {"jobs": [{"script": "check.py"}]}}]}
        }

        expect_equal(uncounted_jobs(document), ["pre-commit: a job with no name (check.py)"])

    @staticmethod
    @pytest.mark.parametrize("legacy", ["commands", "scripts"])
    def test_an_entry_of_a_legacy_map_is_reported(legacy: str) -> None:
        document: dict[str, YamlValue] = {"pre-push": {legacy: {"new-validator": {"run": "x"}}}}

        expect_equal(uncounted_jobs(document), [f"pre-push: {legacy} entry new-validator"])

    @staticmethod
    def test_a_group_without_a_name_is_not_reported() -> None:
        document: dict[str, YamlValue] = {"pre-push": {"jobs": [{"group": {"jobs": []}}]}}

        expect_equal(uncounted_jobs(document), [])

    @staticmethod
    def test_settings_that_are_not_hooks_are_ignored() -> None:
        document: dict[str, YamlValue] = {
            "output": ["failure"],
            "min_version": "2.1.10",
            "pre-push": {"piped": True},
        }

        expect_equal(uncounted_jobs(document), [])
