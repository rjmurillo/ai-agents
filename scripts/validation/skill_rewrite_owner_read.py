"""Mechanical tree and staging guard for the agent runner.

`evals/agents/run.py` loads this module only when a paid pass needs it, because it imports
`skill_rewrite_skills`, which imports PyYAML. Under an interpreter without it the runner refuses
the pass with a reason (exit 2) and no traceback.

Human `owner-read.json` attestation was retired by ADR-057 Amendment 2026-12-17. The guard
retains the other mechanical checks: tree cleanliness, tracked regular inputs, agent case layout
bounds, and gitignored files that staging copies. It adds a trust tool and publish grant check.
The amendment lists the checks it lost.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

import yaml
from skill_rewrite_blobs import regular_files
from skill_rewrite_skills import Git, GitError

from scripts.eval import skill_cases
from scripts.hook_utilities.frontmatter_block import parse_frontmatter

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.hook_utilities.frontmatter_block import FrontmatterResult

# Allowed tracked layout for an agent corpus directory (minus `split.json`, handled in `_unbound`):
# the prompt and graders of every verdict case whose agent name does not start with `_`.
_BOUND = re.compile(r"evals/agents/[^_/][^/]*/verdict-[^/]+/(?:prompt\.md|graders/[^/]+\.md)")
# Allowed tracked layout for `evals/agents/_trust/`: the probe agent that `build_trust_root` copies,
# and the prompt and graders of each trust case. test_trust_probe_name_matches_the_runner pins
# the probe name to `TRUST_AGENT` in `evals/agents/run.py`.
_TRUST_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]*"
_TRUST_BOUND = re.compile(
    rf"evals/agents/_trust/(?:agents/zz-probe\.md|cases/{_TRUST_NAME}/"
    rf"(?:prompt\.md|graders/{_TRUST_NAME}\.md))"
)
_TRUST_PROBE = "evals/agents/_trust/agents/zz-probe.md"
# The keys a trust prompt may carry: those the skill-case converter writes, plus `model`.
# The probe may carry `name` and `description` only.
_TRUST_PROMPT_KEYS = frozenset(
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
_TRUST_PROBE_KEYS = frozenset({"name", "description"})
# Line breaks other than LF: a host may read them as line ends where the guard does not.
_EXOTIC_BREAKS = re.compile(r"[\x85\u2028\u2029]")
_FENCE = re.compile(r"-{3,}\s*")
_GUARDED = ("evals/agents", "src/claude", ".claude/skills")
# test_plugin_exclusions_match_the_stager pins this to SCRATCH_IGNORE in the adapter.
PLUGIN_COPY_IGNORES = frozenset({".git", ".in_use", "evals", "__pycache__"})
# The runner appends to this file on every pass, so it cannot count as an uncommitted change.
_LEDGER_PATH = "evals/agents/ledger.jsonl"


def _git(repo: Path, *args: str) -> str:
    """Run one git command in *repo* through the `Git` reader of the rewrite gate.

    Returns:
        The standard output.

    Raises:
        ValueError: Git cannot start, times out, or exits non-zero.
    """
    try:
        return str(Git(repo).text(*args))
    except GitError as exc:
        raise ValueError(str(exc)) from exc


def _dirty(repo: Path) -> list[str]:
    """List the uncommitted or untracked paths under the guarded trees, the ledger excepted.

    Returns:
        The paths as `git status --porcelain` prints them.
    """
    out = _git(repo, "status", "--porcelain", "--untracked-files=all", "--", *_GUARDED)
    return [line[3:] for line in out.splitlines() if line[3:] != _LEDGER_PATH]


def _nul_split(out: str) -> list[str]:
    """Split `git ... -z` output into paths, dropping the empty tail entry.

    Returns:
        The repository paths in the output.
    """
    return [p for p in out.split("\0") if p]


def _unbound(repo: Path, agent: str) -> list[str]:
    """Tracked files under `evals/agents/<agent>/` outside the case layout and `split.json`.

    `shutil.copytree` in `build_agent_root` copies the whole agent directory into the staged
    root, so a tracked file outside the expected case layout reaches the session unexpectedly.
    `split.json` is a gate input that the session never uses. This guard reads `git ls-files -z`,
    so it sees tracked files only without octal quoting of non-ASCII names; `_ignored` covers the
    gitignored files of the same directory.

    Returns:
        The repository paths of those files.
    """
    prefix = f"evals/agents/{agent}/"
    out = _git(repo, "ls-files", "-z", "--", prefix)
    tracked = _nul_split(out)
    return [p for p in tracked if not _BOUND.fullmatch(p) and p != f"{prefix}split.json"]


def _trust_unbound(repo: Path) -> list[str]:
    """Tracked files under `evals/agents/_trust/` outside the allowed trust layout.

    The retired owner-read hash was the only check that bound this tree. `build_trust_root`
    copies `_trust/cases/` whole and the one probe file. The layout is stricter than that copy:
    it also refuses a tracked file the stager never copies, so the tree stays one known shape.
    It is an allowlist, so an empty tree or a missing probe passes here and fails in the copy.
    This guard reads `git ls-files -z`, like `_unbound`.

    Returns:
        The repository paths of those files.
    """
    out = _git(repo, "ls-files", "-z", "--", "evals/agents/_trust/")
    return [p for p in _nul_split(out) if not _TRUST_BOUND.fullmatch(p)]


def _case_grant(path: str, text: str) -> str:
    """Describe the tool or publish grant of one trust case prompt, or return an empty string.

    Case files hold JSON values, so `skill_cases.parse_frontmatter` reads them, as it does for
    the skill cases. That reader keeps the last of a repeated key, so a repeat refuses here. A key
    outside `_TRUST_PROMPT_KEYS` refuses too, so a spelling variant cannot hide a grant. Both
    keys must be present: the repository does not document what the host does with an absent
    `allowed_tools` or `artifact_publish`, so an absent key refuses.

    Returns:
        The finding for *path*, or an empty string when the prompt grants nothing.
    """
    return _prompt_unreadable(path, text) or _prompt_problem(path, text)


def _prompt_problem(path: str, text: str) -> str:
    """Describe the first key or value problem of a prompt that parses, or return nothing.

    Returns:
        The finding for *path*, or an empty string.
    """
    meta, _ = skill_cases.parse_frontmatter(text, path)
    lines = text.split("\n")
    keys = [line.partition(": ")[0] for line in lines[1 : lines.index("---", 1)]]
    extra = sorted(set(keys) - _TRUST_PROMPT_KEYS)
    tools = meta.get("allowed_tools", "absent")
    publish = meta.get("artifact_publish", "absent")
    problems = (
        (len(keys) != len(set(keys)), "repeats a frontmatter key"),
        (bool(extra), f"keys outside the trust prompt set: {extra}"),
        (tools != [], f"allowed_tools is {tools!r}, not []"),
        (json.dumps(publish) != "false", f"artifact_publish is {publish!r}, not false"),
    )
    return next((f"{path}: {why}" for bad, why in problems if bad), "")


def _prompt_unreadable(path: str, text: str) -> str:
    """Describe why one trust case prompt cannot be read, or return an empty string.

    Returns:
        The finding for *path*, or an empty string when the frontmatter parses.
    """
    if _EXOTIC_BREAKS.search(text):
        return f"{path}: holds a line break other than LF"
    try:
        skill_cases.parse_frontmatter(text, path)
    except skill_cases.CaseTreeError as exc:
        return str(exc)
    except RecursionError:
        return f"{path}: a frontmatter value is nested too deeply to read"
    except ValueError as exc:
        return f"{path}: a frontmatter value cannot be read: {exc}"
    return ""


def _probe_grant(path: str, text: str) -> str:
    """Describe a key beyond `name` and `description` in the trust probe, or return nothing.

    The probe is an agent file, so its frontmatter is YAML. It uses the loader of the other
    frontmatter checks, which rejects a repeated key. A file that does not parse refuses. Any key
    beyond the two, `tools` among them, refuses, so the probe cannot gain a tool, a server, a hook,
    or a permission mode. The fences must be exactly `---`, because the loader accepts longer ones.
    An absent `tools` key passes. `.claude/rules/claude-agents.md` treats that as inheriting tools.

    Returns:
        The finding for *path*, or an empty string when the probe declares no other key.
    """
    loaded = _load_probe(path, text)
    if isinstance(loaded, str):
        return loaded
    lines = text.split("\n")
    closing = next((ln for ln in lines[1:] if _FENCE.fullmatch(ln)), None)
    extra = sorted(map(str, set(loaded.metadata or {}) - _TRUST_PROBE_KEYS))
    problems = (
        (lines[0] != "---" or closing != "---", "the frontmatter fences are not exactly ---"),
        (bool(extra), f"declares keys beyond name and description: {extra}"),
    )
    return next((f"{path}: {why}" for bad, why in problems if bad), "")


def _load_probe(path: str, text: str) -> FrontmatterResult | str:
    """Parse the trust probe, or describe why it cannot be read.

    Returns:
        The parse result, or the finding for *path*.
    """
    if _EXOTIC_BREAKS.search(text):
        return f"{path}: holds a line break other than LF"
    try:
        result = parse_frontmatter(text, yaml)
    except RecursionError:
        return f"{path}: frontmatter is nested too deeply to read"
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
        ValueError: The file cannot be read or is not UTF-8.
    """
    target = repo / path
    if target.is_symlink() or not target.is_file():
        msg = f"{path}: is not a regular file"
        raise ValueError(msg)
    try:
        return target.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        msg = f"{path}: {exc}"
        raise ValueError(msg) from exc


