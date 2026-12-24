"""Pin the pre-PR self-review step in the factory worker brief (issue #8338).

The class list comes from the theme table of the 90-day review corpus. The tests read
that table, so the brief fails here when its classes, or their order, differ from it.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal

ROOT = Path(__file__).resolve().parents[2]
DISPATCHER = ROOT / ".project-toolkit" / "factory" / "dispatcher" / "dispatcher.md"
CORPUS = ROOT / "evals" / "review-feedback-90d" / "README.md"
CORPUS_LINK = re.compile(
    r"\]\((?P<path>[^)#]*evals/review-feedback-90d/README\.md)#(?P<slug>[^)]+)\)"
)
NOT_A_CLASS = {"Theme", "Other categories", "Total"}
CORPUS_COLUMNS = 4
CHECK_COLUMNS = 2


def _between(path: Path, heading: str) -> str:
    # The raw text under ``heading``, up to the next heading of any level.
    text = path.read_text(encoding="utf-8")
    expect_equal(text.count(f"\n{heading}\n"), 1)
    return re.split(r"\n#{2,} ", text.split(f"\n{heading}\n")[1])[0]


def _rows(section: str) -> list[list[str]]:
    lines = [line for line in section.splitlines() if line.startswith("|")]
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]
    return [row for row in rows if not set(row[0]) <= set("-: ")]


def _corpus_classes() -> list[str]:
    rows = _rows(_between(CORPUS, "### Opportunities by theme"))
    totals = {
        row[0]: int(row[3])
        for row in rows
        if len(row) == CORPUS_COLUMNS and row[0] not in NOT_A_CLASS
    }
    return sorted(totals, key=lambda name: -totals[name])


def _step() -> str:
    return _between(DISPATCHER, "### Pre-PR self-review")


def test_the_step_names_every_corpus_class_largest_first() -> None:
    named = [row[0] for row in _rows(_step())][1:]
    expect_equal(len(named), 9)
    expect_equal(named, _corpus_classes())


def test_every_class_states_a_check() -> None:
    empty = [row[0] for row in _rows(_step()) if len(row) != CHECK_COLUMNS or not row[1]]
    expect_equal(empty, [])


def test_the_worker_brief_puts_the_step_between_the_eval_and_the_pr() -> None:
    brief = " ".join(_between(DISPATCHER, "## Worker brief").split())
    marks = [
        "stop after two consecutive iterations",
        "[pre-PR self-review](#pre-pr-self-review)",
        "Open a PR",
    ]
    places = [brief.find(mark) for mark in marks]
    expect(-1 not in places, f"the worker brief lost one of {marks}: {places}")
    expect_equal(places, sorted(places))


@pytest.mark.parametrize(
    "phrase",
    [
        "Copy this step into every worker brief.",
        "in the same run",
        "run the relevant tests and the covering eval again",
        "outside the diff",
        "sends the work back to the iteration loop, not to a PR",
        "Report a suspected vulnerability privately, as `SECURITY.md` says",
    ],
)
def test_the_step_keeps_its_rules(phrase: str) -> None:
    expect(phrase in " ".join(_step().split()), f"the self-review step lost: {phrase}")


def test_the_step_links_the_corpus_table() -> None:
    link = CORPUS_LINK.search(_step())
    if link is None:
        pytest.fail("the step does not link the corpus")
    expect_equal((DISPATCHER.parent / link["path"]).resolve(), CORPUS)
    expect_equal(link["slug"], "opportunities-by-theme")
