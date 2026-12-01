"""Tests for scripts/ci/write_pr_maintenance_summary.py."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

import scripts.ci.write_pr_maintenance_summary as wpms

# ---------------------------------------------------------------------------
# build_next_steps
# ---------------------------------------------------------------------------


_ASK = "answer the review comments and give the merge verdict"


def _require(condition, message=""):
    if not condition:
        pytest.fail(message or "requirement failed")


def _extract_pr_numbers(text, capsys):
    # Run the context extractor the single-PR workflow runs at Step -1.2.
    path = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "claude"
        / "skills"
        / "github"
        / "scripts"
        / "utils"
        / "extract_github_context.py"
    )
    spec = importlib.util.spec_from_file_location("extract_github_context_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    capsys.readouterr()
    code = module.main(["--text", text, "--require-pr"])
    if code != 0:
        return []
    return json.loads(capsys.readouterr().out)["pr_numbers"]


def test_build_next_steps_single_pr(capsys):
    prs = [{"number": 42, "reason": "stale review"}]
    result = wpms.build_next_steps(prs)
    assert "### Next Steps" in result
    assert f"| #42 | stale review | `/pr-comment-responder PR 42: {_ASK}` |" in result
    out = capsys.readouterr().out
    assert "::notice::Action required for PRs: #42" in out
    assert f"Run: /pr-comment-responder PR 42: {_ASK}" in out


def test_build_next_steps_multiple_prs(capsys):
    prs = [{"number": 1, "reason": "r1"}, {"number": 2, "reason": "r2"}]
    result = wpms.build_next_steps(prs)
    assert f"| #1 | r1 | `/pr-comment-responder PR 1: {_ASK}` |" in result
    assert f"| #2 | r2 | `/pr-comment-responder PR 2: {_ASK}` |" in result
    out = capsys.readouterr().out
    assert f"Run: /pr-comment-responder PR 1, PR 2: {_ASK}" in out


def test_build_next_steps_never_emits_a_bare_pr_number(capsys):
    """A bare number fails the extractor and skips the completion gate."""
    result = wpms.build_next_steps([{"number": 1234, "reason": "r"}])
    out = capsys.readouterr().out
    _require("/pr-comment-responder 1234" not in result)
    _require("/pr-comment-responder 1234" not in out)


def test_the_extractor_rejects_the_old_bare_number_form(capsys):
    _require(_extract_pr_numbers("1234", capsys) == [])


def test_build_next_steps_request_survives_the_context_extractor(capsys):
    """The emitted request must name a PR the single-PR workflow can extract."""
    wpms.build_next_steps([{"number": 7, "reason": "a"}, {"number": 8, "reason": "b"}])
    out = capsys.readouterr().out
    run_line = next(line for line in out.splitlines() if line.startswith("Run: "))
    request = run_line.removeprefix("Run: /pr-comment-responder ")
    _require(_extract_pr_numbers(request, capsys) == [7, 8], request)
    _require("merge verdict" in request, request)


# ---------------------------------------------------------------------------
# main - config error
# ---------------------------------------------------------------------------


def test_main_missing_summary_path(monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert wpms.main() == wpms.EXIT_CONFIG


# ---------------------------------------------------------------------------
# main - no SUMMARY_JSON
# ---------------------------------------------------------------------------


def test_main_empty_summary_json(tmp_path, monkeypatch):
    summary_file = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))
    monkeypatch.delenv("SUMMARY_JSON", raising=False)
    assert wpms.main() == wpms.EXIT_SUCCESS
    assert not summary_file.exists()


# ---------------------------------------------------------------------------
# main - invalid JSON
# ---------------------------------------------------------------------------


def test_main_invalid_json(tmp_path, monkeypatch):
    summary_file = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))
    monkeypatch.setenv("SUMMARY_JSON", "not json")
    assert wpms.main() == wpms.EXIT_SUCCESS
    assert not summary_file.exists()


# ---------------------------------------------------------------------------
# main - no agent-controlled PRs
# ---------------------------------------------------------------------------


def test_main_no_agent_controlled_prs(tmp_path, monkeypatch):
    summary_file = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))
    data = {"prs": [{"number": 5, "category": "stale", "reason": "old"}]}
    monkeypatch.setenv("SUMMARY_JSON", json.dumps(data))
    assert wpms.main() == wpms.EXIT_SUCCESS
    assert not summary_file.exists()


# ---------------------------------------------------------------------------
# main - writes next steps for agent-controlled PRs
# ---------------------------------------------------------------------------


def test_main_writes_next_steps(tmp_path, monkeypatch):
    summary_file = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))
    data = {
        "prs": [
            {"number": 10, "category": "agent-controlled", "reason": "needs review"},
            {"number": 11, "category": "stale", "reason": "old"},
            {"number": 12, "category": "agent-controlled", "reason": "unresolved"},
        ]
    }
    monkeypatch.setenv("SUMMARY_JSON", json.dumps(data))
    assert wpms.main() == wpms.EXIT_SUCCESS
    content = summary_file.read_text(encoding="utf-8")
    assert "### Next Steps" in content
    assert f"| #10 | needs review | `/pr-comment-responder PR 10: {_ASK}` |" in content
    assert f"| #12 | unresolved | `/pr-comment-responder PR 12: {_ASK}` |" in content
    # Stale PR should NOT be in next steps
    assert "#11" not in content


def test_main_appends_to_existing_file(tmp_path, monkeypatch):
    summary_file = tmp_path / "summary.md"
    summary_file.write_text("existing content\n", encoding="utf-8")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))
    data = {"prs": [{"number": 3, "category": "agent-controlled", "reason": "r"}]}
    monkeypatch.setenv("SUMMARY_JSON", json.dumps(data))
    wpms.main()
    content = summary_file.read_text(encoding="utf-8")
    assert content.startswith("existing content")
    assert "### Next Steps" in content
