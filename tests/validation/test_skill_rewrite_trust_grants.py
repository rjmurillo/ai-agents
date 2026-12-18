"""`trust_grants` refuses a `_trust` tree that grants a tool, publishes, or cannot be read.

It reads the keys of each trust prompt and of the probe agent, the `allowed_tools` and
`artifact_publish` values, and the case directory names. It reads no prompt body, no grader text,
and no value of `name`, `description`, `model`, `max_turns`, `tags`, or `expected_outcome`.
"""

from __future__ import annotations

import importlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

from scripts.eval import skill_cases
from tests.validation.skill_rewrite_helpers import (
    _VALIDATION,
    TRUST_PROBE,
    TRUST_PROMPT,
    VERDICT_PROMPT,
    commit,
    git,
    write,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_VALIDATION))
guard = importlib.import_module("skill_rewrite_owner_read")
grants = importlib.import_module("skill_rewrite_trust_grants")

TRUST = "evals/agents/_trust"
PROBE = f"{TRUST}/agents/zz-probe.md"
ORACLE = f"{TRUST}/cases/oracle/prompt.md"
GRANT_REFUSAL = "grants a tool or publication"
STAGED_SKILL_REFUSAL = "stages the repo-local skill"
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="Windows symlinks need privileges")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    write(tmp_path, "src/claude/.claude-plugin/plugin.json", "{}")
    commit(tmp_path, "base")
    write(tmp_path, "evals/agents/qa/verdict-S1/prompt.md", VERDICT_PROMPT)
    write(tmp_path, ORACLE, TRUST_PROMPT)
    commit(tmp_path, "cases")
    return tmp_path


def _prompt(**fields: str) -> str:
    """Build a trust prompt from the valid one, replacing or adding frontmatter lines.

    Returns:
        The prompt text.
    """
    lines = [ln for ln in TRUST_PROMPT.split("\n") if ln.split(":")[0] not in fields]
    extra = [f"{key}: {value}" for key, value in fields.items() if value]
    return "\n".join([lines[0], *extra, *lines[1:]])


def _stage(root: Path, files: Mapping[str, str | bytes], *, probe: bool = True) -> None:
    """Commit the files over a valid tree, with the probe unless `probe` is false."""
    if probe:
        write(root, PROBE, TRUST_PROBE)
    for rel, body in files.items():
        write(root, rel, body)
    commit(root, "trust edit")


def _refusal(
    root: Path,
    files: Mapping[str, str | bytes],
    *,
    probe: bool = True,
    agent: str | None = None,
) -> str:
    """Commit the files over a valid tree (probe included unless `probe` is false), then refuse.

    Returns:
        The refusal text, empty when the pass is not refused.
    """
    _stage(root, files, probe=probe)
    return str(guard.refusal(root, agent, trust=agent is None))


def _expect_clean(reason: str, what: str) -> None:
    if reason:
        pytest.fail(f"{what}: {reason!r}")


def _expect_refusal(reason: str, *needles: str) -> None:
    missing = [needle for needle in needles if needle not in reason]
    if missing:
        pytest.fail(f"expected {missing!r} in the refusal, got {reason!r}")


_DEEP = "[" * 100_000 + "]" * 100_000
_BAD_PROMPT_FENCE = "---\nallowed_tools: []\n"
_PROBE_HEAD = "---\nname: zz-probe\n"


def _o(text: str, needle: str) -> tuple[str, str, str]:
    return (ORACLE, text, needle)


def _p(text: str, needle: str) -> tuple[str, str, str]:
    return (PROBE, text, needle)


def _twice(first: str, last: str) -> str:
    return TRUST_PROMPT.replace("allowed_tools: []\n", f"{first}allowed_tools: []\n{last}")


_BASH = 'allowed_tools: ["Bash"]\n'


def _nest(depth: int) -> str:
    return "[" * depth + "]" * depth


def _nest_object(depth: int) -> str:
    return '{"a": ' * depth + "1" + "}" * depth


def _nest_with_closers_in_strings(depth: int) -> str:
    """Nest *depth* levels where each level also holds a string made of a closing bracket.

    Returns:
        The nested JSON text.
    """
    return "[" + '"]",[' * depth + "]" * (depth + 1)


