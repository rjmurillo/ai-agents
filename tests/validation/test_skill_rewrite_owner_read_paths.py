"""`_unbound` and `_trust_unbound` read tracked paths with `git ls-files -z`.

Non-ASCII paths stay unquoted, and the `_trust` tree is bound to its allowed layout. The same
tree grants no tool and publishes nothing: `trust_grants` reads the keys of each prompt and of the
probe agent, the `allowed_tools` and `artifact_publish` values, and the case directory names.
"""

from __future__ import annotations

import importlib
import os
import re
import sys
from pathlib import Path

import pytest

from scripts.eval import skill_cases
from tests.validation.skill_rewrite_helpers import (
    _VALIDATION,
    TRUST_PROBE,
    TRUST_PROMPT,
    commit,
    git,
    write,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_VALIDATION))
guard = importlib.import_module("skill_rewrite_owner_read")
grants = importlib.import_module("skill_rewrite_trust_grants")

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
    write(bare, "evals/agents/qa/verdict-S1/prompt.md", "prompt qa")
    write(bare, f"{TRUST}/cases/oracle/prompt.md", TRUST_PROMPT)
    commit(bare, "cases")
    return bare


def _reason(root: Path, agent: str | None = None, *, trust: bool = True) -> str:
    return str(guard.refusal(root, agent, trust=trust))


def _body(rel: str) -> str:
    """Valid trust content for a probe or case prompt path, a small stub for any other path.

    Returns:
        The file text to commit.
    """
    if rel == PROBE:
        return TRUST_PROBE
    if rel.startswith(f"{TRUST}/cases/") and rel.endswith("/prompt.md"):
        return TRUST_PROMPT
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
    reason = _commit_then_refuse(repo, files, "qa")
    if reason:
        pytest.fail(f"refused a legitimate non-ASCII case path: {reason!r}")


def test_a_non_ascii_trust_file_is_refused_unquoted(repo: Path) -> None:
    reason = _commit_then_refuse(repo, [f"{TRUST}/cases/oracle/caf\u00e9.md"])
    if LAYOUT_REFUSAL not in reason or "caf\u00e9.md" not in reason:
        pytest.fail(f"expected unquoted non-ASCII trust refusal, got {reason!r}")


def test_the_allowed_trust_layout_is_accepted(repo: Path) -> None:
    files = [
        f"{TRUST}/agents/zz-probe.md",
        f"{TRUST}/cases/known-bad/prompt.md",
        f"{TRUST}/cases/known-bad/graders/inverted.md",
        f"{TRUST}/cases/oracle/graders/token.md",
    ]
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
    reason = _commit_then_refuse(repo, [rel])
    if LAYOUT_REFUSAL not in reason or repr(rel)[1:-1] not in reason:
        pytest.fail(f"expected a trust layout refusal naming {rel!r}, got {reason!r}")


def test_a_trust_stray_file_does_not_refuse_an_agent_pass(repo: Path) -> None:
    reason = _commit_then_refuse(repo, [f"{TRUST}/README.md"], "qa")
    if reason:
        pytest.fail(f"a trust stray file refused an agent pass: {reason!r}")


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
    if reason:
        pytest.fail(f"the layout refuses the runner probe {match.group(1)!r}: {reason!r}")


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
    reason = _reason(bare)
    if reason:
        pytest.fail(f"the committed _trust tree is refused: {reason!r}")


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


def _prompt(**fields: str) -> str:
    """Build a trust prompt from the valid one, replacing or adding frontmatter lines.

    Returns:
        The prompt text.
    """
    lines = [ln for ln in TRUST_PROMPT.split("\n") if ln.split(":")[0] not in fields]
    extra = [f"{key}: {value}" for key, value in fields.items() if value]
    return "\n".join([lines[0], *extra, *lines[1:]])


