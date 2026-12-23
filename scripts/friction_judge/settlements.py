"""Turn a judge's verified T3 settlement reviews into filing candidates."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from hashlib import sha256
from typing import TYPE_CHECKING, NotRequired, TypedDict, cast

from jsonschema import Draft202012Validator, ValidationError

from scripts.failure_classifier import redact_text
from scripts.friction_judge.findings import (
    MAX_IDS,
    Cost,
    Finding,
    one_line,
    scrub_home,
    write_findings,
)
from scripts.friction_judge.fix_target import SETTLEMENT_PREFIX

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.schema import FilingPlan, ScanMeta

SOURCE = "t3:settlement-review"
REVIEWS_FILE = "settlement-reviews.json"
_OVERFLOW_RECEIPT = "Corroborating receipt: `"
_THREAD_REF = r"t3-thread://v2/[a-f0-9-]+/[A-Za-z0-9:._%~/-]+"
_GITHUB_REF = r"https://github\.com/[\w./#-]+"
_TIMESTAMP = {"type": "string", "pattern": r"T.*(?:Z|[+-]\d{2}:\d{2})\Z"}
_FAILURE_FIELDS = {
    "thread": {"type": "string", "pattern": rf"^{_THREAD_REF}\Z"},
    "receipt": {"type": "string", "pattern": rf"^(?:{_THREAD_REF}|{_GITHUB_REF})\Z"},
    "attempted_at": _TIMESTAMP,
    "outstanding_items": {
        "type": "array",
        "minItems": 1,
        "items": {"type": "string", "pattern": r"\S"},
    },
    "rework_cycles": {"type": "integer", "minimum": 1, "maximum": 2**53 - 1},
}
_SCHEMA = Draft202012Validator(
    {
        "type": "array",
        "items": {
            "type": "object",
            "required": ["outcome"],
            "properties": {"outcome": {"enum": ["failed", "passed", "held", "unverified"]}},
            "if": {"properties": {"outcome": {"const": "failed"}}},
            "then": {
                "required": list(_FAILURE_FIELDS),
                "properties": {
                    **_FAILURE_FIELDS,
                    "reviewed_at": _TIMESTAMP,
                    "verified_at": _TIMESTAMP,
                },
            },
        },
    }
)


class ReviewError(ValueError):
    """The settlement review input cannot be used."""

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(f"settlement review input: {detail}")


class FailedReview(TypedDict):
    """A sidecar record that passed the failure schema."""

    thread: str
    receipt: str
    attempted_at: str
    reviewed_at: NotRequired[str]
    verified_at: NotRequired[str]
    outstanding_items: list[str]
    rework_cycles: int


def _timestamp(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value).astimezone(UTC)
    except (ValueError, OverflowError) as exc:
        message = "invalid timestamp"
        raise ReviewError(message) from exc


def _stamp(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


def _finding(review: FailedReview, attempt: datetime, reviewed: datetime) -> Finding:
    stamp = _stamp(attempt)
    event = sha256(f"{review['thread']}\n{stamp}".encode()).hexdigest()[:24]
    return Finding(
        key=f"{SETTLEMENT_PREFIX}{event}",
        friction_class="agent-requirements",
        title=f"settlement failed maintainer review ({event})",
        source=SOURCE,
        cost=Cost("iteration_cycles_events", review["rework_cycles"]),
        root_cause="Settlement was attempted before the required disposition was verified.",
        fix_detail="settlement review in .project-toolkit/factory/protocol.md",
        counts={"failed_runs": 1, "total_runs": 1},
        first_seen=stamp,
        last_seen=_stamp(reviewed),
        ids=[review["thread"], review["receipt"]],
        evidence=[
            f"Outstanding item: {scrub_home(one_line(redact_text(item)))}"
            for item in review["outstanding_items"]
        ],
    )


def _failed_reviews(path: Path) -> list[tuple[int, FailedReview]]:
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    try:
        _SCHEMA.validate(rows)
    except ValidationError as exc:
        message = f"violates {exc.validator} at {exc.json_path}"
        raise ReviewError(message) from exc
    return [
        (index, cast("FailedReview", row))
        for index, row in enumerate(rows)
        if row["outcome"] == "failed"
    ]


def _in_window(review: FailedReview, reviewed: datetime, window: tuple[datetime, datetime]) -> bool:
    start, end = window
    if "verified_at" not in review:
        return start <= reviewed < end
    verified = _timestamp(review["verified_at"])
    if not reviewed <= verified <= datetime.now(UTC):
        message = "verification time must be between the receipt time and now"
        raise ReviewError(message)
    # The cycle receipt carries verified failures until filing, across scan windows.
    return True


def _merge_receipt(previous: Finding, current: Finding) -> None:
    if previous.cost != current.cost:
        message = f"conflicting measured costs for attempt {current.key}"
        raise ReviewError(message)
    previous.last_seen = max(previous.last_seen, current.last_seen, key=_timestamp)
    references = list(dict.fromkeys([*previous.ids, *current.ids]))
    previous.ids = references[:MAX_IDS]
    overflow = [f"{_OVERFLOW_RECEIPT}{ref}`" for ref in references[MAX_IDS:]]
    previous.evidence = list(dict.fromkeys([*previous.evidence, *current.evidence, *overflow]))


def _findings(path: Path, meta: ScanMeta) -> list[Finding]:
    window = (_timestamp(meta["window_start"]), _timestamp(meta["window_end"]))
    findings: dict[str, Finding] = {}
    for index, review in _failed_reviews(path):
        try:
            finding = _review_finding(review, window)
            if finding:
                _merge_receipt(findings.setdefault(finding.key, finding), finding)
        except ReviewError as exc:
            message = f"row {index}: {exc.detail}"
            raise ReviewError(message) from exc
    return list(findings.values())


def _review_finding(review: FailedReview, window: tuple[datetime, datetime]) -> Finding | None:
    attempt = _timestamp(review["attempted_at"])
    reviewed = _timestamp(review.get("reviewed_at", review["attempted_at"]))
    if reviewed < attempt:
        message = "receipt predates its attempt"
        raise ReviewError(message)
    return _finding(review, attempt, reviewed) if _in_window(review, reviewed, window) else None


def write_ingested(run_dir: Path, findings: list[Finding], meta: ScanMeta) -> int:
    """Write the ingest output.

    Returns:
        The number of settlement findings written.
    """
    reviewed = _findings(run_dir / REVIEWS_FILE, meta)
    write_findings(run_dir / "findings.json", findings + reviewed, meta)
    return len(reviewed)


def _evidence_parts(finding: Finding) -> tuple[set[str], set[str]]:
    references = set(finding.ids)
    items: set[str] = set()
    for item in finding.evidence:
        if item.startswith(_OVERFLOW_RECEIPT):
            references.add(item.removeprefix(_OVERFLOW_RECEIPT).removesuffix("`"))
        else:
            items.add(item)
    return references, items


def evidence_fingerprint(finding: Finding) -> str:
    """Bind a filing outcome to the evidence and cost supplied for that attempt.

    Returns:
        A digest of the receipt links, outstanding items, and measured cost.
    """
    references, items = _evidence_parts(finding)
    data = (sorted(references), sorted(items), finding.cost)
    return sha256(json.dumps(data).encode()).hexdigest()


def has_filed_evidence(finding: Finding, body: str) -> bool:
    """Check the issue's evidence and measured cost before accepting a filing retry.

    Returns:
        Whether the issue records the current links, items, and rework count.
    """
    body = body.replace("\r\n", "\n")
    _, _, evidence = body.partition("\n## Evidence\n")
    evidence = evidence.split("\n## ", 1)[0]
    _, _, cost = body.partition("\n## Measured cost\n")
    cost = cost.split("\n## ", 1)[0]
    prefix = f"- {int(finding.cost.value)} {finding.cost.unit} ("
    references, items = _evidence_parts(finding)
    return (
        all(f"`{scrub_home(ref)}`" in evidence for ref in references)
        and {f"- {scrub_home(one_line(item))}" for item in items} <= set(evidence.splitlines())
        and any(line.startswith(prefix) for line in cost.splitlines())
    )


def require_filed(findings: list[Finding], plan: FilingPlan, *, dry_run: bool) -> None:
    """Check for a filing outcome before recording a real cycle.

    Raises:
        ReviewError: A settlement finding is missing from the filing plan.
    """
    if dry_run:
        return
    acknowledged = {key for key, number in plan["filed"].items() if number} | plan[
        "duplicates"
    ].keys()
    missing = {f.key for f in findings if f.source == SOURCE} - acknowledged
    if missing:
        message = f"settlement findings have no filing outcome: {', '.join(sorted(missing))}"
        raise ReviewError(message)
    recorded = plan.get("settlement_evidence") or {}
    changed = [
        f.key
        for f in findings
        if f.source == SOURCE and recorded.get(f.key) != evidence_fingerprint(f)
    ]
    if changed:
        message = f"settlement evidence changed after filing for {', '.join(changed)}. Rerun file."
        raise ReviewError(message)
