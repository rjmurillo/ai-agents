#!/usr/bin/env python3
"""Say which model the scheduled live re-run takes next (issue #8325).

The scheduled agent holds model and GitHub logins, and anybody can comment on a
public issue. This command therefore reads the watch issues for the agent and
prints only issue numbers, model ids, states, comment ids, and times, never issue
or comment text. It counts a marker only in a comment of an owner, member, or
collaborator.

Usage: uv run --frozen python scripts/eval/model_watch_queue.py

States:
    open       no trusted comment starts with the re-run marker
    claimed    an earlier run claimed the model and posted no result
    attempted  a trusted comment holds a result; to allow one more, delete each marked comment

Exit codes (AGENTS.md):
    0 - the queue is on stdout as JSON; `next` is null when there is no work
    2 - wrong arguments
    3 - GitHub failed, so the state is unknown
    4 - gh is not signed in
"""

from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from operator import itemgetter
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

from model_watch_issues import ISSUE_LABEL, ISSUE_TITLE_PREFIX

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from scripts.factory.loop_core import JsonObject

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

# Like model_watch_run: the `scripts` package is out of reach until the line above.
loop_github = importlib.import_module("scripts.factory.loop_github")

RERUN_MARKER = "<!-- model-watch-live-rerun -->"
PRECHECK_MARKER = "<!-- model-watch-live-precheck -->"
CLAIM_TEXT = "is in progress"
WATCH_AUTHOR = "github-actions[bot]"
#: Safe in a shell word and a path, and short enough for a job name with its prefix.
MODEL_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,45}", re.ASCII)


class Author(TypedDict):
    """The account that filed an issue."""

    login: str


class LabeledIssue(TypedDict, total=False):
    """A GitHub REST issue, reduced to the fields the queue reads."""

    number: int
    title: str
    created_at: str
    user: Author | None
    pull_request: JsonObject


class WatchComment(TypedDict, total=False):
    """The loop's `Comment`, with the time that orders the failed checks."""

    id: int
    body: str | None
    author_association: str | None
    updated_at: str


class QueueItem(TypedDict):
    """One watched model, without any text from its issue."""

    issue: int
    model: str
    state: str
    comment_id: int | None
    precheck_comment_id: int | None
    precheck_at: str | None


class Queue(TypedDict):
    """What the scheduled session reads."""

    next: QueueItem | None
    items: list[QueueItem]
    dropped: list[int]


def watched_model(issue: LabeledIssue) -> str | None:
    """Read the model id of an issue that the daily workflow filed.

    Returns:
        The model id, or None when the author, the title, or the id does not fit.
    """
    title = str(issue.get("title", ""))
    model = title.removeprefix(ISSUE_TITLE_PREFIX)
    user = issue.get("user")
    author = user["login"] if user else None
    fits = author == WATCH_AUTHOR and "pull_request" not in issue and model != title
    return model if fits and MODEL_RE.fullmatch(model) else None


def marked(comments: Sequence[WatchComment], marker: str) -> list[WatchComment]:
    """Pick the trusted comments that start with `marker`.

    Returns:
        The comments in the order GitHub gave them.
    """
    return [
        c
        for c in comments
        if loop_github.is_trusted(c) and str(c.get("body") or "").startswith(marker)
    ]


def is_claim(comment: WatchComment) -> bool:
    """Say whether the first paragraph after the marker is the claim, not a result.

    Returns:
        True for a claim that no result replaced.
    """
    text = str(comment["body"]).removeprefix(RERUN_MARKER).strip()
    first = re.split(r"\n\s*\n", text, maxsplit=1)[0]
    return CLAIM_TEXT in " ".join(first.split())


def describe(issue: LabeledIssue, model: str, comments: Sequence[WatchComment]) -> QueueItem:
    """Reduce one issue and its comments to a state without text.

    Returns:
        The issue number, model, state, and the comment ids a later step updates.
    """
    attempts = marked(comments, RERUN_MARKER)
    results = [c for c in attempts if not is_claim(c)]
    prechecks = marked(comments, PRECHECK_MARKER)
    deciding = results or attempts
    state = "attempted" if results else "claimed" if attempts else "open"
    return {
        "issue": issue["number"],
        "model": model,
        "state": state,
        "comment_id": deciding[0]["id"] if deciding else None,
        "precheck_comment_id": prechecks[0]["id"] if prechecks else None,
        "precheck_at": max((c.get("updated_at", "") for c in prechecks), default=None),
    }


def build_queue(
    issues: Sequence[LabeledIssue], read_comments: Callable[[int], Sequence[WatchComment]]
) -> Queue:
    """List the watched models, oldest issue first, and pick the next one.

    A claimed model goes first. Then comes the oldest open one without a failed check, then
    the one whose check failed longest ago, so an unavailable model cannot block the others.
    An open issue is no work when another issue of its model has a claim or a result.

    Returns:
        `next` (None without work), `items`, and `dropped`, the numbers of labeled issues
        that are not watch issues.
    """
    items, dropped = [], []
    for issue in sorted(issues, key=itemgetter("created_at", "number")):
        model = watched_model(issue)
        if model is None:
            dropped.append(issue["number"])
        else:
            items.append(describe(issue, model, read_comments(issue["number"])))
    taken = {item["model"] for item in items if item["state"] != "open"}
    fresh = [item for item in items if item["model"] not in taken]
    work = [item for item in items if item["state"] == "claimed"]
    work += sorted(fresh, key=lambda item: item["precheck_at"] or "")
    return {"next": work[0] if work else None, "items": items, "dropped": dropped}


def main(argv: Sequence[str] | None = None) -> int:
    """Print the queue as JSON.

    Returns:
        0. A GitHub failure exits 3 or 4 from the shared client.
    """
    parser = argparse.ArgumentParser(description="Print the next model for the live re-run.")
    parser.parse_args(argv)
    repo = loop_github.current_repo()
    issues = loop_github.fetch_issues(repo.owner, repo.repo, ISSUE_LABEL, "open")
    queue = build_queue(
        issues, lambda number: loop_github.fetch_comments(repo.owner, repo.repo, number)
    )
    print(json.dumps(queue, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
