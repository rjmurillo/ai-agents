"""Tool and publish grant checks for the agent runner.

`build_trust_root` in `evals/agents/run.py` stages each trust case prompt and the probe agent
with their settings. The retired owner-read hash was the only check on those settings, so a
committed change to a tool grant reached a paid `--trust` pass unseen. `trust_grants` reads the
tracked trust files from the working tree, as the stager copies them, and reports each file that
grants a tool or a publication, repeats or adds a key, stages a repo-local skill, or cannot be
read. Verdict prompts may use the four tools in the converted corpus. Both checks run from
`skill_rewrite_owner_read`, which keeps the tree and layout checks.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

import yaml

from scripts.eval import skill_cases
from scripts.hook_utilities.frontmatter_block import parse_frontmatter

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.hook_utilities.frontmatter_block import FrontmatterResult

TRUST_PROBE = "evals/agents/_trust/agents/zz-probe.md"
# Pin the reviewed grant independently of the converter that writes the corpus.
VERDICT_TOOLS = ("Glob", "Grep", "Read", "Skill")
# The keys a prompt may carry: those the skill-case converter writes, plus `model`.
# test_the_trust_prompt_keys_match_the_converter_output reads the committed converter output.
PROMPT_KEYS = frozenset(
    {
        "name",
        "description",
        "expected_outcome",
        "tags",
        "model",
        "max_turns",
        "allowed_tools",
        "artifact_publish",
    }
)
# The probe may carry `name` and `description` only.
PROBE_KEYS = frozenset({"name", "description"})
# Line breaks other than LF: a host may read them as line ends where the guard does not.
_EXOTIC_BREAKS = re.compile(r"[\r\x85\u2028\u2029]")
_FENCE = re.compile(r"-{3,}\s*")
# The one line a probe key may take: the key and a text on the same line.
_PROBE_LINE = re.compile(r"(?:name|description): \S.*")
# One JSON string literal on one line, or the rest of the line when the string is not closed. The
# pattern cannot fail, so the scan never retries from a later quote and takes linear time.
_JSON_STRING = re.compile(r'"(?:[^"\\\n]|\\.?)*"?')
# More digits than any committed value holds. CPython refuses an int of more than 4300 digits by
# default and an environment variable lifts that limit, so the guard counts digits in the text.
_LONG_NUMBER = re.compile(r"\d{1001,}")
# Bracket depth a frontmatter value may reach.
MAX_NESTING = 32
# Frontmatter lines a trust file may hold. The loader of the probe compares every key with each
# earlier key, so a hostile file of thousands of keys would stall the check.
MAX_LINES = 100
# Characters of probe frontmatter. The probe is plain YAML with two short values. A key flood on
# one line has no line break to count, and the loader compares every key with each earlier key.
MAX_PROBE_CHARS = 4096
# An anchor or alias lets a small probe expand without bound when the loader compares keys. A tag
# makes the loader raise an error type that no caller handles, such as `!!bool x`.
_ANCHOR_ALIAS_TAG = re.compile(r"[&*!]")
# Bytes of one trust file. A prompt or the probe holds a few hundred bytes. A file of 50 MB took
# 5 GB of memory in the nesting scan, so a read stops after one MiB and a longer file is refused.
MAX_FILE_BYTES = 1_048_576
_TOO_LONG = "the frontmatter is too long to read"
_INDIRECT = "a YAML anchor, alias, or tag is not read"
_NESTED = "a value is nested too deeply to read"
# A probe holds its opening and closing fence and no other fence line.
PROBE_FENCES = 2


def _depth(text: str) -> int:
    """Count the deepest bracket or brace nesting of *text*, as text.

    Returns:
        The deepest nesting level; 0 when *text* holds no opening bracket.
    """
    depth = deepest = 0
    for char in text:
        if char in "[{":
            depth += 1
            deepest = max(deepest, depth)
        elif char in "]}":
            depth = max(depth - 1, 0)
    return deepest


def _unreadable(lines: list[str], *, json_values: bool) -> str:
    """Name why the frontmatter *lines* are too large to read, from the text alone.

    The check runs before any parser, so the answer does not depend on the recursion limit, the C
    stack, or the integer digit limit of the interpreter. JSON values drop string literals, then
    count the nesting depth. YAML quoting differs, so a YAML value counts every opening bracket,
    which is never less than the depth.

    Returns:
        A clause for more than `MAX_LINES` lines, a number of more than 1000 digits, brackets
        nested deeper than `MAX_NESTING`, or a probe of more than `MAX_PROBE_CHARS` characters
        or with an anchor, alias, or tag, else an empty string.
    """
    if len(lines) > MAX_LINES:
        return _TOO_LONG
    text = "\n".join(lines)
    if json_values:
        text = _JSON_STRING.sub('""', text)
    if _LONG_NUMBER.search(text):
        return "a number is too long to read"
    deepest = _depth(text) if json_values else sum(text.count(c) for c in "[{")
    if deepest > MAX_NESTING:
        return _NESTED
    if json_values:
        return ""
    if len(text) > MAX_PROBE_CHARS:
        return _TOO_LONG
    return _INDIRECT if _ANCHOR_ALIAS_TAG.search(text) else ""


def _prompt_problem(path: str, text: str, allowed: tuple[str, ...]) -> str:
    """Describe the first key or value problem of a prompt that parses, or return nothing.

    Case files hold JSON values, so `skill_cases.parse_frontmatter` reads them, as it does for
    the skill cases. That reader keeps the last of a repeated key, so a repeat refuses here. A key
    outside `PROMPT_KEYS` refuses too, so a spelling variant cannot hide a grant. Both keys must
    be present: the repository does not document what the host does with an absent
    `allowed_tools` or `artifact_publish`, so an absent key refuses.

    Returns:
        The finding for *path*, or an empty string.
    """
    meta, _ = skill_cases.parse_frontmatter(text, path)
    head, _ = skill_cases.frontmatter_lines(text, path)
    keys = [line.partition(": ")[0] for line in head]
    extra = sorted(set(keys) - PROMPT_KEYS)
    tools = meta.get("allowed_tools", "absent")
    publish = meta.get("artifact_publish", "absent")
    invalid_tools = (
        not isinstance(tools, list)
        or any(not isinstance(tool, str) for tool in tools)
        or sorted(tools) != list(allowed)
    )
    prompt_set = "verdict" if allowed else "trust"
    problems = (
        (len(keys) != len(set(keys)), "repeats a frontmatter key"),
        (bool(extra), f"keys outside the {prompt_set} prompt set: {extra}"),
        (invalid_tools, f"allowed_tools is {tools!r}; expected {list(allowed)}"),
        (json.dumps(publish) != "false", f"artifact_publish is {publish!r}, not false"),
    )
    return next((f"{path}: {why}" for bad, why in problems if bad), "")


def _prompt_unreadable(path: str, text: str) -> str:
    """Describe why one case prompt cannot be read, or return an empty string.

    A value whose brackets nest deeper than `MAX_NESTING` refuses by a count of the text, so the
    reason is the same on every interpreter. The `RecursionError` arm stays as a backstop.

    Returns:
        The finding for *path*, or an empty string when the frontmatter parses.
    """
    if _EXOTIC_BREAKS.search(text):
        return f"{path}: holds a line break other than LF"
    try:
        head, _ = skill_cases.frontmatter_lines(text, path)
        if problem := _unreadable(head, json_values=True):
            return f"{path}: {problem}"
        skill_cases.parse_frontmatter(text, path)
    except skill_cases.CaseTreeError as exc:
        return str(exc)
    except RecursionError:
        return f"{path}: {_NESTED}"
    except ValueError as exc:
        return f"{path}: a frontmatter value cannot be read: {exc}"
    return ""


def _probe_grant(path: str, text: str) -> str:
    """Describe a key beyond `name` and `description` in the trust probe, or return nothing.

    The probe is an agent file, so its frontmatter is YAML. It uses the loader of the other
    frontmatter checks, which rejects a repeated key. A file that does not parse refuses. Any key
    beyond the two, `tools` among them, refuses, so the probe cannot gain a tool, a server, a hook,
    or a permission mode. The fences must be exactly `---`, because the loader accepts longer ones.
    No other line may start with `---`, because a reader may close the block at a later one.
    A probe with no `name` text refuses: an empty block is the shape where a later block can hide a
    key. Each frontmatter line must hold one key and its text, so a quoted value cannot span lines
    and carry a `key: value` line that a line reader takes for a key.
    A `description` that is present and null (`null`, `~`) refuses, because both probe keys are
    text. An absent `description` passes.
    An absent `tools` key passes. `.claude/rules/claude-agents.md` treats that as inheriting tools.

    Returns:
        The finding for *path*, or an empty string when the probe declares no other key.
    """
    loaded = _load_probe(path, text)
    if isinstance(loaded, str):
        return loaded
    lines = text.split("\n")
    closing = next((ln for ln in lines[1:] if _FENCE.fullmatch(ln)), None)
    meta = loaded.metadata or {}
    extra = sorted(map(str, set(meta) - PROBE_KEYS))
    nested = sorted(k for k in PROBE_KEYS if not isinstance(meta.get(k), (str, type(None))))
    fences = sum(1 for ln in lines if ln.startswith("---"))
    block = lines[1 : lines.index(closing, 1)] if closing is not None else []
    single = len(block) == len(meta) and all(_PROBE_LINE.fullmatch(ln) for ln in block)
    problems = (
        (lines[0] != "---" or closing != "---", "the frontmatter fences are not exactly ---"),
        (fences != PROBE_FENCES, f"the probe holds {fences} fence lines, not {PROBE_FENCES}"),
        (bool(extra), f"declares keys beyond name and description: {extra}"),
        (bool(nested), f"{nested} must be text, because a block value nests without brackets"),
        (not isinstance(meta.get("name"), str) or not meta["name"], "the probe declares no name"),
        ("description" in meta and meta["description"] is None, "the probe description is null"),
        (not single, "a probe key must sit on one line, as name: or description: and its text"),
    )
    return next((f"{path}: {why}" for bad, why in problems if bad), "")


def _load_probe(path: str, text: str) -> FrontmatterResult | str:
    """Parse the trust probe, or describe why it cannot be read.

    Returns:
        The parse result, or the finding for *path*.
    """
    if _EXOTIC_BREAKS.search(text):
        return f"{path}: holds a line break other than LF"
    lines = text.split("\n")
    closing = next((i for i, ln in enumerate(lines[1:], 1) if _FENCE.fullmatch(ln)), len(lines))
    if problem := _unreadable(lines[1:closing], json_values=False):
        return f"{path}: {problem}"
    try:
        result = parse_frontmatter(text, yaml)
    except RecursionError:
        return f"{path}: {_NESTED}"
    except ValueError as exc:
        return f"{path}: a frontmatter value cannot be read: {exc}"
    if not result.ok:
        return f"{path}: frontmatter does not parse ({result.status.name})"
    return result


def _staged_skill(repo: Path, name: str) -> str:
    """Describe a trust case directory whose name makes `build_root` stage a repo-local skill.

    `build_root` in `evals/skills/run.py` copies `.claude/skills/<case>` into the staged plugin
    when the case name is not a skill of `src/claude/skills/` and the local entry is a directory.

    Returns:
        The finding for the case directory *name*, or an empty string.
    """
    local = repo / ".claude" / "skills" / name
    shipped = repo / "src" / "claude" / "skills" / name
    if shipped.is_dir() or not local.is_dir() or local.is_symlink():
        return ""
    return f"evals/agents/_trust/cases/{name}: the name stages the repo-local skill {local.name}"


def _read(repo: Path, path: str) -> str:
    """Read one tracked file from the working tree, the bytes that staging copies.

    Returns:
        The decoded text.

    Raises:
        ValueError: The file cannot be read, is not UTF-8, or holds more than `MAX_FILE_BYTES`.
    """
    target = repo / path
    if target.is_symlink() or not target.is_file():
        msg = f"{path}: is not a regular file"
        raise ValueError(msg)
    try:
        with target.open("rb") as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
        text = data.decode("utf-8") if len(data) <= MAX_FILE_BYTES else ""
    except (OSError, UnicodeDecodeError) as exc:
        msg = f"{path}: {exc}"
        raise ValueError(msg) from exc
    if len(data) > MAX_FILE_BYTES:
        msg = f"{path}: is too large to read"
        raise ValueError(msg)
    return text


def trust_grants(repo: Path, tracked: list[str]) -> list[str]:
    """Findings for tracked trust files that grant a tool or publish a report.

    Each file is read from the working tree, as the stager does, so an index flag that hides an
    edit from `git status` does not hide it here. A file that cannot be read, or is not a regular
    file, refuses. Case names come from the directory, as `build_root` takes them, because git
    lists no empty directory. A tracked file named `prompt.md` at any depth is read as a case
    prompt, because the host may treat it as one. This check binds the keys and the
    `allowed_tools` and `artifact_publish` values of each prompt, and the keys of the probe. The
    probe `name` and `description` must be text. It does not read prompt text, grader text, grader
    frontmatter, the probe body, or the values of `expected_outcome`, `model`, `max_turns`,
    `tags`, and the prompt `name` and `description`. It refuses a
    case name that stages a repo-local skill. The caller does not re-check that skill name
    against the CI tree, so that refusal holds on a local pass only.

    Returns:
        One finding per file that grants, or does not parse.
    """
    cases = repo / "evals" / "agents" / "_trust" / "cases"
    names = sorted(p.name for p in cases.iterdir() if p.is_dir()) if cases.is_dir() else []
    findings = [_staged_skill(repo, name) for name in names]
    findings += [_file_grant(repo, path, ()) for path in tracked]
    return [f for f in findings if f]


def verdict_grants(repo: Path, tracked: list[str]) -> list[str]:
    """Check the tracked verdict prompts in the selected agent tree.

    Returns:
        One finding per prompt with an invalid grant.
    """
    return [finding for path in tracked if (finding := _file_grant(repo, path, VERDICT_TOOLS))]


def _file_grant(repo: Path, path: str, allowed: tuple[str, ...]) -> str:
    """Check the bytes the stager copies against the expected grant.

    Returns:
        The finding for *path*; empty for a file the guard does not read.
    """
    if path == TRUST_PROBE:
        return _probe_grant(path, _read(repo, path))
    if path.endswith("/prompt.md"):
        text = _read(repo, path)
        return _prompt_unreadable(path, text) or _prompt_problem(path, text, allowed)
    return ""
