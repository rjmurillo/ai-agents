"""The agent and trust layout checks read tracked paths with `git ls-files -z`.

Non-ASCII paths stay unquoted, and the `_trust` tree is bound to its allowed layout. The grant
checks live in `test_skill_rewrite_trust_grants.py`; one test here runs the committed tree through
the whole guard so a bad commit turns CI red.
"""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path

import pytest

from tests.validation.skill_rewrite_helpers import (
    _VALIDATION,
    TRUST_PROBE,
    TRUST_PROMPT,
    VERDICT_PROMPT,
    commit,
    git,
    write,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_VALIDATION))
guard = importlib.import_module("skill_rewrite_owner_read")

LAYOUT_REFUSAL = "outside the trust layout"
TRUST = "evals/agents/_trust"
PROBE = f"{TRUST}/agents/zz-probe.md"
ORACLE = f"{TRUST}/cases/oracle/prompt.md"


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
    write(bare, "evals/agents/qa/verdict-S1/prompt.md", VERDICT_PROMPT)
    write(bare, f"{TRUST}/cases/oracle/prompt.md", TRUST_PROMPT)
    commit(bare, "cases")
    return bare


def _reason(root: Path, agent: str | None = None, *, trust: bool = True) -> str:
    return str(guard.refusal(root, agent, trust=trust))


def _expect_clean(reason: str, what: str) -> None:
    if reason:
        pytest.fail(f"{what}: {reason!r}")


def _body(rel: str) -> str:
    """Valid trust content for a probe or case prompt path, a small stub for any other path.

    Returns:
        The file text to commit.
    """
    if rel == PROBE:
        return TRUST_PROBE
    if rel.endswith("/prompt.md"):
        return TRUST_PROMPT if rel.startswith(f"{TRUST}/") else VERDICT_PROMPT
    return "x"


def _commit_then_refuse(root: Path, rels: list[str], agent: str | None = None) -> str:
    """Commit one small file per path, then refuse a pass over that tree.

    Returns:
        The refusal text, empty when the pass is not refused.
    """
    for rel in rels:
        write(root, rel, _body(rel))
    commit(root, "files under test")
    return _reason(root, agent, trust=agent is None)


def test_a_non_ascii_stray_file_is_refused_unquoted(repo: Path) -> None:
    reason = _commit_then_refuse(repo, ["evals/agents/qa/caf\u00e9.md"], "qa")
    if "outside the case layout" not in reason or "caf\u00e9.md" not in reason:
        pytest.fail(f"expected unquoted non-ASCII stray refusal, got {reason!r}")


def test_a_legitimate_non_ascii_case_path_is_not_refused(repo: Path) -> None:
    files = [
        "evals/agents/qa/verdict-S\u00e9/prompt.md",
        "evals/agents/qa/verdict-S\u00e9/graders/caf\u00e9.md",
    ]
    _expect_clean(_commit_then_refuse(repo, files, "qa"), "refused a legitimate non-ASCII case")


def test_the_reason_signal_of_a_case_is_accepted(repo: Path) -> None:
    files = ["evals/agents/qa/verdict-S1/reason-signal.json"]
    _expect_clean(_commit_then_refuse(repo, files, "qa"), "refused the converter's diagnostic")


@pytest.mark.parametrize(
    "rel",
    [
        "evals/agents/qa/reason-signal.json",
        "evals/agents/qa/verdict-S1/notes.json",
        "evals/agents/qa/verdict-S1/graders/reason-signal.json",
        "evals/agents/qa/verdict-S1/reason-signal.json.bak",
    ],
)
def test_other_json_files_in_an_agent_tree_are_refused(repo: Path, rel: str) -> None:
    reason = _commit_then_refuse(repo, [rel], "qa")
    if "outside the case layout" not in reason or rel not in reason:
        pytest.fail(f"expected {rel} to be refused, got {reason!r}")


@pytest.mark.parametrize(
    "agent",
    sorted(
        path.name
        for path in (REPO_ROOT / "evals/agents").iterdir()
        if path.is_dir() and path.name[0] != "_"
    ),
)
def test_the_committed_agent_trees_stay_in_the_case_layout(agent: str) -> None:
    """A converter output the guard does not know blocks every paid pass of that agent."""
    reason = _reason(REPO_ROOT, agent, trust=False)
    refusals = ("outside the case layout", "invalid verdict prompt grants", "non-regular tracked")
    if any(text in reason for text in refusals):
        pytest.fail(f"a paid {agent} pass is refused on the committed tree: {reason}")


