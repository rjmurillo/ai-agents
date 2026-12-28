"""Replay the factory entry points with IO fixtures and score ten expected outcomes."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts.factory import improvement_loop, loop_queue
from scripts.friction_judge import __main__ as judge
from scripts.friction_judge import cycle, sources
from tests.lib.expectations import expect, expect_equal

SEEDS = [
    ("V001", "settled threads", "#maintainer-review-before-settling"),
    ("V002", "merge approval", "#lights-out-escalation"),
    ("V003", "manual restarts", "#quota-outage-mode"),
    ("V004", "skipped it silently", "#the-blockedhuman-label"),
]
LEDGER = ".project-toolkit/factory/violations.yaml"
PROSE_ONLY = """\
schema: factory-violations/v1
violations:
  - id: V001
    title: A status-only sweep settled threads with outstanding work
    rule: .project-toolkit/factory/protocol.md#maintainer-review-before-settling
    status: closed
    occurrences:
      - date: '2026-12-19'
        evidence: The sweep left a hand-back outstanding.
        refs: [https://github.com/rjmurillo/ai-agents/issues/8278]
    structural_fix: Gate settlement on a verified disposition for every item.
    verification: Exercise settlement with a missing hand-back and a valid successor.
    prose_fix: [.project-toolkit/factory/protocol.md]
    enforcement: [.project-toolkit/factory/protocol.md]
    closed_by: https://github.com/rjmurillo/ai-agents/pull/8279
    closure_evidence:
      head_sha: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
      run: https://github.com/rjmurillo/ai-agents/actions/runs/12345
      result: passed
"""


@pytest.fixture(params=("judge", "loop"))
def consumer(request, monkeypatch, capsys, tmp_path):
    """Replay the CLI with only external data acquisition replaced.

    Returns:
        A callable that returns the exit code and decoded JSON.
    """
    now = datetime(2026, 12, 22, tzinfo=UTC)
    if request.param == "judge":
        monkeypatch.setattr(cycle, "_read_ledger", Mock(return_value=(None, [])))
        monkeypatch.setattr(judge.GitHub, "list_issues", Mock(return_value=[]))
        monkeypatch.setattr(sources, "read_hub", Mock(return_value=sources.SourceResult([], "ok")))
        monkeypatch.setattr(
            sources, "read_actions", Mock(return_value=sources.SourceResult([], "ok"))
        )
        monkeypatch.setattr(
            sources,
            "read_transcripts",
            Mock(return_value=sources.TranscriptResult([], "ok", [], 0)),
        )
        entry_point = judge.main
        args = ["scan", "--run-dir", str(tmp_path / "scan")]
    else:
        monkeypatch.setattr(loop_queue, "utc_now", Mock(return_value=now))
        monkeypatch.setattr(
            loop_queue.github,
            "current_repo",
            Mock(return_value=SimpleNamespace(owner="rjmurillo", repo="ai-agents")),
        )
        monkeypatch.setattr(loop_queue.github, "fetch_issues", Mock(return_value=[]))
        monkeypatch.setattr(
            loop_queue,
            "open_ledger",
            Mock(return_value=SimpleNamespace(read=SimpleNamespace(records=[]))),
        )
        entry_point = improvement_loop.main
        args = ["queue"]

    def run():
        code = entry_point(args)
        output = capsys.readouterr()
        return code, json.loads(output.out or output.err)

    return run


@pytest.mark.parametrize(("identifier", "failure", "rule"), SEEDS)
def test_seed_reaches_consumer(consumer, identifier, failure, rule):
    code, output = consumer()
    expect_equal(code, 0)
    entries = {row["id"]: row for row in output.get("violations", ())}
    expect(identifier in entries, f"{identifier} missing from consumer output")
    entry = entries[identifier]
    expect(entry["status"] in {"open", "closed"}, "the incident status is invalid")
    expect(failure in entry["title"], "the incident title does not describe the failure")
    expect(entry["rule"].endswith(rule), "the incident points to another rule")
    expect(entry["structural_fix"].strip(), "the structural fix is missing")
    expect(entry["verification"].strip(), "the proof requirement is missing")
    expect(entry["occurrences"][0]["refs"], "the incident evidence is missing")


@pytest.mark.parametrize("invalid", ["missing", "prose-only"])
def test_bad_ledger_stops_consumer(consumer, monkeypatch, invalid):
    read_text = Path.read_text

    def read(path, *args, **kwargs):
        if path.as_posix().endswith(LEDGER):
            if invalid == "missing":
                raise FileNotFoundError(LEDGER)
            return PROSE_ONLY
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    code, output = consumer()
    expect(code in {1, 2}, f"expected a ledger error, got {code}")
    expect("violations" in output["error"].lower(), "the error does not name the ledger")
    marker = "V001" if invalid == "prose-only" else "violations.yaml"
    expect(marker in str(output), f"the error omits {marker}")
