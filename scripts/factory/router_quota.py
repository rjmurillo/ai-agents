"""Measure private Hub burn and forecast from provider quota observations."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Literal, NamedTuple, TypedDict, cast

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_core import Json

MAX_ROUTES = 1000
MAX_MINUTES = 24 * 60
FULL_PERCENT = 100
COUNTERS = (
    "requests",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "reasoning_tokens",
    "quota_responses",
    "failovers",
)

BURN_QUERY = """
SELECT provider, account, model, effort,
       count() AS requests, sum(input_tokens) AS input_tokens,
       sum(output_tokens) AS output_tokens, sum(cache_read_tokens) AS cache_read_tokens,
       sum(cache_write_tokens) AS cache_write_tokens, sum(reasoning_tokens) AS reasoning_tokens,
       countIf(status IN (402, 429) OR client_status IN (402, 429)) AS quota_responses,
       countIf(attempts > 1) AS failovers, uniqExact(file) AS distinct_files
FROM hub.requests
WHERE account != '' AND ts >= {lo:DateTime64(6, 'UTC')} AND ts < {hi:DateTime64(6, 'UTC')}
GROUP BY provider, account, model, effort
ORDER BY provider, account, model, effort
LIMIT 1001
"""


def timestamp(value: str) -> datetime:
    """Parse an offset-aware ISO timestamp.

    Returns:
        The timestamp in UTC.

    Raises:
        ValueError: The timestamp is malformed or lacks an offset.
    """
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo:
        return stamp.astimezone(UTC)
    msg = "timestamp requires a UTC offset"
    raise ValueError(msg)


class MeasureQuery(TypedDict):
    """Bounded gateway query and UTC parameters."""

    query: str
    params: dict[str, str]


def measure_query(as_of: datetime, window: timedelta) -> MeasureQuery:
    """Prepare the measurement for all live account traffic in one window.

    Returns:
        The query and its inclusive lower and exclusive upper UTC bounds.

    Raises:
        ValueError: The window lies outside the supported range.
    """
    if not timedelta(0) < window <= timedelta(hours=24):
        msg = "the Hub window must be positive and at most 24 hours"
        raise ValueError(msg)
    return {
        "query": BURN_QUERY,
        "params": {
            "lo": (as_of - window).astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S.%f"),
            "hi": as_of.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S.%f"),
        },
    }


class BurnResult(TypedDict):
    """Parsed result of the gateway measurement query."""

    columns: list[str]
    rows: list[list[str | int]]


class BurnRate(TypedDict):
    """Observed rate for one served route."""

    provider: str
    account: str
    model: str
    effort: str
    requests: int
    per_hour: dict[str, float]


def burn_rates(result: BurnResult, window: timedelta) -> list[BurnRate]:
    """Compute account burn from the complete gateway result.

    Returns:
        Per-hour rates and sample sizes by route.

    Raises:
        ValueError: The result is malformed, truncated or contains duplicate files,
            or the window is empty.
    """
    columns = ["provider", "account", "model", "effort", *COUNTERS, "distinct_files"]
    rows = result["rows"]
    if result["columns"] != columns or len(rows) > MAX_ROUTES:
        msg = "unexpected or truncated Hub result"
        raise ValueError(msg)
    hours = window.total_seconds() / 3600
    if hours <= 0:
        msg = "the measurement window must be positive"
        raise ValueError(msg)
    rates: list[BurnRate] = []
    for values in rows:
        row = dict(zip(columns, values, strict=True))
        if row["requests"] != row["distinct_files"]:
            msg = "duplicate Hub request files in a route"
            raise ValueError(msg)
        rates.append(
            {
                "provider": str(row["provider"]),
                "account": str(row["account"]),
                "model": str(row["model"]),
                "effort": str(row["effort"]),
                "requests": int(row["requests"]),
                "per_hour": {key: int(row[key]) / hours for key in COUNTERS},
            }
        )
    return rates


class Observation(NamedTuple):
    """Provider observation of a single metered window, in percentage points."""

    observed_at: datetime
    resets_at: datetime
    used_percent: float


QuotaState = Literal["ready", "at_risk", "blocked", "unknown"]


class Forecast(NamedTuple):
    """A forecast for the current provider window."""

    state: QuotaState
    remaining_percent: float | None = None
    points_per_hour: float | None = None
    exhaustion_at: datetime | None = None


class ForecastSettings(NamedTuple):
    """Time and safety margins shared by the candidate routes."""

    as_of: datetime
    fresh_for: timedelta
    horizon: timedelta
    reserve_percent: float


def _consumption_rate(
    previous: Observation | None, latest: Observation, fresh_for: timedelta
) -> float | None:
    if previous is None or previous.resets_at != latest.resets_at:
        return None
    elapsed = latest.observed_at - previous.observed_at
    if not (
        0 <= previous.used_percent <= latest.used_percent and timedelta(0) < elapsed <= fresh_for
    ):
        return None
    return (latest.used_percent - previous.used_percent) / (elapsed.total_seconds() / 3600)


def forecast(
    previous: Observation | None, latest: Observation, settings: ForecastSettings
) -> Forecast:
    """Classify the current window using two fresh measurements from one reset.

    Returns:
        Headroom, measured consumption, and exhaustion time when available.
    """
    as_of, fresh_for, horizon, reserve_percent = settings
    if not (
        timedelta(0) <= as_of - latest.observed_at <= fresh_for
        and latest.resets_at > as_of
        and 0 <= latest.used_percent <= FULL_PERCENT
    ):
        return Forecast("unknown")
    remaining = FULL_PERCENT - latest.used_percent
    if remaining <= reserve_percent:
        return Forecast("blocked" if remaining == 0 else "at_risk", remaining)
    fresh_previous = previous if previous and as_of - previous.observed_at <= fresh_for else None
    rate = _consumption_rate(fresh_previous, latest, fresh_for)
    if not rate:
        return Forecast("unknown", remaining, rate)
    # Check the duration against the current reset before constructing a date.
    exhaustion_hours = remaining / rate
    if exhaustion_hours >= (latest.resets_at - latest.observed_at).total_seconds() / 3600:
        return Forecast("ready", remaining, rate)
    exhaustion = latest.observed_at + timedelta(hours=exhaustion_hours)
    state: QuotaState = "at_risk" if exhaustion <= as_of + horizon else "ready"
    return Forecast(state, remaining, rate, exhaustion)


def choose_route(routes: Sequence[tuple[str, Sequence[Forecast]]]) -> str | None:
    """Select the first approved route with headroom in every applicable window.

    Returns:
        Its opaque ID, or None when there is no ready option.
    """
    return next(
        (
            route
            for route, windows in routes
            if windows and all(window.state == "ready" for window in windows)
        ),
        None,
    )


class Snapshot(TypedDict):
    """Serialized private quota observation."""

    observed_at: str
    resets_at: str
    used_percent: float


class QuotaRoute(TypedDict):
    """An approved provider, account, model and effort route and its meter history."""

    route_id: str
    metering_complete: bool
    ordinary_usage_allowed: bool | None
    windows: dict[str, list[Snapshot]]


class QuotaPolicy(TypedDict):
    """June's approved candidate order and safety margins for one task and harness."""

    max_age_minutes: float
    horizon_minutes: float
    reserve_percent: float
    routes: list[QuotaRoute]


