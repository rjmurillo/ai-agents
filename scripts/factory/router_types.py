"""Source export shapes for the factory router."""

from __future__ import annotations

from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from scripts.factory.loop_core import JsonObject


class LinkSnapshot(TypedDict):
    closedAt: str | None
    mergedAt: str | None


class PullLink(TypedDict):
    number: int
    source: str | None
    linkedAt: str
    snapshot: LinkSnapshot


class SourceLink(PullLink):
    host: str
    repository: str


class HeadReceipts(TypedDict, total=False):
    merges: dict[str, str]


class RunTiming(TypedDict):
    run_id: str
    thread_id: str
    started_at: str | None
    completed_at: str | None


class Run(RunTiming):
    ordinal: int
    provider: str
    provider_instance_id: str
    status: str | None
    requested_at: str
    delivery: bool
    branch: str | None
    links: list[PullLink]
    failure: str | None
    task_class: str
    model: str | None
    effort: str | None
    head_receipts: HeadReceipts


class Attempt(TypedDict):
    run_id: str
    attempt_id: str
    provider: str
    session: str | None
    started: str | None
    ended: str | None
    overlaps: bool
    shared: bool


class Capture(TypedDict):
    since: str
    before: str
    project_id: str
    runs: list[Run]
    attempts: list[Attempt]
    earlier_runs: list[RunTiming]


class PullRequest(TypedDict):
    number: int
    state: str
    head_sha: str | None
    head_branch: str
    checks: JsonObject


class AttributedPR(TypedDict):
    url: str
    state: str
    head_sha: str
    checks: JsonObject
    head_evidence: str


# Column order returned by the bounded gateway query.
HubRow = tuple[int, int, int, int, int, int, int, int, int, list[str], list[str]]


class HubParams(TypedDict):
    ids: list[int]
    sessions: list[str]
    providers: list[str]
    starts: list[str]
    ends: list[str]
    lo: str
    hi: str


class HubCall(TypedDict):
    query: str
    params: HubParams
