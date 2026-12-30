"""The friction finding: one recurring cost with its evidence and suspected cause."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from functools import cache
from typing import TYPE_CHECKING, NamedTuple, NotRequired, TypedDict, Unpack

from scripts.eval.actionability_validate import is_int
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT
from scripts.friction_judge.fix_target import fix_target

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from scripts.friction_judge.schema import (
        FindingRecord,
        FindingsFile,
        JsonObject,
        ScanMeta,
    )

FRICTION_CLASSES = ("agent-prior-run", "agent-tool", "agent-requirements", "model-provider")
_KEY_PATTERN = r"[a-z0-9][a-z0-9:/._-]{2,119}"
KEY_RE = re.compile(_KEY_PATTERN)
KEY_MARKER_RE = re.compile(rf"<!-- friction-key: ({_KEY_PATTERN}) -->")
# A scorer pattern counts over many cycles. An incident slug holds no colon, so a
# per-incident key never matches.
PATTERN_KEY_RE = re.compile(r"scorer:([a-z0-9-]+):pattern:([a-z0-9-]+)")
TOOL_FAILURE_PREFIX = "transcripts:tool-failure:"
RED_WORKFLOW_PREFIX = "actions:red:"
SOURCE_KEY_RE = re.compile(rf"{TOOL_FAILURE_PREFIX}[0-9a-f]{{12}}|{RED_WORKFLOW_PREFIX}[a-z0-9-]+")


def is_pattern_key(key: str) -> bool:
    return PATTERN_KEY_RE.fullmatch(key) is not None


def is_source_key(key: str) -> bool:
    """Whether the judge can recount ``key`` from the transcripts or the Actions history.

    Returns:
        True for a tool failure and for a red workflow.
    """
    return SOURCE_KEY_RE.fullmatch(key) is not None


def is_counted_key(key: str) -> bool:
    """Whether the judge keeps the count of an open issue with ``key`` up to date.

    Returns:
        True for a scorer pattern, a tool failure, and a red workflow.
    """
    return is_pattern_key(key) or is_source_key(key)


def key_marker(key: str) -> str:
    """The ``friction-key`` marker line an issue body carries for ``key``.

    Returns:
        The HTML comment that ``KEY_MARKER_RE`` reads back.
    """
    return f"<!-- friction-key: {key} -->"


MAX_IDS = 20
FINDINGS_VERSION = 3
SUPPORTED_FINDINGS_VERSIONS = (2, FINDINGS_VERSION)
SCORER_SOURCE = "scorer:"
RUN_COUNTS = ("failed_runs", "total_runs")
_SLUG_RE = re.compile(r"[^a-z0-9]+")
# A user home directory names the person who ran the agent. Issues are public.
_HOME_RE = re.compile(
    r"(?:/home|/Users)/[^/\s\"'`]+"
    # A Windows user folder name can hold spaces: C:\Users\Jane Doe\src.
    r"|[A-Za-z]:[\\/]+Users[\\/]+[^\\/\"'`\r\n]+"
    # A Claude project folder name encodes the path with dashes: -home-jane-doe-src-...
    # The user name and the path share the dash, so the whole folder name goes.
    r"|-(?:home|Users)-[A-Za-z0-9_.-]+",
    re.IGNORECASE,
)


def scrub_home(text: str) -> str:
    """Replace each user home directory in ``text`` with ``~``.

    Returns:
        ``text`` with every home directory replaced.
    """
    return _HOME_RE.sub("~", text)


def slug(text: str, limit: int = 48) -> str:
    """Lower-case ``text`` and join its alphanumeric runs with hyphens.

    Returns:
        The slug cut to ``limit`` characters, or ``unknown`` when nothing is left.
    """
    value = _SLUG_RE.sub("-", text.lower()).strip("-")
    return value[:limit].rstrip("-") or "unknown"


class Cost(NamedTuple):
    """A measured cost.

    ``tokens`` is the token-denominated part, when measured. The abort rule compares it
    with the scan cost, so a ``session_tokens`` upper bound leaves it unset.
    """

    unit: str
    value: float
    tokens: int | None = None


class FindingCountsError(ValueError):
    """A finding has no usable run rate: a total is missing, zero, or below the failures."""

    def __init__(self, key: str, problem: str) -> None:
        super().__init__(f"finding {key}: {problem}")
        self.key = key


class CostUnitError(ValueError):
    """A finding's cost has a unit that the factory loop cannot count."""

    def __init__(self, key: str, unit: str) -> None:
        super().__init__(
            f"finding {key}: the factory loop does not know cost unit {unit!r}; "
            f"known units are judge_format.cost_units in {DEFAULT_BLUEPRINT.name}. "
            "If an older judge wrote findings.json, run scan again in a new run directory"
        )
        self.key = key


