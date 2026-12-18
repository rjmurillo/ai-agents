"""The friction finding: one recurring cost with its evidence and suspected cause."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

FRICTION_CLASSES = ("agent-prior-run", "agent-tool", "agent-requirements", "model-provider")
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9:._-]{2,119}$")
KEY_MARKER_RE = re.compile(r"<!-- friction-key: ([a-z0-9][a-z0-9:._-]{2,119}) -->")
MAX_IDS = 20
_SLUG_RE = re.compile(r"[^a-z0-9]+")
# A user home directory names the person who ran the agent. Issues are public.
_HOME_RE = re.compile(
    r"(?:/home|/Users)/[^/\s\"'`]+"
    r"|[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s\"'`]+"
    # A Claude project folder name encodes the path with dashes: -home-<user>-src-...
    r"|-(?:home|Users)-[A-Za-z0-9_.]+(?=-)",
    re.I,
)


def scrub_home(text: str) -> str:
    """Replace each user home directory in ``text`` with ``~``."""
    return _HOME_RE.sub("~", text)


def slug(text: str, limit: int = 48) -> str:
    """Lower-case ``text`` and join its alphanumeric runs with hyphens."""
    value = _SLUG_RE.sub("-", text.lower()).strip("-")
    return value[:limit].rstrip("-") or "unknown"


@dataclass(frozen=True)
class Cost:
    """A measured cost. ``tokens`` is the token-denominated part, when measured."""

    unit: str
    value: float
    tokens: int | None = None


@dataclass
class Finding:
    """One friction finding. ``key`` is the dedupe key across cycles."""

    key: str
    friction_class: str
    title: str
    source: str
    cost: Cost
    root_cause: str
    counts: dict[str, float]
    first_seen: str
    last_seen: str
    ids: list[str] = field(default_factory=list)
    search_terms: list[str] = field(default_factory=list)
    score: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if not KEY_RE.match(self.key):
            raise ValueError(f"invalid finding key: {self.key!r}")
        if self.friction_class not in FRICTION_CLASSES:
            raise ValueError(f"invalid friction class: {self.friction_class!r}")
        self.ids = list(dict.fromkeys(scrub_home(i) for i in self.ids))[:MAX_IDS]
        self.title = scrub_home(self.title)
        self.root_cause = scrub_home(self.root_cause)
        self.search_terms = [scrub_home(t) for t in self.search_terms]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Finding:
        values = dict(data)
        values["cost"] = Cost(**values["cost"])
        return cls(**values)


def write_findings(
    path: Path, findings: list[Finding], extra: dict[str, Any] | None = None
) -> None:
    payload: dict[str, Any] = {"schema_version": 1, **(extra or {})}
    payload["findings"] = [f.to_dict() for f in findings]
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_findings(path: Path) -> tuple[list[Finding], dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    findings = [Finding.from_dict(item) for item in payload.get("findings", [])]
    return findings, payload


def issue_title(finding: Finding) -> str:
    return scrub_home(f"friction({finding.friction_class}): {finding.title}")[:240]


def _count_line(name: str, value: float, finding: Finding) -> str:
    number = int(value) if float(value).is_integer() else round(value, 3)
    return f"- {name}: {number} ({finding.first_seen} to {finding.last_seen})"


def issue_body(finding: Finding, window: tuple[str, str]) -> str:
    """Render the issue body. Every count line carries its ISO time span."""
    cost = finding.cost
    value = int(cost.value) if float(cost.value).is_integer() else round(cost.value, 3)
    lines = [
        f"<!-- friction-key: {finding.key} -->",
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