def _alias_bomb(levels: int) -> str:
    """Build a probe whose two equal complex keys each expand nine-fold at every level.

    Returns:
        The probe text. The loader compares the two keys with `==` and walks every expansion.
    """
    rows = ["a0: &a0 [x]", "b0: &b0 [x]"]
    rows += [
        f"{side}{level}: &{side}{level} [{', '.join([f'*{side}{level - 1}'] * 9)}]"
        for level in range(1, levels + 1)
        for side in "ab"
    ]
    keys = [f"? *a{levels}", ": 1", f"? *b{levels}", ": 1"]
    return "\n".join(["---", "name: zz", *rows, *keys, "---", ""])


_ONE_LINE = "must sit on one line"
_FENCE_COUNT = "fence lines, not 2"
_NO_NAME = "declares no name"
_NULL_DESCRIPTION = "the probe description is null"
_LF_ONLY = "line break other than LF"

GRANT_CASES: dict[str, tuple[str, str, str]] = {
    "tool": _o(_prompt(allowed_tools='["Bash"]'), "allowed_tools is ['Bash']"),
    "string": _o(_prompt(allowed_tools='"Bash"'), "allowed_tools is 'Bash'"),
    "null": _o(_prompt(allowed_tools="null"), "allowed_tools is None"),
    "no-tools-key": _o(_prompt(allowed_tools=""), "allowed_tools is 'absent'"),
    "pub": _o(_prompt(artifact_publish="true"), "artifact_publish is True"),
    "pub-zero": _o(_prompt(artifact_publish="0"), "artifact_publish is 0"),
    "no-pub": _o(_prompt(artifact_publish=""), "artifact_publish is 'absent'"),
    "empty-block": _o("---\n---\nbody\n", "allowed_tools is 'absent'"),
    "prompt-no-block": _o("no frontmatter\n", "no frontmatter"),
    "prompt-bad-json": _o("---\nallowed_tools: [\n---\n", "is not JSON"),
    "prompt-unclosed": _o(_BAD_PROMPT_FENCE, "not closed"),
    "prompt-crlf": _o(TRUST_PROMPT.replace("\n", "\r\n"), _LF_ONLY),
    "prompt-bare-cr-tools": _o(
        TRUST_PROMPT.replace("allowed_tools: []", "allowed_tools: \r[]"), _LF_ONLY
    ),
    "prompt-bare-cr-publish": _o(
        TRUST_PROMPT.replace("artifact_publish: false", "artifact_publish: \rfalse"),
        _LF_ONLY,
    ),
    "prompt-repeat-bad-first": _o(_twice(_BASH, ""), "repeats a frontmatter key"),
    "prompt-repeat-bad-last": _o(_twice("", _BASH), "repeats a frontmatter key"),
    "variant": _o(
        _prompt(allowedTools='["Bash"]'), "outside the trust prompt set: ['allowedTools']"
    ),
    "space-before-colon": _o(
        TRUST_PROMPT.replace("allowed_tools:", "allowed_tools :"), "outside the trust prompt set"
    ),
    "system-prompt": _o(_prompt(append_system_prompt='"x"'), "['append_system_prompt']"),
    "deep-json": _o(f"---\nallowed_tools: {_DEEP}\n---\n", "nested too deeply"),
    "json-over-limit": _o(
        f"---\nallowed_tools: {_nest(grants.MAX_NESTING + 1)}\n---\n", "nested too deeply"
    ),
    "json-at-limit": _o(
        f"---\nallowed_tools: {_nest(grants.MAX_NESTING)}\n---\n", "allowed_tools is [["
    ),
    "json-over-limit-braces": _o(
        f"---\nallowed_tools: {_nest_object(grants.MAX_NESTING + 1)}\n---\n", "nested too deeply"
    ),
    "json-over-limit-closers-in-strings": _o(
        f"---\nallowed_tools: {_nest_with_closers_in_strings(grants.MAX_NESTING)}\n---\n",
        "nested too deeply",
    ),
    "json-closers-first": _o(
        f"---\nallowed_tools: {']' * 40}{'[' * (grants.MAX_NESTING + 1)}\n---\n",
        "nested too deeply",
    ),
    "probe-tool": _p(f"{_PROBE_HEAD}tools: Read\n---\n", "['tools']"),
    "probe-empty": _p(f"{_PROBE_HEAD}tools: []\n---\n", "['tools']"),
    "probe-variant": _p(f"{_PROBE_HEAD}Tools: Read\n---\n", "['Tools']"),
    "probe-mcp": _p(f"{_PROBE_HEAD}mcpServers: {{}}\n---\n", "['mcpServers']"),
    "probe-hooks": _p(f"{_PROBE_HEAD}hooks: {{}}\n---\n", "['hooks']"),
    "probe-bad-yaml": _p("---\nname: [oops\n---\n", "does not parse"),
    "probe-no-block": _p("You are a probe.\n", "does not parse (ABSENT)"),
    "probe-dup-key": _p("---\ntools: a\ntools: b\n---\n", "does not parse"),
    "probe-deep": _p(f"---\nname: {_DEEP}\n---\n", "nested too deeply"),
    "probe-over-limit": _p(
        f"---\nname: {_nest(grants.MAX_NESTING + 1)}\n---\n", "nested too deeply"
    ),
    "probe-long-fence-over-limit": _p(
        f"---\nname: {_nest(grants.MAX_NESTING + 1)}\n----\nbody\n", "nested too deeply"
    ),
    "probe-closers-in-strings": _p(
        f"---\nname: zz\ntools: {_nest_with_closers_in_strings(grants.MAX_NESTING + 1)}\n---\n",
        "nested too deeply",
    ),
    "probe-many-keys": _p(
        "---\nname: zz\n" + "".join(f"k{i}: 1\n" for i in range(grants.MAX_LINES)) + "---\n",
        "too long to read",
    ),
    "prompt-many-keys": _o(
        "---\n" + "".join(f"k{i}: 1\n" for i in range(grants.MAX_LINES + 1)) + "---\n",
        "too long to read",
    ),
    "probe-alias": _p("---\nname: &a zz\ndescription: *a\n---\n", "anchor, alias, or tag"),
    "probe-alias-bomb": _p(_alias_bomb(8), "anchor, alias, or tag"),
    "probe-merge-key": _p("---\nname: zz\n<<: *a\n---\n", "anchor, alias, or tag"),
    "probe-key-flood-one-line": _p(
        "---\nname: zz\ndescription: {" + ", ".join(f"k{i}: 1" for i in range(3000)) + "}\n---\n",
        "too long to read",
    ),
    "probe-key-flood-bare-cr": _p(
        "---\nname: zz" + "".join(f"\rk{i}: 1" for i in range(3000)) + "\n---\n",
        _LF_ONLY,
    ),
    "probe-over-char-limit": _p(
        f"---\nname: zz\ndescription: {'x' * (grants.MAX_PROBE_CHARS + 1)}\n---\n",
        "too long to read",
    ),
    "probe-anchor-only": _p("---\nname: &a zz\n---\n", "anchor, alias, or tag"),
    "probe-tag-bool": _p("---\nname: zz\ndescription: !!bool x\n---\n", "anchor, alias, or tag"),
    "probe-tag-timestamp": _p("---\nname: zz\ndescription: !!timestamp x\n---\n", "or tag"),
    "probe-tag-int-empty": _p("---\nname: zz\ndescription: !!int\n---\n", "or tag"),
    "probe-tag-map": _p("---\nname: zz\ndescription: !!map [a]\n---\n", "or tag"),
    "probe-quotes-hide-brackets": _p(
        f'---\nname: zz\ntools: [a"b, {_nest(grants.MAX_NESTING + 1)}, c"d]\n---\n',
        "nested too deeply",
    ),
    "probe-crlf": _p(TRUST_PROBE.replace("\n", "\r\n"), _LF_ONLY),
    "probe-empty-block": _p("---\n---\nYou are a probe.\n", _NO_NAME),
    "probe-doubled-open-bad-closer": _p("---\n---\nname: zz\ntools: Bash\n---x\n", _FENCE_COUNT),
    "probe-doubled-open-no-closer": _p("---\n---\nname: zz\ntools: Bash\n", _NO_NAME),
    "probe-whitespace-block": _p("---\n  \n---\nname: zz\ntools: Bash\n---x\n", _FENCE_COUNT),
    "probe-dashes-in-body": _p("---\nname: zz\n---\nb\n----\n", _FENCE_COUNT),
    "probe-loose-fence-last-line": _p("---\nname: zz\n---\nb\n--- #c", _FENCE_COUNT),
    "probe-fence-on-last-line": _p("---\nname: zz\n---\nb\n---", _FENCE_COUNT),
    "probe-quoted-key": _p('---\n"name": zz\ndescription: d\n---\nb\n', _ONE_LINE),
    "probe-null-name": _p("---\nname:\ndescription: d\n---\nb\n", _NO_NAME),
    "probe-empty-name": _p('---\nname: ""\ndescription: d\n---\nb\n', _NO_NAME),
    "probe-null-description": _p("---\nname: zz\ndescription: null\n---\nb\n", _NULL_DESCRIPTION),
    "probe-tilde-description": _p("---\nname: zz\ndescription: ~\n---\nb\n", _NULL_DESCRIPTION),
    "probe-bare-description": _p("---\nname: zz\ndescription:\n---\nb\n", _NULL_DESCRIPTION),
    "probe-quoted-spans-lines": _p(
        '---\nname: zz\ndescription: "a: b\ntools: Bash\nc: x"\n---\nb\n', _ONE_LINE
    ),
    "probe-single-quoted-spans-lines": _p(
        "---\nname: zz\ndescription: 'a: b\nmcpServers: x\nc: y'\n---\nb\n", _ONE_LINE
    ),
    "probe-repeated-key-line-in-scalar": _p(
        '---\nname: zz\ndescription: "a\nname: y"\n---\nb\n', _ONE_LINE
    ),
    "probe-folded-scalar": _p("---\nname: zz\ndescription: >\n  text\n---\nb\n", _ONE_LINE),
    "probe-blank-line-in-block": _p("---\nname: zz\n\ndescription: d\n---\nb\n", _ONE_LINE),
    "probe-comment-line-in-block": _p("---\nname: zz\n# c\ndescription: d\n---\nb\n", _ONE_LINE),
    "probe-doubled-open-fence": _p("---\n---\nname: zz\ntools: Bash\n---\nb\n", _FENCE_COUNT),
    "probe-fence-in-body": _p("---\nname: zz\n---\nb\n---\ntools: Bash\n---\n", _FENCE_COUNT),
    "probe-long-fence": _p(f"{_PROBE_HEAD}----\ntools: Bash\n---\nb\n", "not exactly ---"),
    "probe-mixed-keys": _p("---\nname: zz\n1: x\ntools: y\n---\n", "['1', 'tools']"),
    "probe-ls": _p("---\nname: zz\u2028tools: y\n---\n", _LF_ONLY),
    "prompt-ls": _o(TRUST_PROMPT.replace("Harness trust control.", "a\u2028b"), _LF_ONLY),
    "probe-nel": _p("---\nname: zz\x85tools: y\n---\n", _LF_ONLY),
    "probe-ps": _p("---\nname: zz\u2029tools: y\n---\n", _LF_ONLY),
    "prompt-nel": _o(TRUST_PROMPT.replace("Harness trust control.", "a\x85b"), _LF_ONLY),
    "prompt-ps": _o(TRUST_PROMPT.replace("Harness trust control.", "a\u2029b"), _LF_ONLY),
    "probe-bad-date": _p("---\nname: zz\ndescription: 2001-13-45\n---\n", "cannot be read"),
    "prompt-huge-int": _o(f"---\nmax_turns: {'9' * 5000}\n---\n", "too long to read"),
    "probe-huge-int": _p(f"---\nname: zz\ndescription: {'9' * 1001}\n---\n", "too long to read"),
    "probe-block-list": _p("---\nname:\n  - a\n---\n", "must be text"),
    "probe-block-deep": _p(f"---\nname: {'- ' * 400}x\n---\n", PROBE),
    "grader-named-prompt": (
        f"{TRUST}/cases/oracle/graders/prompt.md",
        _prompt(allowed_tools='["Bash"]', artifact_publish="true"),
        "allowed_tools is ['Bash']",
    ),
}


