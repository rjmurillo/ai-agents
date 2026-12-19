"""Exercise quota forecasts, window boundaries and guarded fallback."""

from datetime import UTC, datetime, timedelta

import pytest

from scripts.factory.router_quota import (
    COUNTERS,
    BurnResult,
    Forecast,
    ForecastSettings,
    Observation,
    QuotaPolicy,
    Snapshot,
    burn_rates,
    forecast,
    measure_query,
    recommend,
)
from tests.factory.factory_helpers import check_equal

NOW = datetime(2026, 12, 19, 19, 0, tzinfo=UTC)
RESET = NOW + timedelta(hours=4)
MINUTE = timedelta(minutes=1)
SETTINGS = ForecastSettings(NOW, 15 * MINUTE, 20 * MINUTE, 5)


def test_hub_query_and_rates() -> None:
    """Preserve UTC bounds, token buckets and the account dimension."""
    check_equal(
        measure_query(NOW, 30 * MINUTE)["params"],
        {"lo": "2026-12-19 18:30:00.000000", "hi": "2026-12-19 19:00:00.000000"},
    )
    result: BurnResult = {
        "columns": ["provider", "account", "model", "effort", *COUNTERS, "distinct_files"],
        "rows": [["codex", "private-a", "sol", "high", 5, 11, 3, 19, 0, 1, 0, 2, 5]],
    }
    check_equal(
        burn_rates(result, 30 * MINUTE),
        [
            {
                "provider": "codex",
                "account": "private-a",
                "model": "sol",
                "effort": "high",
                "requests": 5,
                "per_hour": dict(zip(COUNTERS, (10, 22, 6, 38, 0, 2, 0, 4), strict=True)),
            }
        ],
    )
    result["rows"][0][-1] = 4
    with pytest.raises(ValueError, match="duplicate"):
        burn_rates(result, 30 * MINUTE)


@pytest.mark.parametrize(
    ("used", "older", "reset", "age", "expected"),
    [
        (90, 80, RESET, 0, Forecast("at_risk", 10, 60, NOW + 10 * MINUTE)),
        (40, 30, RESET, 0, Forecast("ready", 60, 60, NOW + 60 * MINUTE)),
        (40, 40, RESET, 0, Forecast("unknown", 60, 0)),
        (40, 30, NOW + 30 * MINUTE, 0, Forecast("ready", 60, 60)),
        (90, 80, RESET, 30, Forecast("unknown")),
        (100, 90, RESET, 0, Forecast("blocked", 0)),
        (96, 90, RESET, 0, Forecast("at_risk", 4)),
        (90, 80, NOW, 0, Forecast("unknown")),
    ],
)
def test_window_forecast(
    used: float, older: float, reset: datetime, age: int, expected: Forecast
) -> None:
    """Only project to exhaustion inside the observed current reset window."""
    latest = Observation(NOW - age * MINUTE, reset, used)
    prior = Observation(latest.observed_at - 10 * MINUTE, reset, older)
    check_equal(forecast(prior, latest, SETTINGS), expected)


def test_new_reset_does_not_inherit_previous_rate() -> None:
    result = forecast(
        Observation(NOW - 10 * MINUTE, NOW - MINUTE, 70),
        Observation(NOW, RESET, 30),
        SETTINGS,
    )
    check_equal(result, Forecast("unknown", 70))


def _samples(previous: float, latest: float) -> list[Snapshot]:
    return [
        {"observed_at": at.isoformat(), "resets_at": RESET.isoformat(), "used_percent": used}
        for at, used in ((NOW - 10 * MINUTE, previous), (NOW, latest))
    ]


def test_recommend_uses_every_meter_on_an_approved_route() -> None:
    policy: QuotaPolicy = {
        "as_of": NOW.isoformat(),
        "max_age_minutes": 15,
        "horizon_minutes": 20,
        "reserve_percent": 5,
        "routes": [
            {
                "route_id": "preferred",
                "metering_complete": True,
                "ordinary_usage_allowed": True,
                "windows": {"short": _samples(30, 40), "long": _samples(80, 90)},
            },
            {
                "route_id": "fallback",
                "metering_complete": True,
                "ordinary_usage_allowed": True,
                "windows": {"short": _samples(20, 30)},
            },
        ],
    }
    check_equal(recommend(policy)["route_id"], "fallback")
    policy["routes"][1]["metering_complete"] = False
    check_equal(recommend(policy)["route_id"], None)
    policy["routes"][1]["metering_complete"] = True
    policy["routes"][1]["ordinary_usage_allowed"] = False
    check_equal(recommend(policy)["route_id"], None)
