"""Match a friction finding with the reviewed list of causes outside this repository.

``config.outside_causes`` in the blueprint holds the list. A loop pull request cannot change
it, because ``protected_paths`` covers the blueprint. A match needs the friction key and each
evidence field that the entry names, as the friction judge wrote them. When a field is
missing or differs, there is no match, and the loop works the finding.
"""

from __future__ import annotations

import re
from fnmatch import fnmatchcase
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_judge import JUDGE_SOURCE

if TYPE_CHECKING:
    from scripts.factory.loop_config import Config, OutsideCause
    from scripts.factory.loop_queue import ParsedFinding

# The first sentences of ``## Suspected root cause``, from ``friction_judge/hub.py`` and
# ``friction_judge/transcripts.py``.
_HUB_RE = re.compile(
    r"The hub answered \d+ \(upstream status (?P<status>[\d, ]+)\)\. "
    r"(?P<unsent>\d{1,9}) of (?P<failed>\d{1,9}) requests never reached a provider "
    r"\(attempts = 0\)\. "
    r"Requested models: .*?\. Representative error: `(?P<error>.*)`"
)
_TOOL_RE = re.compile(r"The normalized failure `(?P<error>.*)` recurs in \d+ sessions ")


class _Evidence(NamedTuple):
    error: str
    upstream_status: str | None = None
    never_sent: str | None = None


def _read(text: str) -> _Evidence | None:
    if tool := _TOOL_RE.match(text):
        return _Evidence(tool["error"])
    hub = _HUB_RE.fullmatch(text)
    if hub is None:
        return None
    unsent, failed = int(hub["unsent"]), int(hub["failed"])
    shares = {0: "none", failed: "all"} if failed else {}
    return _Evidence(hub["error"], hub["status"], shares.get(unsent))


def _fits(entry: OutsideCause, key: str, seen: _Evidence) -> bool:
    return (
        fnmatchcase(key, entry["key"])
        and entry["error"] in seen.error
        and entry.get("upstream_status") == seen.upstream_status
        and entry.get("never_sent") == seen.never_sent
    )


def outside_cause(key: str, finding: ParsedFinding, config: Config) -> OutsideCause | None:
    """Find the list entry that explains a finding.

    Args:
        key: The friction key of the issue.
        finding: The parsed finding. Only one in the judge's format can match.
        config: The blueprint config.

    Returns:
        The first entry that fits, or None.
    """
    seen = _read(finding.suspected_root_cause) if finding.source == JUDGE_SOURCE else None
    if seen is None:
        return None
    return next((e for e in config.get("outside_causes", []) if _fits(e, key, seen)), None)