def decode_snapshot(row: Snapshot) -> Observation:
    """Parse an offset-aware provider sample.

    Returns:
        A dated quota counter eligible for forecasting.
    """
    return Observation(
        timestamp(row["observed_at"]), timestamp(row["resets_at"]), row["used_percent"]
    )


class WindowAssessment(TypedDict):
    """A current quota meter and projection."""

    state: QuotaState
    remaining_percent: float | None
    points_per_hour: float | None
    exhaustion_at: str | None


class RouteAssessment(TypedDict):
    """Quota states considered for one candidate and the meter details."""

    states: list[QuotaState]
    windows: dict[str, WindowAssessment]


class Recommendation(TypedDict):
    """An optional candidate and the evidence behind the evaluation."""

    route_id: str | None
    assessments: dict[str, RouteAssessment]


def recommend(policy: QuotaPolicy, *, as_of: datetime) -> Recommendation:
    """Apply an approved policy to provider samples.

    Returns:
        The first ready route and all route assessments.

    Raises:
        ValueError: Policy margins are invalid or route IDs repeat.
    """
    fresh_for = timedelta(minutes=policy["max_age_minutes"])
    horizon = timedelta(minutes=policy["horizon_minutes"])
    reserve = policy["reserve_percent"]
    if not 0 <= reserve < FULL_PERCENT or min(fresh_for, horizon) <= timedelta(0):
        msg = "invalid quota policy margins"
        raise ValueError(msg)
    settings = ForecastSettings(as_of, fresh_for, horizon, reserve)
    assessments: dict[str, RouteAssessment] = {}
    choices = []
    for route in policy["routes"]:
        route_id = route["route_id"]
        if route_id in assessments:
            msg = "duplicate quota route"
            raise ValueError(msg)
        windows = {}
        for window, entries in route["windows"].items():
            samples = sorted(map(decode_snapshot, entries), key=lambda sample: sample.observed_at)
            if samples:
                windows[window] = forecast(
                    samples[-2] if len(samples) > 1 else None,
                    samples[-1],
                    settings,
                )
        usable = route["metering_complete"] and windows.keys() == route["windows"].keys()
        permission = route["ordinary_usage_allowed"]
        if permission is not None and not permission:
            states = [Forecast("blocked")]
        else:
            states = list(windows.values()) if usable else [Forecast("unknown")]
        choices.append((route_id, states))
        assessments[route_id] = {
            "states": [state.state for state in states],
            "windows": {
                window: {
                    "state": value.state,
                    "remaining_percent": value.remaining_percent,
                    "points_per_hour": value.points_per_hour,
                    "exhaustion_at": (
                        value.exhaustion_at.isoformat() if value.exhaustion_at else None
                    ),
                }
                for window, value in windows.items()
            },
        }
    return {"route_id": choose_route(choices), "assessments": assessments}


