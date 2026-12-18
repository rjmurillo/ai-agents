"""Regrade saved spike responses locally. Print comparisons, never overwrite a run."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from _eval_agent_types import Assertion, AssertionKind, RunRecord
from _report_aggregator import (
    _detect_flaky_fixtures,
    _flaky_halt_count,
    _per_fixture_pass_rates,
    _records_by_fixture_variant,
    compute_form_factor,
)
from _run_persistence import _parse_record
from _scoring_engine import build_default_engine, validate_reason_pattern


def regrade(path: Path) -> tuple[list[RunRecord], Counter[str]]:
    engine = build_default_engine()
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
                validate_reason_pattern(spec["pattern"])
            assertions.append(Assertion(**{**spec, "kind": AssertionKind(spec["kind"])}))
        fixtures[data["id"]] = assertions
    for line in path.read_text(encoding="utf-8").splitlines():
        record = _parse_record(line)
        if record is None:
            continue
        if record.outcome != "success" or not record.raw_response:
            raise ValueError(f"{path}: cannot replay {record.fixture_id} without a response")
        before = [a.passed for a in record.assertions]
        record.assertions = engine.score_all(fixtures[record.fixture_id], record.raw_response)
        if before != [a.passed for a in record.assertions]:
            changes[record.fixture_id] += 1
        records.append(record)
    return records, changes


def main() -> None:
    root = Path(__file__).resolve().parents[2] / "evals"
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
        headline = [r for r in rows if r.variant != "skill"]
        rates = _per_fixture_pass_rates(_records_by_fixture_variant(headline))
        unstable = _detect_flaky_fixtures(rates)
        old = report.get("flaky_fixtures_detected", report["flaky_fixtures_excluded"])
        gate = "halt" if len(unstable) >= _flaky_halt_count(len(rates)) else "manual review"
        previous = report["recommendation"] or "unissued"
        delta = ", ".join(f"{k} x{v}" for k, v in sorted(changes.items()))
        print(
            f"| {suite.name} | {run} | {len(rows)} | {delta or '-'} | "
            f"{', '.join(old) or '-'} | {', '.join(unstable) or '-'} | {previous} to {gate} |"
        )
        if report.get("form_factor"):
            populations = (("full", []), ("historical", report["flaky_fixtures_excluded"]))
            for label, excluded in populations:
                result = compute_form_factor(rows, exclude_fixture_ids=set(excluded))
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
