"""Order the stored passes of one skill or agent by their recorded start time.

:func:`order_findings` orders the stored :class:`Pass` records by ``startedAt`` and reports
an ambiguous order among the candidate passes of one tree (:func:`pass_key`).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timezone
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

Json = Any
_COUNTED = ("genuine", "refusal", "unknown")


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


def comparable_findings(b: Pass, d: Pass, *, agent: bool) -> list[str]:
    """Check receipt comparability and recorded agent pass order."""
    base, deciding = b.receipt, d.receipt
    problems = [
        f"baseline and deciding pass differ in {key}: {base[key]!r} vs {deciding[key]!r}"
        for key in ("judge_model", "claude_version", "served_model", "ablation")
        if base[key] != deciding[key]
    ]
    if agent and base["served_model_verified"] != deciding["served_model_verified"]:
        problems.append("baseline and deciding pass differ in served_model_verified")
    before = started_at(b.aggregate) or datetime.max.replace(tzinfo=UTC)
    after = started_at(d.aggregate) or datetime.min.replace(tzinfo=UTC)
    if agent and before >= after:
        problems.append("agent baseline must start before its deciding candidate")
    return problems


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


def log_coverage(
    report: Callable[[str], None],
    skill: str,
    sides: tuple[dict[str, Json], dict[str, Json]],
    *,
    fallback: bool,
) -> None:
    """Log attempted, eligible, refused, unknown, and other unscored runs per agent pass side."""
    for side, stats in zip(("baseline", "candidate"), sides, strict=True):
        total: Counter[str] = Counter()
        for st in stats.values():
            total.update(dict(st.classes))
        n = {k: total[k] for k in _COUNTED}
        attempted = sum(total.values())
        report(
            f"agent {skill} {side}: {attempted} attempted, {n['genuine']} eligible, "
            f"{n['refusal']} refused, {n['unknown']} unknown, "
            f"{attempted - sum(n.values())} other unscored"
        )
    if fallback:
        report(f"agent {skill}: unverified pinned-model fallback comparison")
