"""The ``queue`` subcommand: parse friction issues, classify them, and rank the ready ones."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, NamedTuple, TypedDict, cast

from scripts.factory import loop_github as github
from scripts.factory import violations_ledger
from scripts.factory.loop_config import COST_KEYS, load_blueprint
from scripts.factory.loop_core import (
    EXIT_OK,
    Json,
    JsonObject,
    LoopError,
    load_json_strict,
    schema_errors,
)
from scripts.factory.loop_gate import (
    blocked_by_count,
    failure_rate,
    gate_path,
    label_names,
    verdict_labels,
    without_labels,
)
from scripts.factory.loop_judge import (
    JUDGE_SOURCE,
    is_judge_body,
    parse_judge_body,
)
from scripts.factory.loop_ledger import open_ledger, utc_now
from scripts.factory.loop_outside import outside_cause
from scripts.factory.loop_shipped import ShippedState, is_shipped, shipped_state
from src.claude.skills.friction.scripts import friction_schema as schema

if TYPE_CHECKING:
    import argparse
    from collections.abc import Mapping, Sequence

    from scripts.factory.loop_config import Config, CostRanking, JudgeFormat
    from scripts.factory.loop_core import Issue
    from scripts.github_core.api import RepoInfo

NO_SHIPPED = ShippedState([], [])
STATUSES = (
    "untrusted",
    "shipped",
    "attempted",
    "blocked",
    "unmeasured",
    "needs_format",
    "below_threshold",
    "outside_cause",
    "ready",
)
ROUND_DIGITS = 4
COUNT_KEYS = ("tokens", "retries")
MAX_PROBLEM_TEXT = 40

KEY_RE = re.compile(r"<!--\s*friction-key:\s*(\S+)\s*-->")
_SEP = r"\**\s*:\s*\**\s*"
_COUNT = r"(\d[\d,.]*)(?!\w)"
PROSE_PATTERNS: dict[str, re.Pattern[str]] = {
    "failed_runs": re.compile(rf"failed runs?{_SEP}{_COUNT}", re.IGNORECASE),
    "total_runs": re.compile(rf"\btotal runs?{_SEP}{_COUNT}", re.IGNORECASE),
    "completed_runs": re.compile(rf"\bcompleted runs?{_SEP}{_COUNT}", re.IGNORECASE),
    "tokens": re.compile(rf"\btokens?{_SEP}{_COUNT}", re.IGNORECASE),
    "retries": re.compile(rf"\bretries{_SEP}{_COUNT}", re.IGNORECASE),
    "wall_minutes": re.compile(rf"\bwall(?: time)?(?: minutes)?{_SEP}([\d.]+)", re.IGNORECASE),
    "blocked_hours": re.compile(rf"\bblocked hours{_SEP}([\d.]+)", re.IGNORECASE),
    "friction_class": re.compile(rf"friction class{_SEP}(.+)", re.IGNORECASE),
}

_COST_VALUE: JsonObject = {"type": "number", "minimum": 0, "maximum": schema.MAX_COST_VALUE}
FINDING_SCHEMA: JsonObject = {
    "type": "object",
    "properties": {
        "friction_class": {"type": "string"},
        "metric": {"type": "string"},
        "failed_runs": {"type": "integer", "minimum": 0, "maximum": schema.MAX_COUNT},
        "total_runs": {"type": "integer", "minimum": 0, "maximum": schema.MAX_COUNT},
        "cost": {
            "type": "object",
            "properties": {key: dict(_COST_VALUE) for key in COST_KEYS},
            "additionalProperties": False,
        },
        "evidence": {"type": "array", "items": {"type": "string"}},
        "suspected_root_cause": {"type": "string"},
    },
}


class FindingData(TypedDict, total=False):
    friction_class: str
    metric: str
    failed_runs: int
    total_runs: int
    cost: dict[str, float]
    evidence: list[str]
    suspected_root_cause: str


class ParsedFinding(NamedTuple):
    friction_class: str
    metric: str
    failed_runs: int | None
    cost: dict[str, float]
    evidence: list[str]
    suspected_root_cause: str
    source: str
    problems: list[str]
    total_runs: int | None = None


class Entry(NamedTuple):
    issue: Issue
    finding: ParsedFinding
    cost: float
    status: str
    friction_key: str


def blank_finding(source: str, problems: list[str]) -> ParsedFinding:
    return ParsedFinding("", "", None, {}, [], "", source, problems)


def _finding(source: str, problems: list[str], data: FindingData) -> ParsedFinding:
    if problems:
        return blank_finding(source, problems)
    return ParsedFinding(
        friction_class=data.get("friction_class", ""),
        metric=data.get("metric", ""),
        failed_runs=data.get("failed_runs"),
        cost={key: float(value) for key, value in (data.get("cost") or {}).items()},
        evidence=data.get("evidence") or [],
        suspected_root_cause=data.get("suspected_root_cause", ""),
        source=source,
        problems=[],
        total_runs=data.get("total_runs"),
    )


def _parse_fenced(body: str) -> ParsedFinding | None:
    match = schema.FINDING_FENCE.search(body)
    if match is None:
        return None
    try:
        data = load_json_strict(match[1])
    except ValueError:
        return None
    return _finding("fenced", schema_errors(FINDING_SCHEMA, data), cast("FindingData", data))


def _read_number(key: str, text: str, problems: list[str]) -> float | None:
    try:
        number = float(text.replace(",", ""))
    except ValueError:
        problems.append(f"{key}: {text[:MAX_PROBLEM_TEXT]!r} is not a number")
        return None
    return number


def _read_count(key: str, text: str, problems: list[str]) -> int | None:
    try:
        count = int(text.replace(",", ""))
    except ValueError:
        problems.append(f"{key}: {text[:MAX_PROBLEM_TEXT]!r} is not a whole number")
        return None
    return count


def _read_cost(key: str, text: str, problems: list[str]) -> float | None:
    """Read a prose cost. ``tokens`` and ``retries`` are counts; the others may be decimals.

    Returns:
        The value, or None with a problem appended.
    """
    if key in COUNT_KEYS and _read_count(key, text, problems) is None:
        return None
    return _read_number(key, text, problems)


def _parse_prose(body: str) -> ParsedFinding:
    found = {
        key: match[1].strip() if key == "friction_class" else match[1].strip().rstrip(".,")
        for key, pattern in PROSE_PATTERNS.items()
        if (match := pattern.search(body))
    }
    problems: list[str] = []
    total_key = "total_runs" if "total_runs" in found else "completed_runs"
    runs, total = (
        _read_count(key, found[key], problems) if key in found else None
        for key in ("failed_runs", total_key)
    )
    numbers = {
        key: _read_cost(key, value, problems) for key, value in found.items() if key in COST_KEYS
    }
    data: JsonObject = {
        "friction_class": found.get("friction_class", "").strip("* "),
        "cost": {key: number for key, number in numbers.items() if number is not None},
    }
    counts = {"failed_runs": runs, "total_runs": total}
    data.update({key: value for key, value in counts.items() if value is not None})
    problems.extend(schema_errors(FINDING_SCHEMA, data))
    return _finding("prose" if found else "none", problems, cast("FindingData", data))


def _parse_judge(body: str, judge: JudgeFormat) -> ParsedFinding:
    parsed = parse_judge_body(body, judge)
    problems = [*parsed.problems, *schema_errors(FINDING_SCHEMA, parsed.data)]
    if problems:
        return blank_finding(JUDGE_SOURCE, problems)
    finding = _finding(JUDGE_SOURCE, [], cast("FindingData", parsed.data))
    return finding._replace(problems=parsed.notes)


def _usable(finding: ParsedFinding) -> bool:
    """Say whether a finding has what ``classify_finding`` needs to rank it.

    Returns:
        True when no fatal problem is left and the run count and the cost are present.
    """
    fatal = finding.problems and finding.source != JUDGE_SOURCE
    return not fatal and finding.failed_runs is not None and bool(finding.cost)


def parse_finding(body: str | None, judge: JudgeFormat) -> ParsedFinding:
    """Parse a friction finding.

    A fenced block that validates wins. When it does not validate, a body in the
    judge's format or prose lines that give a usable finding replace it. When neither
    does, the fence's diagnostics stay. Without a fence, the judge format is read, then
    prose lines. The fallback reads only the text outside every ``friction-finding``
    fence, so a number inside a rejected fence never counts.

    Args:
        body: The issue body.
        judge: ``config.judge_format``.

    Returns:
        The finding. A malformed value leaves it blank with the reasons in ``problems``.
        A judge issue keeps notes about unknown cost units in ``problems`` and stays usable.
    """
    text = body or ""
    outside = schema.FINDING_FENCE.sub("", text)
    fallback = _parse_judge(outside, judge) if is_judge_body(outside) else _parse_prose(outside)
    fenced = _parse_fenced(text)
    if fenced is None or not fenced.problems:
        return fenced or fallback
    return fallback if _usable(fallback) else fenced


def compute_cost_agent_minutes(cost: Mapping[str, float], ranking: CostRanking) -> float:
    """Convert the cost parts to agent-minutes.

    Args:
        cost: Any of tokens, wall_minutes, retries, and blocked_hours.
        ranking: The ``config.cost_ranking`` rates.

    Returns:
        tokens / tokens_per_agent_minute + wall + retries * per-retry + blocked * per-hour.
    """
    return (
        cost.get("tokens", 0.0) / ranking["tokens_per_agent_minute"]
        + cost.get("wall_minutes", 0.0)
        + cost.get("retries", 0.0) * ranking["minutes_per_retry"]
        + cost.get("blocked_hours", 0.0) * ranking["minutes_per_blocked_hour"]
    )


def missing_fields(finding: ParsedFinding, judge: JudgeFormat) -> list[str]:
    """Name what a finding lacks for the loop to act on it.

    Args:
        finding: The parsed finding.
        judge: ``config.judge_format``.

    Returns:
        One entry per missing field, then the parse problems. Empty when the finding is
        complete.
    """
    others = [key for key in judge["failed_runs_keys"] if key != "failed_runs"]
    alternatives = f" (or {', '.join(others)})" if others else ""
    lacks_runs = finding.failed_runs is None
    named = [
        *([f"## Evidence: failed_runs{alternatives}"] if lacks_runs else []),
        *([] if finding.cost else ["## Measured cost: a line with a known unit"]),
    ]
    return [*named, *finding.problems] if named else []


def classify_finding(finding: ParsedFinding, config: Config) -> str:
    """Classify a finding of a trusted author, from its parsed fields alone.

    Args:
        finding: The parsed finding.
        config: The blueprint config.

    Returns:
        ``needs_format`` when a field is missing, ``below_threshold`` when no gate path
        holds, else ``ready``.
    """
    if missing_fields(finding, config["judge_format"]):
        return "needs_format"
    path = gate_path(finding.failed_runs, finding.total_runs, config)
    return "ready" if path else "below_threshold"


def issue_status(issue: Issue, finding: ParsedFinding, config: Config) -> str:
    """Pick the status of a trusted, unshipped issue from GitHub state, then its body.

    Order: attempted (label), blocked (open blockers), unmeasured (label or the
    ``- cost: unmeasured`` line of the ``## Measured cost`` section, outside fenced code),
    then the body classification. A finding that is ready there is ``outside_cause`` when
    the reviewed list in the blueprint explains it. No label sets that status.

    Returns:
        The status.
    """
    labels = label_names(issue)
    if config["state_labels"]["attempted"] in labels:
        return "attempted"
    if blocked_by_count(issue) > 0:
        return "blocked"
    cost = schema.sections(issue.get("body") or "").get(schema.COST_SECTION, schema.NO_SECTION)
    if config["state_labels"]["unmeasured"] in labels or schema.is_unmeasured(cost):
        return "unmeasured"
    status = classify_finding(finding, config)
    if status == "ready" and outside_cause(friction_key(issue.get("body")), finding, config):
        return "outside_cause"
    return status


def friction_key(body: str | None) -> str:
    """Read the judge's ``<!-- friction-key: ... -->`` marker.

    Returns:
        The key, or an empty string when the body has none.
    """
    match = KEY_RE.search(body or "")
    return match[1] if match else ""


def _entry(issue: Issue, config: Config, shipped: ShippedState) -> Entry:
    if not github.is_trusted(issue):
        return Entry(issue, blank_finding("none", []), 0.0, "untrusted", "")
    key = friction_key(issue.get("body"))
    finding = parse_finding(issue.get("body"), config["judge_format"])
    cost = compute_cost_agent_minutes(finding.cost, config["cost_ranking"])
    matched = is_shipped(shipped, issue.get("number", -1), key, issue.get("created_at", ""))
    status = "shipped" if matched else issue_status(issue, finding, config)
    return Entry(issue, finding, cost, status, key)


def _item(entry: Entry, config: Config) -> JsonObject:
    issue, finding = entry.issue, entry.finding
    head: JsonObject = {
        "issue": issue.get("number"),
        "title": issue.get("title", ""),
        "url": issue.get("html_url", ""),
        "created_at": issue.get("created_at", ""),
        "status": entry.status,
        "friction_key": entry.friction_key,
    }
    if entry.status == "untrusted":
        return {**head, "author_association": issue.get("author_association")}
    state: JsonObject = {}
    if entry.status == "needs_format":
        state["missing_fields"] = cast("Json", missing_fields(finding, config["judge_format"]))
    if entry.status == "outside_cause":
        state["outside_cause"] = cast("Json", outside_cause(entry.friction_key, finding, config))
    return {
        **head,
        **state,
        "friction_class": finding.friction_class,
        "metric": finding.metric,
        "failed_runs": finding.failed_runs,
        "total_runs": finding.total_runs,
        "failure_rate": failure_rate(finding.failed_runs, finding.total_runs),
        "gate_path": gate_path(finding.failed_runs, finding.total_runs, config),
        "cost": dict(finding.cost),
        "cost_agent_minutes": round(entry.cost, ROUND_DIGITS),
        "evidence": list(finding.evidence),
        "suspected_root_cause": finding.suspected_root_cause,
        "parsed_from": finding.source,
        "problems": list(finding.problems),
    }


def _rank_key(entry: Entry) -> tuple[float, int, str]:
    return (-entry.cost, -(entry.finding.failed_runs or 0), entry.issue.get("created_at", ""))


def _group(entries: Sequence[Entry], status: str) -> list[Entry]:
    members = [entry for entry in entries if entry.status == status]
    return sorted(members, key=_rank_key) if status == "ready" else members


def build_queue(
    issues: Sequence[Issue], config: Config, shipped: ShippedState = NO_SHIPPED
) -> JsonObject:
    """Build the queue from plain data. A malformed issue is listed as needs_format, never raised.

    The queue reads no issue comments. State comes from a label (``config.state_labels``)
    or an issue dependency, so a comment never decides a status. ``fetch_queue`` leaves out
    the labels that a bot set.

    Args:
        issues: REST issues, with their labels and ``issue_dependencies_summary``. Pull
            requests are skipped.
        config: The blueprint config.
        shipped: The fixes that already merged, from the ledger.

    Returns:
        The label, the counts, and one list per status. Precedence: untrusted, shipped,
        attempted (label), blocked (open blocker), unmeasured, needs_format,
        below_threshold, outside_cause, ready. ``ready`` is ranked by cost, then failed
        runs, then oldest first. ``untrusted`` and ``shipped`` issues are counted and never ranked.
    """
    entries = [_entry(issue, config, shipped) for issue in issues if "pull_request" not in issue]
    groups: dict[str, Json] = {
        status: [_item(entry, config) for entry in _group(entries, status)] for status in STATUSES
    }
    counts: JsonObject = {status: len(cast("list[Json]", groups[status])) for status in STATUSES}
    counts["total"] = len(entries)
    return {"label": config["issue_label"], "counts": counts, **groups}


class QueueRead(NamedTuple):
    """The queue and what it was built from. ``bot_labels`` has the ignored labels by issue."""

    repo: RepoInfo
    issues: list[Issue]
    queue: JsonObject
    bot_labels: dict[int, set[str]]


def _bot_verdicts(repo: RepoInfo, issues: Sequence[Issue], config: Config) -> dict[int, set[str]]:
    # One events read for each issue that carries such a label.
    found: dict[int, set[str]] = {}
    for issue in issues:
        verdicts = label_names(issue) & verdict_labels(config)
        if verdicts and "pull_request" not in issue and github.is_trusted(issue):
            number = issue["number"]
            found[number] = verdicts & github.bot_set_labels(repo.owner, repo.repo, number)
    return {number: labels for number, labels in found.items() if labels}


def fetch_queue(config: Config) -> QueueRead:
    """Read the open friction issues and the ledger, and build the queue.

    Returns:
        The repository, the raw issues (with labels), the queue, and the labels that the
        queue ignored because a bot set them.

    Raises:
        LoopError: The factory violations ledger cannot be used.
    """
    try:
        violations = violations_ledger.read_entries()
    except violations_ledger.LedgerError as exc:
        raise LoopError(exc.code, str(exc)) from exc
    repo = github.current_repo()
    issues = github.fetch_issues(repo.owner, repo.repo, config["issue_label"], "open")
    ledger = open_ledger(config, utc_now())
    bot_labels = _bot_verdicts(repo, issues, config)
    seen = [without_labels(i, bot_labels.get(i.get("number", -1), set())) for i in issues]
    queue = build_queue(seen, config, shipped_state(ledger.read.records))
    queue["violations"] = cast("Json", violations)
    return QueueRead(repo, issues, queue, bot_labels)


def cmd_queue(args: argparse.Namespace) -> tuple[int, JsonObject]:
    config = load_blueprint(args.blueprint)["config"]
    return EXIT_OK, fetch_queue(config).queue