@pytest.mark.parametrize("case", list(GRANT_CASES.values()), ids=list(GRANT_CASES))
def test_a_trust_file_that_grants_or_fails_to_parse_is_refused(
    repo: Path, case: tuple[str, str, str]
) -> None:
    rel, text, needle = case
    _expect_refusal(_refusal(repo, {rel: text}), GRANT_REFUSAL, needle, rel)


def test_numbers_and_strings_at_the_limits_are_not_refused(repo: Path) -> None:
    outcome = json.dumps(_nest(grants.MAX_NESTING + 8))
    files = {ORACLE: _prompt(max_turns="9" * 600, expected_outcome=outcome)}
    _expect_clean(_refusal(repo, files), "refused a 600-digit number or a string holding brackets")


SCAN_SECONDS = 2.0


@pytest.mark.parametrize("target", ["prompt", "probe"])
@pytest.mark.parametrize(
    "pairs", ['"' + '\\"' * 40_000, '"' + '\\"' * 40_000 + "\\", '"a"' * 40_000]
)
def test_a_hostile_line_is_scanned_in_linear_time(repo: Path, pairs: str, target: str) -> None:
    if target == "prompt":
        files = {ORACLE: _prompt(expected_outcome=pairs)}
    else:
        files = {PROBE: f"---\nname: {pairs}\n---\nYou are a probe.\n"}
    _stage(repo, files)
    start = time.process_time()
    guard.refusal(repo, None, trust=True)
    elapsed = time.process_time() - start
    if elapsed > SCAN_SECONDS:
        pytest.fail(f"the trust check used {elapsed:.1f} s of CPU on a long line")


