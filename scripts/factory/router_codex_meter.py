"""Normalize an authenticated Codex app-server quota sample for the router."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal, NotRequired, TypedDict, cast

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.factory.router_quota import FULL_PERCENT, read_json_input, timestamp

if TYPE_CHECKING:
    from scripts.factory.router_quota import QuotaRoute, Snapshot


class CodexWindow(TypedDict):
    """Fields from an account rate-limit window."""

    usedPercent: float
    resetsAt: NotRequired[int | None]


class CodexSpendLimit(TypedDict):
    """An account spend-control window returned by the provider."""

    limit: str
    remainingPercent: float
    resetsAt: int


class CodexLimit(TypedDict, total=False):
    """Applicable fields from one rate-limit bucket."""

    limitId: str | None
    primary: CodexWindow | None
    secondary: CodexWindow | None
    individualLimit: CodexSpendLimit | None
    spendControlReached: bool | None
    rateLimitReachedType: str | None


class CodexQuota(TypedDict, total=False):
    """Account scope and quota buckets returned by the app server."""

    accountId: str | None
    ordinaryUsageAllowed: bool | None
    rateLimitsByLimitId: dict[str, CodexLimit] | None
    rateLimits: CodexLimit


class CodexSample(TypedDict):
    """A dated, private app-server response."""

    observed_at: str
    result: CodexQuota


Limits = dict[str, list[Literal["primary", "secondary", "spend"]]]


class CodexBinding(TypedDict):
    """June's account binding and all required provider windows for one route."""

    route_id: str
    account_id: str
    limits: Limits
    unrelated_limit_ids: NotRequired[list[str]]
    samples: list[CodexSample]


def _windows(bucket: CodexLimit) -> dict[str, CodexWindow]:
    windows = {
        key: window
        for key, window in (
            ("primary", bucket.get("primary")),
            ("secondary", bucket.get("secondary")),
        )
        if window is not None
    }
    spend = bucket.get("individualLimit")
    if spend and spend["limit"] != "unlimited":
        windows["spend"] = {
            "usedPercent": FULL_PERCENT - spend["remainingPercent"],
            "resetsAt": spend["resetsAt"],
        }
    return windows


def _buckets(result: CodexQuota) -> dict[str, CodexLimit]:
    legacy = result.get("rateLimits")
    bucket_id = legacy.get("limitId") if legacy else None
    fallback = {bucket_id: legacy} if bucket_id and legacy else {}
    return result.get("rateLimitsByLimitId") or fallback


def _record_sample(
    item: CodexSample, binding: CodexBinding, windows: dict[str, list[Snapshot]]
) -> tuple[bool, bool | None]:
    result = item["result"]
    permission = result.get("ordinaryUsageAllowed")
    buckets = _buckets(result)
    covered = set()
    limits = binding["limits"]
    configured_all = buckets.keys() <= limits.keys() | set(binding.get("unrelated_limit_ids", ()))
    for limit, required in limits.items():
        bucket = buckets.get(limit)
        if not bucket:
            continue
        if bucket.get("spendControlReached") or bucket.get("rateLimitReachedType"):
            permission = False
        observed = _windows(bucket)
        configured_all = configured_all and observed.keys() <= set(required)
        for window in required:
            value = observed.get(window)
            reset = value.get("resetsAt") if value else None
            if value and isinstance(reset, int):
                key = f"{limit}/{window}"
                windows[key].append(
                    {
                        "observed_at": item["observed_at"],
                        "used_percent": value["usedPercent"],
                        "resets_at": datetime.fromtimestamp(reset, UTC).isoformat(),
                    }
                )
                covered.add(key)
    complete = (
        configured_all and all(limits.values()) and bool(windows) and covered == windows.keys()
    )
    return complete, permission


def normalize(binding: CodexBinding) -> QuotaRoute:
    """Normalize samples from the configured provider account.

    Returns:
        A private route with complete or unknown window coverage.

    Raises:
        ValueError: A provider response names a different account.
    """
    account = binding["account_id"]
    windows: dict[str, list[Snapshot]] = {
        f"{limit}/{window}": []
        for limit, required in binding["limits"].items()
        for window in required
    }
    permission = None
    complete = False
    samples = sorted(binding["samples"], key=lambda value: timestamp(value["observed_at"]))
    for item in samples:
        result = item["result"]
        if not account or result.get("accountId") != account:
            msg = "Codex quota response lacks the bound account identity"
            raise ValueError(msg)
        complete, reported = _record_sample(item, binding, windows)
        if reported is None and permission is not None and not permission:
            continue
        permission = reported
    return {
        "route_id": binding["route_id"],
        "metering_complete": complete and permission is not None,
        "ordinary_usage_allowed": permission,
        "windows": windows,
    }


def main() -> None:
    """Convert locally captured app-server quota responses without credentials."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binding", type=Path)
    args = parser.parse_args()
    binding = cast("CodexBinding", read_json_input(parser, args.binding))
    print(json.dumps(normalize(binding)))


if __name__ == "__main__":
    main()
