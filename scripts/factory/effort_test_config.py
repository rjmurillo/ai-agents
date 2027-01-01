"""Read the definition of the worker effort test and assign an arm to a lane."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, NamedTuple, cast

import yaml

if TYPE_CHECKING:
    from pathlib import Path

CONFIG = "worker-effort-test.yaml"
ROUTER = "router.yaml"
STATUSES = ("active", "stopped")


class EffortTest(NamedTuple):
    """The worker effort test, with the rate floor of the ``worker`` route."""

    id: str
    active: bool
    instance: str
    model: str
    arms: tuple[str, str]
    harder_effort: str
    stop_after: int
    min_success_rate: float
    cache_write_factors: tuple[float, float]
    list_prices: dict[str, dict[str, float]]

    def arm_for(self, key: str) -> str:
        """Pick the arm of a lane from its key alone.

        The pick reads no size, no repository and no earlier lane, and the same key always
        gets the same arm. So a retry of a launch or a nudge can ask again.

        Returns:
            The effort of the arm.
        """
        digest = hashlib.sha256(f"{self.id}\n{key}".encode()).digest()
        return self.arms[digest[0] % 2]

    def price(self, model: str, tokens: dict[str, float]) -> tuple[float, float]:
        """Price tokens at list price.

        Returns:
            The low and the high USD: each cache write at the 5 minute and the 1 hour price.

        Raises:
            ValueError: When the definition has no price for the model.
        """
        rates = self.list_prices.get(model)
        if rates is None:
            message = f"{CONFIG} has no list price for {model}"
            raise ValueError(message)
        fixed = sum(tokens[name] * rates[name] for name in ("input", "output", "cache_read"))
        low, high = (
            (fixed + tokens["cache_write"] * rates["input"] * factor) / 1_000_000
            for factor in self.cache_write_factors
        )
        return low, high


def lane_key(text: str) -> str:
    """Put a lane title on one line with single spaces.

    Returns:
        The key.

    Raises:
        ValueError: When nothing is left.
    """
    key = " ".join(text.split())
    if not key:
        message = "the key is empty"
        raise ValueError(message)
    return key


def read_test(folder: Path) -> EffortTest:
    """Read the definition and the ``worker`` rows from the router folder.

    Returns:
        The test.

    Raises:
        ValueError: When the control is not the current default worker route, or a value is
            not one that the test can use.
    """
    raw = yaml.safe_load((folder / CONFIG).read_text(encoding="utf-8"))
    routes = yaml.safe_load((folder / ROUTER).read_text(encoding="utf-8"))["routes"]
    worker = routes["worker"]
    arms = (raw["arms"]["control"], raw["arms"]["treatment"])
    control = (raw["provider_instance_id"], raw["model"], arms[0])
    default = (worker["provider_instance_id"], worker["model"], worker["effort"])
    if control != default:
        message = f"the control {control} is not the worker route {default} of {ROUTER}"
        raise ValueError(message)
    if arms[0] == arms[1] or raw["status"] not in STATUSES:
        message = f"{CONFIG} needs two different arms and a status of {' or '.join(STATUSES)}"
        raise ValueError(message)
    low, high = raw["cache_write_factors"]
    return EffortTest(
        id=raw["id"],
        active=raw["status"] == "active",
        instance=raw["provider_instance_id"],
        model=raw["model"],
        arms=arms,
        harder_effort=routes["worker_harder"]["effort"],
        stop_after=raw["stop_after_decided_prs"],
        min_success_rate=worker["proposed_min_success_rate"],
        cache_write_factors=(low, high),
        list_prices=cast("dict[str, dict[str, float]]", raw["list_prices"]),
    )
