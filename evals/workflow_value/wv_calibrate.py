"""Rubric calibration: judge each fixture's reference deliverable and a wrong one.

A reference deliverable must pass every rubric item. The reference of another
fixture for the same track must fail at least one item. `wv_pipeline.py` starts
this from its `calibrate` command and passes in the judge call.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from . import wv_fixture
from .wv_records import has_fault, stored_judge

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from .wv_types import Doc, Json

    Judge = Callable[[Path, Doc, Doc, Doc], Doc]


def _calibration_case(name: str, track: str, kind: str, reference: Json) -> Doc:
    return {
        "run_id": f"{name}-{track}-{kind}",
        "fixture": name,
        "track": track,
        "kind": kind,
        "observation": {"deliverable": wv_fixture.text(reference)},
    }


def calibration_cases(tasks: Doc, fixtures: list[str]) -> list[Doc]:
    """Return one record per (fixture, track, kind) for the rubric calibration.

    Kind `ref` holds the fixture's own reference deliverable. Kind `swap`
    holds the reference of the next fixture in the list: the right format with
    the wrong content.

    Returns:
        The calibration records, ready for the judge call.
    """
    loaded = {name: wv_fixture.load(name) for name in fixtures}
    return [
        _calibration_case(name, track, kind, loaded[source]["reference"][spec["deliverable"]])
        for index, name in enumerate(fixtures)
        for track, spec in tasks["tracks"].items()
        for kind, source in (("ref", name), ("swap", fixtures[(index + 1) % len(fixtures)]))
    ]


def calibrate(runs: Path, tasks: Doc, cfg: Doc, workers: int, judge: Judge) -> list[str]:
    """Judge the calibration cases with `judge`, which writes `judge.json` in the case folder.

    Returns:
        One message for each case the rubric read wrongly.
    """
    fixtures = [*tasks["pilot_fixtures"], *tasks["scored_fixtures"]]
    cases = calibration_cases(tasks, fixtures)

    def one(case: Doc) -> tuple[Doc, Doc]:
        folder = runs / case["run_id"]
        folder.mkdir(parents=True, exist_ok=True)
        stored = stored_judge(folder)
        if stored is not None and not has_fault(stored):
            return case, stored
        return case, judge(folder, case, tasks, cfg)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(one, cases))
    wrong = []
    for case, result in results:
        items = result["items"]
        if items is None:
            wrong.append(f"{case['run_id']}: judge fault: {result.get('fault')}")
        elif case["kind"] == "ref" and not all(items.values()):
            failed = sorted(k for k, ok in items.items() if not ok)
            wrong.append(f"{case['run_id']}: reference fails {failed}")
        elif case["kind"] == "swap" and all(items.values()):
            wrong.append(f"{case['run_id']}: a wrong deliverable passes every item")
    print(f"calibrated {len(results)} cases, {len(wrong)} read wrongly")
    return wrong