def _trust_grants(repo: Path) -> list[str]:
    """Findings for tracked trust files that grant a tool or publish a report.

    `build_trust_root` stages the trust case prompts and the probe agent with their settings, and
    the retired owner-read hash was the only check on those settings. This reads each file from
    the working tree, as the stager does, so an index flag that hides an edit from `git status`
    does not hide it here. A file that cannot be read, or is not a regular file, refuses. Case
    names come from the directory, as `build_root` takes them, because git lists no empty
    directory. A tracked file named `prompt.md` at any depth is read as a case prompt, because
    the host may treat it as one. This check binds the keys and the `allowed_tools` and
    `artifact_publish` values of each prompt, and the keys of the probe. It does not read prompt
    text, grader text, grader frontmatter, the probe body, or the values of `expected_outcome`,
    `model`, `max_turns`, `tags`, `name`, and `description`. It refuses a case name that stages a
    repo-local skill.

    Returns:
        One finding per file that grants, or does not parse.
    """
    tracked = _nul_split(_git(repo, "ls-files", "-z", "--", "evals/agents/_trust/"))
    cases = repo / "evals" / "agents" / "_trust" / "cases"
    names = sorted(p.name for p in cases.iterdir() if p.is_dir()) if cases.is_dir() else []
    findings = [_staged_skill(repo, name) for name in names]
    findings += [_file_grant(repo, path) for path in tracked]
    return [f for f in findings if f]


