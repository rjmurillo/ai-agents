"""Path-filter wiring for the agent-skill discriminator workflow (issue #4087).

The gate reads the diff, so a path filter is the right shape for it
(`.claude/rules/ci-scripts.md`, "Path filters gate the diff, never the tree").
What a diff-shaped filter still has to do is name every file whose change can
alter the verdict. `check_agent_skill_discriminator.py` moved half its logic
into `agent_skill_discriminator_baseline.py` and the filter kept naming only
the first, so a PR touching only the helper matched nothing, `check-paths`
emitted `should-run-discriminator != 'true'`, and `skip-discriminator`
reported a fresh green tick in the checker's place. Nothing was inherited from
an earlier run; the tick asserted only that the diff looked uninteresting.

Asserted against the parsed object graph, never a substring of the YAML text,
per `rule-testing.md` MUST-9: a text match passes when the pattern
survives in a comment or a neighbouring job after the filter entry itself has
been deleted.
"""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.validation import check_agent_skill_discriminator as discriminator
from scripts.validation.agent_skill_discriminator_baseline import (
    DEFAULT_BASELINE_NAME,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_WORKFLOW = _REPO_ROOT / ".github" / "workflows" / "agent-skill-discriminator-check.yml"

# Every first-party module the checker's own logic lives in. A change to any
# one of them can move an agent's score, so a diff touching only that file
# must still run the gate.
_DISCRIMINATOR_SOURCES = (
    "scripts/validation/check_agent_skill_discriminator.py",
    "scripts/validation/agent_skill_discriminator_baseline.py",
    "scripts/validation/portability_*.py",
)


def _agent_filter_patterns() -> list[str]:
    """The parsed ``agents`` filter patterns from the paths-filter step.

    ``filters:`` is a YAML document nested inside a workflow string scalar, so
    it is parsed twice: once to reach the step, once to read the filter body.
    Both reads go through ``yaml.safe_load``; neither inspects raw text.
    """
    workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
    steps = workflow["jobs"]["check-paths"]["steps"]
    filter_steps = [
        step
        for step in steps
        if isinstance(step, dict) and str(step.get("uses", "")).startswith("dorny/paths-filter@")
    ]
    assert len(filter_steps) == 1, (
        f"Expected exactly one dorny/paths-filter step in check-paths, found "
        f"{len(filter_steps)} across {len(steps)} steps."
    )
    filters: dict[str, Any] = yaml.safe_load(filter_steps[0]["with"]["filters"])
    patterns = filters["agents"]
    assert isinstance(patterns, list) and patterns, (
        "The 'agents' filter parsed to something other than a non-empty list: "
        f"{patterns!r}. Every assertion below would pass vacuously."
    )
    return [str(pattern) for pattern in patterns]


class TestAgentFilterCoversTheCheckerSources:
    """The filter names every module the discriminator's verdict depends on."""

    def test_the_filter_output_gates_the_run(self) -> None:
        """The parsed filter is what decides whether the checker runs at all.

        Without this, a filter that covers every source proves nothing: the
        job could ignore ``steps.filter.outputs.agents`` entirely.
        """
        workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
        outputs = workflow["jobs"]["check-paths"]["outputs"]

        assert "steps.filter.outputs.agents" in outputs["should-run-discriminator"]
        assert (
            workflow["jobs"]["validate-discriminator"]["if"]
            == "needs.check-paths.outputs.should-run-discriminator == 'true'"
        )

    def test_every_discriminator_source_is_a_filter_pattern(self) -> None:
        patterns = _agent_filter_patterns()

        missing = [src for src in _DISCRIMINATOR_SOURCES if src not in patterns]

        assert not missing, (
            f"{len(missing)} of {len(_DISCRIMINATOR_SOURCES)} discriminator "
            f"source files are not named in the 'agents' path filter: "
            f"{missing}. A PR changing only such a file skips the gate and "
            f"the skip job reports success in its place. Filter holds: "
            f"{patterns}"
        )

    def test_every_named_source_pattern_exists_on_disk(self) -> None:
        """A filter entry naming a moved or deleted file gates nothing.

        The pattern list is the only place these paths are written down, so a
        rename that misses it fails open rather than loudly.
        """
        for source in _DISCRIMINATOR_SOURCES:
            if "*" in source:
                matches = list(_REPO_ROOT.glob(source))
                assert matches, (
                    f"{source} is named in _DISCRIMINATOR_SOURCES but matches "
                    "no files. Either the modules moved and the filter is now "
                    "stale, or this glob is wrong."
                )
            else:
                assert (_REPO_ROOT / source).is_file(), (
                    f"{source} is named in _DISCRIMINATOR_SOURCES but is not a "
                    "file. Either the module moved and the filter is now stale, "
                    "or this list is."
                )

    def test_the_agent_definition_roots_are_still_covered(self) -> None:
        """Control: the pre-existing agent-corpus patterns are untouched.

        Without it, deleting every agent pattern and leaving the two script
        entries would satisfy the test above.
        """
        patterns = _agent_filter_patterns()

        assert ".claude/agents/**.md" in patterns
        assert "templates/agents/**.shared.md" in patterns


_BASELINE = "scripts/validation/agent_skill_discriminator_baseline.json"
_CHECKER = "scripts/validation/check_agent_skill_discriminator.py"


def _checker_invocations() -> list[list[str]]:
    """Argument vectors of every run step in the gate job that calls the checker.

    Each ``run`` scalar is read from the parsed workflow and tokenized with
    ``shlex``, so a flag surviving only in a comment does not count.
    """
    workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
    steps = workflow["jobs"]["validate-discriminator"]["steps"]
    invocations = []
    for step in steps:
        run = step.get("run") if isinstance(step, dict) else None
        if not run:
            continue
        # Lines not naming the checker (shell continuations elsewhere in the
        # job) are skipped before tokenizing; shlex rejects a trailing "\".
        for line in str(run).splitlines():
            if _CHECKER not in line:
                continue
            argv = shlex.split(line, comments=True)
            if _CHECKER in argv:
                invocations.append(argv)
    return invocations


class TestGateRunsAgainstTheCommittedBaseline:
    """Issue #4087: the gate fails only on a score rise, not on old debt."""

    def test_both_run_modes_invoke_the_checker(self) -> None:
        """Control: the PR step and the scheduled full-corpus step both exist.

        Without it, deleting a step would satisfy the baseline test below.
        """
        invocations = _checker_invocations()

        assert len(invocations) == 2, invocations
        assert sum("--all" in argv for argv in invocations) == 1, invocations

    def test_every_checker_invocation_passes_the_baseline(self) -> None:
        for argv in _checker_invocations():
            assert "--baseline" in argv, (
                f"{argv} runs the plain score>=2 threshold, so a PR touching "
                "a pre-existing candidate fails for debt it did not cause."
            )
            assert argv[argv.index("--baseline") + 1] == _BASELINE, argv

    def test_ci_reads_the_file_update_baseline_writes(self) -> None:
        """``--update-baseline`` with no path writes the default name.

        If CI read a different path, a refreshed baseline would never reach
        the gate.
        """
        assert _BASELINE == f"scripts/validation/{DEFAULT_BASELINE_NAME}"
        assert (_REPO_ROOT / _BASELINE).is_file()

    def test_a_baseline_only_change_runs_the_gate(self) -> None:
        """A PR that edits only the baseline must not get the skip job's tick."""
        assert _BASELINE in _agent_filter_patterns()


def test_the_changed_file_step_lists_the_rendered_agents() -> None:
    """An edit to an included partial changes only the rendered agent (issue #8117)."""
    workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
    steps = workflow["jobs"]["validate-discriminator"]["steps"]
    script = next(step["run"] for step in steps if step.get("id") == "changed")
    listed = shlex.split(script, comments=True).count("src/claude/agents")

    branches = 2  # the git diff branch and the git ls-files branch
    if listed != branches:
        pytest.fail(f"both branches must list src/claude/agents, found {listed}")


def test_a_rendered_agent_change_starts_the_run() -> None:
    """The path filter names the rendered agents."""
    if "src/claude/agents/**.md" not in _agent_filter_patterns():
        pytest.fail("the filter does not list src/claude/agents")


def test_an_include_layout_source_scores_as_its_rendered_agent(tmp_path: Path) -> None:
    """A shared source that holds only a tag has no body of its own to score."""
    table = "---\nname: widget\n---\n" + "| a | b |\n" * 10
    for rel, text in (
        ("templates/agents/widget.shared.md", "---\nrole: x\n---\n# W\n\n{{> widget-body}}\n"),
        ("src/claude/agents/widget.md", table),
    ):
        (tmp_path / rel).parent.mkdir(parents=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    index = discriminator.PipelineIndex({}, {})

    score = discriminator.score_agent(tmp_path, "templates/agents/widget.shared.md", index)

    if not score.c2:
        pytest.fail("the table in the rendered agent was not scored")


@pytest.mark.parametrize("with_link", [False, True])
def test_a_rendered_agent_is_scored_under_its_baseline_path(*, with_link: bool) -> None:
    """The baseline records the link path, and one agent is scored once."""
    link = ".claude/agents/architect.md"
    changed = [link] if with_link else ["src/claude/agents/AGENTS.md", "src/claude/rules/core.md"]

    observed = discriminator.filter_agent_paths([*changed, "src/claude/agents/architect.md"])

    if observed != [link]:
        pytest.fail(f"expected {[link]}, got {observed}")


class TestBodyEditsDoNotCancelRuns:
    """A body edit re-runs the check and cancels nothing (issue #7829)."""

    def test_body_edits_still_trigger_the_check(self) -> None:
        workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
        # PyYAML reads the bare key `on` as the boolean True.
        assert "edited" in workflow[True]["pull_request"]["types"]

        steps = workflow["jobs"]["validate-discriminator"]["steps"]
        envs = [step["env"] for step in steps if "PR_BODY" in step.get("env", {})]
        assert len(envs) == 1
        assert envs[0]["PR_BODY"] == "${{ github.event.pull_request.body }}"

    def test_the_scoring_step_can_read_the_current_body(self) -> None:
        """Edit runs overlap, so an older run must not score the body from its event."""
        workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
        steps = workflow["jobs"]["validate-discriminator"]["steps"]
        env = next(step["env"] for step in steps if "PR_BODY" in step.get("env", {}))

        assert env["PR_NUMBER"] == "${{ github.event.pull_request.number }}"
        assert env["GH_TOKEN"] == "${{ github.token }}"
        assert workflow["permissions"] == {"contents": "read", "pull-requests": "read"}

    def test_only_an_edited_run_gets_a_group_of_its_own(self) -> None:
        """The run id is unique, so no later run shares the group and cancels it."""
        workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
        shared = "${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}"
        own = "${{ github.event.action == 'edited' && format('-edited-{0}', github.run_id) || '' }}"

        assert workflow["concurrency"]["group"] == shared + own

    def test_a_push_still_cancels_the_run_on_the_older_commit(self) -> None:
        workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))

        assert workflow["concurrency"]["cancel-in-progress"] is True

    def test_no_job_skips_an_edited_run(self) -> None:
        """A skipped job would replace a failed result on the same commit with a pass."""
        jobs = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))["jobs"]
        # Exact conditions, so a new one of any kind fails here.
        changed_paths = "needs.check-paths.outputs.should-run-discriminator"
        assert {name: job.get("if") for name, job in jobs.items()} == {
            "check-paths": None,
            "validate-discriminator": f"{changed_paths} == 'true'",
            "skip-discriminator": f"{changed_paths} != 'true'",
        }

        manual_or_weekly = (
            "github.event_name != 'workflow_dispatch' && github.event_name != 'schedule'"
        )
        changed_files_only = "needs.check-paths.outputs.full-corpus != 'true'"
        steps = [step for name in jobs for step in jobs[name]["steps"]]
        conditions = [step["if"] for step in steps if "if" in step]
        assert conditions == [
            manual_or_weekly,
            changed_files_only,
            changed_files_only,
            "needs.check-paths.outputs.full-corpus == 'true'",
        ]