_DEEP = "[" * 100_000 + "]" * 100_000
GRANT_CASES = [
    pytest.param(ORACLE, _prompt(allowed_tools='["Bash"]'), "allowed_tools is ['Bash']", id="tool"),
    pytest.param(ORACLE, _prompt(allowed_tools='"Bash"'), "allowed_tools is 'Bash'", id="string"),
    pytest.param(ORACLE, _prompt(allowed_tools="null"), "allowed_tools is None", id="null"),
    pytest.param(ORACLE, _prompt(allowed_tools=""), "allowed_tools is 'absent'", id="no-tools-key"),
    pytest.param(ORACLE, _prompt(artifact_publish="true"), "artifact_publish is True", id="pub"),
    pytest.param(ORACLE, _prompt(artifact_publish="0"), "artifact_publish is 0", id="pub-zero"),
    pytest.param(ORACLE, _prompt(artifact_publish=""), "artifact_publish is 'absent'", id="no-pub"),
    pytest.param(ORACLE, "---\n---\nbody\n", "allowed_tools is 'absent'", id="empty-block"),
    pytest.param(ORACLE, "no frontmatter\n", "no frontmatter", id="prompt-no-block"),
    pytest.param(ORACLE, "---\nallowed_tools: [\n---\n", "is not JSON", id="prompt-bad-json"),
    pytest.param(ORACLE, "---\nallowed_tools: []\n", "not closed", id="prompt-unclosed"),
    pytest.param(ORACLE, TRUST_PROMPT.replace("\n", "\r\n"), "no frontmatter", id="prompt-crlf"),
    pytest.param(
        ORACLE,
        TRUST_PROMPT.replace("allowed_tools: []\n", 'allowed_tools: ["Bash"]\nallowed_tools: []\n'),
        "repeats a frontmatter key",
        id="prompt-repeat-bad-first",
    ),
    pytest.param(
        ORACLE,
        TRUST_PROMPT.replace("allowed_tools: []\n", 'allowed_tools: []\nallowed_tools: ["Bash"]\n'),
        "repeats a frontmatter key",
        id="prompt-repeat-bad-last",
    ),
    pytest.param(
        ORACLE,
        _prompt(allowedTools='["Bash"]'),
        "outside the trust prompt set: ['allowedTools']",
        id="variant",
    ),
    pytest.param(
        ORACLE,
        TRUST_PROMPT.replace("allowed_tools:", "allowed_tools :"),
        "outside the trust prompt set",
        id="space-before-colon",
    ),
    pytest.param(
        ORACLE, _prompt(append_system_prompt='"x"'), "['append_system_prompt']", id="system-prompt"
    ),
    pytest.param(
        ORACLE, f"---\nallowed_tools: {_DEEP}\n---\n", "nested too deeply", id="deep-json"
    ),
    pytest.param(PROBE, "---\nname: zz-probe\ntools: Read\n---\n", "['tools']", id="probe-tool"),
    pytest.param(PROBE, "---\nname: zz-probe\ntools: []\n---\n", "['tools']", id="probe-empty"),
    pytest.param(PROBE, "---\nname: zz-probe\nTools: Read\n---\n", "['Tools']", id="probe-variant"),
    pytest.param(
        PROBE, "---\nname: zz-probe\nmcpServers: {}\n---\n", "['mcpServers']", id="probe-mcp"
    ),
    pytest.param(PROBE, "---\nname: zz-probe\nhooks: {}\n---\n", "['hooks']", id="probe-hooks"),
    pytest.param(PROBE, "---\nname: [oops\n---\n", "does not parse", id="probe-bad-yaml"),
    pytest.param(PROBE, "You are a probe.\n", "does not parse (ABSENT)", id="probe-no-block"),
    pytest.param(PROBE, "---\ntools: a\ntools: b\n---\n", "does not parse", id="probe-dup-key"),
    pytest.param(PROBE, f"---\nname: {_DEEP}\n---\n", "nested too deeply", id="probe-deep"),
    pytest.param(PROBE, TRUST_PROBE.replace("\n", "\r\n"), "not exactly ---", id="probe-crlf"),
    pytest.param(
        PROBE,
        "---\nname: zz-probe\n----\ntools: Bash\n---\nb\n",
        "not exactly ---",
        id="probe-long-fence",
    ),
    pytest.param(
        PROBE, "---\nname: zz\n1: x\ntools: y\n---\n", "['1', 'tools']", id="probe-mixed-keys"
    ),
    pytest.param(
        PROBE, "---\nname: zz\u2028tools: y\n---\n", "line break other than LF", id="probe-ls"
    ),
    pytest.param(
        ORACLE,
        TRUST_PROMPT.replace("Harness trust control.", "a\u2028b"),
        "line break other than LF",
        id="prompt-ls",
    ),
    pytest.param(
        PROBE,
        "---\nname: zz\ndescription: 2001-13-45\n---\n",
        "cannot be read",
        id="probe-bad-date",
    ),
    pytest.param(
        ORACLE, f"---\nmax_turns: {'9' * 5000}\n---\n", "cannot be read", id="prompt-huge-int"
    ),
    pytest.param(
        f"{TRUST}/cases/oracle/graders/prompt.md",
        _prompt(allowed_tools='["Bash"]', artifact_publish="true"),
        "allowed_tools is ['Bash']",
        id="grader-named-prompt",
    ),
]