class FindingsVersionError(RuntimeError):
    """``findings.json`` was written by a different version of the judge."""

    def __init__(self, path: Path, found: int | None) -> None:
        super().__init__(
            f"{path} has schema version {found}, this judge reads {FINDINGS_VERSION}; "
            "run scan again in a new run directory"
        )
        self.found = found


@cache
def loop_cost_units() -> frozenset[str]:
    """Read the units the factory loop counts, from its blueprint.

    Returns:
        The keys of ``config.judge_format.cost_units``.
    """
    judge_format = load_blueprint(DEFAULT_BLUEPRINT)["config"]["judge_format"]
    return frozenset(judge_format["cost_units"])


def _require_loop_unit(key: str, cost: Cost) -> None:
    if cost.unit not in loop_cost_units():
        raise CostUnitError(key, cost.unit)


def _counts_problem(key: str, counts: dict[str, float]) -> str:
    values = [counts.get(name) for name in RUN_COUNTS]
    # type() is int, not isinstance: bool subclasses int, and True would render as 1/1 measured.
    if not all(is_int(v) for v in values):
        return f"{' and '.join(RUN_COUNTS)} must be whole numbers, got {values}"
    failed, total = counts["failed_runs"], counts["total_runs"]
    if failed == total == 0 and is_pattern_key(key):
        # An open pattern issue stays honest when every scored session left the window.
        return ""
    if total <= 0:
        return f"total_runs is {total}: a run rate needs a total above 0, and none is known"
    if failed < 0 or failed > total:
        return f"failed_runs {failed} is outside 0 to total_runs {total}"
    return ""


def _identity_problem(key: str, friction_class: str) -> str:
    if KEY_RE.fullmatch(key) is None:
        return f"invalid finding key: {key!r}"
    if friction_class not in FRICTION_CLASSES:
        return f"invalid friction class: {friction_class!r}"
    return ""


class FindingFields(TypedDict):
    """The keyword arguments of ``Finding``."""

    key: str
    friction_class: str
    title: str
    source: str
    cost: Cost
    root_cause: str
    fix_detail: str
    counts: dict[str, float]
    first_seen: str
    last_seen: str
    ids: NotRequired[list[str]]
    evidence: NotRequired[Sequence[str]]
    search_terms: NotRequired[list[str]]
    score: NotRequired[JsonObject | None]


