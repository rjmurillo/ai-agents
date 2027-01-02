"""Read the definition of the worker effort test and assign an arm to a lane."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from typing import TYPE_CHECKING, NamedTuple, cast

import yaml

if TYPE_CHECKING:
    from pathlib import Path

CONFIG = "worker-effort-test.yaml"
ROUTER = "router.yaml"
STATUSES = ("active", "stopped")
#: A shell reads no character of a key as syntax, so a key is safe in a command line.
KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}")


class Route(NamedTuple):
    """One row of ``router.yaml``, as far as a launch needs it."""

    instance: str
    model: str
    effort: str


class EffortTest(NamedTuple):
    """The worker effort test, with the worker routes that it does not change."""

    id: str
    active: bool
    #: In UTC and in the format of T3, so a text comparison with a lane works.
    started_at: str
    instance: str
    model: str
    arms: tuple[str, str]
    default: Route
    harder: Route
    stop_after: int
    min_success_rate: float
    cache_write_factors: dict[str, tuple[float, float]]
    list_prices: dict[str, dict[str, float]]

    def arm_for(self, key: str) -> str:
        """Pick the arm of a lane from its key alone.

        The pick reads no size, no repository and no earlier lane, and the same key always
        gets the same arm. ``assign`` also applies the stop rule, so its answer can change. A
        nudge reads the level from the brief.

        Returns:
            The effort of the arm.
        """
        digest = hashlib.sha256(f"{self.id}\n{key}".encode()).digest()
        return self.arms[digest[0] % 2]

    def price(self, model: str, tokens: dict[str, float]) -> tuple[float, float]:
        """Price tokens at list price.

        Returns:
            The low and the high USD: each cache write at the 5 minute and the 1 hour price.
            A GPT cache write has one price.

        Raises:
            ValueError: When the definition has no price for the model.
        """
        if model not in self.list_prices:
            message = f"{CONFIG} has no list price for {model}"
            raise ValueError(message)
        rates = self.list_prices[model]
        fixed = sum(tokens[name] * rates[name] for name in ("input", "output", "cache_read"))
        vendor = model.partition("-")[0]
        low, high = (
            (fixed + tokens["cache_write"] * rates["input"] * factor) / 1_000_000
            for factor in self.cache_write_factors[vendor]
        )
        return low, high


def lane_key(text: str) -> str:
    """Check a lane key. A title is not a key: other people write issue titles.

    Returns:
        The key.

    Raises:
        ValueError: When the key has a character that is not a letter, a digit or ``._/-``.
    """
    if not KEY.fullmatch(text):
        message = "a key is issue-<number> or a branch name, never a title"
        raise ValueError(message)
    return text


def _route(row: dict[str, str]) -> Route:
    return Route(row["provider_instance_id"], row["model"], row["effort"])


def _started_at(value: datetime | str | None) -> str:
    if not isinstance(value, datetime) or value.tzinfo is None:
        message = (
            f"{CONFIG} needs a started_at with a time and a zone, such as 2027-01-01T20:44:11Z"
        )
        raise ValueError(message)
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def read_test(folder: Path) -> EffortTest:
    """Read the definition and the ``worker`` rows from the router folder.

    Returns:
        The test.

    Raises:
        ValueError: When the control of an active test is not the current default worker
            route, or a value is not one that the test can use.
    """
    raw = yaml.safe_load((folder / CONFIG).read_text(encoding="utf-8"))
    routes = yaml.safe_load((folder / ROUTER).read_text(encoding="utf-8"))["routes"]
    worker = routes["worker"]
    arms = (raw["arms"]["control"], raw["arms"]["treatment"])
    if arms[0] == arms[1] or raw["status"] not in STATUSES:
        message = f"{CONFIG} needs two different arms and a status of {' or '.join(STATUSES)}"
        raise ValueError(message)
    active = raw["status"] == "active"
    control, default = Route(raw["provider_instance_id"], raw["model"], arms[0]), _route(worker)
    if active and control != default:
        message = f"the control {control} is not the worker route {default} of {ROUTER}"
        raise ValueError(message)
    return EffortTest(
        id=raw["id"],
        active=active,
        started_at=_started_at(raw.get("started_at")),
        instance=control.instance,
        model=control.model,
        arms=arms,
        default=default,
        harder=_route(routes["worker_harder"]),
        stop_after=raw["stop_after_decided_prs"],
        min_success_rate=worker["proposed_min_success_rate"],
        cache_write_factors={
            vendor: (low, high) for vendor, (low, high) in raw["cache_write_factors"].items()
        },
        list_prices=cast("dict[str, dict[str, float]]", raw["list_prices"]),
    )
