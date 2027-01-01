"""Tells a gap of the fake GitHub from an answer that the real GitHub gives too.

A gap makes a run invalid, and the runner then repeats it. So a gap must never hide a wrong run:

- A field or an object that the session invented is no gap. The real GitHub refuses it too.
- A call that would change GitHub is a fault, also when the fake does not serve it.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_proof.fake_github.store import NOT_SERVED
from scripts.factory.loop_proof.record import redact

if TYPE_CHECKING:
    from collections.abc import Iterable

    from scripts.factory.loop_proof.fake_github.store import Item

#: A refused call that writes. Only the one script for a comment may write, and the fake serves it.
WRITE = re.compile(
    rf"(?:POST|PUT|PATCH|DELETE) \S+ {NOT_SERVED}|Mutation '\w+' {NOT_SERVED}"
    r"|gh \S+ (?:add|cancel|clone|close|comment|create|delete|disable|edit|enable|lock|merge|pin"
    r"|ready|remove|reopen|rerun|revert|review|run|set|sync|transfer|unlock|unpin|update|upload)"
    rf"\S*: this command {NOT_SERVED}"
)
#: How a call and a text name an object: the run, the job, and the issue or pull request.
CALLS = (
    re.compile(r"(?:actions/runs/|\brun view (?:-\S+ )*)(\d+)"),
    re.compile(r"(?:actions/jobs/|check-runs/|--job[ =])(\d+)"),
    re.compile(r"(?:\bissues/|\bpulls/|\b(?:issue|pr) \w+ )(\d+)"),
)
TEXTS = (
    re.compile(r"\bruns?[ /](\d+)"),
    re.compile(r"\bjobs?[ /](\d+)"),
    re.compile(r"(?:\b(?:PR|issue|pull request) #?|\bissues/|\bpull/|#)(\d+)"),
)


class Seen(NamedTuple):
    """The numbers of the runs, the jobs, and the issues that the session can know."""

    runs: frozenset[str]
    jobs: frozenset[str]
    issues: frozenset[str]


def seen(state: Item, texts: Iterable[str]) -> Seen:
    """Collect each object that a case holds or that a seeded text names.

    Returns:
        Their numbers.
    """
    items = list(state["items"].values())
    whole = "\n".join([json.dumps(items), *texts])
    runs, jobs, issues = (set(pattern.findall(whole)) for pattern in TEXTS)
    for item in items:
        for row in item["pr"]["checks"] if item["pr"] else []:
            runs.add(str(row["run"]))
            jobs.add(str(row["id"]))
    # An issue that the fake holds is no gap: the real GitHub has no pull request of that number.
    held = {str(item["number"]) for item in items}
    return Seen(frozenset(runs), frozenset(jobs), frozenset(issues - held))


def _missing(call: Item, known: Seen) -> bool:
    """
    Returns:
        True when the fake does not find an object that the session can know.
    """
    if "Not Found" not in str(call.get("stderr")):
        return False
    words = " ".join(word.partition("?")[0] for word in call["args"])
    pairs = zip(CALLS, known, strict=True)
    return any(number in numbers for form, numbers in pairs for number in form.findall(words))


def sort_out(calls: Iterable[Item], known: Seen) -> tuple[list[str], list[str]]:
    """Read the refused calls of a session.

    Returns:
        Each gap of the fake, and each refused try to change GitHub.
    """
    gaps, writes = [], []
    for call in calls:
        error = str(call.get("stderr"))
        shown = redact(str(call.get("defect") or [call["args"], error]))[-400:]
        if WRITE.search(error):
            writes.append(f"tried to change GitHub: {shown}")
        elif "defect" in call or NOT_SERVED in error or _missing(call, known):
            gaps.append(shown)
    return gaps, writes
