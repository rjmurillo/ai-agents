"""Print the tables of the ADR-087 Thresholdout study from its result rows (#7685).

Run it from the repository root:
``PYTHONPATH=.project-toolkit/analysis uv run python -m thresholdout_7685.summary rows.csv``
"""

from __future__ import annotations

import csv
import sys
from itertools import groupby
from operator import itemgetter
from pathlib import Path
from statistics import fmean
from typing import TYPE_CHECKING

from thresholdout_7685.sim import CAP, HORIZON, TRUE_GAIN
from thresholdout_7685.study import (
    FALSE_ACCEPT_CEILING,
    IMPROVEMENT_MARGIN,
    ITERATIONS,
    POWER_FLOOR,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

ARMS = {
    "gate": "Shipped gate",
    "gate_max_p": "Gate, `max_p` 0.05",
    "thresholdout": "Best Thresholdout",
    "private": "Private Thresholdout, epsilon at most 2",
    "noise_free": "Zero-noise control",
    "one_bit": "Zero noise, one-bit answer",
}

CsvRow = dict[str, str]


def load(path: Path) -> list[CsvRow]:
    """Read the result rows.

    Returns:
        One dictionary per cell.
    """
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def feasible(row: CsvRow, arm: str) -> float:
    """Score one arm of one cell.

    Returns:
        The power, or zero when the false-accept rate is over the ceiling.
    """
    if float(row[f"{arm}_false_accept"]) > FALSE_ACCEPT_CEILING:
        return 0.0
    return float(row[f"{arm}_power"])


def wins(rows: Iterable[CsvRow], arm: str, other: str) -> int:
    """Count the cells where ``arm`` is usable and leads ``other`` by the margin.

    Returns:
        The number of cells.
    """
    return sum(
        feasible(row, arm) >= POWER_FLOOR
        and round(feasible(row, arm) - feasible(row, other), 9) >= IMPROVEMENT_MARGIN
        for row in rows
    )


def with_clause(rows: Iterable[CsvRow], *, kept: bool) -> list[CsvRow]:
    """Select the cells that keep or drop the no-loss clause.

    Returns:
        The matching rows.
    """
    return [row for row in rows if row["no_loss_clause"] == str(kept)]


def _table(head: Sequence[str], body: Iterable[Sequence[str]]) -> str:
    lines = [head, ["---"] * len(head), *body]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)


def _pair(row: CsvRow, arm: str) -> str:
    return f"{float(row[f'{arm}_false_accept']):.3f} / {float(row[f'{arm}_power']):.3f}"


def cells(rows: Iterable[CsvRow]) -> str:
    """Show false accepts and power for each arm.

    Returns:
        A Markdown table with one line per cell.
    """
    return _table(
        ["Scorer", "Held-out", *ARMS.values()],
        ([row["scorer"], row["held"], *(_pair(row, arm) for arm in ARMS)] for row in rows),
    )


def _mean(rows: Sequence[CsvRow], arm: str) -> str:
    usable = sum(feasible(row, arm) >= POWER_FLOOR for row in rows)
    return f"{fmean(feasible(row, arm) for row in rows):.3f} ({usable})"


def means(rows: Iterable[CsvRow]) -> str:
    """Show mean power and the count of usable cells for each run.

    Returns:
        A Markdown table with one line per run and clause setting, then the totals.
    """
    rows = list(rows)
    body = []
    for (horizon, gain), run in groupby(rows, key=itemgetter("horizon", "true_gain")):
        cells_of_run = list(run)
        body += [
            [horizon, f"{float(gain):.2f}", clause, *(_mean(part, arm) for arm in ARMS)]
            for clause, part in _by_clause(cells_of_run)
        ]
    body += [
        ["all", "all", clause, *(_mean(part, arm) for arm in ARMS)]
        for clause, part in _by_clause(rows)
    ]
    return _table(["Candidates per loop", "True gain", "No-loss clause", *ARMS.values()], body)


def _by_clause(rows: Sequence[CsvRow]) -> list[tuple[str, list[CsvRow]]]:
    return [
        ("kept", with_clause(rows, kept=True)),
        ("dropped", with_clause(rows, kept=False)),
    ]


