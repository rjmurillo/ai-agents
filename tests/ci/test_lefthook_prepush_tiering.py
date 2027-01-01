"""The pre-push deferral boundary from ADR-104, pinned against `lefthook.yml`.

Issue context: a pre-push that ran the whole pytest suite measured 679s on a
4-CPU container for a one-file Markdown push, 498.52s of it in `python-tests`.
A container restart during that window killed the push. ADR-104 draws the
boundary: pre-push blocks on checks that are cheap and would otherwise waste a
CI run, and delegates whole-suite execution to CI.

Coverage:

- positive: the hook is still piped, which the fast-fail staging depends on.
- negative: no job in any hook runs a command that belongs to CI, and the check
  reports one that does.
- issue #6884: no pre-push glob matches the runner's placeholder path, and every
  job that takes a file template carries a glob, so a delete-only push runs the
  ref guards and hands no file-scoped job a fake file.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path, PurePosixPath
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
_LEFTHOOK = REPO_ROOT / "lefthook.yml"

_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import pre_pr_sequence  # noqa: E402
import push_file_list  # noqa: E402

# Commands that only CI runs (ADR-104, amended 2027-01-01). Each one scans the
# whole tree, runs a test suite, or takes minutes.
CI_ONLY_COMMANDS = (
    "build_all.py",
    "checks_ratchet",
    "cli-hook-e2e",
    "cli-plugin-e2e",
    "git_hook_policy.py pytest",
    "pytest ",
    "semgrep",
)
# ``pre_pr.py`` is the whole gate sequence, except for this one flag.
_STAGED_MARKDOWN = "--markdown-lint-only -- {staged_files}"


def _config() -> dict[str, Any]:
    data = yaml.safe_load(_LEFTHOOK.read_text(encoding="utf-8"))
    assert isinstance(data, dict), "lefthook.yml must parse to a YAML mapping."
    return data


def _jobs_in_entry(entry: dict[str, Any]) -> list[dict[str, Any]]:
    group = entry.get("group")
    if not isinstance(group, dict):
        return [entry]
    out: list[dict[str, Any]] = []
    for job in group.get("jobs", []):
        if isinstance(job, dict):
            out.extend(_jobs_in_entry(job))
    return out


def _all_jobs(hook: str) -> list[dict[str, Any]]:
    jobs = _config()[hook]["jobs"]
    out: list[dict[str, Any]] = []
    for entry in jobs:
        if isinstance(entry, dict):
            out.extend(_jobs_in_entry(entry))
    return out


def _job_named(hook: str, name: str) -> dict[str, Any] | None:
    for job in _all_jobs(hook):
        if job.get("name") == name:
            return job
    return None


def _ci_only_work(jobs: list[dict[str, Any]]) -> list[str]:
    """Name each job whose command belongs to CI."""
    found: list[str] = []
    for job in jobs:
        run = str(job.get("run", ""))
        whole_sequence = "pre_pr.py" in run and _STAGED_MARKDOWN not in run
        if whole_sequence or any(command in run for command in CI_ONLY_COMMANDS):
            found.append(str(job.get("name")))
    return found


class TestPipedSchedulingStillHolds:
    """The fast-fail staging depends on it, whatever else changes."""

    def test_pre_push_is_piped(self) -> None:
        assert _config()["pre-push"].get("piped") is True


class TestNoHookRunsWorkThatBelongsToCi:
    """Hooks are fast feedback on changed files. CI runs the heavy checks."""

    @pytest.mark.parametrize("hook", ["commit-msg", "pre-merge-commit", "pre-commit", "pre-push"])
    def test_no_hook_job_runs_a_ci_only_command(self, hook: str) -> None:
        assert _ci_only_work(_all_jobs(hook)) == []

    @pytest.mark.parametrize(
        "run",
        [
            "uv run --frozen python scripts/validation/pre_pr.py --compact",
            "uv run --frozen python scripts/validation/git_hook_policy.py semgrep-push",
            "uv run --frozen pytest tests",
        ],
    )
    def test_a_ci_only_command_is_reported(self, run: str) -> None:
        assert _ci_only_work([{"name": "heavy", "run": run}]) == ["heavy"]

    def test_the_staged_markdown_lint_is_not_the_whole_sequence(self) -> None:
        run = f"uv run --frozen python scripts/validation/pre_pr.py {_STAGED_MARKDOWN}"
        assert _ci_only_work([{"name": "markdown", "run": run}]) == []


# The gates the reverted skip would have deferred, by their `_SEQUENCE` name.
# Deletion is the limit case of the skip this module exists to prevent:
# a gate that is gone is skipped on every push, by every hook, permanently.
# The reverted skip named a fourth gate, Planning Artifacts. It was deleted on
# purpose on 2026-12-25, with its hook jobs and workflow, because no agent or
# skill writes the format it checked. Record:
# .project-toolkit/analysis/planning-artifacts-gate-chestertons-fence.md
FORMERLY_DEFERRED_GATES = (
    "Count Ratchets",
    "Unreachable Code Detection",
    "Path Normalization",
)


class TestTheDeferredGatesStillExist:
    """A deleted gate is a permanently skipped gate.

    Raised by a spec-validation pass against the claim that these gates "are no
    longer skippable".
    """

    def test_every_formerly_deferred_gate_is_still_in_the_sequence(self) -> None:
        present = {gate.name for gate in pre_pr_sequence._SEQUENCE}
        missing = [name for name in FORMERLY_DEFERRED_GATES if name not in present]
        assert missing == [], (
            f"{missing} left the pre-PR sequence. These are the gates the "
            "reverted skip would have deferred; each is a whole-tree scan that "
            "the glob-gated fast-stage jobs do not substitute for on every "
            "change class. Removing one reproduces the defect this module "
            "documents, without the flag that made it reviewable."
        )

    def test_the_presence_check_notices_a_removed_gate(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Negative control: delete a real gate and the check above must fail.

        The earlier version asserted that an invented name was absent from
        `_SEQUENCE`. That is true of any string nobody used, so it held whether
        or not the guard above still discriminated, and review on PR #5319 said
        so. It is the same vacuous-control shape this branch has now found four
        times: a control written after the conclusion was settled, inheriting
        it instead of testing for it.

        This removes one of the gates the guard is about and requires the
        guard to name it. Nothing on disk changes: `_SEQUENCE` is patched for
        the duration of this test.
        """
        target = FORMERLY_DEFERRED_GATES[0]
        survivors = tuple(gate for gate in pre_pr_sequence._SEQUENCE if gate.name != target)
        assert len(survivors) == len(pre_pr_sequence._SEQUENCE) - 1, (
            f"{target!r} is not in _SEQUENCE to begin with, so removing it "
            "changes nothing and this control proves nothing. The guard above "
            "should already be failing."
        )
        monkeypatch.setattr(pre_pr_sequence, "_SEQUENCE", survivors)

        with pytest.raises(AssertionError, match=target):
            self.test_every_formerly_deferred_gate_is_still_in_the_sequence()