@pytest.mark.parametrize("rel", [ORACLE, PROBE])
def test_the_recursion_backstop_refuses_when_the_parser_overflows(
    repo: Path, monkeypatch: pytest.MonkeyPatch, rel: str
) -> None:
    monkeypatch.setattr(grants, "_unreadable", Mock(return_value=""))
    overflow = Mock(side_effect=RecursionError)
    monkeypatch.setattr(grants.skill_cases, "parse_frontmatter", overflow)
    monkeypatch.setattr(grants, "parse_frontmatter", overflow)
    text = TRUST_PROBE if rel == PROBE else TRUST_PROMPT
    _expect_refusal(_refusal(repo, {rel: text}), "nested too deeply", rel)


def test_the_probe_path_names_the_runner_trust_agent() -> None:
    runner = (REPO_ROOT / "evals/agents/run.py").read_text(encoding="utf-8")
    match = re.search(r'^TRUST_AGENT = "([^"]+)"$', runner, re.MULTILINE)
    if match is None:
        pytest.fail("evals/agents/run.py defines no TRUST_AGENT")
    pinned = grants.TRUST_PROBE
    expected = f"{TRUST}/agents/{match[1]}.md"
    if pinned != expected:
        pytest.fail(f"TRUST_PROBE {pinned!r} does not name TRUST_AGENT {match[1]!r}")


