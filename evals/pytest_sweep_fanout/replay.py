"""Replay the main-branch timing gates with the sweep fan-out of this checkout.

``runs.json`` holds the recorded main runs of ``pytest.yml``. The probe counts the
tests of the target module that need the real gate sweep. One run can pay for at most
that many sweeps, so the replay drops the recorded sweeps above the count and judges
the recorded breaches again with the rules of the two timing gates.

    uv run --frozen python -m evals.pytest_sweep_fanout.replay

Exit codes: 0 measured, 2 broken data or probe.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from typing import TypedDict

from scripts.testing.duration_compare import regressed, upper_quartile
from scripts.testing.duration_gates import PARTITION_WALL_LIMIT_SECONDS

from .sweep_probe import sweep_tests

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
MODULE = "tests/validation/test_pre_pr_covers_workflow_validators.py"
WORKERS = 4  # xdist workers on the ubuntu-latest runner of every leg

HISTORY = 30  # duration_trend.py --max-history
MODULE_RATIO = 1.5  # duration_trend.py --module-ratio
MODULE_MIN_DELTA = 10.0  # duration_trend.py --module-min-delta


class Breach(TypedDict):
    """One breach that a timing gate reported in the job log."""

    gate: str
    key: str
    previous_unknown: bool


class Run(TypedDict):
    """One recorded main run."""

    id: int
    failed: bool
    legs: dict[str, float]
    module_leg: str | None
    sweeps: list[float]
    other_seconds: float
    breaches: list[Breach]


class Rate(TypedDict):
    """Failed runs out of all runs."""

    failed: int
    runs: int
    rate: float


def module_seconds(run: Run, cap: int) -> float:
    return sum(run["sweeps"][:cap]) + run["other_seconds"]


# A dropped sweep frees one of the leg's workers, so the leg that ran the module gets
# shorter by the sweep's seconds divided by the worker count.
def slowest_leg(run: Run, cap: int, workers: float) -> float:
    legs = dict(run["legs"])
    if run["module_leg"]:
        legs[run["module_leg"]] -= sum(run["sweeps"][cap:]) / workers
    return max(legs.values(), default=0.0)


def leg_still_fails(runs: list[Run], index: int, breach: Breach, cap: int, workers: float) -> bool:
    previous_over_limit = (
        index == 0
        or breach["previous_unknown"]
        or not runs[index - 1]["legs"]
        or slowest_leg(runs[index - 1], cap, workers) > PARTITION_WALL_LIMIT_SECONDS
    )
    over_limit = slowest_leg(runs[index], cap, workers) > PARTITION_WALL_LIMIT_SECONDS
    return over_limit and previous_over_limit


def trend_reference(history: list[float]) -> float:
    return max(statistics.median(history), upper_quartile(history))


# The trend rule without the partition speed, which can only keep more breaches.
def module_still_regressed(runs: list[Run], index: int, cap: int) -> bool:
    history = [module_seconds(run, cap) for run in runs[:index] if run["sweeps"]][-HISTORY:]
    seconds = module_seconds(runs[index], cap)
    return not history or regressed(
        seconds, trend_reference(history), MODULE_RATIO, MODULE_MIN_DELTA
    )


def breach_stays(runs: list[Run], index: int, breach: Breach, cap: int, workers: float) -> bool:
    if breach["gate"] == "leg":
        return leg_still_fails(runs, index, breach, cap, workers)
    unchanged = breach["key"] != MODULE or cap >= WORKERS
    return unchanged or module_still_regressed(runs, index, cap)


# A failed run with no recorded breach failed outside the timing gates and stays failed.
def still_fails(runs: list[Run], index: int, cap: int, workers: float) -> bool:
    breaches = runs[index]["breaches"]
    if not runs[index]["failed"] or not breaches:
        return runs[index]["failed"]
    return any(breach_stays(runs, index, breach, cap, workers) for breach in breaches)


def replay(runs: list[Run], cap: int, workers: float = WORKERS) -> list[bool]:
    return [still_fails(runs, index, cap, workers) for index in range(len(runs))]


def rate(failed: list[bool]) -> Rate:
    total = len(failed)
    return {"failed": sum(failed), "runs": total, "rate": round(sum(failed) / total, 4)}


def build_report(
    runs: list[Run], tests: list[str]
) -> dict[str, str | int | float | Rate | list[int]]:
    cap = min(len(tests), WORKERS)
    result = replay(runs, cap)
    half = len(runs) // 2
    sweep_seconds = [sum(run["sweeps"][:cap]) for run in runs if run["sweeps"]]
    return {
        "module": MODULE,
        "sweep_tests": len(tests),
        "most_sweeps_per_run": cap,
        "recorded": rate([run["failed"] for run in runs]),
        "replayed": rate(result),
        "replayed_first_half": rate(result[:half]),
        "replayed_held_out_half": rate(result[half:]),
        "replayed_without_leg_effect": rate(replay(runs, cap, float("inf"))),
        "mean_sweep_seconds_per_run": round(statistics.mean(sweep_seconds), 1),
        "runs_that_no_longer_fail": [
            run["id"] for run, now in zip(runs, result, strict=True) if run["failed"] and not now
        ],
    }


def main() -> int:
    try:
        runs: list[Run] = json.loads((HERE / "runs.json").read_text(encoding="utf-8"))
        tests = sweep_tests(REPO_ROOT, MODULE)
    except (OSError, ValueError) as error:
        print(f"replay: {error}", file=sys.stderr)
        return 2
    if replay(runs, WORKERS) != [run["failed"] for run in runs]:
        print("replay: the unchanged fan-out does not reproduce the record", file=sys.stderr)
        return 2
    print(json.dumps(build_report(runs, tests), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
