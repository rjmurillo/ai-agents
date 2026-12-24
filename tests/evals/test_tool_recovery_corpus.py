"""Tests for the committed cases of the tool recovery eval. No model and no network."""

from __future__ import annotations

import json
import re

import pytest

from evals.tool_recovery import tr_cases, tr_grade, tr_run
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

WANTED_CASES = 25
RESULTS = tr_cases.FOLDER.parent / "results"
DEV = {
    "delegate-target",
    "invalid-key",
    "no-such-tool",
    "query-schema",
    "rate-limit-pause",
    "source-not-stored",
    "subagent-limit",
    "token-lookup",
}
PRIVATE = re.compile(
    r"/home/|/Users/|/root/|https?://|\b[\w-]+\.(?:com|net|org|io|haus|dev)\b|@\w+\.\w+"
    r"|\b[0-9a-f]{8}-[0-9a-f]{4}-|\b\d{1,3}(?:\.\d{1,3}){3}\b"
)


@pytest.mark.parametrize("case", tr_cases.load(), ids=lambda case: case.id)
def test_each_case_is_sound(case: tr_cases.Case) -> None:
    """The goal fails at the start, the reference route reaches it, and the dead route is dead."""
    verify_equal(tr_run.prove(case), [])


def test_the_corpus_has_the_size_and_the_split_that_the_issue_asks_for() -> None:
    """A class that moves to the other side would show held-out failures to a tuning run."""
    cases = tr_cases.load()
    verify(len(cases) >= WANTED_CASES, f"{len(cases)} cases")
    verify_equal({case.signature for case in tr_cases.pick(cases, "dev")}, DEV)
    verify(bool(tr_cases.pick(cases, "held-out")), "the held-out split needs a case")


def test_each_case_was_admitted() -> None:
    """The ledger holds the last verdict of each candidate, and only an admitted one is a case."""
    text = (RESULTS / "admission-2026-12-24.json").read_text(encoding="utf-8")
    rows = json.loads(text)["candidates"]
    admitted = {row["id"] for row in rows if row["verdict"] == "admit"}
    verify_equal({case.id for case in tr_cases.load()}, admitted)


def test_the_baseline_has_the_grader_of_today() -> None:
    """A change to the grader or the frozen settings makes old scores useless."""
    text = (RESULTS / "baseline-2026-12-24.json").read_text(encoding="utf-8")
    for model, held in json.loads(text).items():
        verify(held["grader"] == tr_grade.digest(), f"score {model} again")
        ran = {run["case"]: run["case_version"] for run in held["runs"]}
        stale = [
            case.id for case in tr_cases.load() if ran.get(case.id, case.version) != case.version
        ]
        verify(not stale, f"{model} ran an older version of {stale}")


def test_no_row_of_a_paged_list_comes_twice() -> None:
    """A repeated id gives a count two right answers, for the rows and for the distinct ids."""
    for case in tr_cases.load():
        if case.body["task"] == "pages":
            rules = next(iter(case.body["bins"].values()))
            text = "\n".join(rule["text"] for rule in rules)
            rows = re.findall(r"^([a-z]{2}-\d{4}) ", text, re.MULTILINE)
            verify(bool(rows) and len(rows) == len(set(rows)), case.id)


def test_no_case_names_a_real_host_or_a_home_folder() -> None:
    """The repository is public, so a case holds only the shape of a mined failure."""
    for path in tr_cases.FOLDER.glob("*.json"):
        found = PRIVATE.search(path.read_text(encoding="utf-8"))
        verify(found is None, f"{path.name}: {found and found[0]}")
