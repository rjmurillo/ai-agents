"""Append-only history of stored aggregates under ``evals/skill-rewrites/<skill>/``.

Pass files (``<pass>/aggregate-result.json`` and ``<pass>/receipt.json``) keep the first
run on record (ADR-057 Amendment 2026-11-28 item 6): a later pass is a new directory, so
an edit or delete of an existing file fails. ``retired.json`` and files outside a pass
directory may change.

:func:`order_findings` orders the stored :class:`Pass` records by ``startedAt`` and reports
an ambiguous order among the candidate passes of one tree (:func:`pass_key`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from skill_rewrite_context import Context

RECEIPT_FILE = "receipt.json"
AGGREGATE_FILE = "aggregate-result.json"


def is_aggregate_file(path: str, results_dir: str) -> bool:
    """A pass file: ``<pass>/aggregate-result.json`` or ``<pass>/receipt.json``.

    Both are append-only. The receipt fixes a pass's tree and kind, and the first
    whole-corpus candidate pass per tree decides, so rewriting either moves the verdict.
    """
    if not path.startswith(results_dir):
        return False
    rel = path[len(results_dir) :]
    return rel.count("/") == 1 and rel.rsplit("/", 1)[-1] in (AGGREGATE_FILE, RECEIPT_FILE)


def _head_blob_findings(
    ctx: Context, results_dir: str, added: dict[str, int], flagged: set[str]
) -> list[str]:
    """Each aggregate the branch added, or that the base ref holds, must reach head unchanged.

    ``Context.changes`` sees a path only when a commit differs from every parent,
    so a merge that drops a file the other parent holds never shows there.
    Comparing head to the blob at the first add needs no per-commit view.
    """
    at_head = ctx.git.tree_blobs(ctx.head, results_dir)
    problems = []
    on_base = ctx.git.tree_blobs(ctx.merge_base, results_dir)
    for path, blob in sorted(on_base.items()):
        if (
            is_aggregate_file(path, results_dir)
            and path not in flagged
            and at_head.get(path) != blob
        ):
            state = "is missing at HEAD" if path not in at_head else "differs at HEAD"
            problems.append(f"{path} from the base ref {state}; aggregates are append-only")
    for path, index in sorted(added.items()):
        commit = ctx.commits[index]
        if path in flagged or at_head.get(path) == ctx.git.tree_blobs(commit, path)[path]:
            continue
        state = (
            "is missing at HEAD"
            if path not in at_head
            else "differs at HEAD from its first-added version"
        )
        problems.append(f"{path} {state} (added in {commit[:10]}); aggregates are append-only")
    return problems


def aggregate_history(ctx: Context, results_dir: str) -> list[str]:
    """Every edit, delete, re-add, or hidden change of a stored aggregate on the branch."""
    added: dict[str, int] = {}
    problems = []
    flagged: set[str] = set()
    for index, commit in enumerate(ctx.commits):
        for path, status in ctx.changes(commit).items():
            if not is_aggregate_file(path, results_dir):
                continue
            # ``--cc`` prints one letter per parent for a merge: ``AA`` is an add.
            is_add = set(status) == {"A"}
            if is_add and path not in added:
                added[path] = index
                continue
            flagged.add(path)
            what = "added again" if is_add else "edited or deleted"
            problems.append(f"{path} is {what} in {commit[:10]}; aggregates are append-only")
    return problems + _head_blob_findings(ctx, results_dir, added, flagged)


def pass_key(tree_sha256: str, surface_sha256: str, *, agent: bool) -> str:
    """Key one pass by the tree it ran on. An agent also keys on its surface.

    The agent file is outside ``skill_tree_sha256``, so two edits of one agent share a tree
    hash. Keying on the tree alone would let the first candidate pass of the first edit decide
    for every later edit. Stricter than a skill key, by design.

    Returns:
        The tree hash for a skill, ``<tree>:<surface>`` for an agent.
    """
    return f"{tree_sha256}:{surface_sha256}" if agent else tree_sha256


@dataclass(frozen=True)
class Pass:
    """One pass directory: its receipt, stored aggregate, and whether this change adds it.

    A pass that exists at the merge base is history. It stays append-only, but it is
    neither re-verified against today's corpus nor counted toward the attempt limit.
    """

    name: str
    receipt: Any
    aggregate: Any
    new: bool = True


def started_at(agg: object) -> datetime | None:
    """The host run start recorded in the aggregate (``startedAt``), or None when absent or bad.

    The aggregate is hashed through ``aggregate_sha256``, so the value cannot move
    after the receipt is written. A naive timestamp is read as UTC.
    """
    raw = agg.get("startedAt") if isinstance(agg, dict) else None
    if not isinstance(raw, str):
        return None
    try:
        stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def order_findings(passes: list[Pass], *, agent: bool = False) -> tuple[list[Pass], list[str]]:
    """Order *passes* by ``startedAt``; refuse an ambiguous order among candidates of one tree.

    Two candidate passes for one skill tree decide which one is the first pass, so
    their order must come from a recorded field. A missing, unreadable or equal
    ``startedAt`` among them is a finding, never a guess from names or commits.
    """
    problems: list[str] = []
    by_tree: dict[str, list[Pass]] = {}
    for p in passes:
        if p.receipt.get("pass_kind") == "candidate":
            key = pass_key(
                p.receipt["skill_tree_sha256"], p.receipt["prompt_surface_sha256"], agent=agent
            )
            by_tree.setdefault(key, []).append(p)
    for group in by_tree.values():
        if len(group) < 2:
            continue
        stamps = {p.name: started_at(p.aggregate) for p in group}
        for name, stamp in stamps.items():
            if stamp is None:
                problems.append(
                    f"pass {name}: aggregate has no readable startedAt, so the order of"
                    f" {len(group)} candidate passes for one skill tree is ambiguous"
                )
        known = [s for s in stamps.values() if s is not None]
        if len(known) != len(set(known)):
            names = ", ".join(sorted(stamps))
            problems.append(
                f"candidate passes {names} share an equal startedAt: order is ambiguous"
            )
    missing = datetime.max.replace(tzinfo=timezone.utc)
    ordered = sorted(passes, key=lambda p: (started_at(p.aggregate) or missing, p.name))
    return ordered, problems
