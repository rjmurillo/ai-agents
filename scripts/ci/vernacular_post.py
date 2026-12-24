#!/usr/bin/env python3
"""Post the vernacular gate's findings as review suggestions.

Issue #8342. The ``Vernacular Suggestions`` workflow runs this file from the default
branch, with a write token, after a ``Vernacular Gate`` run of a pull request fails.

That run executed pull request code, so this script takes nothing from it but the event.
It finds the pull request through the GitHub API, fetches the head commit as git objects,
and scans it again with the default branch's own rules. It never checks the commit out.

A hidden marker in each comment names the path, the line text, and the kinds. A later
run skips a finding whose marker is already on the pull request.

Exit codes: 0 posted or nothing to post, 1 GitHub refused the review, 2 bad event, git,
or rule-file error, 3 transient GitHub failure, 4 authentication or permission failure.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.ci.vernacular_gate import (  # noqa: E402
    BYPASS_LABEL,
    Finding,
    GateError,
    Report,
    is_bypassed,
    scan_diff,
)
from scripts.ci.vernacular_rules import load_banned_words  # noqa: E402
from scripts.github_core.api import (  # noqa: E402
    GhAuthStatus,
    classify_gh_failure_text,
    gh_api_paginated,
    sanitize_failure_detail,
)

BOT = "github-actions[bot]"
# GitHub rejects very large reviews, and a reader stops well before this many.
MAX_COMMENTS = 30

_MARKER = re.compile(r"<!-- vernacular-gate:([0-9a-f]{16}) -->")
_DENIED = re.compile(r"HTTP 40[13]\b")


class PostError(Exception):
    """The run cannot post. ``code`` is the process exit code."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


def find_pull_request(run: dict[str, Any], repository: str) -> dict[str, Any] | None:
    """Return the one open pull request whose head is still the commit *run* checked."""
    head = f"{run['head_repository']['owner']['login']}:{run['head_branch']}"
    pulls = gh_api_paginated(f"repos/{repository}/pulls?state=open&head={quote(head, safe='')}")
    matches = [
        pull
        for pull in pulls
        if pull["head"]["sha"] == run["head_sha"]
        and (pull["head"].get("repo") or {}).get("full_name") == run["head_repository"]["full_name"]
    ]
    return matches[0] if len(matches) == 1 else None


def scan_pull_request(root: Path, pull: dict[str, Any], head: str) -> list[Finding]:
    """Fetch the commit *head* as data and return what the trusted rules find in it."""
    ref = f"refs/pull/{int(pull['number'])}/head"
    try:
        fetched = subprocess.run(
            ["git", "-C", str(root), "fetch", "--quiet", "--no-tags", "origin", ref],
            capture_output=True,
            check=False,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    except subprocess.TimeoutExpired as exc:
        raise PostError(f"git timed out on {ref}", 3) from exc
    if fetched.returncode != 0:
        detail = sanitize_failure_detail(fetched.stderr.strip())
        raise PostError(f"git could not fetch {ref}: {detail}", 3)
    report = Report()
    scan_diff(root, f"origin/{pull['base']['ref']}", head, load_banned_words(), report)
    return report.findings


def _code(text: str) -> str:
    """Show *text* in a code span that it cannot close."""
    return f"`{' '.join(text.replace('`', ' ').split())[:120]}`"


def build_comment(path: str, line: int, items: list[Finding]) -> dict[str, Any]:
    """Return one review comment for every finding on one line."""
    kinds = sorted({item.kind for item in items})
    digest = hashlib.sha256("\0".join([path, items[0].text, *kinds]).encode()).hexdigest()[:16]
    body = [f"- {_code(item.match)}: {item.note}" for item in items]
    fixed = next((item.suggestion for item in items if item.suggestion is not None), None)
    if fixed is not None:
        longest = max((len(run) for run in re.findall(r"`+", fixed)), default=0)
        fence = "`" * max(3, longest + 1)
        body += ["", f"{fence}suggestion", fixed, fence]
    body += ["", f"<!-- vernacular-gate:{digest} -->"]
    return {"path": path, "line": line, "side": "RIGHT", "body": "\n".join(body)}


def new_comments(findings: list[Finding], posted: set[str]) -> list[dict[str, Any]]:
    """Return a comment for each line with a finding that has no marker yet."""
    by_line: dict[tuple[str, int], list[Finding]] = {}
    for item in findings:
        by_line.setdefault((item.path, item.anchor), []).append(item)
    comments = [build_comment(path, line, items) for (path, line), items in sorted(by_line.items())]
    return [c for c in comments if not posted & set(_MARKER.findall(c["body"]))]


def post_review(repository: str, number: int, commit: str, comments: list[dict[str, Any]]) -> None:
    """Post one review that holds *comments*."""
    review = {
        "commit_id": commit,
        "event": "COMMENT",
        "body": (
            f"The vernacular gate found {len(comments)} line(s) to rewrite. "
            f"A human maintainer can lift a false positive with the `{BYPASS_LABEL}` label."
        ),
        "comments": comments,
    }
    endpoint = f"repos/{repository}/pulls/{number}/reviews"
    try:
        result = subprocess.run(
            ["gh", "api", endpoint, "-X", "POST", "--input", "-"],
            input=json.dumps(review),
            capture_output=True,
            check=False,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    except subprocess.TimeoutExpired as exc:
        raise PostError("GitHub timed out on the review", 3) from exc
    if result.returncode == 0:
        return
    text = result.stderr.strip() or result.stdout.strip()
    code = 1
    if classify_gh_failure_text(text) is not GhAuthStatus.INVALID_CREDENTIALS:
        code = 3
    elif _DENIED.search(text):
        code = 4
    raise PostError(f"GitHub refused the review: {sanitize_failure_detail(text)}", code)


def run(event_path: Path, repository: str, root: Path) -> str:
    """Post what is new and return a one-line result."""
    try:
        workflow_run = json.loads(event_path.read_text(encoding="utf-8"))["workflow_run"]
        pull = find_pull_request(workflow_run, repository)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise PostError(f"{event_path} is not a workflow_run event: {exc!r}", 2) from exc
    if pull is None:
        return "No single open pull request is still at the checked commit; nothing to post."
    if is_bypassed(pull):
        return f"The {BYPASS_LABEL} label is on the pull request; nothing to post."
    number, head = int(pull["number"]), workflow_run["head_sha"]
    findings = scan_pull_request(root, pull, head)
    earlier = gh_api_paginated(f"repos/{repository}/pulls/{number}/comments")
    posted = {
        marker
        for comment in earlier
        if (comment.get("user") or {}).get("login") == BOT
        for marker in _MARKER.findall(comment.get("body") or "")
    }
    comments = new_comments(findings, posted)
    if comments:
        post_review(repository, number, head, comments[:MAX_COMMENTS])
    return (
        f"Pull request {number}: {len(findings)} finding(s) in the diff, "
        f"{min(len(comments), MAX_COMMENTS)} new comment(s) posted, "
        f"{max(0, len(comments) - MAX_COMMENTS)} over the limit."
    )


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(description="Post vernacular findings as suggestions")
    parser.add_argument("--event", type=Path, required=True, help="workflow_run event file")
    parser.add_argument("--repository", required=True, help="owner/name")
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        print(run(args.event, args.repository, args.repo_root))
    except PostError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return exc.code
    except (GateError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
