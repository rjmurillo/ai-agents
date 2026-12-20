"""Exercise quota forecasts, window boundaries and guarded fallback."""

import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from scripts.factory import router_agy_meter, router_codex_meter, router_quota
from scripts.factory.router_agy_meter import AgyBinding
from scripts.factory.router_agy_meter import normalize as normalize_agy
from scripts.factory.router_codex_meter import CodexBinding, normalize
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
from tests.factory.factory_helpers import check_contains, check_equal, check_flag

NOW = datetime(2026, 12, 19, 19, 0, tzinfo=UTC)
RESET = NOW + timedelta(hours=4)
MINUTE = timedelta(minutes=1)
SETTINGS = ForecastSettings(NOW, 15 * MINUTE, 20 * MINUTE, 5)


@pytest.mark.parametrize(
    "cli",
    [
        pytest.param((router_quota.main, ["--result"]), id="hub-result"),
        pytest.param((router_quota.main, ["--policy"]), id="quota-policy"),
        pytest.param((router_codex_meter.main, []), id="codex-binding"),
        pytest.param((router_agy_meter.main, []), id="agy-binding"),
    ],
)
@pytest.mark.parametrize(
    "input_case",
    [
        pytest.param((None, "cannot read the input file as UTF-8"), id="missing"),
        pytest.param((b"\xff", "cannot read the input file as UTF-8"), id="non-utf8"),
        pytest.param((b"{", "the input file contains invalid JSON"), id="malformed-json"),
    ],
)
def test_quota_cli_reports_input_errors(
    cli: tuple[Callable[[], None], list[str]],
    input_case: tuple[bytes | None, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    main, options = cli
    contents, message = input_case
    path = tmp_path / "input.json"
    if contents is not None:
        path.write_bytes(contents)
    monkeypatch.setattr(sys, "argv", ["router", *options, str(path)])
    with pytest.raises(SystemExit) as exit_info:
        main()
    check_equal(exit_info.value.code, 2)
    check_contains(capsys.readouterr().err, message)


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
        (40, 30, RESET, 14, Forecast("unknown", 60)),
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
    check_equal(recommend(policy, as_of=NOW)["route_id"], "fallback")
    check_equal(recommend(policy, as_of=RESET)["route_id"], None)
    policy["routes"][1]["metering_complete"] = False
    check_equal(recommend(policy, as_of=NOW)["route_id"], None)
    policy["routes"][1]["metering_complete"] = True
    policy["routes"][1]["ordinary_usage_allowed"] = False
    check_equal(recommend(policy, as_of=NOW)["route_id"], None)


@pytest.fixture
def codex_binding() -> CodexBinding:
    return {
        "account_id": "private-a",
        "route_id": "test-route",
        "limits": {"codex": ["primary", "spend"]},
        "samples": [
            {
                "observed_at": NOW.isoformat(),
                "result": {
                    "accountId": "private-a",
                    "ordinaryUsageAllowed": True,
                    "rateLimitsByLimitId": {
                        "codex": {
                            "primary": {"usedPercent": 39, "resetsAt": int(RESET.timestamp())},
                            "individualLimit": {
                                "limit": "10",
                                "remainingPercent": 80,
                                "resetsAt": int(RESET.timestamp()),
                            },
                        },
                    },
                },
            }
        ],
    }


def test_codex_normalizes_every_bound_window(codex_binding: CodexBinding) -> None:
    result = normalize(codex_binding)
    check_flag(result["metering_complete"], "configured windows", expected=True)
    windows = result["windows"]
    primary, *_ = windows["codex/primary"]
    spend, *_ = windows["codex/spend"]
    check_equal(primary["used_percent"], 39)
    check_equal(spend["used_percent"], 20)
    check_equal(spend["resets_at"], RESET.isoformat())


def test_codex_rejects_a_different_account(codex_binding: CodexBinding) -> None:
    codex_binding["account_id"] = "private-b"
    with pytest.raises(ValueError, match="bound account identity"):
        normalize(codex_binding)


def test_codex_reports_an_unbound_spend_window(codex_binding: CodexBinding) -> None:
    codex_binding["limits"]["codex"] = ["primary"]
    check_flag(normalize(codex_binding)["metering_complete"], "incomplete windows", expected=False)


def test_codex_requires_explicit_scope(codex_binding: CodexBinding) -> None:
    first, *_ = codex_binding["samples"]
    result = first["result"]
    buckets = result.get("rateLimitsByLimitId") or {}
    result["rateLimitsByLimitId"] = {
        **buckets,
        "other": {"rateLimitReachedType": "rate_limit_reached"},
    }
    check_flag(normalize(codex_binding)["metering_complete"], "unmapped bucket", expected=False)
    codex_binding["unrelated_limit_ids"] = ["other"]
    check_flag(normalize(codex_binding)["metering_complete"], "unrelated bucket", expected=True)
    codex_binding["limits"]["other"] = []
    check_flag(
        normalize(codex_binding)["metering_complete"], "empty bucket binding", expected=False
    )


def test_codex_requires_explicit_recovery(codex_binding: CodexBinding) -> None:
    first, *_ = codex_binding["samples"]
    prior = first["result"]
    prior["ordinaryUsageAllowed"] = False
    later = prior.copy()
    later["ordinaryUsageAllowed"] = None
    codex_binding["samples"].append(
        {
            "observed_at": (NOW + MINUTE).isoformat(),
            "result": later,
        }
    )
    check_flag(normalize(codex_binding)["ordinary_usage_allowed"], "no recovery", expected=False)
    later["ordinaryUsageAllowed"] = True
    check_flag(normalize(codex_binding)["ordinary_usage_allowed"], "recovered", expected=True)


@pytest.mark.parametrize("account_binding_verified", [True, False])
def test_agy_requires_a_verified_account_and_active_reset(
    *, account_binding_verified: bool
) -> None:
    binding: AgyBinding = {
        "route_id": "neon",
        "account_binding_verified": account_binding_verified,
        "bucket_ids": ["gemini-weekly"],
        "samples": [
            {
                "observed_at": NOW.isoformat(),
                "status": "SUCCESS",
                "command": {
                    "name": "usage",
                    "data": {
                        "groups": [
                            {
                                "buckets": [
                                    {
                                        "id": "gemini-weekly",
                                        "remaining_fraction": 0.75,
                                        "reset_time": RESET.isoformat(),
                                    },
                                    {"id": "3p-weekly", "remaining_fraction": 1},
                                ]
                            }
                        ]
                    },
                },
            }
        ],
    }
    route = normalize_agy(binding)
    check_flag(route["metering_complete"], "account binding", expected=account_binding_verified)
    windows = route["windows"]
    sample, *_ = windows["gemini-weekly"]
    check_equal(sample["used_percent"], 25)
    binding["bucket_ids"] = ["3p-weekly"]
    check_flag(normalize_agy(binding)["metering_complete"], "reset missing", expected=False)