def test_a_prompt_with_an_outcome_passes(repo: Path) -> None:
    files = {ORACLE: _prompt(expected_outcome='"A hello."')}
    _expect_clean(_refusal(repo, files), "refused an allowed prompt key")


def test_brackets_in_the_probe_body_are_not_counted_as_nesting(repo: Path) -> None:
    body = _nest(grants.MAX_NESTING + 1)
    reason = _refusal(repo, {PROBE: f"{_PROBE_HEAD}---\n{body}\n"})
    _expect_clean(reason, "counted brackets after the closing fence")


def test_the_size_limit_is_at_most_one_mebibyte() -> None:
    if grants.MAX_FILE_BYTES > 2**20:
        pytest.fail(
            f"MAX_FILE_BYTES is {grants.MAX_FILE_BYTES}, over the 1 MiB the memory bound needs"
        )


@pytest.mark.parametrize("rel", [ORACLE, PROBE])
def test_a_trust_file_over_the_size_limit_is_refused(repo: Path, rel: str) -> None:
    text = TRUST_PROBE if rel == PROBE else TRUST_PROMPT
    reason = _refusal(repo, {rel: text + "x" * grants.MAX_FILE_BYTES})
    _expect_refusal(reason, "too large to read", rel)


@pytest.mark.parametrize("rel", [ORACLE, PROBE])
def test_a_trust_file_at_the_size_limit_is_not_refused(repo: Path, rel: str) -> None:
    text = TRUST_PROBE if rel == PROBE else TRUST_PROMPT
    padding = "x" * (grants.MAX_FILE_BYTES - len(text.encode("utf-8")))
    _expect_clean(_refusal(repo, {rel: text + padding}), "refused a file at the size limit")