def _file_grant(repo: Path, path: str) -> str:
    """Describe the grant of one tracked trust file, or return an empty string.

    Returns:
        The finding for *path*; empty for a file the guard does not read.
    """
    if path == _TRUST_PROBE:
        return _probe_grant(path, _read(repo, path))
    if path.endswith("/prompt.md"):
        return _case_grant(path, _read(repo, path))
    return ""


def _ignored(repo: Path, prefix: str) -> list[str]:
    """Gitignored files under the supplied repository path.

    `_dirty` and `_unbound` do not list ignored files, but the stager can copy them.

    Returns:
        The repository paths of those files.
    """
    out = _git(repo, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--", prefix)
    return _nul_split(out)


def _refusal_reasons(repo: Path, agent: str | None, *, trust: bool) -> list[str]:
    """Collect each reason of `owner_read_refusal`.

    Returns:
        One entry per check; an empty entry is a check that passed.
    """
    dirty = _dirty(repo)
    git = Git(repo)
    regular_files(git, "HEAD", "src/claude/")  # called for its GitError on a non-regular input
    reasons = [f"uncommitted or untracked changes: {', '.join(sorted(dirty)[:5])}" if dirty else ""]
    plugin_ignored = [
        p
        for p in _ignored(repo, "src/claude/")
        if not PLUGIN_COPY_IGNORES.intersection(p.split("/")[2:])
    ]
    if plugin_ignored:
        reasons.append(
            f"src/claude/ holds gitignored files the stager copies: {plugin_ignored[:5]}"
        )
    if agent is not None:
        stray = _unbound(repo, agent)
        if stray:
            reasons.append(
                f"evals/agents/{agent}/ holds tracked files outside the case layout: {stray[:5]}"
            )
    if trust:
        reasons += _trust_reasons(repo)
    tree = "_trust" if trust else agent
    if tree is None:
        return reasons
    prefix = f"evals/agents/{tree}/"
    regular_files(git, "HEAD", prefix)  # called for its GitError on a non-regular input
    ignored = _ignored(repo, prefix)
    if ignored:
        reasons.append(
            f"evals/agents/{tree}/ holds gitignored files the stager copies: {ignored[:5]}"
        )
    return reasons


def _trust_reasons(repo: Path) -> list[str]:
    """List the refusal reasons that belong to the `_trust` tree alone.

    Returns:
        The layout reason and the grant reason, each present only when it applies.
    """
    stray = _trust_unbound(repo)
    grants = _trust_grants(repo)
    return [
        reason
        for found, reason in (
            (
                stray,
                f"evals/agents/_trust/ holds tracked files outside the trust layout: {stray[:5]}",
            ),
            (grants, f"evals/agents/_trust/ grants a tool or publication: {grants[:5]}"),
        )
        if found
    ]


def refusal(repo: Path, agent: str | None, *, trust: bool) -> str:
    """The reason to refuse a paid pass, or an empty string.

    A paid pass is any pass that is not a dry run. It needs: no uncommitted or untracked change
    under `evals/agents/` (ledger excepted), `src/claude/`, `.claude/skills/`; only regular tracked
    plugin and selected case inputs; no gitignored plugin files staging copies; for an agent pass,
    no tracked file outside the case layout or `split.json` and no gitignored case file; and, for
    a `--trust` pass, no tracked file outside the trust layout, no gitignored trust file, and no
    tool grant, publish setting, or unparseable file among the trust prompts and the probe.

    Args:
        repo: Repository root.
        agent: Agent of an `--agent` pass, else None.
        trust: True for a `--trust` pass.

    Returns:
        The reasons joined by `; `, or an empty string.
    """
    try:
        reasons = _refusal_reasons(repo, agent, trust=trust)
    except (ValueError, GitError, OSError) as exc:
        return str(exc)
    return "; ".join(r for r in reasons if r)
