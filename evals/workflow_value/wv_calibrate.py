"""Rubric calibration: judge each fixture's reference deliverable and a wrong one.

A reference deliverable must pass every rubric item. The reference of another
fixture for the same track must fail at least one item. `wv_pipeline.py` starts
this from its `calibrate` command and passes in the judge call. A stored
`judge.json` is reused only when its digest matches what would be judged now.
"""

from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from . import wv_fixture, wv_judge
from .wv_records import has_fault, stored_judge, write_json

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


def judged_digest(case: Doc, tasks: Doc, cfg: Doc) -> str:
    """Return the digest of everything that decides the judge result of one case.

    It covers the rubric items, the judge model and effort, the judge command
    with its system prompt, the judge prompt, and the deliverable text.

    Returns:
        The SHA-256 digest as hex text.
    """
    track = tasks["tracks"][case["track"]]
    setup = cfg.get("judge") or {}
    model, effort = str(setup.get("model")), str(setup.get("effort"))
    fixture = wv_fixture.load(case["fixture"])
    deliverable = case["observation"]["deliverable"]
    diff = wv_judge.unified_diff(
        wv_fixture.tree(fixture, "plan"), wv_fixture.tree(fixture, "review")
    )
    inputs = {
        "rubric": track["rubric"],
        "model": model,
        "effort": effort,
        "argv": wv_judge.judge_argv(model, effort),
        "prompt": wv_judge.build_prompt(track, fixture, deliverable, diff),
        "deliverable": deliverable,
    }
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode("utf-8")).hexdigest()


def calibrate(runs: Path, tasks: Doc, cfg: Doc, workers: int, judge: Judge) -> list[str]:
    """Judge the calibration cases with `judge`, which writes `judge.json` in the case folder.

    A stored result with no fault and the digest of the current inputs is reused.
    Any other stored result is judged again. The digest is stored with each result.

    Returns:
        One message for each case the rubric read wrongly.
    """
    fixtures = [*tasks["pilot_fixtures"], *tasks["scored_fixtures"]]
    cases = calibration_cases(tasks, fixtures)

    def one(case: Doc) -> tuple[Doc, Doc]:
        folder = runs / case["run_id"]
        folder.mkdir(parents=True, exist_ok=True)
        digest = judged_digest(case, tasks, cfg)
        stored = stored_judge(folder)
        if stored is not None and not has_fault(stored) and stored.get("digest") == digest:
            return case, stored
        result = {**judge(folder, case, tasks, cfg), "digest": digest}
        write_json(folder / "judge.json", result)
        return case, result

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
