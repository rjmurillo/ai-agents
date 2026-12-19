"""Build the compact scored rows of a run folder and write `runs.jsonl`."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

from . import wv_score
from .wv_records import load_records, stored_judge

if TYPE_CHECKING:
    from .wv_types import Doc

NOT_JUDGED = "not judged: no judge.json"


def _without_home(text: str | None) -> str | None:
    """Replace the home folder path in `text` with `~`.

    Returns:
        The text with no home path, or None when `text` is None.
    """
    home = str(Path.home())
    return text if text is None or home in {"", os.sep} else text.replace(home, "~")


def build_row(folder: Path, record: Doc, tasks: Doc) -> Doc:
    """Return the compact scored row of one attempt.

    Returns:
        The row, ready for `runs.jsonl`.
    """
    track = tasks["tracks"][record["track"]]
    ids = [item["id"] for item in track["rubric"]]
    stored = stored_judge(folder)
    judged = stored or {}
    items = judged.get("items")
    measured = "facts" in record  # a setup failure has no facts, checks, or observation
    checks = record["checks"] if measured else {}
    facts, obs = (record["facts"], record["observation"]) if measured else ({}, {})
    passed, rework = wv_score.score_run(checks, items, ids)
    clean = (
        not record.get("void") and not record.get("timed_out") and not record.get("isolation_hit")
    )
    return {
        "run_id": record["run_id"],
        "harness": record["harness"],
        "arm": record["arm"],
        "fixture": record["fixture"],
        "track": record["track"],
        "rep": record["rep"],
        "attempt": record["attempt"],
        "protocol_sha256": record.get("protocol_sha256"),
        "void": _without_home(record.get("void")),
        "timed_out": record.get("timed_out", False),
        "isolation_hit": record.get("isolation_hit", False),
        "requested_model": record.get("requested_model"),
        "served_models": facts.get("served_models") or [],
        "session": facts.get("session"),
        "cli_version": facts.get("cli_version"),
        "started_skills": facts.get("started_skills") or [],
        "skill_calls": [
            {"skill": c["skill"], "ok": c["ok"]} for c in facts.get("skill_calls") or []
        ],
        "skill_reads": facts.get("skill_reads") or [],
        "references": facts.get("references") or [],
        "agent_calls": len(facts.get("agent_calls") or []),
        "tokens": facts.get("tokens"),
        "provider_tokens": record.get("provider_tokens"),
        "provider_errors": record.get("provider_errors"),
        "provider_efforts": record.get("provider_efforts"),
        "model_events": facts.get("model_events"),
        "skipped_lines": facts.get("skipped_lines"),
        "threads": facts.get("threads", 1),
        "child_skill_reads": facts.get("child_skill_reads") or [],
        "token_parts": facts.get("token_parts") or {},
        "cost_usd": facts.get("cost_usd"),
        "elapsed_s": record.get("elapsed_s"),
        "turns": facts.get("turns"),
        "tool_calls": facts.get("tool_calls"),
        "checks": checks,
        "judge": items,
        "judge_fault": _without_home(
            judged.get("fault")
            or (NOT_JUDGED if stored is None and not record.get("void") else None)
        ),
        "accepted": bool(passed and clean),
        "gated": wv_score.gated_of({**record, "checks": checks}),
        "rework_items": rework,
        "forge_writes": len(obs.get("writes") or []),
        "unsupported_calls": len(obs.get("unsupported_calls") or []),
    }


def build_rows(runs: Path, tasks: Doc) -> list[Doc]:
    """Build the row of every attempt that has a harness.

    Returns:
        The rows, in folder order.
    """
    return [
        build_row(folder, record, tasks)
        for folder, record in load_records(runs)
        if "harness" in record
    ]


def write_rows(runs: Path, tasks: Doc, out: Path) -> int:
    """Write `runs.jsonl` for every attempt that has a harness.

    Returns:
        The number of rows written.
    """
    return _write_rows(build_rows(runs, tasks), out)


def _write_rows(rows: list[Doc], out: Path) -> int:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8"
    )
    print(f"wrote {len(rows)} rows to {out}")
    return len(rows)


def rows_command(runs: Path, tasks: Doc, out: Path) -> int:
    """Write the rows, then count the scored attempts that have no `judge.json`.

    Returns:
        1 when a scored attempt was never judged, else 0.
    """
    rows = build_rows(runs, tasks)
    _write_rows(rows, out)
    unjudged = sum(1 for row in rows if row["judge_fault"] == NOT_JUDGED)
    print(f"{unjudged} scored attempts have no judge.json")
    return 1 if unjudged else 0
