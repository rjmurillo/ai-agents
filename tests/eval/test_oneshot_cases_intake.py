"""Tests for the intake of one-shot cases (issue #8331)."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

import pytest

from scripts.oneshot_cases import intake
from tests.eval.oneshot_cases_support import SOURCE
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from scripts.oneshot_cases.rules import Record
    from scripts.oneshot_cases.solve import Finished

SHA = "a" * 40
PR = 8000
PRIVATE = "private words"
MENTION = "see @/etc/hostname"
SECURITY = {"id": "R1", "defect_class": "security"}


def thread(path: str, number: int) -> Record:
    url = f"https://github.com/o/r/pull/1#discussion_r{number}"
    opening = {"author": {"login": "me"}, "body": "A real defect.", "url": url}
    reply = {"author": {"login": "me"}, "body": "Fixed in abcdef1234.", "url": url + "0"}
    comments = [{**opening, "originalCommit": {"oid": SHA}}, reply]
    return {"path": path, "line": 1, "isResolved": True, "comments": comments}


def dump(*threads: Record) -> Record:
    pr = {"number": PR, "baseRefOid": SHA, "author": {"login": "me"}, "title": "t"}
    pr |= {"mergedAt": "2026-12-01T00:00:00Z", "reviewThreads": list(threads)}
    return {"mined_on": "2026-12-24", "pull_requests": [pr]}


def git(args: tuple[str, ...]) -> str | None:
    return {"rev-parse": SHA, "show": SOURCE, "merge-base": SHA}.get(args[0], "")


def test_an_accepted_finding_on_source_after_the_frozen_window_is_kept() -> None:
    mined = dump(thread(SOURCE, 1), thread("docs/a.md", 2))
    rows, funnel = intake.admit(mined, sys.maxsize, git)
    expect_equal([(r["id"], r["split"], r["merged"]) for r in rows], [("R1", "heldout", True)])
    expect_equal(funnel, {"threads": 2, "accepted": 2, "on_source": 1, "admitted": 1})


@pytest.mark.parametrize(("last_pr", "kept"), [(PR - 1, 0), (PR, 1)])
def test_only_a_pull_request_past_the_last_one_is_left_out(last_pr: int, kept: int) -> None:
    rows, funnel = intake.admit(dump(thread(SOURCE, 1)), last_pr, git)
    expect_equal((len(rows), funnel["threads"]), (kept, kept))


def test_a_fix_that_git_cannot_find_is_counted_not_kept() -> None:
    rows, funnel = intake.admit(dump(thread(SOURCE, 1)), sys.maxsize, lambda _: None)
    expect_equal((rows, funnel["fix_unresolved"]), ([], 1))


def answer(*labels: Record, text: str = "") -> str:
    said = text or json.dumps(list(labels))
    return json.dumps({"type": "result", "result": said, "total_cost_usd": 0.5}) + "\n"


def admitted(body: str = PRIVATE) -> list[Record]:
    row: Record = dict.fromkeys((*intake.FINDING_KEYS, *intake.TEXT_KEYS))
    row |= {"merged": True, "first_reply": "Fixed.", "body": body, "path": SOURCE}
    return [{**row, "id": "R1", "url": "u/R1"}]


def test_a_full_answer_is_read() -> None:
    told = intake.parse_labels(answer(SECURITY), admitted())
    expect_equal(told, ([{"url": "u/R1", "defect_class": "security"}], 0.5))


@pytest.mark.parametrize(
    "stdout",
    [
        "",
        "not json\n",
        answer(text="no list here"),
        answer(text='["R1"]'),
        answer({"id": "R2", "defect_class": "security"}),
        answer({"id": "R1", "defect_class": "invented"}),
        answer({"id": ["R1"], "defect_class": "security"}),
        answer(SECURITY, {**SECURITY, "defect_class": "logic-error"}),
    ],
)
def test_a_bad_answer_is_refused(stdout: str) -> None:
    with pytest.raises(intake.LabelError):
        intake.parse_labels(stdout, admitted())


def test_a_number_is_not_the_id_that_looks_the_same() -> None:
    batch = [{**admitted()[0], "id": "1"}]
    with pytest.raises(intake.LabelError, match="does not label the ids"):
        intake.parse_labels(answer({"id": 1, "defect_class": "security"}), batch)


def test_the_labeling_model_gets_the_text_and_no_tools() -> None:
    seen: list[str] = []

    def launch(
        argv: Sequence[str], _folder: Path, _env: Mapping[str, str], *, timeout: float
    ) -> Finished:
        expect_equal(timeout, intake.LABEL_TIMEOUT_SECONDS)
        seen.extend(argv)
        return 0, answer(SECURITY), "", ""

    intake.label_batch(admitted(f"{PRIVATE}, {MENTION}"), "m", launch)
    prompt = next(part for part in seen if PRIVATE in part)
    expect("@" not in prompt, "review text can name a local file for the CLI to read")
    expect_equal(seen[seen.index("--tools") + 1], "")


@pytest.mark.parametrize(
    ("body", "problem"),
    [(PRIVATE, "exit code 1"), ("x" * intake.MAX_PROMPT_BYTES, "too long")],
)
def test_a_call_that_cannot_answer_is_refused(body: str, problem: str) -> None:
    failed: Finished = (1, answer(SECURITY), "", "exit code 1")
    with pytest.raises(intake.LabelError, match=problem):
        intake.label_batch(admitted(body), "m", lambda *_, **_options: failed)


def test_findings_hold_no_review_text() -> None:
    rows = intake.finding_rows(admitted(), {"u/R1": SECURITY})
    expect(PRIVATE not in json.dumps(rows), "a finding holds review text")
    expect_equal(rows[0]["defect_class"], "security")
