"""Turn session tallies into metrics, and compare two sets of metrics."""

from __future__ import annotations

import math
import statistics
from collections import Counter
from operator import itemgetter
from typing import TYPE_CHECKING, TypedDict

from scripts.forge.schema import (
    MAX_RATE_DELTA,
    MAX_TOOL_DISTANCE,
    MIN_COMPLETENESS,
    MIN_SESSIONS,
    OUTPUT_RATIO_RANGE,
    Check,
    ForgeError,
    Metrics,
    NotGradeableError,
    Profile,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

# A tool below this share of the calls is folded into ``other``.
MIN_TOOL_SHARE = 0.01


class SessionTally(TypedDict):
    """What one session did under one subject. ``first`` is its earliest record."""

    session: str
    first: str
    records: int
    complete: int
    pr_linked: bool
    # Request id to (output tokens, fresh tokens).
    requests: dict[str, tuple[int, int]]
    models: Counter[str]
    tools: Counter[str]
    tool_results: int
    failure_modes: Counter[str]


def new_tally(session: str, first: str) -> SessionTally:
    """Start the tally of one session.

    Returns:
        A tally that counts nothing yet.
    """
    return SessionTally(
        session=session,
        first=first,
        records=0,
        complete=0,
        pr_linked=False,
        requests={},
        models=Counter(),
        tools=Counter(),
        tool_results=0,
        failure_modes=Counter(),
    )


def add_request(tally: SessionTally, request: str, output: int, fresh: int) -> None:
    """Count one request once, at its largest reported usage.

    A transcript repeats the usage of one request on every content block.
    """
    old = tally["requests"].get(request, (0, 0))
    tally["requests"][request] = (max(old[0], output), max(old[1], fresh))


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
    requests = [use for tally in tallies for use in tally["requests"].values()]
    tools: Counter[str] = Counter()
    modes: Counter[str] = Counter()
    models: Counter[str] = Counter()
    for tally in tallies:
        tools.update(tally["tools"])
        modes.update(tally["failure_modes"])
        models.update(tally["models"])
    fresh = [sum(use[1] for use in tally["requests"].values()) for tally in tallies]
    return Metrics(
        sessions=len(tallies),
        requests=len(requests),
        completeness=_rate(sum(t["complete"] for t in tallies), sum(t["records"] for t in tallies)),
        output_tokens_p50=statistics.median([use[0] for use in requests]) if requests else None,
        output_tokens_p90=percentile([use[0] for use in requests], 0.9),
        fresh_tokens_per_session_p50=statistics.median(fresh) if fresh else None,
        request_error_rate=None,
        tool_calls=sum(tools.values()),
        tool_error_rate=_rate(sum(modes.values()), sum(t["tool_results"] for t in tallies)),
        tool_share=_shares(tools, MIN_TOOL_SHARE),
        failure_modes=dict(sorted(modes.items())),
        models=_shares(models),
        pr_session_rate=_rate(sum(t["pr_linked"] for t in tallies), len(tallies)),
    )


def halves(tallies: Sequence[SessionTally]) -> tuple[list[SessionTally], list[SessionTally]]:
    """Split sessions into an earlier and a later half. The later one gets the odd session.

    Returns:
        The two halves, ordered by each session's first record.
    """
    ordered = sorted(tallies, key=itemgetter("first", "session"))
    middle = len(ordered) // 2
    return ordered[:middle], ordered[middle:]


def tool_distance(left: Mapping[str, float], right: Mapping[str, float]) -> float:
    """Total variation distance between two tool mixes.

    Returns:
        0 for the same mix, 1 for mixes with no tool in common.
    """
    names = left.keys() | right.keys()
    return round(sum(abs(left.get(n, 0.0) - right.get(n, 0.0)) for n in names) / 2, 4)


_STATUS = {None: "unavailable", True: "pass", False: "fail"}


def _check(
    name: str, left: float | None, right: float | None, limit: str, *, holds: bool | None
) -> Check:
    return Check(name=name, left=left, right=right, limit=limit, status=_STATUS[holds])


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
    limit = f"distance <= {MAX_TOOL_DISTANCE}"
    if left["tool_share"] is None or right["tool_share"] is None:
        return _check("tool_share", None, None, limit, holds=None)
    distance = tool_distance(left["tool_share"], right["tool_share"])
    return _check("tool_share", None, distance, limit, holds=distance <= MAX_TOOL_DISTANCE)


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


def require_gradeable(profile: Profile) -> None:
    """Refuse a profile whose two halves do not match each other.

    Raises:
        NotGradeableError: The window is too thin or too unstable.
    """
    if profile["gradeable"]:
        return
    weak = [check["name"] for check in profile["stability"] if check["status"] == "fail"]
    slug = "@".join(filter(None, (profile["name"], profile["effort"])))
    label = f"{slug} {profile['version']}"
    raise NotGradeableError(label, weak)


def grade(baseline: Profile, candidate: Profile) -> tuple[bool, list[Check]]:
    """Grade a candidate against a baseline. This is the fidelity test.

    A pass means that no limit was crossed. It does not identify the subject:
    two different subjects can stay inside the same limits.

    Returns:
        Whether the candidate stays inside every limit, and each check.

    Raises:
        ForgeError: The two profiles were measured from different stores, or one
            of them is not gradeable.
    """
    if baseline["graded_source"] != candidate["graded_source"]:
        message = (
            f"baseline is from {baseline['graded_source']}, "
            f"candidate is from {candidate['graded_source']}"
        )
        raise ForgeError(message)
    require_gradeable(baseline)
    require_gradeable(candidate)
    checks = compare(baseline["metrics"], candidate["metrics"])
    return holds(checks), checks
