"""Count one arm of the worker effort test: its PRs, its deliveries and its spend."""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.model_frontier_pairs import MIN_DECIDED, MIN_DELIVERIES
from scripts.factory.model_frontier_rows import Delivery
from scripts.factory.model_frontier_switch import WORKER, Level

if TYPE_CHECKING:
    from scripts.factory.effort_test_lanes import Lane


class Spend(NamedTuple):
    """The list-price spend of an arm. ``missing`` counts the sessions without tokens in the log."""

    low: float
    high: float
    missing: int


class Arm(NamedTuple):
    """The numbers of one arm."""

    effort: str
    lanes: int
    off_route: int
    changed: int
    t3_runs: int
    level: Level
    merged: int
    rescued: int
    closed: int
    open: int
    spend: Spend

    @property
    def decided(self) -> int:
        """Count the PRs that ended. A rescued one is not a merge of the arm."""
        return self.merged + self.rescued + self.closed

    @property
    def delivered(self) -> int:
        """Count the groups of lanes that share a PR and have a decided one."""
        return len(self.level.runs)

    @property
    def large(self) -> bool:
        """Tell whether the sample reaches both floors of FRONTIER.md."""
        return self.decided >= MIN_DECIDED and self.delivered >= MIN_DELIVERIES


def _spend(lanes: list[Lane], usage: dict[str, tuple[float, float]]) -> Spend:
    sessions = {session for lane in lanes for session in lane.sessions}
    known = [price for session in sessions if (price := usage.get(session, (0, 0)))[1] > 0]
    return Spend(
        sum(low for low, _ in known), sum(high for _, high in known), len(sessions) - len(known)
    )


def _groups(lanes: list[Lane]) -> list[list[Lane]]:
    """Group the lanes that share a PR, and keep the groups with a decided one.

    A lane can join two others through links alone, so every lane counts for the groups.

    Returns:
        The lanes of each group.
    """
    groups: list[tuple[frozenset[int], list[Lane]]] = []
    for lane in lanes:
        joined = [group for group in groups if group[0] & lane.prs]
        groups = [group for group in groups if not group[0] & lane.prs]
        members = [lane, *(member for _, some in joined for member in some)]
        groups.append((lane.prs.union(*(prs for prs, _ in joined)), members))
    return [some for _, some in groups if any(s != "open" for lane in some for s in lane.states)]


def _delivery(
    lanes: list[Lane], effort: str, model: str, usage: dict[str, tuple[float, float]]
) -> Delivery:
    """Describe one group as a run of June's rule.

    Returns:
        The delivery. A rescued PR is not an accepted result of the arm, so it counts as
        closed. The spend is None when a lane has no session, or when the hub log has no tokens
        for one. The frontier never has such a counted row, but ``Switch`` allows it. The window
        and the scope are only labels.
    """
    states = [state for lane in lanes for state in lane.states]
    spent = _spend(lanes, usage)
    known = not spent.missing and all(lane.sessions for lane in lanes)
    return Delivery(
        window="test",
        model=model,
        effort=effort,
        status="counted",
        scope="ai-agents",
        task_class=WORKER,
        led_by=(),
        runs=sum(len(lane.routes) for lane in lanes),
        merged=states.count("merged"),
        closed=states.count("closed") + states.count("rescued"),
        open=states.count("open"),
        spend_low_usd=spent.low if known else None,
        spend_high_usd=spent.high if known else None,
    )


def arm(effort: str, lanes: list[Lane], model: str, usage: dict[str, tuple[float, float]]) -> Arm:
    """Count one arm.

    Returns:
        The numbers of the arm.
    """
    states = [state for lane in lanes for state in lane.states]
    return Arm(
        effort=effort,
        lanes=len(lanes),
        off_route=sum(lane.routes[:1] != ((model, effort),) for lane in lanes if lane.routes),
        changed=sum(len(set(lane.routes)) > 1 for lane in lanes),
        t3_runs=sum(len(lane.routes) for lane in lanes),
        level=Level(effort, [_delivery(some, effort, model, usage) for some in _groups(lanes)]),
        merged=states.count("merged"),
        rescued=states.count("rescued"),
        closed=states.count("closed"),
        open=states.count("open"),
        spend=_spend(lanes, usage),
    )
