"""Normalize a private Antigravity CLI account quota receipt."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NotRequired, TypedDict, cast

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.factory.router_quota import FULL_PERCENT, read_json_input, timestamp

if TYPE_CHECKING:
    from scripts.factory.router_quota import QuotaRoute, Snapshot


class AgyBucket(TypedDict):
    """Remaining fraction and reset reported by the usage subcommand."""

    id: str
    remaining_fraction: NotRequired[float | None]
    reset_time: NotRequired[str | None]


class AgyGroup(TypedDict):
    """A family of Antigravity quota windows."""

    buckets: list[AgyBucket]


class AgyQuota(TypedDict):
    """Successful usage response data."""

    groups: list[AgyGroup]


class AgyCommand(TypedDict):
    """Command metadata in an Antigravity CLI response."""

    name: str
    data: AgyQuota


class AgySample(TypedDict):
    """One capture from the bound signed-in CLI instance."""

    observed_at: str
    status: str
    command: AgyCommand


class AgyBinding(TypedDict):
    """June's private binding of an authenticated CLI to one route."""

    route_id: str
    account_binding_verified: bool
    bucket_ids: list[str]
    samples: list[AgySample]


def normalize(binding: AgyBinding) -> QuotaRoute:
    """Normalize the approved bucket scope from Antigravity CLI samples.

    Returns:
        A private route with incomplete coverage when any required reset is missing.
    """
    windows: dict[str, list[Snapshot]] = {bucket_id: [] for bucket_id in binding["bucket_ids"]}
    samples = sorted(binding["samples"], key=lambda item: timestamp(item["observed_at"]))
    complete = False
    for sample in samples:
        command = sample["command"]
        covered = set()
        if sample["status"] == "SUCCESS" and command["name"] == "usage":
            data = command["data"]
            for group in data["groups"]:
                for bucket in group["buckets"]:
                    bucket_id, reset = bucket["id"], bucket.get("reset_time")
                    remaining = bucket.get("remaining_fraction")
                    if (
                        bucket_id in windows
                        and reset
                        and remaining is not None
                        and 0 <= remaining <= 1
                    ):
                        windows[bucket_id].append(
                            {
                                "observed_at": sample["observed_at"],
                                "used_percent": (1 - remaining) * FULL_PERCENT,
                                "resets_at": timestamp(reset).isoformat(),
                            }
                        )
                        covered.add(bucket_id)
        complete = bool(windows) and covered == windows.keys()
    return {
        "route_id": binding["route_id"],
        "metering_complete": binding["account_binding_verified"] and complete,
        "ordinary_usage_allowed": None,
        "windows": windows,
    }


def main() -> None:
    """Convert an Antigravity CLI receipt captured from the private account."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binding", type=Path)
    args = parser.parse_args()
    binding = cast("AgyBinding", read_json_input(parser, args.binding))
    print(json.dumps(normalize(binding)))


if __name__ == "__main__":
    main()
