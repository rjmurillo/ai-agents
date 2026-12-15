"""Tests for the anchor, the stamp, and the stamp arguments of the report builder.

Every count line carries a commit SHA and an ISO date.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from evals.workflow_value import (
    wv_report,
    wv_report_notes,
    wv_score,
)
from tests.evals.workflow_value_gate_support import (
    DATE,
    DRAFT,
    FREEZE,
    FROZEN,
    SHA_AND_DATE,
    STAMP,
    TASKS,
    _complete,
    _line,
    _render,
)
from tests.evals.workflow_value_replicate_support import task_hashes
from tests.evals.workflow_value_support import report_row as _run
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from evals.workflow_value.wv_types import Doc


def test_anchor_holds_a_sha_and_the_date() -> None:
    verify_equal(wv_report_notes.anchor(FROZEN, STAMP), f"(at {FREEZE[:10]}, {DATE})")
    draft = wv_report_notes.anchor(DRAFT, wv_report_notes.Stamp(None, DATE))
    verify_equal(draft, f"(at {DRAFT['arm_commit'][:10]}, {DATE})")


def test_every_count_line_of_the_report_carries_the_anchor() -> None:
    rows = _complete()[1:]
    slot = wv_score.expected_slots(DRAFT, TASKS)[5]
    rows.extend([_run(slot, attempt=1, void="provider error: x"), _run(slot, attempt=2)])
    text = _render(rows)
    starts = ["Coverage:", "Missing slots", "Discarded attempts:", "Attempts by void cause:"]
    starts.extend(["Counts of attempts", "Run health per harness"])
    for start in starts:
        verify(SHA_AND_DATE.search(_line(text, start)) is not None, _line(text, start))


def test_header_of_a_frozen_protocol_names_both_commits_and_the_date() -> None:
    header = _line(_render(_complete(), FROZEN), "Protocol frozen")
    for part in (FREEZE[:10], DRAFT["arm_commit"][:10], DATE):
        verify(part in header, header)


def test_header_of_a_draft_protocol_says_pilot() -> None:
    text = _render(_complete())
    verify("protocol not frozen" in text, text[:400])
    verify("pilot, not a scored run" in text, text[:400])
    verify("Protocol frozen" not in text, text[:400])


def _argv(folder: Path, protocol: Doc, *extra: str) -> list[str]:
    rows = folder / "runs.jsonl"
    rows.write_text("".join(json.dumps(r) + "\n" for r in _complete()), encoding="utf-8")
    (folder / "protocol.json").write_text(json.dumps(protocol), encoding="utf-8")
    out = folder / "out"
    base = ["--rows", str(rows), "--protocol", str(folder / "protocol.json"), "--out", str(out)]
    return [*base, *extra]


def test_main_needs_both_stamp_arguments_for_a_frozen_protocol(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    refused = 2
    for extra in ((), ("--date", DATE), ("--freeze-commit", FREEZE)):
        verify_equal(wv_report.main(_argv(tmp_path, FROZEN, *extra)), refused)
    verify("needs --freeze-commit and --date" in capsys.readouterr().err, "no reason")
    verify(not (tmp_path / "out").exists(), "no report without the stamp")
    hashed = {**FROZEN, "frozen": {"files": task_hashes()}}
    verify_equal(
        wv_report.main(_argv(tmp_path, hashed, "--freeze-commit", FREEZE, "--date", DATE)), 0
    )
    text = (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
    verify(f"Protocol frozen at commit {FREEZE[:10]}" in text, text[:300])


def test_main_refuses_a_malformed_stamp(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    refused = 2
    for extra in (("--date", "15/12/2026"), ("--date", "2026-13-40"), ("--freeze-commit", "xyz")):
        verify_equal(wv_report.main(_argv(tmp_path, DRAFT, *extra)), refused)
    verify("--date must be YYYY-MM-DD" in capsys.readouterr().err, "no reason")


def test_main_takes_a_draft_protocol_with_no_stamp(tmp_path: Path) -> None:
    verify_equal(wv_report.main(_argv(tmp_path, DRAFT, "--no-splits")), 0)
    text = (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
    verify(SHA_AND_DATE.search(_line(text, "Coverage:")) is not None, _line(text, "Coverage:"))