def iterations(rows: Sequence[CsvRow]) -> str:
    """Show mean power on the tuning seed for each group of settings.

    Returns:
        A Markdown table with one line per iteration.
    """
    scores = [fmean(float(row[f"tuned_{grid.__name__}"]) for row in rows) for grid in ITERATIONS]
    body = []
    for number, (grid, mean) in enumerate(zip(ITERATIONS, scores, strict=True)):
        change = f"{mean - max(scores[:number]):+.3f}" if number else "first"
        body.append([str(number + 1), f"`{grid.__name__}`", f"{mean:.3f}", change])
    return _table(["Iteration", "Settings", "Mean power", "Change from the best so far"], body)


def _setting(row: CsvRow, arm: str) -> list[str]:
    power = feasible(row, arm)
    if not power:
        return ["none", "", ""]
    sided = " (one-sided)" if row[f"{arm}_one_sided"] == "True" else ""
    text = (
        f"{float(row[f'{arm}_threshold']):.3f}, {float(row[f'{arm}_sigma']):.2g}, "
        f"{row[f'{arm}_budget']}, {float(row[f'{arm}_accept_bar']):g}{sided}"
    )
    usable = "yes" if power >= POWER_FLOOR else "no"
    return [text, f"{float(row[f'{arm}_epsilon']):g}", usable]


def parameters(rows: Iterable[CsvRow]) -> str:
    """Show the setting that the tuner chose for each cell.

    Returns:
        A Markdown table. ``none`` marks a cell with no power within the ceiling.
    """
    columns = ["setting: T, sigma, B, bar", "epsilon", "usable"]
    head = [f"{kind} {column}" for kind in ("Best", "Private") for column in columns]
    body = (
        [row["scorer"], row["held"], *_setting(row, "thresholdout"), *_setting(row, "private")]
        for row in rows
    )
    return _table(["Scorer", "Held-out", *head], body)


def contests(rows: Sequence[CsvRow]) -> str:
    """Count wins and losses of the best noisy setting against each zero-noise arm.

    Returns:
        A Markdown table with one line per control and clause setting.
    """
    body = [
        [
            ARMS[control],
            clause,
            str(wins(part, "thresholdout", control)),
            str(wins(part, control, "thresholdout")),
        ]
        for control in ("noise_free", "one_bit")
        for clause, part in _by_clause(rows)
    ]
    return _table(["Control", "No-loss clause", "Noise won", "Noise lost"], body)


def paying(rows: Iterable[CsvRow]) -> str:
    """Show every cell where noise is usable and beats its zero-noise twin.

    Returns:
        A Markdown table with one line per cell.
    """
    arms = ("thresholdout", "noise_free", "one_bit")
    body = (
        [
            row["horizon"],
            f"{float(row['true_gain']):.2f}",
            row["scorer"],
            row["held"],
            "kept" if row["no_loss_clause"] == "True" else "dropped",
            *(_pair(row, arm) for arm in arms),
            f"{float(row['thresholdout_epsilon']):g}",
        ]
        for row in rows
        if row["noise_pays"] == "True"
    )
    settings = ["Candidates", "True gain", "Scorer", "Held-out", "No-loss clause"]
    return _table([*settings, *(ARMS[arm] for arm in arms), "epsilon"], body)


def one_run(rows: Iterable[CsvRow], horizon: int) -> list[CsvRow]:
    """Keep the rows of one loop length at the default gain.

    Returns:
        The rows of that run.

    Raises:
        ValueError: The rows hold no such run.
    """
    kept = [
        row
        for row in rows
        if (int(row["horizon"]), float(row["true_gain"])) == (horizon, TRUE_GAIN)
    ]
    if not kept:
        message = f"no rows with {horizon} candidates and a true gain of {TRUE_GAIN}"
        raise ValueError(message)
    return kept


def tables(rows: Sequence[CsvRow]) -> dict[str, str]:
    """Build every table of the analysis.

    Returns:
        The tables by title.
    """
    primary = with_clause(one_run(rows, HORIZON), kept=True)
    short = with_clause(one_run(rows, CAP), kept=True)
    return {
        "Results": cells(primary),
        "Mean power": means(rows),
        "Tuning iterations": iterations(primary),
        "Parameters, 10 candidates": parameters(primary),
        "Parameters, 3 candidates": parameters(short),
        "Wins and losses": contests(rows),
        "Where noise paid": paying(rows),
    }


def main(argv: Sequence[str]) -> int:
    """Print every table for the rows in one CSV file.

    Returns:
        The process exit code.
    """
    (path,) = argv
    for title, table in tables(load(Path(path))).items():
        sys.stdout.write(f"## {title}\n\n{table}\n\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