def test_a_verdict_grader_named_prompt_is_not_checked_as_a_case(repo: Path) -> None:
    write(repo, "evals/agents/qa/verdict-S1/graders/prompt.md", '---\ntype: "regex"\n---\n')
    commit(repo, "add grader named prompt")
    _expect_clean(_reason(repo, "qa", trust=False), "refused a grader named prompt")


def test_a_non_ascii_trust_file_is_refused_unquoted(repo: Path) -> None:
    reason = _commit_then_refuse(repo, [f"{TRUST}/cases/oracle/caf\u00e9.md"])
    if LAYOUT_REFUSAL not in reason or "caf\u00e9.md" not in reason:
        pytest.fail(f"expected unquoted non-ASCII trust refusal, got {reason!r}")


def test_the_allowed_trust_layout_is_accepted(repo: Path) -> None:
    layout = [
        f"{TRUST}/agents/zz-probe.md",
        f"{TRUST}/cases/known-bad/prompt.md",
        f"{TRUST}/cases/known-bad/graders/inverted.md",
        f"{TRUST}/cases/oracle/graders/token.md",
    ]
    _expect_clean(_commit_then_refuse(repo, layout), "refused the allowed trust layout")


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
    reason = _commit_then_refuse(repo, [rel])
    if LAYOUT_REFUSAL not in reason or repr(rel)[1:-1] not in reason:
        pytest.fail(f"expected a trust layout refusal naming {rel!r}, got {reason!r}")


def test_a_trust_stray_file_does_not_refuse_an_agent_pass(repo: Path) -> None:
    reason = _commit_then_refuse(repo, [f"{TRUST}/README.md"], "qa")
    _expect_clean(reason, "a trust stray file refused an agent pass")


def test_a_trust_pass_lists_at_most_five_stray_files(repo: Path) -> None:
    reason = _commit_then_refuse(repo, [f"{TRUST}/stray-{n}.md" for n in range(7)])
    if "stray-4.md" not in reason or "stray-5.md" in reason:
        pytest.fail(f"expected five listed stray files, got {reason!r}")


def test_trust_probe_name_matches_the_runner(repo: Path) -> None:
    runner = (REPO_ROOT / "evals" / "agents" / "run.py").read_text(encoding="utf-8")
    match = re.search(r'^TRUST_AGENT = "([^"]+)"$', runner, re.MULTILINE)
    if match is None:
        pytest.fail("evals/agents/run.py defines no TRUST_AGENT")
    reason = _commit_then_refuse(repo, [f"{TRUST}/agents/{match.group(1)}.md"])
    _expect_clean(reason, f"the layout refuses the runner probe {match.group(1)!r}")


def _tracked_trust() -> list[str]:
    """List the `_trust` files this repository tracks.

    Returns:
        The repository paths, never empty.
    """
    listing = git(REPO_ROOT, "ls-files", "-z", TRUST)
    tracked = [p for p in listing.split("\0") if p]
    if not tracked:
        pytest.fail("the repository tracks no files under evals/agents/_trust")
    return tracked


def test_the_tracked_trust_tree_matches_the_allowed_layout(repo: Path) -> None:
    reason = _commit_then_refuse(repo, _tracked_trust())
    if LAYOUT_REFUSAL in reason:
        pytest.fail(f"the tracked _trust tree holds files outside the layout: {reason!r}")


def test_the_committed_trust_tree_grants_nothing(bare: Path) -> None:
    """Runs on the committed bytes, so a commit that grants a tool or breaks a fence is red."""
    for rel in _tracked_trust():
        write(bare, rel, (REPO_ROOT / rel).read_bytes())
    commit(bare, "committed trust tree")
    _expect_clean(_reason(bare), "the committed _trust tree is refused")


@pytest.mark.skipif(sys.platform == "win32", reason="Windows symlinks need privileges")
def test_a_tracked_symlink_at_an_allowed_trust_name_is_refused(repo: Path) -> None:
    link = repo / TRUST / "cases/oracle/graders/token.md"
    link.parent.mkdir(parents=True)
    link.symlink_to(repo / TRUST / "cases/oracle/prompt.md")
    reason = _commit_then_refuse(repo, [])
    if "non-regular" not in reason or LAYOUT_REFUSAL in reason:
        pytest.fail(f"expected the regular-input refusal, got {reason!r}")


def test_an_empty_trust_tree_passes_the_layout_check(bare: Path) -> None:
    """The layout is an allowlist: a missing probe fails later, in `build_trust_root`."""
    reason = _reason(bare)
    if LAYOUT_REFUSAL in reason:
        pytest.fail(f"an empty trust tree was listed as stray: {reason!r}")
