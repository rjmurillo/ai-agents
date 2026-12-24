"""Mechanical tree and staging guard for the agent runner.

`evals/agents/run.py` loads this module only when a paid pass needs it, because it imports
`skill_rewrite_skills`, which imports PyYAML. Under an interpreter without it the runner refuses
the pass with a reason (exit 2) and no traceback.

Human `owner-read.json` attestation was retired by ADR-057 Amendment 2026-12-17. The guard
retains the other mechanical checks: tree cleanliness, tracked regular inputs, agent case layout
bounds, and gitignored files that staging copies. It checks tool and publish grants.
The amendment lists the checks it lost.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from skill_rewrite_blobs import regular_files
from skill_rewrite_skills import Git, GitError
from skill_rewrite_trust_grants import trust_grants, verdict_grants

if TYPE_CHECKING:
    from pathlib import Path

# Allowed tracked layout for an agent corpus directory (minus `split.json`):
# the prompt, graders, and `reason-signal.json` diagnostic of every verdict case whose agent name
# does not start with `_`. `build_root` in `evals/skills/run.py` drops every `*.json` file, so the
# diagnostic never reaches the session.
_BOUND = re.compile(
    r"evals/agents/[^_/][^/]*/verdict-[^/]+/"
    r"(?:(?P<prompt>prompt\.md)|graders/[^/]+\.md|reason-signal\.json)"
)
# Allowed tracked layout for `evals/agents/_trust/`: the probe agent that `build_trust_root` copies,
# and the prompt and graders of each trust case. test_trust_probe_name_matches_the_runner pins
# the probe name to `TRUST_AGENT` in `evals/agents/run.py`.
_TRUST_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]*"
_TRUST_BOUND = re.compile(
    rf"evals/agents/_trust/(?:agents/zz-probe\.md|cases/{_TRUST_NAME}/"
    rf"(?:prompt\.md|graders/{_TRUST_NAME}\.md))"
)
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


def _agent_reasons(repo: Path, agent: str) -> list[str]:
    """Refusal reasons for the verdict layout and prompt grants of the selected agent.

    `shutil.copytree` in `build_agent_root` copies the whole agent directory into the staged
    root, so a tracked file outside the expected case layout reaches the session unexpectedly.
    `split.json` is a gate input that the session never uses. This guard reads `git ls-files -z`,
    so it sees tracked files only without octal quoting of non-ASCII names; `_ignored` covers the
    gitignored files of the same directory.

    Returns:
        One reason per failed check.
    """
    prefix = f"evals/agents/{agent}/"
    out = _git(repo, "ls-files", "-z", "--", prefix)
    tracked = _nul_split(out)
    stray = [p for p in tracked if not _BOUND.fullmatch(p) and p != f"{prefix}split.json"]
    prompts = [p for p in tracked if (match := _BOUND.fullmatch(p)) and match["prompt"]]
    grants = verdict_grants(repo, prompts)
    reasons = []
    if stray:
        reasons.append(f"{prefix} holds tracked files outside the case layout: {stray[:5]}")
    if grants:
        reasons.append(f"{prefix} has invalid verdict prompt grants ({len(grants)}): {grants[:5]}")
    return reasons


def _trust_unbound(repo: Path) -> list[str]:
    """Tracked files under `evals/agents/_trust/` outside the allowed trust layout.

    The retired owner-read hash was the only check that bound this tree. `build_trust_root`
    copies `_trust/cases/` whole and the one probe file. The layout is stricter than that copy:
    it also refuses a tracked file the stager never copies, so the tree stays one known shape.
    It is an allowlist, so an empty tree or a missing probe passes here and fails in the copy.
    This guard reads `git ls-files -z`, like the verdict layout check.

    Returns:
        The repository paths of those files.
    """
    out = _git(repo, "ls-files", "-z", "--", "evals/agents/_trust/")
    return [p for p in _nul_split(out) if not _TRUST_BOUND.fullmatch(p)]


def _ignored(repo: Path, prefix: str) -> list[str]:
    """Gitignored files under the supplied repository path.

    The stager can copy ignored files. The dirty and tracked-file checks do not list them.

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
        reasons += _agent_reasons(repo, agent)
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
    tree = "evals/agents/_trust/"
    grants = trust_grants(repo, _nul_split(_git(repo, "ls-files", "-z", "--", tree)))
    found_grants = f"({len(grants)} found): {grants[:5]}"
    return [
        reason
        for found, reason in (
            (
                stray,
                f"evals/agents/_trust/ holds tracked files outside the trust layout: {stray[:5]}",
            ),
            (
                grants,
                f"{tree} grants a tool or publication, or holds an unreadable file {found_grants}",
            ),
        )
        if found
    ]


def refusal(repo: Path, agent: str | None, *, trust: bool) -> str:
    """The reason to refuse a paid pass, or an empty string.

    A paid pass is any pass that is not a dry run. It needs: no uncommitted or untracked change
    under `evals/agents/` (ledger excepted), `src/claude/`, `.claude/skills/`; only regular tracked
    plugin and selected case inputs; no gitignored plugin files staging copies; for an agent pass,
    no tracked file outside the case layout or `split.json`, no gitignored case file, and no
    invalid tool or publish grant among the verdict prompts; and, for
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
        return str(exc) or type(exc).__name__
    return "; ".join(r for r in reasons if r)
