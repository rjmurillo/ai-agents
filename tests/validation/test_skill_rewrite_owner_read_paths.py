"""`_unbound` and `_trust_unbound` read tracked paths with `git ls-files -z`.

Non-ASCII paths stay unquoted, and the `_trust` tree is bound to its allowed layout.
"""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.validation.skill_rewrite_helpers import _VALIDATION, commit, git, write

REPO_ROOT = Path(__file__).resolve().parents[2]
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


def test_a_legitimate_non_ascii_case_path_is_not_refused(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    write(tmp_path, "evals/agents/qa/verdict-S\u00e9/prompt.md", "prompt")
    write(tmp_path, "evals/agents/qa/verdict-S\u00e9/graders/caf\u00e9.md", "grader")
    commit(tmp_path, "non-ascii case")
    reason = str(guard.refusal(tmp_path, "qa", trust=False))
    if reason:
        pytest.fail(f"refused a legitimate non-ASCII case path: {reason!r}")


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


def test_trust_probe_name_matches_the_runner(tmp_path: Path) -> None:
    runner = (REPO_ROOT / "evals" / "agents" / "run.py").read_text(encoding="utf-8")
    match = re.search(r'^TRUST_AGENT = "([^"]+)"$', runner, re.MULTILINE)
    if match is None:
        pytest.fail("evals/agents/run.py defines no TRUST_AGENT")
    _init_repo(tmp_path)
    write(tmp_path, f"evals/agents/_trust/agents/{match.group(1)}.md", "probe")
    commit(tmp_path, "runner probe")
    reason = _trust_reason(tmp_path)
    if "outside the trust layout" in reason:
        pytest.fail(f"the layout refuses the runner probe {match.group(1)!r}: {reason!r}")


def test_the_tracked_trust_tree_matches_the_allowed_layout(tmp_path: Path) -> None:
    listing = subprocess.run(
        ["git", "ls-files", "-z", "evals/agents/_trust"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
    )
    tracked = [p for p in listing.stdout.decode("utf-8").split("\0") if p]
    if not tracked:
        pytest.fail("the repository tracks no files under evals/agents/_trust")
    _init_repo(tmp_path)
    for rel in tracked:
        write(tmp_path, rel, "x")
    commit(tmp_path, "mirror of the tracked trust tree")
    reason = _trust_reason(tmp_path)
    if "outside the trust layout" in reason:
        pytest.fail(f"the tracked _trust tree holds files outside the layout: {reason!r}")


@pytest.mark.parametrize(
    "rel",
    [
        "evals/agents/_trust/cases/my case/prompt.md",
        "evals/agents/_trust/cases/-flag/prompt.md",
        "evals/agents/_trust/cases/oracle/graders/.hidden-name.md",
        "evals/agents/_trust/cases/oracle/graders/two words.md",
    ],
)
def test_a_trust_name_outside_the_safe_character_set_is_refused(tmp_path: Path, rel: str) -> None:
    _init_repo(tmp_path)
    write(tmp_path, rel, "extra")
    commit(tmp_path, "unsafe trust name")
    reason = _trust_reason(tmp_path)
    if "outside the trust layout" not in reason:
        pytest.fail(f"expected a trust layout refusal for {rel!r}, got {reason!r}")


@pytest.mark.skipif(sys.platform == "win32", reason="Windows cannot create these names")
def test_a_newline_in_a_trust_file_name_is_refused(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    write(tmp_path, "evals/agents/_trust/cases/oracle/graders/a\nb.md", "extra")
    commit(tmp_path, "newline name")
    reason = _trust_reason(tmp_path)
    if "outside the trust layout" not in reason:
        pytest.fail(f"expected a trust layout refusal for a newline name, got {reason!r}")


@pytest.mark.skipif(sys.platform == "win32", reason="Windows symlinks need privileges")
def test_a_tracked_symlink_at_an_allowed_trust_name_is_refused(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    link = tmp_path / "evals/agents/_trust/cases/oracle/graders/token.md"
    link.parent.mkdir(parents=True)
    link.symlink_to(tmp_path / "evals/agents/_trust/cases/oracle/prompt.md")
    commit(tmp_path, "symlink grader")
    reason = _trust_reason(tmp_path)
    if "non-regular" not in reason or "outside the trust layout" in reason:
        pytest.fail(f"expected the regular-input refusal, got {reason!r}")


def test_an_empty_trust_tree_passes_the_layout_check(tmp_path: Path) -> None:
    """The layout is an allowlist: a missing probe fails later, in `build_trust_root`."""
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    write(tmp_path, "src/claude/.claude-plugin/plugin.json", "{}")
    commit(tmp_path, "no trust tree")
    reason = str(guard.refusal(tmp_path, None, trust=True))
    if "outside the trust layout" in reason:
        pytest.fail(f"an empty trust tree was listed as stray: {reason!r}")
