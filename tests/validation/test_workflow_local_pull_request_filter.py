"""``workflow-local`` runs ``act`` only for a workflow that no pull request proves.

The fake stands in for the ``act`` runner only, so the real git range and the real
YAML trigger code run.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from scripts.validation import git_hook_policy as policy
from tests.lib.expectations import expect, expect_equal, expect_in

WORKFLOW = ".github/workflows/changed.yml"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("on: pull_request\n", True),
        ("on: [push, pull_request]\n", True),
        ("on:\n  pull_request:\n", True),
        ("on:\n  pull_request:\n    types: [opened, synchronize]\n", True),
        ("on:\n  pull_request:\n    branches: [main]\n", True),
        ("on:\n  pull_request:\n    branches: main\n", True),
        ("on:\n  pull_request:\n    branches: [main]\n    paths: ['src/**']\n", False),
        ("on:\n  pull_request:\n    branches: maintenance\n", False),
        ("on:\n  pull_request:\n    branches-ignore: [main]\n", False),
        ("on: push\n", False),
        ("on: [push]\n", False),
        ("on:\n  schedule:\n    - cron: '0 0 * * *'\n", False),
        ("on:\n  pull_request_target:\n", False),
        ("on:\n  pull_request:\n    types: [labeled]\n", False),
        ("on:\n  pull_request:\n    paths: ['src/**']\n", False),
        ("on:\n  pull_request:\n    paths-ignore: ['docs/**']\n", False),
        ("on:\n  pull_request:\n    branches: [release]\n", False),
        ("on:\n  pull_request: [opened]\n", False),
        ("on:\n  pull_request:\n    types:\n", False),
        ("on:\n  pull_request:\n    types: synchronize\n", True),
        ("on:\n  pull_request:\n    types: 5\n", False),
        ("on:\n  pull_request:\n    branches: 5\n", False),
        ("name: no trigger\n", False),
        ("- a list\n", False),
        ("on: [unclosed\n", False),
    ],
)
def test_only_a_trigger_that_no_pull_request_into_main_escapes_counts(
    tmp_path, text, expected
) -> None:
    workflow = tmp_path / "w.yml"
    workflow.write_text(text, encoding="utf-8")

    expect_equal(policy._runs_on_every_pull_request(workflow), expected)


def test_a_deleted_workflow_does_not_count(tmp_path) -> None:
    counts = policy._runs_on_every_pull_request(tmp_path / "absent.yml")
    expect(not counts, "an absent file counted as a workflow that CI runs")


@pytest.fixture
def act_calls(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Select every path as pushed.

    Returns:
        Each ``act`` runner call.
    """
    calls: list[list[str]] = []

    def fake(command, _root, **_kwargs) -> SimpleNamespace:
        calls.append([str(part) for part in command])
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(policy, "_select_pushed_workflows", lambda paths, _root: list(paths))
    monkeypatch.setattr(policy, "_run_command", fake)
    return calls


@pytest.mark.parametrize(
    ("trigger", "runs"), [("pull_request", 0), ("schedule", 1)], ids=["ci-runs-it", "ci-cannot"]
)
def test_act_runs_only_when_no_pull_request_does(
    tmp_path, act_calls, capsys, trigger, runs
) -> None:
    path = tmp_path / WORKFLOW
    path.parent.mkdir(parents=True)
    path.write_text(f"on:\n  {trigger}:\n", encoding="utf-8")

    expect_equal(policy.run_workflow_local([WORKFLOW], tmp_path), 0)

    expect_equal(len(act_calls), runs)
    if not runs:
        expect_in("the pull request runs 1 workflow(s)", capsys.readouterr().out)