@pytest.mark.parametrize(("rel", "text", "needle"), GRANT_CASES)
def test_a_trust_file_that_grants_or_fails_to_parse_is_refused(
    repo: Path, rel: str, text: str, needle: str
) -> None:
    write(repo, PROBE, TRUST_PROBE)
    write(repo, rel, text)
    commit(repo, "trust edit")
    reason = _reason(repo)
    if "grants a tool or publication" not in reason or needle not in reason or rel not in reason:
        pytest.fail(f"expected a grant refusal naming {rel!r} and {needle!r}, got {reason!r}")


def test_a_probe_with_an_empty_block_and_a_prompt_with_an_outcome_pass(repo: Path) -> None:
    write(repo, PROBE, "---\n---\nYou are a probe.\n")
    write(repo, ORACLE, _prompt(expected_outcome='"A hello."'))
    commit(repo, "empty probe block, allowed extra prompt key")
    reason = _reason(repo)
    if reason:
        pytest.fail(f"refused an empty probe block or an allowed prompt key: {reason!r}")


@pytest.mark.parametrize("rel", [ORACLE, PROBE])
def test_a_trust_file_that_is_not_utf8_is_refused(repo: Path, rel: str) -> None:
    write(repo, PROBE, TRUST_PROBE)
    write(repo, rel, b"---\n\xff\n---\n")
    commit(repo, "binary file")
    reason = _reason(repo)
    if "grants a tool" in reason or rel not in reason:
        pytest.fail(f"expected a read refusal naming {rel!r}, got {reason!r}")


def test_a_case_named_after_a_repo_local_skill_is_refused(repo: Path) -> None:
    write(repo, PROBE, TRUST_PROBE)
    write(repo, ".claude/skills/localskill/SKILL.md", "skill")
    write(repo, f"{TRUST}/cases/localskill/graders/g.md", "grader only")
    commit(repo, "a case named after a local skill")
    reason = _reason(repo)
    if "stages the repo-local skill" not in reason or "localskill" not in reason:
        pytest.fail(f"expected a staged-skill refusal, got {reason!r}")


def test_an_empty_untracked_case_directory_named_after_a_local_skill_is_refused(repo: Path) -> None:
    write(repo, PROBE, TRUST_PROBE)
    write(repo, ".claude/skills/localskill/SKILL.md", "skill")
    commit(repo, "a local skill")
    (repo / TRUST / "cases" / "localskill").mkdir()
    reason = _reason(repo)
    if "stages the repo-local skill" not in reason:
        pytest.fail(f"expected a staged-skill refusal for an empty directory, got {reason!r}")


def test_the_trust_prompt_keys_match_the_converter_output() -> None:
    """The converter writes every key but `model`, so the guard key set is the output plus it."""
    seen: set[str] = set()
    for path in REPO_ROOT.glob("evals/agents/*/verdict-*/prompt.md"):
        head, _ = skill_cases.frontmatter_lines(path.read_text(encoding="utf-8"), str(path))
        seen |= {line.partition(": ")[0] for line in head}
    if seen != grants.PROMPT_KEYS - {"model"}:
        pytest.fail(f"converter output keys {sorted(seen)} differ from the guard key set")


