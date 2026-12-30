"""Apply the registered gate to one candidate arm and two baseline arms. See README.md."""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import fmean
from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from .run import Row

SKILL_SCRIPTS = Path(__file__).resolve().parents[2] / "src/claude/skills/skillopt/scripts"
COST_RATIO_MAX = 1.25
EXIT_FAIL = 1


class CaseStat(TypedDict):
    """The valid runs of one case."""

    group: str
    runs: int
    fraction: float
    done: float


class Floor(TypedDict):
    """The part of the ``noise_floor`` report that the gate reads."""

    valid: bool
    floor: float


class Report(TypedDict):
    """The numbers and the verdict of the gate."""

    before: dict[str, CaseStat]
    after: dict[str, CaseStat]
    gain: float
    noise_floor: Floor
    cost_ratio: float
    regressed: list[str]
    checks: dict[str, bool]
    passed: bool


def load(path: Path) -> list[Row]:
    """Read one arm.

    Returns:
        Its rows.
    """
    rows: list[Row] = json.loads(path.read_text(encoding="utf-8"))["rows"]
    return rows


def by_case(rows: list[Row]) -> dict[str, CaseStat]:
    """Group the valid runs by case. A case without a valid run is left out.

    Returns:
        The share of runs with a refused call, and the share of finished runs, for each case.
    """
    stats: dict[str, CaseStat] = {}
    for case in sorted({row["case"] for row in rows if row["valid"]}):
        part = [row for row in rows if row["case"] == case and row["valid"]]
        stats[case] = {
            "group": part[0]["group"],
            "runs": len(part),
            "fraction": fmean(row["denied"] > 0 for row in part),
            "done": fmean(row["done"] for row in part),
        }
    return stats


def noise_floor(
    first: list[Row], second: list[Row], gated: list[str], held_out: list[str]
) -> Floor:
    """Call ``noise_floor`` of the skillopt skill on the two baseline arms.

    Returns:
        Its report.
    """
    sys.path.insert(0, str(SKILL_SCRIPTS))
    try:
        trust = importlib.import_module("_skillopt_trust")
    finally:
        sys.path.remove(str(SKILL_SCRIPTS))
    report: Floor = trust.noise_floor(by_case(first), by_case(second), gated, held_out)
    return report


def runs_of(rows: list[Row]) -> Counter[str]:
    """Count the valid runs of each case.

    Returns:
        The counts. Arms that can be compared have the same counts.
    """
    return Counter(row["case"] for row in rows if row["valid"])


def same_setup(first: list[Row], second: list[Row], last: list[Row]) -> bool:
    """Check that the arms differ only in the commit of the candidate.

    Returns:
        True for three arms on one model, effort, and hook version, with both baselines at one
        commit and the candidate at another.
    """
    arms = (first, second, last)
    names = [{row["arm"] for row in rows} for rows in arms]
    commits = [{row["commit"] for row in rows} for rows in arms]
    hosts = {(row["model"], row["effort"], row["hook"]) for row in first + second + last}
    single = all(len(found) == 1 for found in names + commits) and len(hosts) == 1
    return single and len(set.union(*names)) == len(arms) and commits[0] == commits[1] != commits[2]


def cost(rows: list[Row]) -> float:
    """Average the cost of the valid runs.

    Returns:
        USD for each run.
    """
    return fmean(row["cost_usd"] for row in rows if row["valid"])


def is_worse(before: CaseStat, after: CaseStat) -> bool:
    """Compare one case.

    Returns:
        True when the candidate has more refusals or fewer finished chores.
    """
    return after["fraction"] > before["fraction"] or after["done"] < before["done"]


def judge(first: list[Row], second: list[Row], last: list[Row]) -> Report:
    """Compare the candidate arm with both baseline arms.

    Returns:
        The numbers and the verdict.
    """
    before, after = by_case(first + second), by_case(last)
    gated = [case for case, stat in before.items() if stat["group"] != "control"]
    held_out = [case for case, stat in before.items() if stat["group"] == "held-out"]
    floor = noise_floor(first, second, gated, held_out)
    both = before.keys() & after.keys()
    gain = fmean(before[case]["fraction"] - after[case]["fraction"] for case in both & set(gated))
    ratio = cost(last) / cost(first + second)
    regressed = [
        case
        for case in sorted(both)
        if before[case]["group"] != "named" and is_worse(before[case], after[case])
    ]
    checks = {
        "same_setup": same_setup(first, second, last),
        "every_case_ran": runs_of(first) == runs_of(second) == runs_of(last),
        "gain_above_floor": floor["valid"] and gain > floor["floor"],
        "no_held_out_or_control_regression": not regressed,
        "cost_ratio_in_limit": ratio <= COST_RATIO_MAX,
    }
    return {
        "before": before,
        "after": after,
        "gain": round(gain, 3),
        "noise_floor": floor,
        "cost_ratio": round(ratio, 3),
        "regressed": regressed,
        "checks": checks,
        "passed": all(checks.values()),
    }


def main(argv: list[str] | None = None) -> int:
    """Print the numbers and the verdict.

    Returns:
        0 when the gate passes, 1 when it fails.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, nargs=2, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    options = parser.parse_args(argv)
    first, second = (load(path) for path in options.baseline)
    report = judge(first, second, load(options.candidate))
    print(json.dumps(report, indent=1))
    return 0 if report["passed"] else EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