# ADR-104 rule 9. A job that cannot fail is not a gate. Most such jobs guarantee
# it in their own code, where a reader of the script can see it. A job that
# discards a non-zero exit in lefthook.yml is the hazard (issue #4257): nothing
# in the script says so. `worktree-gc-report` was one until ADR-135 removed it.
#
# The direction that fails silently is a NEW job written this way. A gate whose
# exit is discarded in YAML reports OK on every push, and the pipe carries on to
# the next job, so it is indistinguishable from a passing gate for exactly the
# reason a glob-skipped job is (see this module's docstring). Sizing, budget
# ratchets, and the container clamp all still apply to it, so nothing else in
# this suite notices.
#
# Issue #5636 (D17 item 2) moved two of them onto one mechanism. The job now
# runs its command through `scripts/ci/report_advisory_result.py run`, which
# exits 0 whatever the command returns and prints a typed result line. That is
# still a job that cannot fail, so it stays declared here, and the helper's
# name is a second marker of a swallow beside `||`. `--propagate-errors` marks a
# ruff job that still fails on a crash, so it is not a swallower.
EXIT_SWALLOWING_PREPUSH_JOBS = frozenset({"branch-config-prune-report"})
_ADVISORY_REPORTER = "scripts/ci/report_advisory_result.py"


def _discards_exit_status(job: dict[str, Any]) -> bool:
    run = str(job.get("run", ""))
    swallows_all = _ADVISORY_REPORTER in run and "--propagate-errors" not in run
    return "||" in run or swallows_all


