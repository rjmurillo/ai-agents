"""Append-only history of stored aggregates under ``evals/skill-rewrites/<skill>/``.

Aggregate files keep the first run on record (ADR-057 Amendment 2026-11-28
item 6): a later pass is a new file, so an edit or delete of an existing one
fails. ``receipt.json`` and ``retired.json`` may change, since the receipt is
rewritten after each pass and ``retired.json`` grows with the cases.
"""

from __future__ import annotations

from skill_rewrite_context import RETIRED_FILE, Context

RECEIPT_FILE = "receipt.json"


def is_aggregate_file(path: str, results_dir: str) -> bool:
    return (
        path.startswith(results_dir)
        and path.endswith(".json")
        and not path.endswith((f"/{RETIRED_FILE}", f"/{RECEIPT_FILE}"))
    )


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
