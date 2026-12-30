"""Shared parts of the traveler record tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

from scripts.ci import merge_tree_materialization as git_runner
from scripts.factory import traveler_events as te
from scripts.factory import traveler_state as ts

if TYPE_CHECKING:
    from scripts.factory.loop_core import Json

A, B, HEAD = "a" * 40, "b" * 40, "c" * 40
THREAD = "mcp:c89d6fbe-ab1f-4fbd-9ee2-d631a8a003b0"
RUN = "run:thread:thread%3Ax:ordinal:1"
PR = f"{te.REPO_URL}/pull/1250"
NOW, LATER = "2026-12-29T12:00:00Z", "2026-12-29T13:00:00Z"
HANG = git_runner.subprocess.TimeoutExpired("gh", 30)
VERDICT: dict = {
    "pointer": f"{PR}#pullrequestreview-1",
    "head": HEAD,
    "result": "approve",
}
WORKER: dict = {
    "issue": 7,
    "thread_id": THREAD,
    "launched_at": "2026-12-28T10:00:00+02:00",
    "config_version": A,
    "attempts": [{"run": RUN, "kind": "launch", "at": "2026-12-28T08:01:00Z"}],
}
MERGED: dict = {
    **WORKER,
    "outcome": "merged",
    "pr": 1250,
    "head": HEAD,
    "merged_at": "2026-12-29T09:00:00Z",
    "finished_at": "2026-12-29T09:30:00Z",
    "evidence": ["not a link", PR],
    "verdicts": [{**VERDICT, "by": "critic", "at": "2026-12-29T08:00:00Z"}],
}
CHANGE: dict = {
    "cycle": "9",
    "at": "2026-12-28T12:00:00Z",
    "from": A,
    "to": B,
    "issues": [7],
}


def comment(body: str, number: int = 1, **fields: Json) -> dict:
    row = {"user": {"login": te.AUTHOR}, "created_at": NOW, "updated_at": NOW, "body": body}
    return {**row, "html_url": f"{te.REPO_URL}/issues/7#issuecomment-{number}", **fields}


def ids(events: list) -> list[str]:
    return [event["id"] for event in events]


def event(kind: str = "dispatch", key: str = THREAD, now: str = NOW, **fields: Json) -> dict:
    return te.make_event(kind, key, "worker", now, **fields)


def project(state: dict, *times: str) -> ts.Projection:
    return ts.project(state, *times)


def first_time(state: dict, now: str) -> str:
    return ts.first_time(state, now)