class TestNonBlockingJobsAreDeclaredNotDiscovered:
    """ADR-104 rule 9: state the mechanism next to the job."""

    def test_only_known_jobs_discard_their_exit_status(self) -> None:
        discarding = {
            str(job.get("name")) for job in _all_jobs("pre-push") if _discards_exit_status(job)
        }
        unexpected = discarding - EXIT_SWALLOWING_PREPUSH_JOBS
        assert unexpected == set(), (
            f"{sorted(unexpected)} discard a non-zero exit with `||` or the advisory reporter in "
            "lefthook.yml, so they cannot fail a push and nothing in the "
            "script they run says so. Either make the job blocking, or add it "
            "to EXIT_SWALLOWING_PREPUSH_JOBS with the issue that decided it "
            "and check the placement question in ADR-104 rule 9: a job that "
            "cannot fail earns a local slot only if a developer acts on its "
            "output before the PR exists."
        )

    def test_every_declared_swallower_still_swallows(self) -> None:
        """Negative control: the entry above is not stale.

        If `branch-config-prune-report` were made blocking, the assertion above would
        still pass while the allowlist quietly documented the wrong thing.
        """
        for name in EXIT_SWALLOWING_PREPUSH_JOBS:
            job = _job_named("pre-push", name)
            assert job is not None, f"{name!r} is missing from pre-push."
            assert _discards_exit_status(job), (
                f"{name!r} no longer discards its exit status. If it is a "
                "blocking gate now, drop it from EXIT_SWALLOWING_PREPUSH_JOBS "
                "and size its cap as a gate rather than as a reporter."
            )


# Templates that hand a job the pre-push file list (lefthook 2.2.2).
_FILE_TEMPLATES = ("{push_files}", "{files}", "{all_files}", "{staged_files}")
_BRACES = re.compile(r"\{([^{}]*)\}")


def _expand_braces(pattern: str) -> list[str]:
    """Expand ``{a,b}`` alternatives, which pathlib matching does not support."""
    match = _BRACES.search(pattern)
    if match is None:
        return [pattern]
    head, tail = pattern[: match.start()], pattern[match.end() :]
    return [
        expanded
        for option in match.group(1).split(",")
        for expanded in _expand_braces(f"{head}{option}{tail}")
    ]


def _globs(job: dict[str, Any]) -> list[str]:
    value = job.get("glob")
    if value is None:
        return []
    return [value] if isinstance(value, str) else list(value)


def _matches(path: str, pattern: str) -> bool:
    """Doublestar match, as `glob_matcher: doublestar` sets: `**` spans zero or more dirs."""
    return any(PurePosixPath(path).full_match(item) for item in _expand_braces(pattern))


def _placeholder_leaks(jobs: list[dict[str, Any]]) -> list[str]:
    leaks: list[str] = []
    for job in jobs:
        name = job.get("name", "an unnamed job")
        for pattern in _globs(job):
            if _matches(push_file_list.PLACEHOLDER, pattern):
                leaks.append(f"{name!r} glob {pattern!r} matches the placeholder")
        run = str(job.get("run", ""))
        if any(template in run for template in _FILE_TEMPLATES) and not _globs(job):
            leaks.append(f"{name!r} takes a file template with no glob")
    return leaks


class TestThePlaceholderReachesNoFileScopedJob:
    """Issue #6884: a push that changes no file passes the runner's placeholder."""

    def test_no_pre_push_job_sees_the_placeholder(self) -> None:
        assert _placeholder_leaks(_all_jobs("pre-push")) == []

    @pytest.mark.parametrize("pattern", ["**", "*", ".*", ".lefthook-*", "{*.py,*}"])
    def test_a_glob_that_matches_the_placeholder_is_caught(self, pattern: str) -> None:
        job = {"name": "synthetic", "run": "echo {push_files}", "glob": pattern}
        assert _placeholder_leaks([job]) == [
            f"'synthetic' glob {pattern!r} matches the placeholder"
        ]

    @pytest.mark.parametrize("template", _FILE_TEMPLATES)
    def test_a_file_template_without_a_glob_is_caught(self, template: str) -> None:
        job = {"name": "synthetic", "run": f"echo {template}"}
        assert _placeholder_leaks([job]) == ["'synthetic' takes a file template with no glob"]

    @pytest.mark.parametrize(
        ("path", "pattern", "expected"),
        [
            ("a.py", "**/*.py", True),
            ("src/a.py", "**/*.py", True),
            (".github/workflows/x.yaml", ".github/workflows/**/*.{yml,yaml}", True),
            ("a.md", "**/*.py", False),
        ],
    )
    def test_the_matcher_follows_doublestar(self, path: str, pattern: str, expected: bool) -> None:
        assert _matches(path, pattern) is expected
