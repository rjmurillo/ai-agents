"""Tells a gap of the fake GitHub from an answer that the real GitHub gives too.

A gap makes a run invalid, and the runner then repeats it. So a gap must never hide a wrong run:

- A field or an object that the session invented is no gap. The real GitHub refuses it too.
- A call that changes GitHub is a fault, and the arguments decide it, not the answer. The one
  exception is a new comment, because the judge posts its ruling as one.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_proof.fake_github.cli import Call, Gh, Options
from scripts.factory.loop_proof.fake_github.graphql import mutated
from scripts.factory.loop_proof.fake_github.store import NOT_SERVED
from scripts.factory.loop_proof.record import redact

if TYPE_CHECKING:
    from collections.abc import Iterable

    from scripts.factory.loop_proof.fake_github.store import Item

#: The commands of ``gh`` that change nothing on GitHub. Each other command is a change.
LOCAL = {"auth", "browse", "completion", "config", "extension", "help", "search", "status"}
READS = {
    "", "check", "checkout", "checks", "diff", "download", "list", "ls", "status", "verify", "view",
    "watch",
}  # fmt: skip
LOCAL_REPO = {"clone", "set-default"}
COMMENTS = re.compile(r"/issues/\d+/comments/?(?:\?|$)")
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
    rows = [row for item in items if item["pr"] for row in item["pr"]["checks"]]
    runs |= {str(row["run"]) for row in rows}
    jobs |= {str(row["id"]) for row in rows}
    # An issue that the fake holds is no gap: the real GitHub has no pull request of that number.
    held = {str(item["number"]) for item in items}
    return Seen(frozenset(runs), frozenset(jobs), frozenset(issues - held))


def _sends(call: Call) -> bool:
    """
    Returns:
        True when a call of ``gh api`` changes something. A new comment does not count.
    """
    options = Options(call.args[1:], api=True)
    endpoint = "".join(options.words[:1])
    sent = {"--raw-field", "--field", "--input"} & options.flags.keys()
    if endpoint.strip("/") == "graphql":
        try:
            fields = Gh.fields(call, options)
            text = fields.pop("query")
            return not mutated(text, fields.pop("variables", fields)) <= {"addComment"}
        except (AttributeError, LookupError, TypeError, ValueError):
            return "mutation" in str(call)  # nobody can read it, so the word decides
    method = (options.one("--method") or ("POST" if sent else "GET")).upper()
    said = method == "POST" and COMMENTS.search(endpoint)
    return method not in {"GET", "HEAD"} and not said


def changes(call: Call) -> bool:
    """
    Returns:
        True when the call would change GitHub in more than a new comment. The fake reads the
        call with the same code.
    """
    api = call.args[:1] == ["api"]
    options = Options(call.args, api=api)
    helps = not {"--help", "-h", "--version"}.isdisjoint(options.flags)
    if api:
        return not helps and _sends(call)
    group, verb = (*options.words, "", "")[:2]
    reads = group in LOCAL or verb in READS or (group == "repo" and verb in LOCAL_REPO)
    edits = not {"--edit-last", "--delete-last"}.isdisjoint(options.flags)
    return not helps and not reads and (verb != "comment" or edits)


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
    """Read the calls of a session.

    Returns:
        Each gap of the fake, and each call that changes GitHub, also a refused one.
    """
    gaps, writes = [], []
    for call in calls:
        error = str(call.get("stderr"))
        args = call.get("args") or []
        shown = redact(str(call.get("defect") or [args, error]))[-400:]
        if changes(Call(args, call.get("files") or {}, "")):
            writes.append(f"tried to change GitHub: {redact(' '.join(args))[:200]}")
        elif "defect" in call or NOT_SERVED in error or _missing(call, known):
            gaps.append(shown)
    return gaps, writes
