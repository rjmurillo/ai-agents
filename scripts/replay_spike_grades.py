"""Regrade saved spike responses locally. Print comparisons, never overwrite a run."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "eval"))

import _eval_agent_types as types
import _report_aggregator as aggregate
import _run_persistence as persistence
import _scoring_engine as scoring


def regrade(path: Path) -> tuple[list[types.RunRecord], Counter[str]]:
    engine = scoring.build_default_engine()
    changes: Counter[str] = Counter()
    records = []
    fixtures = {}
    suite = path.parents[2]
    if suite.parent.name == "_archive":
        suite = suite.parents[1] / "security-spike"
    for fixture in suite.joinpath("fixtures").glob("*.json"):
        data = json.loads(fixture.read_text(encoding="utf-8"))
        assertions = []
        for spec in data["assertions"]:
            if "pattern" in spec:
                scoring.validate_reason_pattern(spec["pattern"])
            assertions.append(
                types.Assertion(**{**spec, "kind": types.AssertionKind(spec["kind"])})
            )
        fixtures[data["id"]] = assertions
    for record in persistence.RunPersistence(path.parent, resume=True).iter_records():
        if record.outcome != "success" or not record.raw_response:
            message = f"{path}: cannot replay {record.fixture_id} without a response"
            raise ValueError(message)
        before = [a.passed for a in record.assertions]
        record.assertions = engine.score_all(fixtures[record.fixture_id], record.raw_response)
        if before != [a.passed for a in record.assertions]:
            changes[record.fixture_id] += 1
        records.append(record)
    return records, changes


def main() -> None:
    root = Path(__file__).resolve().parents[1] / "evals"
    print(
        "| Suite | Run | Rows | Changed assertion vectors | Old unstable | New unstable | "
        "Old to replay gate |"
    )
    print("|---|---|---:|---|---|---|---|")
    paths = list(root.glob("*-spike/runs/*/runs.jsonl"))
    paths.extend(root.glob("_archive/security-spike-*/runs/*/runs.jsonl"))
    for path in sorted(paths):
        suite = path.parents[2]
        run = path.parent.name
        report = json.loads((suite / "reports" / run / "report.json").read_text(encoding="utf-8"))
        rows, changes = regrade(path)
        metrics = aggregate.ReportAggregator(
            rows, model_id=report["model_id"], bootstrap_iterations=100
        ).aggregate()
        unstable = metrics.flaky_fixtures_detected
        old = report.get("flaky_fixtures_detected", report["flaky_fixtures_excluded"])
        gate = "halt" if metrics.halt_due_to_flakiness else "manual review"
        previous = report["recommendation"] or "unissued"
        delta = ", ".join(f"{k} x{v}" for k, v in sorted(changes.items()))
        print(
            f"| {suite.name} | {run} | {len(rows)} | {delta or '-'} | "
            f"{', '.join(old) or '-'} | {', '.join(unstable) or '-'} | {previous} to {gate} |"
        )
        if report.get("form_factor"):
            populations: tuple[tuple[str, list[str]], ...] = (
                ("full", []),
                ("historical", report["flaky_fixtures_excluded"]),
            )
            for label, excluded in populations:
                result = aggregate.compute_form_factor(rows, exclude_fixture_ids=set(excluded))
                original = report["form_factor"]["verdict"]
                interval = tuple(round(x, 4) for x in result.agent_skill_ci)
                print(
                    f"| {label} | {run} | | {original} to {result.verdict} "
                    f"| agent {result.agent_recall:.4f}, skill {result.skill_recall:.4f}, "
                    f"baseline {result.baseline_recall:.4f} | CI {interval}, "
                    f"repeats {result.repeat_disagreements} | "
                    f"differences {result.agent_skill_differences} |"
                )


if __name__ == "__main__":
    main()
