"""What the skill rewrite evidence check expects of one agent, and the loop over one subject kind.

``check_skill_rewrite_evidence.py`` owns the gate and passes its own checks in, so this module
imports nothing back from it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from skill_rewrite_agent_rows import (
    AGENT_DIR,
    agent_prompt_surface_sha256,
    agent_tree_sha256,
    plugin_rows,
    read_agent,
)
from skill_rewrite_cases import corpus_sha256, split_fingerprint
from skill_rewrite_receipt import Expected

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from skill_rewrite_cases import CaseTree
    from skill_rewrite_context import Context
    from skill_rewrite_skills import Git, SkillSide
    from skill_rewrite_subject import Subject


def surface_reasons(
    name: str, base: SkillSide, head: SkillSide, paths: dict[str, str], subject: Subject
) -> list[str]:
    if subject.kind == "agent":
        path = f"{AGENT_DIR}/{name}.md"
        return [f"the rendered agent file {path} changes"] if path in paths else []
    reasons = []
    if base.shape != head.shape and not (base.shape is None and head.shape == "reference"):
        reasons.append(f"metadata.shape changes from {base.shape} to {head.shape}")
    if "driver" in (base.shape, head.shape) and base.surface != head.surface:
        reasons.append("the prompt surface of a driver skill changes")
    return reasons


def agent_expected(ctx: Context, name: str, tree: CaseTree) -> Expected:
    """An agent baseline holds the head plugin tree and the merge-base agent file.

    The tree hash leaves the agent file out, so ``Expected.tree_key`` pairs it with the surface
    hash. The baseline runs on the head tree, so a skill or sibling-agent edit in the same branch
    leaves no baseline on a tree the candidate never ran on.

    Returns:
        The receipt fields the passes of *name* must hold.
    """
    head_tree = agent_tree_sha256(rows_at(ctx, ctx.head), name)
    at_base = read_agent(ctx.git, ctx.merge_base, name).skill_md_path is not None
    return Expected(
        skill=name,
        prompt_surface_sha256=agent_prompt_surface_sha256(ctx.git, ctx.head, name),
        skill_tree_sha256=head_tree,
        base_skill_tree_sha256=head_tree,
        cases_sha256=corpus_sha256(tree),
        split_fingerprint=split_fingerprint(tree),
        tree=tree,
        agent=True,
        base_prompt_surface_sha256=(
            agent_prompt_surface_sha256(ctx.git, ctx.merge_base, name) if at_base else ""
        ),
    )


def run_subject(
    ctx: Context,
    paths: dict[str, str],
    read: Callable[[Git, str, str], SkillSide],
    examine: Callable[..., tuple[list[str], bool]],
) -> tuple[list[str], int, int]:
    """Examine every skill or agent of one subject kind that the branch changes.

    Returns:
        The findings, the count of subjects examined, and the count gated.
    """
    subject, git = ctx.subject, ctx.git
    sides = {
        n: (read(git, ctx.merge_base, n), read(git, ctx.head, n))
        for n in sorted(subject.names(paths))
    }
    deleted = [n for n, (b, h) in sides.items() if b.skill_md_path and not h.skill_md_path]
    findings: list[str] = []
    examined = gated = 0
    for name, pair in sides.items():
        if pair[0].skill_md_path is None and pair[1].skill_md_path is None:
            if any(p.startswith(f"{subject.evidence_root}/{name}/") for p in paths):
                findings.append(f"{subject.evidence_root}/{name}/ names no {subject.kind}")
            continue
        examined += 1
        found, is_gated = examine(ctx, name, pair, paths, deleted=deleted)
        findings += found
        gated += is_gated
    return findings, examined, gated


def rows_at(ctx: Context, ref: str) -> list[list[str]]:
    """Read the plugin tree at *ref* once per ref, with one subprocess for all blobs.

    Returns:
        The ``[path, sha256]`` rows of that tree.
    """
    if ref in ctx.rows:
        cached: list[list[str]] = ctx.rows[ref]
        return cached
    fresh: list[list[str]] = plugin_rows(ctx.git, ref)
    ctx.rows[ref] = fresh
    return fresh


def lacks_case_tree(ctx: Context, name: str, *, renamed_from: Sequence[str] = ()) -> bool:
    """Tell whether an agent was never gated for want of a case tree.

    The tree must be absent at HEAD, at the merge base, and at the base ref, so a branch
    that deletes the tree, or that forked before the tree landed, still fails closed. A new
    agent file beside deleted ones may be a rename, so the trees of *renamed_from* count too.

    Returns:
        True when no ref holds a case tree for the agent or for an agent it may replace.
    """
    roots = [f"{ctx.subject.cases_root}/{n}/" for n in (name, *renamed_from)]
    refs = (ctx.head, ctx.merge_base, ctx.base_ref)
    return not any(ctx.git.files(ref, root) for ref in refs for root in roots)
