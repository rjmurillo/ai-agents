"""The owner-read guard of the agent runner: refuse a paid pass the owner has not read.

`evals/agents/run.py` loads this module only when a paid pass needs it, because it imports
`skill_rewrite_skills`, which imports PyYAML. Under an interpreter without it the runner refuses
the pass with a reason (exit 2) and no traceback.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from skill_rewrite_blobs import regular_files
from skill_rewrite_skills import Git, GitError

if TYPE_CHECKING:
    from pathlib import Path

OWNER_READ_FILE = "owner-read.json"
# The bound paths of the owner read (ADR-057 Amendment 2026-12-01 item 6): the prompt and the
# graders of every verdict case of an agent whose name does not start with an underscore.
_BOUND = re.compile(r"evals/agents/[^_/][^/]*/verdict-[^/]+/(?:prompt\.md|graders/[^/]+\.md)")
_TRUST_PREFIX = "evals/agents/_trust/"
_GUARDED = ("evals/agents", "src/claude", ".claude/skills")
# test_plugin_exclusions_match_the_stager pins this to SCRATCH_IGNORE in the adapter.
PLUGIN_COPY_IGNORES = frozenset({".git", ".in_use", "evals", "__pycache__"})
# The runner appends to this file on every pass, so it cannot count as an uncommitted change.
_LEDGER_PATH = "evals/agents/ledger.jsonl"


def _git(repo: Path, *args: str, stdin: str = "") -> str:
    """Run one git command in *repo* through the `Git` reader of the rewrite gate.

    Returns:
        The standard output.

    Raises:
        ValueError: Git cannot start, times out, or exits non-zero.
    """
    try:
        return str(Git(repo).text(*args, stdin=stdin.encode("utf-8") if stdin else None))
    except GitError as exc:
        raise ValueError(str(exc)) from exc


def read_hash(repo: Path, ref: str = "HEAD", *, trust: bool = False) -> tuple[str, int]:
    """Hash the `git ls-tree -r <ref> -- evals/agents` rows the owner read, and count them.

    The rows are the bound paths of every agent (`_BOUND`), or every path under
    `evals/agents/_trust/` for the trust read. The hash is `git hash-object --stdin` over those
    rows, one per line, as `ls-tree` prints them for an ASCII path.

    Returns:
        The hash and the number of rows.
    """
    rows = []
    # `-z` keeps a non-ASCII path unquoted, so it stays in the filter and the hash.
    for row in _git(repo, "ls-tree", "-r", "-z", ref, "--", "evals/agents").split("\0"):
        path = row.partition("\t")[2]
        if path.startswith(_TRUST_PREFIX) if trust else _BOUND.fullmatch(path):
            rows.append(row + "\n")
    return _git(repo, "hash-object", "--stdin", stdin="".join(rows)).strip(), len(rows)


def _owner_read_problem(repo: Path, *, trust: bool) -> str:
    """Compare the recorded owner read with the tree at HEAD.

    Returns:
        The reason the recorded owner read does not cover HEAD, or an empty string.
    """
    scope = _TRUST_PREFIX if trust else "evals/agents/<agent>/verdict-*/"
    path = repo / "evals" / "agents" / OWNER_READ_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return f"{path} is missing or not JSON ({exc}); no owner read covers {scope}"
    entry = data.get("trust") if trust and isinstance(data, dict) else data
    recorded = entry.get("hash") if isinstance(entry, dict) else None
    if not isinstance(recorded, str):
        what = "records no `trust` hash" if trust else "records no `hash`"
        return f"a pass needs an owner read of {scope}, and {OWNER_READ_FILE} {what}"
    actual, _ = read_hash(repo, trust=trust)
    if actual != recorded:
        return (
            f"the hash of {scope} at HEAD is {actual}, but {OWNER_READ_FILE} records {recorded}: "
            "the owner has not read this change"
        )
    return ""


def _dirty(repo: Path) -> list[str]:
    """List the uncommitted or untracked paths under the guarded trees, the ledger excepted.

    Returns:
        The paths as `git status --porcelain` prints them.
    """
    out = _git(repo, "status", "--porcelain", "--untracked-files=all", "--", *_GUARDED)
    return [line[3:] for line in out.splitlines() if line[3:] != _LEDGER_PATH]


def _unbound(repo: Path, agent: str) -> list[str]:
    """Tracked files under `evals/agents/<agent>/` that the owner read does not bind.

    `shutil.copytree` in `build_agent_root` copies the whole agent directory into the staged
    root, so a tracked file outside the bound paths reaches the session unread. `split.json` is
    a gate input that the session never uses. This guard reads `git ls-files`, so it sees tracked
    files only; `_ignored` covers the gitignored files of the same directory.

    Returns:
        The repository paths of those files.
    """
    prefix = f"evals/agents/{agent}/"
    tracked = _git(repo, "ls-files", "--", prefix).splitlines()
    return [p for p in tracked if not _BOUND.fullmatch(p) and p != f"{prefix}split.json"]


def _ignored(repo: Path, prefix: str) -> list[str]:
    """Gitignored files under the supplied repository path.

    `_dirty` and `_unbound` do not list ignored files, but the stager can copy them.

    Returns:
        The repository paths of those files.
    """
    out = _git(repo, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--", prefix)
    return [p for p in out.split("\0") if p]


def _refusal_reasons(repo: Path, agent: str | None, *, trust: bool) -> list[str]:
    """Collect each reason of `owner_read_refusal`.

    Returns:
        One entry per check; an empty entry is a check that passed.
    """
    dirty = _dirty(repo)
    git = Git(repo)
    regular_files(git, "HEAD", "src/claude/")  # called for its GitError on a non-regular input
    reasons = [f"uncommitted or untracked changes: {', '.join(sorted(dirty)[:5])}" if dirty else ""]
    reasons.append(_owner_read_problem(repo, trust=False))
    if trust:
        reasons.append(_owner_read_problem(repo, trust=True))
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
                f"evals/agents/{agent}/ holds tracked files the owner read skips: {stray[:5]}"
            )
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


def refusal(repo: Path, agent: str | None, *, trust: bool) -> str:
    """The reason to refuse a paid pass, or an empty string.

    A paid pass is any pass that is not a dry run. It needs: no uncommitted or untracked change
    under `evals/agents/`, `src/claude/`, or `.claude/skills/`; the bound-path hash at HEAD equal
    to the one in `owner-read.json`; only regular tracked plugin and selected case inputs;
    no gitignored plugin files that staging copies; and, for an agent pass, no tracked file outside
    the bound paths and no gitignored case file. A `--trust` pass also needs a matching `trust`
    hash for `evals/agents/_trust/`.

    Args:
        repo: Repository root.
        agent: Agent of an `--agent` pass, else None.
        trust: True for a `--trust` pass.

    Returns:
        The reasons joined by `; `, or an empty string.
    """
    try:
        reasons = _refusal_reasons(repo, agent, trust=trust)
    except (ValueError, GitError) as exc:
        return str(exc)
    return "; ".join(r for r in reasons if r)
