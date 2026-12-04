"""Fixture builders for `claude plugin eval` results (schemaVersion 1, host 2.1.332)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DET = "regex"
ADV = "llm"
Json = Any


def same(got: Json, want: Json) -> None:
    """Fail unless `got` equals `want` and has the same type, so `1` never passes for `True`.

    Raises:
        AssertionError: the values or their types differ.
    """
    if got != want or got.__class__ is not want.__class__:
        msg = f"got {got!r}, want {want!r}"
        raise AssertionError(msg)


def write_json(path: Path, value: Json) -> str:
    """Write *value* as JSON and return the path as a string.

    Returns:
        The path, for a CLI argument.
    """
    path.write_text(json.dumps(value), encoding="utf-8")
    return str(path)


def grader(
    name: str, passed: bool = True, *, scored: bool = True, with_only: bool = False
) -> dict[str, Any]:
    return {
        "name": name,
        "passed": passed,
        "weight": 1,
        "explanation": f"{name} {'ok' if passed else 'failed'}",
        "withOnly": with_only,
        "scored": scored,
    }


def run(
    passes: dict[str, bool],
    *,
    error: str | None = None,
    aborted: bool = False,
    duration: float = 10.0,
    cost: float = 0.1,
    judge_cost: float = 0.0,
    trace: str | None = None,
    skipped: list[str] | None = None,
    extra: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    graders = [grader(n, p) for n, p in passes.items()] + (extra or [])
    scored = [g for g in graders if g["scored"] and not g["withOnly"]]
    score = sum(1 for g in scored if g["passed"]) / len(scored) if scored else 0.0
    return {
        "score": score,
        "passed": score >= 1.0,
        "turns": 2,
        "costUsd": cost,
        "judgeCostUsd": judge_cost,
        "durationSeconds": duration,
        "error": error,
        "tracePath": trace,
        "skippedPaidGraders": skipped or [],
        "aborted": aborted,
        "graders": graders,
    }


def case(
    name: str,
    with_runs: list[dict[str, Any]],
    *,
    types: dict[str, str] | None = None,
    without_runs: list[dict[str, Any]] | None = None,
    score_override: float | None = None,
) -> dict[str, Any]:
    names = [g["name"] for g in with_runs[0]["graders"]] if with_runs else []
    types = types or {n: DET for n in names}
    scores = [r["score"] for r in with_runs]
    mean = sum(scores) / len(scores) if scores else 0.0
    return {
        "name": name,
        "graders": [{"name": n, "type": types.get(n, DET)} for n in names],
        "aggregates": {"score": mean if score_override is None else score_override},
        "arms": {"with": with_runs, "without": without_runs or []},
    }


def result(
    cases: list[dict[str, Any]],
    *,
    partial: bool = False,
    reason: str | None = None,
    version: str = "2.1.332",
    schema: int | None = 1,
    cost: float | None = None,
    overall: float | None = None,
) -> dict[str, Any]:
    case_means = [c["aggregates"]["score"] for c in cases]
    computed = sum(case_means) / len(case_means) if case_means else 0.0
    out: dict[str, Any] = {
        "claudeVersion": version,
        "costUsd": 0.0 if cost is None else cost,
        "partial": partial,
        "suite": {"ablation": "with-without"},
        "cases": cases,
        "aggregates": {
            "casesTotal": len(cases),
            "overallScore": computed if overall is None else overall,
        },
    }
    if schema is not None:
        out["schemaVersion"] = schema
    if reason:
        out["partialReason"] = reason
    return out


def passing_runs(n: int, names: tuple[str, ...] = ("g1",)) -> list[dict[str, Any]]:
    return [run(dict.fromkeys(names, True)) for _ in range(n)]


def mixed_runs(passes: int, fails: int, name: str = "g1") -> list[dict[str, Any]]:
    return [run({name: True}) for _ in range(passes)] + [run({name: False}) for _ in range(fails)]


def write_trace(path: Path, *, model: str | None, tools: int, text: str) -> str:
    lines = []
    for _ in range(tools):
        lines.append(
            json.dumps(
                {
                    "message": {
                        "role": "assistant",
                        "content": [{"type": "tool_use", "name": "Read"}],
                    }
                }
            )
        )
    message: dict[str, Any] = {"role": "assistant", "content": [{"type": "text", "text": text}]}
    if model:
        message["model"] = model
    lines.append(json.dumps({"message": message}))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)
