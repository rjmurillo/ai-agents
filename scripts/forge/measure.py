"""Turn session tallies into metrics, and compare two sets of metrics."""

from __future__ import annotations

import math
import statistics
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from scripts.forge.schema import (
    MAX_RATE_DELTA,
    MAX_TOOL_DISTANCE,
    MIN_COMPLETENESS,
    MIN_SESSIONS,
    OUTPUT_RATIO_RANGE,
    Check,
    ForgeError,
    Metrics,
    Profile,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

# A tool below this share of the calls is folded into ``other``.
MIN_TOOL_SHARE = 0.01


@dataclass
class SessionTally:
    """What one session did under one subject."""

    session: str
    first: str
    records: int = 0
    complete: int = 0
    pr_linked: bool = False
    # Request id to (output tokens, fresh tokens). A transcript repeats the usage
    # of one request on every content block, so the largest value counts once.
    requests: dict[str, tuple[int, int]] = field(default_factory=dict)
    models: Counter[str] = field(default_factory=Counter)
    tools: Counter[str] = field(default_factory=Counter)
    tool_results: int = 0
    failure_modes: Counter[str] = field(default_factory=Counter)

    def add_request(self, request: str, output: int, fresh: int) -> None:
        """Count one request once, at its largest reported usage."""
        old = self.requests.get(request, (0, 0))
        self.requests[request] = (max(old[0], output), max(old[1], fresh))


def percentile(values: Sequence[float], share: float) -> float | None:
    """The nearest-rank percentile.

    Returns:
        A member of ``values``, or None when there are none.
    """
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def _shares(counts: Counter[str], floor: float = 0.0) -> dict[str, float]:
    total = sum(counts.values())
    kept: Counter[str] = Counter()
    for name, count in counts.items():
        kept[name if count >= floor * total else "other"] += count
    return {name: round(count / total, 4) for name, count in sorted(kept.items())}


def measure(tallies: Sequence[SessionTally]) -> Metrics:
    """Summarize a group of sessions.

    Returns:
        The metrics of the group.
    """
    requests = [use for tally in tallies for use in tally.requests.values()]
    tools: Counter[str] = Counter()
    modes: Counter[str] = Counter()
    models: Counter[str] = Counter()
    for tally in tallies:
        tools.update(tally.tools)
        modes.update(tally.failure_modes)
        models.update(tally.models)
    fresh = [sum(use[1] for use in tally.requests.values()) for tally in tallies]
    return Metrics(
        sessions=len(tallies),
        requests=len(requests),
        completeness=_rate(sum(t.complete for t in tallies), sum(t.records for t in tallies)),
        output_tokens_p50=statistics.median([use[0] for use in requests]) if requests else None,
        output_tokens_p90=percentile([use[0] for use in requests], 0.9),
        fresh_tokens_per_session_p50=statistics.median(fresh) if fresh else None,
        request_error_rate=None,
        tool_calls=sum(tools.values()),
        tool_error_rate=_rate(sum(modes.values()), sum(t.tool_results for t in tallies)),
        tool_share=_shares(tools, MIN_TOOL_SHARE),
        failure_modes=dict(sorted(modes.items())),
        models=_shares(models),
        pr_session_rate=_rate(sum(t.pr_linked for t in tallies), len(tallies)),
    )


def halves(tallies: Sequence[SessionTally]) -> tuple[list[SessionTally], list[SessionTally]]:
    """Split sessions into an earlier and a later half of equal size.

    Returns:
        The two halves, ordered by each session's first record.
    """
    ordered = sorted(tallies, key=lambda tally: (tally.first, tally.session))
    middle = len(ordered) // 2
    return ordered[:middle], ordered[middle:]


def tool_distance(left: Mapping[str, float], right: Mapping[str, float]) -> float:
    """Total variation distance between two tool mixes.

    Returns:
        0 for the same mix, 1 for mixes with no tool in common.
    """
    names = left.keys() | right.keys()
    return round(sum(abs(left.get(n, 0.0) - right.get(n, 0.0)) for n in names) / 2, 4)


def _check(
    name: str, left: float | None, right: float | None, limit: str, *, holds: bool | None
) -> Check:
    status = "unavailable" if holds is None else "pass" if holds else "fail"
    return Check(name=name, left=left, right=right, limit=limit, status=status)


def _floor(name: str, left: float | None, right: float | None, minimum: float) -> Check:
    holds = None if left is None or right is None else min(left, right) >= minimum
    return _check(name, left, right, f">= {minimum}", holds=holds)


def _delta(name: str, left: float | None, right: float | None) -> Check:
    # The rounding keeps a difference of exactly the limit on the passing side.
    holds = None if left is None or right is None else round(abs(left - right), 6) <= MAX_RATE_DELTA
    return _check(name, left, right, f"differ by <= {MAX_RATE_DELTA}", holds=holds)


def _output_check(left: float | None, right: float | None) -> Check:
    low, high = OUTPUT_RATIO_RANGE
    if left is None or right is None:
        holds = None
    else:
        holds = left > 0 and low <= right / left <= high
    return _check("output_tokens_p50", left, right, f"ratio {low} to {high}", holds=holds)


def _tool_check(left: Metrics, right: Metrics) -> Check:
    mixes = (left["tool_share"], right["tool_share"])
    distance = None if None in mixes else tool_distance(mixes[0] or {}, mixes[1] or {})
    holds = None if distance is None else distance <= MAX_TOOL_DISTANCE
    return _check("tool_share", None, distance, f"distance <= {MAX_TOOL_DISTANCE}", holds=holds)


def compare(left: Metrics, right: Metrics) -> list[Check]:
    """Compare two groups on every graded metric.

    A metric that either side did not measure is ``unavailable``. It never
    counts as a pass.

    Returns:
        One check per graded metric.
    """
    return [
        _floor("sessions", left["sessions"], right["sessions"], MIN_SESSIONS),
        _floor("completeness", left["completeness"], right["completeness"], MIN_COMPLETENESS),
        _delta("tool_error_rate", left["tool_error_rate"], right["tool_error_rate"]),
        _delta("request_error_rate", left["request_error_rate"], right["request_error_rate"]),
        _output_check(left["output_tokens_p50"], right["output_tokens_p50"]),
        _tool_check(left, right),
    ]


REQUIRED_CHECKS = ("sessions", "completeness", "output_tokens_p50")
ERROR_CHECKS = ("tool_error_rate", "request_error_rate")


def holds(checks: Sequence[Check]) -> bool:
    """Whether a comparison supports the claim "same behavior".

    Returns:
        True when nothing failed, each required metric passed, and at least one
        error rate passed.
    """
    status = {check["name"]: check["status"] for check in checks}
    return (
        "fail" not in status.values()
        and all(status.get(name) == "pass" for name in REQUIRED_CHECKS)
        and any(status.get(name) == "pass" for name in ERROR_CHECKS)
    )


def grade(baseline: Profile, candidate: Profile) -> tuple[bool, list[Check]]:
    """Grade a candidate against a baseline. This is the fidelity test.

    Returns:
        Whether the candidate behaves like the baseline, and each check.

    Raises:
        ForgeError: The two profiles were measured from different stores.
    """
    if baseline["graded_source"] != candidate["graded_source"]:
        message = (
            f"baseline is from {baseline['graded_source']}, "
            f"candidate is from {candidate['graded_source']}"
        )
        raise ForgeError(message)
    checks = compare(baseline["metrics"], candidate["metrics"])
    return holds(checks), checks
