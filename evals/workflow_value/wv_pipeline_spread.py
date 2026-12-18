"""The `spread` command: how far a same-arm ratio moves by chance, and the A/A band check."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING, NamedTuple

from . import wv_resample, wv_score

if TYPE_CHECKING:
    import argparse

    from .wv_types import Doc

SPREAD_QUANTILES = (0.0025, 0.025, 0.5, 0.975, 0.9975)


class Resample(NamedTuple):
    """How to resample: runs per group, number of draws, and the random seed."""

    size: int
    draws: int
    seed: int


def spread_report(
    rows: list[Doc],
    arm: str,
    sample: Resample,
    acceptance: str,
    bands: list[wv_score.Band] | None = None,
) -> Doc:
    """Return the same-arm ratio quantiles, and the A/A pass share for each band.

    `acceptance` is `gated` or `judged`: the reading that the pools count.

    Returns:
        Harness to cells of quantiles and band results.
    """
    size, draws, seed = sample
    report: Doc = {}
    scored = [r for r in wv_score.scored_runs(rows) if r["arm"] == arm]
    for harness in sorted({r["harness"] for r in scored}):
        pool = [r for r in scored if r["harness"] == harness]
        cells: Doc = wv_resample.aa_spread(pool, size, draws, seed, acceptance)
        for cell in cells.values():
            ratios = cell.pop("ratios")
            cell["quantiles"] = {str(q): wv_resample.quantile(ratios, q) for q in SPREAD_QUANTILES}
        for band in bands or []:
            held = wv_resample.aa_hold(pool, size, draws, seed, wv_score.Rule(band, acceptance))
            cells[f"band {band.lo} {band.hi}"] = {
                "aa_passes": held["all_tie"] / draws,
                "tie_share_by_track": {
                    track: counts[wv_score.TIES] / draws for track, counts in held["tracks"].items()
                },
            }
        report[harness] = cells
    return report


def candidate_bands(cfg: Doc, edges: list[tuple[float, float]]) -> list[wv_score.Band]:
    """Build the candidate bands of `spread` with the registered floor and count level.

    Returns:
        One band per pair of edges. A pair that is no band raises `ValueError`.
    """
    held = wv_score.band_of(cfg)
    return [wv_score.Band(lo, hi, held.min_accepted, held.count_alpha) for lo, hi in edges]


def _spread_command(args: argparse.Namespace) -> Doc:
    """Run `spread_report` with the candidate bands under the registered floor and count level.

    Returns:
        The spread report.
    """
    lines = args.rows.read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line.strip()]
    cfg = json.loads(args.protocol.read_text(encoding="utf-8"))
    bands = candidate_bands(cfg, args.band or [])
    sample = Resample(args.size, args.draws, args.seed)
    return spread_report(rows, args.arm, sample, args.acceptance, bands)


def _spread_main(args: argparse.Namespace) -> int:
    """Print the spread report.

    Returns:
        0 when the report printed, 2 when the protocol band, a `--band` pair,
        `--acceptance`, or a rows line is not valid.
    """
    try:
        report = _spread_command(args)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"error: spread input is not valid: {exc!r}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0
