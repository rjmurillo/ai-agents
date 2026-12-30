"""Tests of the rules for the frozen assets that grade an agent."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.grading.conftest import on_main, plan_of
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from tests.recheck.small_repo import Repo


@pytest.mark.parametrize(
    "path",
    [
        "evals/skills/a/S1/graders/one.md",
        "evals/skills/a/S1/prompt.md",
        "evals/skills/a/split.json",
        "evals/agents/a/verdict-1/reason-signal.json",
        "evals/agent-verdict-sources/a.json",
        "evals/pilot/fixtures/pilot.json",
        "evals/draft/cases/one.json",
        "evals/rate/corpus.json",
        "evals/rate/corpus/one/task.md",
        "evals/rate/replay-cases.jsonl",
        "evals/rate/labels.json",
        "evals/route/queries.json",
        "evals/route/more-scenarios.json",
        "evals/route/scenarios/one/task.md",
        "evals/skill-cases/a/cases.json",
        "evals/value/protocol.json",
        "evals/rate/results/baseline-1.json",
        "evals/route/changed.json",
        "evals/value/splits.json",
        "evals/value/tasks.json",
        "evals/value/an-input-of-a-new-kind.csv",
        "evals/rate/fixtures/README.md",
        "evals/rate/results/one.jsonl",
        "evals/rate/runs/one.jsonl",
        "evals/reports/a/changed.json",
        "evals/_archive/a/old.json",
        ".project-toolkit/factory/cradle/scenarios/a.json",
    ],
)
def test_an_edit_of_a_frozen_asset_needs_a_ruling(repo: Repo, path: str) -> None:
    on_main(repo, {path: "one\n"})
    repo.commit({path: "two\n"})

    plan = plan_of(repo)

    reasons = {path: ["it is a frozen asset that grades an agent"]}
    expect_equal((plan.restore, dict(plan.reasons), dict(plan.run)), ([path], reasons, {}))


@pytest.mark.parametrize(
    "path",
    [
        "evals/agents/run.py",
        "evals/rate/README.md",
        "evals/reports/a/REPORT.md",
        "evals/skills/ledger.jsonl",
    ],
)
def test_a_guide_a_log_and_code_are_not_frozen(repo: Repo, path: str) -> None:
    on_main(repo, {path: "one\n"})
    repo.commit({path: "two\n"})

    plan = plan_of(repo)

    expect_equal((plan.restore, dict(plan.reasons)), ([], {}))


@pytest.mark.parametrize(
    ("path", "joins"),
    [
        ("evals/skills/a/S1/graders/two.md", True),
        ("evals/pilot/fixtures/more/task.json", True),
        ("evals/pilot/corpus/more/scenario.json", True),
        ("evals/skills/a/S2/graders/one.md", False),
        ("evals/skills/a/S2/prompt.md", False),
        ("evals/reports/one/later.json", False),
        ("evals/pilot/results/later.json", False),
        ("evals/pilot/later.json", True),
        ("evals/pilot/corpus/runs/later.json", True),
    ],
)
def test_a_new_frozen_asset_in_an_eval_that_exists_needs_a_ruling(
    repo: Repo, path: str, *, joins: bool
) -> None:
    old = [
        "skills/a/S1/graders/one.md",
        "pilot/fixtures/old/task.json",
        "pilot/corpus/old.json",
        "pilot/results/old.json",
        "reports/one/old.json",
    ]
    on_main(repo, {f"evals/{name}": "x\n" for name in old})
    repo.commit({path: "x\n"})

    plan = plan_of(repo)

    expect_equal((path in plan.left_out, path in plan.reasons), (joins, joins))