def test_a_caught_error_with_no_message_still_refuses(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_args: object, **_kwargs: object) -> list[str]:
        raise ValueError

    monkeypatch.setattr(guard, "_refusal_reasons", boom)
    if _reason(repo) != "ValueError":
        pytest.fail("an error with an empty message did not refuse")


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0, reason="needs a mode bit that binds the user"
)
def test_an_unreadable_case_directory_is_refused_not_raised(repo: Path) -> None:
    write(repo, PROBE, TRUST_PROBE)
    write(repo, ORACLE, TRUST_PROMPT)
    commit(repo, "a case")
    cases = repo / TRUST / "cases"
    cases.chmod(0o000)
    try:
        reason = _reason(repo)
    finally:
        cases.chmod(0o755)
    if not reason:
        pytest.fail("an unreadable case directory passed the guard")


@pytest.mark.skipif(sys.platform == "win32", reason="Windows symlinks need privileges")
def test_a_symlinked_trust_prompt_is_refused(repo: Path) -> None:
    write(repo, PROBE, TRUST_PROBE)
    write(repo, f"{TRUST}/target.txt", "x")
    (repo / TRUST / "cases/oracle/prompt.md").unlink()
    (repo / TRUST / "cases/oracle/prompt.md").symlink_to(repo / TRUST / "target.txt")
    commit(repo, "symlinked prompt")
    reason = _reason(repo)
    if "not a regular file" not in reason:
        pytest.fail(f"expected a regular-file refusal, got {reason!r}")


def test_a_case_named_after_a_shipped_skill_is_not_refused(repo: Path) -> None:
    write(repo, PROBE, TRUST_PROBE)
    write(repo, ".claude/skills/oracle/SKILL.md", "skill")
    write(repo, "src/claude/skills/oracle/SKILL.md", "skill")
    commit(repo, "a case named after a shipped skill")
    reason = _reason(repo)
    if reason:
        pytest.fail(f"refused a case that names a shipped skill: {reason!r}")


def test_an_edit_hidden_from_git_status_is_still_read(repo: Path) -> None:
    """`assume-unchanged` hides a working-tree edit from the dirty check, not from the stager."""
    write(repo, PROBE, TRUST_PROBE)
    commit(repo, "good probe")
    git(repo, "update-index", "--assume-unchanged", ORACLE)
    write(repo, ORACLE, _prompt(allowed_tools='["Bash"]'))
    reason = _reason(repo)
    if "allowed_tools is ['Bash']" not in reason:
        pytest.fail(f"the hidden edit was not read: {reason!r}")


def test_a_grant_in_a_grader_file_is_not_read(repo: Path) -> None:
    write(repo, PROBE, TRUST_PROBE)
    write(repo, f"{TRUST}/cases/oracle/graders/g.md", _prompt(allowed_tools='["Bash"]'))
    commit(repo, "grader text")
    reason = _reason(repo)
    if reason:
        pytest.fail(f"a grader file was read as a prompt: {reason!r}")


def test_a_trust_grant_does_not_refuse_an_agent_pass(repo: Path) -> None:
    write(repo, ORACLE, _prompt(allowed_tools='["Bash"]'))
    commit(repo, "granting trust prompt")
    reason = _reason(repo, "qa", trust=False)
    if reason:
        pytest.fail(f"a trust grant refused an agent pass: {reason!r}")


def test_a_trust_pass_lists_at_most_five_grants(repo: Path) -> None:
    names = [f"{TRUST}/cases/c{n}/prompt.md" for n in range(7)]
    for rel in names:
        write(repo, rel, _prompt(artifact_publish="true"))
    commit(repo, "seven publishing prompts")
    reason = _reason(repo)
    if "c4/prompt.md" not in reason or "c5/prompt.md" in reason:
        pytest.fail(f"expected five listed grants, got {reason!r}")
