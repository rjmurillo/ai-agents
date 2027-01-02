"""Shared pieces of the worker effort test suites: a key per arm, a lane, and a T3 database."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from typing import TYPE_CHECKING

import yaml

from scripts.factory import effort_test
from scripts.factory.effort_test_config import Route, read_test
from scripts.factory.effort_test_lanes import Lane, Mark

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from scripts.factory.loop_core import Json

FACTORY = effort_test.ROUTER_FOLDER.parent
LIVE = read_test(effort_test.ROUTER_FOLDER)
#: The definition as it is while the test runs. The suites must also pass after a ruling, which can
#: stop the test or raise its stop limit.
TEST = LIVE._replace(
    active=True, default=Route(LIVE.instance, LIVE.model, LIVE.arms[0]), stop_after=10
)
HIGH = ("claude-opus-5-6", "high")
MEDIUM = ("claude-opus-5-6", "medium")
COLUMNS = ["session_id", "model", "requests", "input", "output", "cache_read", "cache_write"]
PLAIN_THREAD: dict = {
    "by": "agent", "source": "mcp", "project": "p",
    "links": [], "assistant": [], "messages": ["Do it."], "efforts": [],
}  # fmt: skip


def key_of(effort: str, start: int = 0) -> str:
    return next(k for n in range(start, 999) if TEST.arm_for(k := f"issue-{n}") == effort)


def definition_in(folder: Path, change: Callable[[dict], None] | None = None) -> Path:
    raw = yaml.safe_load((effort_test.ROUTER_FOLDER / "worker-effort-test.yaml").read_text("utf-8"))
    raw |= {"status": "active", "stop_after_decided_prs": TEST.stop_after}
    if change:
        change(raw)
    (folder / "worker-effort-test.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")
    router = yaml.safe_load((effort_test.ROUTER_FOLDER / "router.yaml").read_text("utf-8"))
    router["routes"]["worker"]["effort"] = TEST.arms[0]
    (folder / "router.yaml").write_text(yaml.safe_dump(router), encoding="utf-8")
    return folder


def lane_in(
    effort: str, *states: str, routes: tuple = (), sessions: tuple = (), **has: int
) -> Lane:
    mark = Mark(TEST.id, effort, None, key_of(effort))
    prs = frozenset(has.values())
    return Lane("2027-01-02T00:00:00.000Z", mark, routes, sessions, states, prs)


def link(number: int, source: str, at: str, **ended: str) -> dict:
    return {
        "number": number, "source": source, "linkedAt": at, "host": "github.com",
        "repository": "rjmurillo/ai-agents", "snapshot": ended,
    }  # fmt: skip


def database(path: Path, threads: list[dict]) -> Path:
    with closing(sqlite3.connect(path)) as made, made:
        made.executescript(
            "CREATE TABLE orchestration_v2_projection_threads"
            " (thread_id, project_id, created_at, payload_json);"
            "CREATE TABLE orchestration_v2_projection_messages"
            " (message_id, thread_id, role, created_at, payload_json);"
            "CREATE TABLE orchestration_v2_projection_runs"
            " (run_id, thread_id, ordinal, payload_json);"
            "CREATE TABLE orchestration_v2_projection_run_attempts (run_id, payload_json);"
        )
        for n, given in enumerate(threads):
            thread = PLAIN_THREAD | given
            name = f"t{n}"
            about = {
                "createdBy": thread["by"],
                "creationSource": thread["source"],
                "pullRequests": thread["links"],
            }  # fmt: skip
            made.execute(
                "INSERT INTO orchestration_v2_projection_threads VALUES (?, ?, ?, ?)",
                (
                    name,
                    thread["project"],
                    f"2027-01-02T00:0{n}:00.000Z",
                    json.dumps(about),
                ),
            )
            for m, text in enumerate(thread["assistant"]):
                made.execute(
                    "INSERT INTO orchestration_v2_projection_messages"
                    " VALUES (?, ?, 'assistant', '2027-01-01T00:00:00Z', ?)",
                    (f"{name}-a{m}", name, json.dumps({"text": text})),
                )
            for m, text in enumerate(thread["messages"]):
                made.execute(
                    "INSERT INTO orchestration_v2_projection_messages VALUES (?, ?, 'user', ?, ?)",
                    (f"{name}-{m}", name, f"2027-01-02T00:0{n}:0{m}Z", json.dumps({"text": text})),
                )
            for r, effort in enumerate(thread["efforts"]):
                options = [{"id": "effort", "value": effort}]
                chosen = {"modelSelection": {"model": TEST.model, "options": options}}
                made.execute(
                    "INSERT INTO orchestration_v2_projection_runs VALUES (?, ?, ?, ?)",
                    (f"{name}-r{r}", name, r, json.dumps(chosen)),
                )
                made.execute(
                    "INSERT INTO orchestration_v2_projection_run_attempts VALUES (?, ?)",
                    (f"{name}-r{r}", json.dumps({"nativeThreadId": f"session-{n}"})),
                )
    return path


def answer(*rows: list[Json]) -> str:
    inner = json.dumps({"columns": COLUMNS, "rows": list(rows)})
    return json.dumps({"result": inner})
