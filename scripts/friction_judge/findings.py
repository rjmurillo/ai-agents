"""The friction finding: one recurring cost with its evidence and suspected cause."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from typing import TYPE_CHECKING, NamedTuple, NotRequired, TypedDict, Unpack

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.schema import (
        FindingRecord,
        FindingsFile,
        JsonObject,
        ScanMeta,
    )

FRICTION_CLASSES = ("agent-prior-run", "agent-tool", "agent-requirements", "model-provider")
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9:._-]{2,119}$")
KEY_MARKER_RE = re.compile(r"<!-- friction-key: ([a-z0-9][a-z0-9:._-]{2,119}) -->")


def key_marker(key: str) -> str:
    """The ``friction-key`` marker line an issue body carries for ``key``.

    Returns:
        The HTML comment that ``KEY_MARKER_RE`` reads back.
    """
    return f"<!-- friction-key: {key} -->"


MAX_IDS = 20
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
    """A measured cost. ``tokens`` is the token-denominated part, when measured."""

    unit: str
    value: float
    tokens: int | None = None


def _identity_problem(key: str, friction_class: str) -> str:
    if not KEY_RE.match(key):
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
    counts: dict[str, float]
    first_seen: str
    last_seen: str
    ids: NotRequired[list[str]]
    search_terms: NotRequired[list[str]]
    score: NotRequired[JsonObject | None]


class Finding:
    """One friction finding. ``key`` is the dedupe key across cycles.

    The constructor checks the key and the class, removes user home
    directories from the free text, and dedupes and caps the ids.
    """

    __slots__ = (
        "cost",
        "counts",
        "first_seen",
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
        self.key = fields["key"]
        self.friction_class = fields["friction_class"]
        self.title = scrub_home(fields["title"])
        self.source = fields["source"]
        self.cost = fields["cost"]
        self.root_cause = scrub_home(fields["root_cause"])
        self.counts = fields["counts"]
        self.first_seen = fields["first_seen"]
        self.last_seen = fields["last_seen"]
        ids = fields.get("ids") or []
        self.ids = list(dict.fromkeys(scrub_home(i) for i in ids))[:MAX_IDS]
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
            "counts": dict(self.counts),
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "ids": list(self.ids),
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
            counts=data["counts"],
            first_seen=data["first_seen"],
            last_seen=data["last_seen"],
            ids=data["ids"],
            search_terms=data["search_terms"],
            score=data["score"],
        )


def write_findings(path: Path, findings: list[Finding], extra: ScanMeta | None = None) -> None:
    payload = {"schema_version": 1, **(extra or {}), "findings": [f.to_dict() for f in findings]}
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_findings(path: Path) -> tuple[list[Finding], FindingsFile]:
    payload: FindingsFile = json.loads(path.read_text(encoding="utf-8"))
    findings = [Finding.from_dict(item) for item in payload.get("findings") or []]
    return findings, payload


def issue_title(finding: Finding) -> str:
    return scrub_home(f"friction({finding.friction_class}): {finding.title}")[:240]


def _count_line(name: str, value: float, finding: Finding) -> str:
    number = int(value) if float(value).is_integer() else round(value, 3)
    return f"- {name}: {number} ({finding.first_seen} to {finding.last_seen})"


def issue_body(finding: Finding, window: tuple[str, str]) -> str:
    """Render the issue body. Every count line carries its ISO time span.

    Returns:
        The Markdown body, with home directories scrubbed.
    """
    cost = finding.cost
    value = int(cost.value) if float(cost.value).is_integer() else round(cost.value, 3)
    lines = [
        key_marker(finding.key),
        f"Friction class: `{finding.friction_class}`. Source: `{finding.source}`.",
        f"Scan window: {window[0]} to {window[1]}.",
        "",
        "## Measured cost",
        "",
        f"- {value} {cost.unit} ({finding.first_seen} to {finding.last_seen})",
    ]
    if cost.tokens is not None:
        lines.append(f"- {cost.tokens} tokens ({finding.first_seen} to {finding.last_seen})")
    lines += ["", "## Evidence", ""]
    lines += [_count_line(name, val, finding) for name, val in sorted(finding.counts.items())]
    if finding.ids:
        lines.append("- Record ids: " + ", ".join(f"`{i}`" for i in finding.ids))
    if finding.score:
        lines += ["", "## Scorer verdict", ""]
        lines += [f"- {k}: {v}" for k, v in finding.score.items()]
    lines += [
        "",
        "## Suspected root cause",
        "",
        finding.root_cause,
        "",
        "Filed by the friction judge (`scripts/friction_judge`). The judge dedupes on the",
        "`friction-key` marker above. Close this issue when the cause is fixed; a later",
        "cycle files a new issue if the friction comes back.",
    ]
    return scrub_home("\n".join(lines)) + "\n"