class Finding:
    """One friction finding. ``key`` is the dedupe key across cycles.

    The constructor checks the key and the class, refuses counts without a
    usable run rate (``failed_runs`` and ``total_runs``), removes user home
    directories from the free text, and dedupes the ids. It caps them, except for a
    scorer pattern, whose issue shows each counted session.
    ``fix_detail`` is the one-line detail after the fix target in the body.

    Raises:
        ValueError: The key or the class is not valid.
        FindingCountsError: ``counts`` lacks a usable ``failed_runs`` and ``total_runs``.
        CostUnitError: The factory loop does not know the unit of ``cost``.
    """

    __slots__ = (
        "cost",
        "counts",
        "evidence",
        "first_seen",
        "fix_detail",
        "friction_class",
        "ids",
        "key",
        "last_seen",
        "root_cause",
        "score",
        "search_terms",
        "source",
        "title",
    )

    def __init__(self, **fields: Unpack[FindingFields]) -> None:
        problem = _identity_problem(fields["key"], fields["friction_class"])
        if problem:
            raise ValueError(problem)
        count_problem = _counts_problem(fields["key"], fields["counts"])
        if count_problem:
            raise FindingCountsError(fields["key"], count_problem)
        _require_loop_unit(fields["key"], fields["cost"])
        self.key = fields["key"]
        self.friction_class = fields["friction_class"]
        self.title = scrub_home(fields["title"])
        self.source = fields["source"]
        self.cost = fields["cost"]
        self.root_cause = scrub_home(fields["root_cause"])
        self.fix_detail = scrub_home(" ".join(fields["fix_detail"].split()))
        self.counts = fields["counts"]
        self.first_seen = fields["first_seen"]
        self.last_seen = fields["last_seen"]
        ids = fields.get("ids") or []
        # A pattern's count adds up many cycles, so the body names every session behind it.
        cap = None if is_pattern_key(self.key) else MAX_IDS
        self.ids = list(dict.fromkeys(scrub_home(i) for i in ids))[:cap]
        self.evidence = [one_line(scrub_home(line)) for line in fields.get("evidence", ())]
        terms = fields.get("search_terms") or []
        self.search_terms = [scrub_home(t) for t in terms]
        self.score = fields.get("score")

    def __repr__(self) -> str:
        return f"Finding(key={self.key!r}, cost={self.cost!r})"

    def to_dict(self) -> FindingRecord:
        """Encode for ``findings.json``. The cost is a JSON object, not a list.

        Returns:
            The finding as a record that ``from_dict`` reads back.
        """
        return {
            "key": self.key,
            "friction_class": self.friction_class,
            "title": self.title,
            "source": self.source,
            "cost": {
                "unit": self.cost.unit,
                "value": self.cost.value,
                "tokens": self.cost.tokens,
            },
            "root_cause": self.root_cause,
            "fix_detail": self.fix_detail,
            "counts": dict(self.counts),
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "ids": list(self.ids),
            "evidence": list(self.evidence),
            "search_terms": list(self.search_terms),
            "score": deepcopy(self.score),
        }

    @classmethod
    def from_dict(cls, data: FindingRecord) -> Finding:
        """Decode a record written by ``to_dict``.

        Returns:
            The finding, with its home directories scrubbed again.
        """
        return cls(
            key=data["key"],
            friction_class=data["friction_class"],
            title=data["title"],
            source=data["source"],
            cost=Cost(**data["cost"]),
            root_cause=data["root_cause"],
            fix_detail=data["fix_detail"],
            counts=data["counts"],
            first_seen=data["first_seen"],
            last_seen=data["last_seen"],
            ids=data["ids"],
            evidence=data.get("evidence", ()),
            search_terms=data["search_terms"],
            score=data["score"],
        )


