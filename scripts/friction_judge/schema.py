"""Typed shapes for the JSON the friction judge reads and writes.

Each class names the keys one JSON document carries: the configuration file,
the rows the github skill scripts return, the ledger records, the run
directory files, and the scorer verdicts. The judge trusts these shapes at the
boundary where it decodes JSON, so the modules after it read typed keys.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NotRequired, TypeAlias, TypedDict

if TYPE_CHECKING:
    from scripts.factory.violations_ledger import Violation

JsonValue: TypeAlias = "str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None"
JsonObject: TypeAlias = "dict[str, JsonValue]"


class RepoConfig(TypedDict):
    owner: str
    name: str


class LedgerConfig(TypedDict):
    label: str
    title: str


class CadenceConfig(TypedDict):
    initial_minutes: int
    backoff_factor: float
    max_minutes: int


class WindowConfig(TypedDict):
    first_cycle_hours: int
    max_hours: int
    recurrence_hours: int


class Thresholds(TypedDict):
    hub_error_min_count: int
    hub_failover_min_retries: int
    spend_multiplier: float
    spend_min_tokens: int
    actions_min_failures: int
    actions_min_failure_rate: float
    transcript_min_sessions: int
    transcript_min_occurrences: int


class HubSettings(TypedDict):
    url_env: str
    password_env: str
    password_file_env: str


class ActionsSettings(TypedDict):
    branch: str


class TranscriptSettings(TypedDict):
    root_env: str
    slug_contains: list[str]
    exclude_branch_prefixes: list[str]
    exclude_cwd_patterns: list[str]


class SourceSettings(TypedDict):
    hub: HubSettings
    actions: ActionsSettings
    transcripts: TranscriptSettings


class ScorerConfig(TypedDict):
    name: str
    rubric: str
    passing_score: float
    sampling_rate: float
    max_sessions: int
    model: str
    self_improvement: bool


class DispatcherLedger(TypedDict):
    """Where the factory dispatcher keeps its state, and who may write it."""

    issue: int
    state_comment: int
    author: str


class Config(TypedDict):
    schema_version: int
    repo: RepoConfig
    label: str
    milestone_default: str
    release_milestone: str
    ledger: LedgerConfig
    dispatcher_ledger: NotRequired[DispatcherLedger]
    cadence: CadenceConfig
    window: WindowConfig
    thresholds: Thresholds
    sources: SourceSettings
    scorers: list[ScorerConfig]


class IssueRow(TypedDict, total=False):
    """One row of ``list_issues.py``."""

    number: int
    title: str
    author: str
    state: str
    assignees: list[str]
    url: str
    createdAt: str
    closedAt: str | None


class CommentRow(TypedDict, total=False):
    """One row of ``get_issue_comments.py``."""

    id: int
    body: str
    author: str
    createdAt: str
    updatedAt: str


class RunRow(TypedDict, total=False):
    """One row of ``get_workflow_runs.py``."""

    id: int | str
    name: str
    workflow: str
    workflow_path: str
    created_at: str
    updated_at: str
    conclusion: str
    event: str
    run_attempt: int


class ScriptData(TypedDict, total=False):
    """The ``Data`` object of a github skill script. Each script fills a few keys."""

    number: int
    body: str
    state: str
    author: str
    labels: list[str]
    milestone: str | None
    issues: list[IssueRow]
    truncated: bool
    existing_pr_count: int
    comments: list[CommentRow]
    runs: list[RunRow]
    existing_issue: IssueRow


class Envelope(TypedDict, total=False):
    """The JSON a github skill script prints."""

    Success: bool
    Error: str | None
    Data: ScriptData


class HubRow(TypedDict, total=False):
    """One ClickHouse row. Every query selects a subset of these columns."""

    client_status: int | str
    statuses: list[int | str]
    provider: str
    msg_class: str
    sample: str
    errors: int | str
    n: int | str
    sessions: int | str
    anomalous: int | str
    never_sent: int | str
    first: str
    last: str
    ids: list[str]
    models: list[str]
    retries: int | str
    session_id: str
    ua: str
    req: int | str
    t: int | str
    m: float | str


class Decision(TypedDict):
    action: str
    cadence_minutes: int
    reason: str
    token_check: NotRequired[str]


class ScoredRow(TypedDict):
    """One session that a scorer judged. ``pattern`` is ``none`` when the session passed."""

    session_id: str
    scorer: str
    pattern: str
    incident: str
    waste_source: str
    count: int
    session_tokens: int
    first_seen: str
    last_seen: str


class Recurrence(TypedDict):
    """``recurrence.json``: what ``ingest`` needs to count a pattern over many cycles.

    ``restarts`` maps a counted key to the last close time of its issue.
    """

    schema_version: int
    count_start: str
    count_end: str
    restarts: dict[str, str]
    rows: list[ScoredRow]


class PatternReport(TypedDict):
    """What ``recurrence`` prints: both counts of one key and the runs behind them.

    A run is a session, or a workflow run for a red workflow. Both lists are oldest first.
    """

    key: str
    since: str
    until: str
    failed_runs: int
    total_runs: int
    failed_sessions: list[str]
    scored_sessions: list[str]


class PeriodCounts(TypedDict):
    failed_runs: int
    total_runs: int
    failed_sessions: list[str]


class MergeReport(TypedDict):
    """What ``recurrence --merged-at`` prints: one key before and after a merge.

    ``merge_verdict.Verdict`` describes the last four fields.
    """

    key: str
    merged_at: str
    before: PeriodCounts
    after: PeriodCounts
    measurable: bool
    moved: bool | None
    most_failures: int | None
    reason: str


class CycleRecord(TypedDict):
    """One ledger comment: what a cycle read, filed, and decided."""

    cycle_id: str
    window_start: str
    window_end: str
    cadence_minutes: int
    sources: dict[str, str]
    findings_observed: int
    new_filed: list[int]
    duplicates: dict[str, int]
    possible_duplicates: dict[str, list[int]]
    friction_tokens: int
    # None when this host has no transcript of the run, so the scan cost is unmeasured.
    scan_tokens: int | None
    decision: NotRequired[Decision]
    abort_issue: NotRequired[int]
    ledger_issue: NotRequired[int]
    # Absent from the records that an older judge wrote.
    scored: NotRequired[list[ScoredRow]]
    recurred: NotRequired[list[int]]


class FilingPlan(TypedDict):
    """``filing.json``: issue numbers by finding key, ``None`` for a dry run."""

    filed: dict[str, int | None]
    unlabeled: dict[str, int]
    duplicates: dict[str, int]
    possible_duplicates: dict[str, list[int]]
    dry_run: bool
    complete: bool
    settlement_evidence: NotRequired[dict[str, str]]
    # Open counted issues whose body this run replaced, and those it left alone, with why.
    updated: dict[str, int]
    not_updated: dict[str, str]


class SampleRow(TypedDict):
    """One sampled session in ``samples.json``."""

    session_id: str
    thread: str | None
    why_sampled: str
    first_seen: str
    last_seen: str
    session_tokens: int
    condensed: str
    scorer: str
    rubric: str
    model: str


class ScanMeta(TypedDict):
    """The scan window and source states kept beside the findings in ``findings.json``."""

    window_start: str
    window_end: str
    cadence_minutes: int
    ledger_issue: int | None
    sources: dict[str, str]
    sessions_read: int
    verdicts: NotRequired[int]
    scored: NotRequired[list[ScoredRow]]
    violations: NotRequired[list[Violation]]


class CostRecord(TypedDict):
    unit: str
    value: float
    tokens: int | None


class FindingRecord(TypedDict):
    """One finding as ``findings.json`` stores it.

    ``counts`` always holds ``failed_runs`` and ``total_runs``. ``fix_detail`` is
    the text after the fix target in the issue body.
    """

    key: str
    friction_class: str
    title: str
    source: str
    cost: CostRecord
    root_cause: str
    fix_detail: str
    counts: dict[str, float]
    first_seen: str
    last_seen: str
    ids: list[str]
    evidence: NotRequired[list[str]]
    search_terms: list[str]
    score: JsonObject | None


class FindingsFile(ScanMeta):
    """``findings.json``: the scan metadata, the schema version, and the findings."""

    schema_version: int
    findings: list[FindingRecord]


class ScanResult(ScanMeta):
    """What ``scan`` prints: the metadata plus the counts it wrote."""

    findings: int
    samples: int


class IngestResult(TypedDict):
    verdicts: int
    scorer_findings: int
    settlement_findings: int


class Verdict(TypedDict):
    """One scorer verdict. ``validate_verdict`` checks the contract at runtime."""

    session_id: str
    scorer: str
    label: str
    score: float
    reason: str
    waste_source: str
    stage: str
    count: int
    fixable_cause: str
    pattern: str
    incident: str