def read_json_input(parser: argparse.ArgumentParser, path: Path) -> Json:
    """Read a CLI input file and report invalid input through argparse.

    Returns:
        The decoded JSON value.
    """
    try:
        return cast("Json", json.loads(path.read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError):
        parser.error("cannot read the input file as UTF-8")
    except json.JSONDecodeError:
        parser.error("the input file contains invalid JSON")


def main() -> None:
    """Prepare a private Hub query or convert its reply to observed burn."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=int, default=60)
    parser.add_argument("--replay-at", type=timestamp, help="explicit clock for a policy replay")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--as-of", type=timestamp, help="UTC window end for a gateway query")
    modes.add_argument("--result", type=Path, help="private gateway result JSON")
    modes.add_argument("--policy", type=Path, help="private policy and provider quota samples")
    args = parser.parse_args()
    if args.replay_at and args.policy is None:
        parser.error("--replay-at requires --policy")
    if not 0 < args.minutes <= MAX_MINUTES:
        parser.error(f"--minutes must be between 1 and {MAX_MINUTES}")
    window = timedelta(minutes=args.minutes)
    if args.as_of is not None:
        output = json.dumps(measure_query(args.as_of, window))
    elif args.result is not None:
        result = cast("BurnResult", read_json_input(parser, args.result))
        output = json.dumps(burn_rates(result, window))
    else:
        policy = cast("QuotaPolicy", read_json_input(parser, args.policy))
        output = json.dumps(recommend(policy, as_of=args.replay_at or datetime.now(UTC)))
    print(output)


if __name__ == "__main__":
    main()