def write_findings(path: Path, findings: list[Finding], extra: ScanMeta | None = None) -> None:
    payload = {
        **(extra or {}),
        "schema_version": FINDINGS_VERSION,
        "findings": [f.to_dict() for f in findings],
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_findings(path: Path) -> tuple[list[Finding], FindingsFile]:
    """Read a ``findings.json`` that ``write_findings`` wrote.

    Returns:
        The findings and the whole payload.

    Raises:
        FindingsVersionError: The file has another schema version. Run ``scan`` again.
    """
    payload: FindingsFile = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") not in SUPPORTED_FINDINGS_VERSIONS:
        raise FindingsVersionError(path, payload.get("schema_version"))
    findings = [Finding.from_dict(item) for item in payload.get("findings") or []]
    return findings, payload


def issue_title(finding: Finding) -> str:
    return scrub_home(f"friction({finding.friction_class}): {finding.title}")[:240]


def _number(value: float) -> int | float:
    return int(value) if float(value).is_integer() else round(value, 3)


def _count_line(name: str, value: float, finding: Finding) -> str:
    return f"- {name}: {_number(value)} ({finding.first_seen} to {finding.last_seen})"


def _measured(value: float, unit: str, finding: Finding) -> str:
    return f"- {_number(value)} {unit} (measured, {finding.first_seen} to {finding.last_seen})"


def failure_percent(failed: int, total: int) -> int:
    """Round ``100 * failed / total`` half up, in integers.

    Returns:
        The whole-number percent. A float would round 12.5 down to 12.
    """
    return (200 * failed + total) // (2 * total)


def _cost_lines(finding: Finding) -> list[str]:
    cost = finding.cost
    if not finding.counts["total_runs"]:
        return [
            "- cost: unmeasured",
            "- Reason: the judge scored no session in the count window",
            "- Closing measurement: a later cycle that scores a session writes the counts here",
        ]
    lines = [_measured(cost.value, cost.unit, finding)]
    if cost.tokens is not None:
        lines.append(_measured(cost.tokens, "tokens", finding))
    return lines


def _run_rate_lines(finding: Finding) -> list[str]:
    failed, total = int(finding.counts["failed_runs"]), int(finding.counts["total_runs"])
    if not total:
        return [f"- {name}: unmeasured" for name in (*RUN_COUNTS, "failure_rate")]
    percent = failure_percent(failed, total)
    return [
        f"- failed_runs: {failed}",
        f"- total_runs: {total}",
        f"- failure_rate: {failed}/{total} ({percent}%)",
    ]


def _quote(text: str) -> list[str]:
    # Model-written text is quoted, so no line of it starts like a schema line. The
    # validator reads a line that starts with "Blocked by #N" as a recorded blocker.
    return [f"> {line}".rstrip() for line in text.splitlines() or [""]]


def _root_cause_lines(finding: Finding) -> list[str]:
    if finding.source.startswith(SCORER_SOURCE):
        return _quote(finding.root_cause)
    return [finding.root_cause]


def _verdict_lines(score: JsonObject) -> list[str]:
    # One line per field: a newline inside a model's reason would start a bare line.
    return [f"- {key}: {' '.join(str(value).split())}" for key, value in score.items()]


def _defang(line: str) -> str:
    # Free text can hold an HTML comment opener (a hub error page). The body carries
    # no HTML comment but the identity marker, so the opener becomes visible text.
    return line.replace("<!--", "&lt;!--")


def one_line(text: str) -> str:
    """Collapse free text to one line with no HTML comment opener.

    Returns:
        The text on a single line, safe to place inside a schema v1 body line.
    """
    return _defang(" ".join(text.split()))


def _fix_detail(finding: Finding) -> str:
    # The validator refuses an empty detail after the fix target, and one such body
    # stops every filing in the cycle. A scorer stage can be blank, so fall back to
    # the finding's source and title.
    if finding.fix_detail.strip():
        # One line: a second line that reads "<target>: ..." would name a second fix target.
        return " ".join(finding.fix_detail.split())
    return " ".join(f"{finding.source}: {finding.title}".split()).rstrip(":").strip() or "unknown"


def issue_body(
    finding: Finding, window: tuple[str, str], *, violation_id: str | None = None
) -> str:
    """Render the issue body to friction schema v1 (the ``friction`` skill).

    The cost lines say ``measured`` with the finding's time span. The run rate
    leads the evidence. The fix target follows the root cause. A scorer
    finding's root cause is a Markdown blockquote: it is a model's text.

    Returns:
        The Markdown body, with home directories scrubbed and HTML comment
        openers in free text made visible. The identity marker stays a comment.
    """
    lines = [
        f"Friction class: `{finding.friction_class}`. Source: `{finding.source}`.",
        f"Scan window: {window[0]} to {window[1]}.",
        "",
        "## Measured cost",
        "",
        *_cost_lines(finding),
        "",
        "## Evidence",
        "",
        *_run_rate_lines(finding),
    ]
    others = sorted((n, v) for n, v in finding.counts.items() if n not in RUN_COUNTS)
    lines += [_count_line(name, val, finding) for name, val in others]
    if finding.ids:
        lines.append("- Record ids: " + ", ".join(f"`{i}`" for i in finding.ids))
    else:
        # Schema v1 needs one traceable reference. With no record id, the dedupe key is the
        # handle that finds this finding again.
        lines.append(f"- Finding key: `{finding.key}`")
    if isinstance(violation_id, str) and re.fullmatch(r"V[0-9]{3}", violation_id):
        lines.append(f"- Related factory violation `{violation_id}`.")
    lines += [f"- {item}" for item in finding.evidence]
    if finding.score:
        lines += ["", "## Scorer verdict", ""]
        lines += _verdict_lines(finding.score)
    lines += [
        "",
        "## Suspected root cause",
        "",
        *_root_cause_lines(finding),
        "",
        "Filed by the friction judge (`scripts/friction_judge`). The judge dedupes on the",
        "`friction-key` marker above. Close this issue when the cause is fixed; a later",
        "cycle files a new issue if the friction comes back.",
        "",
        "## Fix target",
        "",
        f"{fix_target(finding.key, finding.friction_class)}: {_fix_detail(finding)}",
    ]
    text = "\n".join([key_marker(finding.key), *(_defang(line) for line in lines)])
    return scrub_home(text) + "\n"
