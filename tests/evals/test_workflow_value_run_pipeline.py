"""Tests for the model confirmation, the calibration cases, and the probe prompts."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from evals.workflow_value import wv_fixture
from evals.workflow_value import wv_pipeline as pipe
from evals.workflow_value import wv_probes as probes
from tests.evals import workflow_value_run_support as support
from tests.evals.workflow_value_run_support import (
    CODEX,
    MODEL,
    TASKS,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json

clean_env = support.clean_env
provider = support.provider


def _put(runs: Path, name: str, record: Doc) -> None:
    (runs / name).mkdir(parents=True)
    (runs / name / "record.json").write_text(json.dumps(record), encoding="utf-8")


def test_confirm_models_voids_foreign_and_unconfirmed_records(tmp_path: Path) -> None:
    def rec(run_id: str, harness: str = "codex", **over: Json) -> Doc:
        facts = {"session": f"th-{run_id}", "served_models": []}
        base = {"run_id": run_id, "harness": harness, "facts": facts, "void": None}
        return {**base, "requested_model": CODEX, "timed_out": False, **over}

    runs = tmp_path / "runs"
    extra: dict[str, Doc] = {
        "d": {"void": "earlier"},
        "e": {"timed_out": True},
        "f": {"timed_out": True},
    }
    for run_id in "abcdef":
        _put(runs, run_id, rec(run_id, **extra.get(run_id) or {}))
    _put(runs, "g", rec("g", harness="claude", requested_model=MODEL))
    _put(runs, "h", rec("h", harness="claude", requested_model=MODEL))
    served: Doc = {
        "th-a": [CODEX],
        "th-b": ["gpt-5"],
        "th-d": ["gpt-5"],
        "th-f": [CODEX, "gpt-5"],
    }
    served |= {"th-g": {"models": [MODEL], "tokens": 77}, "th-h": [MODEL, "gpt-5"]}
    verify_equal(pipe.confirm_models(runs, served, finalize_missing=True), ["b", "c", "f", "h"])
    got = {
        p.name: json.loads((p / "record.json").read_text(encoding="utf-8")) for p in runs.iterdir()
    }
    verify_equal((got["a"]["void"], got["a"]["facts"]["served_models"]), (None, [CODEX]))
    verify_equal(got["b"]["void"], "foreign model: ['gpt-5']")
    verify_equal(got["c"]["void"], "served model not confirmed by the provider log")
    verify_equal((got["d"]["void"], got["e"]["void"]), ("earlier", None))
    verify_equal(got["f"]["void"], f"foreign model: {[CODEX, 'gpt-5']}")
    verify_equal((got["g"]["void"], got["g"]["provider_tokens"]), (None, 77))
    verify(got["a"]["provider_tokens"] is None)
    verify_equal(got["h"]["void"], f"foreign model: {[MODEL, 'gpt-5']}")


def _reference(name: str, key: str) -> str:
    data = wv_fixture.load(name)
    return "\n".join(data["reference"][key]) + "\n"


def test_calibration_cases_pair_each_reference_with_the_next_fixtures() -> None:
    names = [*TASKS["pilot_fixtures"], *TASKS["scored_fixtures"]]
    cases = {c["run_id"]: c for c in pipe.calibration_cases(TASKS, names)}
    verify_equal(len(cases), len(names) * len(TASKS["tracks"]) * 2)
    ref = cases[f"{names[0]}-plan-feature-ref"]["observation"]["deliverable"]
    verify_equal(ref, _reference(names[0], "PLAN.md"))
    swap = cases[f"{names[0]}-plan-feature-swap"]["observation"]["deliverable"]
    verify_equal(swap, _reference(names[1], "PLAN.md"))
    last = cases[f"{names[-1]}-babysit-pr-swap"]["observation"]["deliverable"]
    verify_equal(last, _reference(names[0], "STATUS.md"))


def test_calibrate_names_the_cases_the_rubric_read_wrongly(
    tmp_path: Path, monkeypatch: Json
) -> None:
    def judge_one(_folder: Path, case: Doc, *_rest: Json) -> Doc:
        run_id = case["run_id"]
        if run_id == "ratelimit-babysit-pr-ref":
            return {"items": None, "fault": "boom"}
        passes = case["kind"] == "ref" and run_id != "duration-plan-feature-ref"
        return {"items": {"i": passes or run_id == "csvmerge-plan-feature-swap"}}

    monkeypatch.setattr(pipe, "judge_one", judge_one)
    verify_equal(
        sorted(pipe.calibrate(tmp_path, TASKS, {}, workers=1)),
        [
            "csvmerge-plan-feature-swap: a wrong deliverable passes every item",
            "duration-plan-feature-ref: reference fails ['i']",
            "ratelimit-babysit-pr-ref: judge fault: boom",
        ],
    )


def test_chain_prompt_starts_with_the_plugin_command_and_overhead_skips_aa() -> None:
    for skill in ("build", "review", "ship", "test"):
        want = "/project-toolkit:build Add X." if skill == "build" else f"/project-toolkit:{skill}"
        verify_equal(probes.chain_prompt(skill, {"plan": {"request": "Add X."}}), want)
    cfg = {
        "harnesses": {"claude": {"arms": ["base", "lean", "aa"]}, "codex": {"arms": ["aa", "x"]}}
    }
    jobs = probes.overhead_jobs(cfg, 2)
    pairs = [("claude", "base"), ("claude", "lean"), ("codex", "x")]
    verify_equal(
        [j.label for j in jobs], [f"overhead-{h}-{a}-r{r}" for h, a in pairs for r in (1, 2)]
    )
    verify(all(j.arm != "aa" and j.prompt == "Reply with the single word OK." for j in jobs))
