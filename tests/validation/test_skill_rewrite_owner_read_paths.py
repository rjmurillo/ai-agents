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

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_VALIDATION))
guard = importlib.import_module("skill_rewrite_owner_read")

LAYOUT_REFUSAL = "outside the trust layout"
TRUST = "evals/agents/_trust"


@pytest.fixture
def bare(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    write(tmp_path, "src/claude/.claude-plugin/plugin.json", "{}")
    commit(tmp_path, "base")
    return tmp_path


@pytest.fixture
def repo(bare: Path) -> Path:
    write(bare, "evals/agents/qa/verdict-S1/prompt.md", "prompt qa")
    write(bare, f"{TRUST}/cases/oracle/prompt.md", "oracle")
    commit(bare, "cases")
    return bare


def _reason(root: Path, agent: str | None = None, *, trust: bool = True) -> str:
    return str(guard.refusal(root, agent, trust=trust))


def _commit_then_refuse(root: Path, files: dict[str, str], agent: str | None = None) -> str:
    """Commit the files, then refuse a pass over that tree.

    Returns:
        The refusal text, empty when the pass is not refused.
    """
    for rel, text in files.items():
        write(root, rel, text)
    commit(root, "files under test")
    return _reason(root, agent, trust=agent is None)


def test_a_non_ascii_stray_file_is_refused_unquoted(repo: Path) -> None:
    reason = _commit_then_refuse(repo, {"evals/agents/qa/caf\u00e9.md": "extra"}, "qa")
    if "outside the case layout" not in reason or "caf\u00e9.md" not in reason:
        pytest.fail(f"expected unquoted non-ASCII stray refusal, got {reason!r}")


def test_a_legitimate_non_ascii_case_path_is_not_refused(repo: Path) -> None:
    files = {
        "evals/agents/qa/verdict-S\u00e9/prompt.md": "prompt",
        "evals/agents/qa/verdict-S\u00e9/graders/caf\u00e9.md": "grader",
    }
    reason = _commit_then_refuse(repo, files, "qa")
    if reason:
        pytest.fail(f"refused a legitimate non-ASCII case path: {reason!r}")


def test_a_non_ascii_trust_file_is_refused_unquoted(repo: Path) -> None:
    reason = _commit_then_refuse(repo, {f"{TRUST}/cases/oracle/caf\u00e9.md": "extra"})
    if LAYOUT_REFUSAL not in reason or "caf\u00e9.md" not in reason:
        pytest.fail(f"expected unquoted non-ASCII trust refusal, got {reason!r}")


def test_the_allowed_trust_layout_is_accepted(repo: Path) -> None:
    files = {
        f"{TRUST}/agents/zz-probe.md": "probe",
        f"{TRUST}/cases/known-bad/prompt.md": "bad",
        f"{TRUST}/cases/known-bad/graders/inverted.md": "grader",
        f"{TRUST}/cases/oracle/graders/token.md": "grader",
    }
    reason = _commit_then_refuse(repo, files)
    if reason:
        pytest.fail(f"refused the allowed trust layout: {reason!r}")


@pytest.mark.parametrize(
    "rel",
    [
        f"{TRUST}/README.md",
        f"{TRUST}/notes.json",
        f"{TRUST}/agents/other.md",
        f"{TRUST}/agents/zz-probe.md.bak",
        f"{TRUST}/agents/sub/zz-probe.md",
        f"{TRUST}/cases/oracle/notes.md",
        f"{TRUST}/cases/oracle/graders/sub/deep.md",
        f"{TRUST}/cases/oracle/graders/token.json",
        f"{TRUST}/cases/prompt.md",
        f"{TRUST}/cases/oracle/split.json",
        f"{TRUST}/cases/my case/prompt.md",
        f"{TRUST}/cases/-flag/prompt.md",
        f"{TRUST}/cases/oracle/graders/.hidden-name.md",
        f"{TRUST}/cases/oracle/graders/two words.md",
        pytest.param(
            f"{TRUST}/cases/oracle/graders/a\nb.md",
            marks=pytest.mark.skipif(
                sys.platform == "win32", reason="Windows cannot create this name"
            ),
        ),
    ],
)
def test_a_tracked_file_outside_the_trust_layout_is_refused(repo: Path, rel: str) -> None:
    reason = _commit_then_refuse(repo, {rel: "extra"})
    if LAYOUT_REFUSAL not in reason or repr(rel)[1:-1] not in reason:
        pytest.fail(f"expected a trust layout refusal naming {rel!r}, got {reason!r}")


def test_a_trust_stray_file_does_not_refuse_an_agent_pass(repo: Path) -> None:
    reason = _commit_then_refuse(repo, {f"{TRUST}/README.md": "extra"}, "qa")
    if reason:
        pytest.fail(f"a trust stray file refused an agent pass: {reason!r}")


def test_a_trust_pass_lists_at_most_five_stray_files(repo: Path) -> None:
    reason = _commit_then_refuse(
        repo, dict.fromkeys((f"{TRUST}/stray-{n}.md" for n in range(7)), "extra")
    )
    if "stray-4.md" not in reason or "stray-5.md" in reason:
        pytest.fail(f"expected five listed stray files, got {reason!r}")


def test_trust_probe_name_matches_the_runner(repo: Path) -> None:
    runner = (REPO_ROOT / "evals" / "agents" / "run.py").read_text(encoding="utf-8")
    match = re.search(r'^TRUST_AGENT = "([^"]+)"$', runner, re.MULTILINE)
    if match is None:
        pytest.fail("evals/agents/run.py defines no TRUST_AGENT")
    reason = _commit_then_refuse(repo, {f"{TRUST}/agents/{match.group(1)}.md": "probe"})
    if reason:
        pytest.fail(f"the layout refuses the runner probe {match.group(1)!r}: {reason!r}")


def test_the_tracked_trust_tree_matches_the_allowed_layout(repo: Path) -> None:
    listing = git(REPO_ROOT, "ls-files", "-z", TRUST)
    tracked = [p for p in listing.split("\0") if p]
    if not tracked:
        pytest.fail("the repository tracks no files under evals/agents/_trust")
    reason = _commit_then_refuse(repo, dict.fromkeys(tracked, "x"))
    if LAYOUT_REFUSAL in reason:
        pytest.fail(f"the tracked _trust tree holds files outside the layout: {reason!r}")


@pytest.mark.skipif(sys.platform == "win32", reason="Windows symlinks need privileges")
def test_a_tracked_symlink_at_an_allowed_trust_name_is_refused(repo: Path) -> None:
    link = repo / TRUST / "cases/oracle/graders/token.md"
    link.parent.mkdir(parents=True)
    link.symlink_to(repo / TRUST / "cases/oracle/prompt.md")
    reason = _commit_then_refuse(repo, {})
    if "non-regular" not in reason or LAYOUT_REFUSAL in reason:
        pytest.fail(f"expected the regular-input refusal, got {reason!r}")


def test_an_empty_trust_tree_passes_the_layout_check(bare: Path) -> None:
    """The layout is an allowlist: a missing probe fails later, in `build_trust_root`."""
    reason = _reason(bare)
    if LAYOUT_REFUSAL in reason:
        pytest.fail(f"an empty trust tree was listed as stray: {reason!r}")