@pytest.mark.parametrize("rel", [ORACLE, PROBE])
def test_a_trust_file_that_is_not_utf8_is_refused(repo: Path, rel: str) -> None:
    reason = _refusal(repo, {rel: b"---\n\xff\n---\n"})
    if "grants a tool" in reason or rel not in reason:
        pytest.fail(f"expected a read refusal naming {rel!r}, got {reason!r}")


def test_a_case_named_after_a_repo_local_skill_is_refused(repo: Path) -> None:
    files = {
        ".claude/skills/localskill/SKILL.md": "skill",
        f"{TRUST}/cases/localskill/graders/g.md": "grader only",
    }
    _expect_refusal(_refusal(repo, files), STAGED_SKILL_REFUSAL, "localskill")


def test_an_empty_untracked_case_directory_named_after_a_local_skill_is_refused(repo: Path) -> None:
    _refusal(repo, {".claude/skills/localskill/SKILL.md": "skill"})
    (repo / TRUST / "cases" / "localskill").mkdir()
    reason = str(guard.refusal(repo, None, trust=True))
    _expect_refusal(reason, STAGED_SKILL_REFUSAL)


def test_a_case_named_after_a_shipped_skill_is_not_refused(repo: Path) -> None:
    files = {
        ".claude/skills/oracle/SKILL.md": "skill",
        "src/claude/skills/oracle/SKILL.md": "skill",
    }
    _expect_clean(_refusal(repo, files), "refused a case that names a shipped skill")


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
    monkeypatch.setattr(guard, "_refusal_reasons", Mock(side_effect=ValueError))
    if str(guard.refusal(repo, None, trust=True)) != "ValueError":
        pytest.fail("an error with an empty message did not refuse")


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0, reason="needs a mode bit that binds the user"
)
def test_an_unreadable_case_directory_is_refused_not_raised(repo: Path) -> None:
    _refusal(repo, {})
    cases = repo / TRUST / "cases"
    cases.chmod(0o000)
    try:
        reason = str(guard.refusal(repo, None, trust=True))
    finally:
        cases.chmod(0o755)
    if not reason:
        pytest.fail("an unreadable case directory passed the guard")


@POSIX_ONLY
def test_a_symlinked_trust_prompt_is_refused(repo: Path) -> None:
    write(repo, f"{TRUST}/target.txt", "x")
    (repo / TRUST / "cases/oracle/prompt.md").unlink()
    (repo / TRUST / "cases/oracle/prompt.md").symlink_to(repo / TRUST / "target.txt")
    _expect_refusal(_refusal(repo, {}), "not a regular file")


def test_an_edit_hidden_from_git_status_is_still_read(repo: Path) -> None:
    """`assume-unchanged` hides a working-tree edit from the dirty check, not from the stager."""
    _refusal(repo, {})
    git(repo, "update-index", "--assume-unchanged", ORACLE)
    write(repo, ORACLE, _prompt(allowed_tools='["Bash"]'))
    _expect_refusal(str(guard.refusal(repo, None, trust=True)), "allowed_tools is ['Bash']")


def test_a_grant_in_a_grader_file_is_not_read(repo: Path) -> None:
    grader = {f"{TRUST}/cases/oracle/graders/g.md": _prompt(allowed_tools='["Bash"]')}
    _expect_clean(_refusal(repo, grader), "a grader file was read as a prompt")


def test_a_trust_grant_does_not_refuse_an_agent_pass(repo: Path) -> None:
    granting = {ORACLE: _prompt(allowed_tools='["Bash"]')}
    _expect_clean(_refusal(repo, granting, probe=False, agent="qa"), "a trust grant refused")


def test_a_trust_pass_lists_at_most_five_grants(repo: Path) -> None:
    names = {f"{TRUST}/cases/c{n}/prompt.md": _prompt(artifact_publish="true") for n in range(7)}
    reason = _refusal(repo, names)
    if "c4/prompt.md" not in reason or "c5/prompt.md" in reason:
        pytest.fail(f"expected five listed grants, got {reason!r}")
