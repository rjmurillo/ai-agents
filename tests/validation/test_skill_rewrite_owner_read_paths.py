"""`_unbound` and `_trust_unbound` read tracked paths with `git ls-files -z`.

Non-ASCII paths stay unquoted, and the `_trust` tree is bound to its allowed layout.
"""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path

import pytest

from tests.validation.skill_rewrite_helpers import _VALIDATION, commit, git, write

sys.path.insert(0, str(_VALIDATION))
guard = importlib.import_module("skill_rewrite_owner_read")


def _init_repo(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    write(tmp_path, "src/claude/.claude-plugin/plugin.json", "{}")
    write(tmp_path, "evals/agents/qa/verdict-S1/prompt.md", "prompt qa")
    write(tmp_path, "evals/agents/_trust/cases/oracle/prompt.md", "oracle")
    commit(tmp_path, "base")


def test_a_non_ascii_stray_file_is_refused_unquoted(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    write(tmp_path, "evals/agents/qa/caf\u00e9.md", "extra")
    commit(tmp_path, "non-ascii stray file")
    reason = guard.refusal(tmp_path, "qa", trust=False)
    if "outside the case layout" not in reason or "caf\u00e9.md" not in reason:
        pytest.fail(f"expected unquoted non-ASCII stray refusal, got {reason!r}")


def _trust_reason(tmp_path: Path) -> str:
    return str(guard.refusal(tmp_path, None, trust=True))


def test_a_non_ascii_trust_file_is_refused_unquoted(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    write(tmp_path, "evals/agents/_trust/cases/oracle/caf\u00e9.md", "extra")
    commit(tmp_path, "non-ascii trust file")
    reason = _trust_reason(tmp_path)
    if "outside the trust layout" not in reason or "caf\u00e9.md" not in reason:
        pytest.fail(f"expected unquoted non-ASCII trust refusal, got {reason!r}")


def test_the_allowed_trust_layout_is_accepted(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    write(tmp_path, "evals/agents/_trust/agents/zz-probe.md", "probe")
    write(tmp_path, "evals/agents/_trust/cases/known-bad/prompt.md", "bad")
    write(tmp_path, "evals/agents/_trust/cases/known-bad/graders/inverted.md", "grader")
    write(tmp_path, "evals/agents/_trust/cases/oracle/graders/token.md", "grader")
    commit(tmp_path, "trust layout")
    reason = _trust_reason(tmp_path)
    if reason:
        pytest.fail(f"refused the allowed trust layout: {reason!r}")


@pytest.mark.parametrize(
    "rel",
    [
        "evals/agents/_trust/README.md",
        "evals/agents/_trust/notes.json",
        "evals/agents/_trust/agents/other.md",
        "evals/agents/_trust/agents/zz-probe.md.bak",
        "evals/agents/_trust/agents/sub/zz-probe.md",
        "evals/agents/_trust/cases/oracle/notes.md",
        "evals/agents/_trust/cases/oracle/graders/sub/deep.md",
        "evals/agents/_trust/cases/oracle/graders/token.json",
        "evals/agents/_trust/cases/prompt.md",
        "evals/agents/_trust/cases/oracle/split.json",
    ],
)
def test_a_tracked_file_outside_the_trust_layout_is_refused(tmp_path: Path, rel: str) -> None:
    _init_repo(tmp_path)
    write(tmp_path, rel, "extra")
    commit(tmp_path, "stray trust file")
    reason = _trust_reason(tmp_path)
    if "outside the trust layout" not in reason or rel not in reason:
        pytest.fail(f"expected a trust layout refusal naming {rel}, got {reason!r}")


def test_a_trust_stray_file_does_not_refuse_an_agent_pass(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    write(tmp_path, "evals/agents/_trust/README.md", "extra")
    commit(tmp_path, "stray trust file")
    reason = str(guard.refusal(tmp_path, "qa", trust=False))
    if reason:
        pytest.fail(f"a trust stray file refused an agent pass: {reason!r}")


def test_a_trust_pass_lists_at_most_five_stray_files(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    for n in range(7):
        write(tmp_path, f"evals/agents/_trust/stray-{n}.md", "extra")
    commit(tmp_path, "many stray trust files")
    reason = _trust_reason(tmp_path)
    if "stray-4.md" not in reason or "stray-5.md" in reason:
        pytest.fail(f"expected five listed stray files, got {reason!r}")


def test_trust_probe_name_matches_the_runner() -> None:
    runner = (Path(__file__).resolve().parents[2] / "evals" / "agents" / "run.py").read_text()
    match = re.search(r'^TRUST_AGENT = "([^"]+)"$', runner, re.MULTILINE)
    if match is None or f"agents/{match.group(1)}\\.md" not in guard._TRUST_BOUND.pattern:
        pytest.fail(f"_TRUST_BOUND does not name the runner probe {match and match.group(1)!r}")


def test_the_tracked_trust_tree_matches_the_allowed_layout() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    stray = guard._trust_unbound(repo_root)
    if stray:
        pytest.fail(f"the tracked _trust tree holds files outside the layout: {stray}")
