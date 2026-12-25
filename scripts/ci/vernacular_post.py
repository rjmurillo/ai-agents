#!/usr/bin/env python3
"""Post the vernacular gate's findings as review suggestions.

Issue #8342. The ``Vernacular Suggestions`` workflow runs this file from the default
branch, with a write token, after a ``Vernacular Gate`` run of a pull request fails.

That run executed pull request code, so this script takes nothing from it but the event.
It finds the pull request through the GitHub API, fetches the head commit as git objects,
and scans it again with the default branch's own rules. It never checks the commit out.
A pull request that changes the scanner or the word list can therefore get comments that
differ from its own gate run.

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
import sys
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict, cast
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.ci.vernacular_gate import (
    BYPASS_LABEL,
    Finding,
    PullRequest,
    Report,
    Repository,
    User,
    is_bypassed,
    scan_diff,
)
from scripts.ci.vernacular_rules import (
    EXIT_AUTH,
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    ROOT,
    VernacularError,
    load_banned_words,
)
from scripts.github_core.api import (
    GhAuthStatus,
    classify_gh_failure_text,
    gh_api_paginated,
    sanitize_failure_detail,
)
from scripts.invoke_batch_pr_review import run_gh
from scripts.maintenance.prune_branch_config import GitError, run_git

BOT = "github-actions[bot]"
# GitHub rejects very large reviews, and a reader stops well before this many.
MAX_COMMENTS = 30

_MARKER = re.compile(r"<!-- vernacular-gate:([0-9a-f]{16}) -->")
_DENIED = re.compile(r"HTTP 40[13]\b")


class HeadRepository(Repository):
    """The repository that the pull request branch lives in."""

    owner: User


class WorkflowRun(TypedDict):
    """The part of a ``workflow_run`` event that the poster reads."""

    head_branch: str
    head_sha: str
    head_repository: HeadRepository


class ReviewComment(TypedDict):
    """One line comment of a pull request review."""

    path: str
    line: int
    side: str
    body: str


class PostedComment(TypedDict):
    """A review comment that is already on the pull request."""

    user: User | None
    body: str | None


def find_pull_request(run: WorkflowRun, repository: str) -> PullRequest | None:
    """Find the one open pull request whose head is still the commit *run* checked.

    Returns:
        The pull request, or None when no single one matches.
    """
    source = run["head_repository"]
    head = quote(f"{source['owner']['login']}:{run['head_branch']}", safe="")
    pulls = cast(
        "list[PullRequest]", gh_api_paginated(f"repos/{repository}/pulls?state=open&head={head}")
    )
    matches = [
        pull
        for pull in pulls
        if pull["head"]["sha"] == run["head_sha"]
        and pull["head"]["repo"] is not None
        and pull["head"]["repo"]["full_name"] == source["full_name"]
    ]
    return matches[0] if len(matches) == 1 else None


def scan_pull_request(root: Path, pull: PullRequest, head: str) -> list[Finding]:
    """Fetch the commit *head* as data and scan it with the trusted rules.

    Args:
        root: The default-branch checkout.
        pull: The pull request to fetch.
        head: The commit the gate checked.

    Returns:
        The findings on the lines the pull request changed.

    Raises:
        VernacularError: Exit 3 when the fetch fails, or 2 when git cannot diff.
    """
    ref = f"refs/pull/{int(pull['number'])}/head"
    try:
        fetched = run_git(root, "fetch", "--quiet", "--no-tags", "origin", ref)
    except GitError as exc:
        raise VernacularError(EXIT_EXTERNAL, f"could not fetch {ref}: {exc}") from exc
    if fetched.returncode:
        detail = sanitize_failure_detail(fetched.stderr.strip())
        raise VernacularError(EXIT_EXTERNAL, f"could not fetch {ref}: {detail}")
    report = Report()
    scan_diff(root, f"origin/{pull['base']['ref']}", head, load_banned_words(), report)
    return report.findings


def _code(text: str) -> str:
    # A code span that *text* cannot close.
    return f"`{' '.join(text.replace('`', ' ').split())[:120]}`"


def build_comment(path: str, line: int, items: list[Finding]) -> ReviewComment:
    """Build one review comment for every finding on one line.

    Returns:
        The comment, with a suggestion block when a replacement exists.
    """
    kinds = sorted({item.tell.kind for item in items})
    digest = hashlib.sha256("\0".join([path, items[0].text, *kinds]).encode()).hexdigest()[:16]
    body = [f"- {_code(item.tell.match)}: {item.tell.note}" for item in items]
    fixed = next((item.suggestion for item in items if item.suggestion is not None), None)
    if fixed is not None:
        longest = max((len(run) for run in re.findall(r"`+", fixed)), default=0)
        fence = "`" * max(3, longest + 1)
        body += ["", f"{fence}suggestion", fixed, fence]
    body += ["", f"<!-- vernacular-gate:{digest} -->"]
    return {"path": path, "line": line, "side": "RIGHT", "body": "\n".join(body)}


def _place(item: Finding) -> tuple[str, int]:
    return item.path, item.tell.anchor


def new_comments(findings: list[Finding], posted: set[str]) -> list[ReviewComment]:
    """Build a comment for each line with a finding that has no marker yet.

    Returns:
        The comments, by path and line.
    """
    comments = [
        build_comment(path, line, list(items))
        for (path, line), items in groupby(sorted(findings, key=_place), key=_place)
    ]
    return [c for c in comments if not posted & set(_MARKER.findall(c["body"]))]


def posted_markers(repository: str, number: int) -> set[str]:
    """Read the markers of the comments this poster left on the pull request.

    Returns:
        The markers. A marker in another author's comment does not count.
    """
    endpoint = f"repos/{repository}/pulls/{number}/comments"
    earlier = cast("list[PostedComment]", gh_api_paginated(endpoint))
    return {
        marker
        for comment in earlier
        if comment["user"] is not None and comment["user"]["login"] == BOT
        for marker in _MARKER.findall(comment["body"] or "")
    }


def _refusal_code(text: str) -> int:
    if classify_gh_failure_text(text) is not GhAuthStatus.INVALID_CREDENTIALS:
        return EXIT_EXTERNAL
    return EXIT_AUTH if _DENIED.search(text) else EXIT_LOGIC


def post_review(repository: str, number: int, commit: str, comments: list[ReviewComment]) -> None:
    """Post one review that holds *comments*.

    Args:
        repository: The ``owner/name`` of the base repository.
        number: The pull request number.
        commit: The commit the comments are about.
        comments: The line comments.

    Raises:
        VernacularError: Exit 1, 3, or 4 when GitHub does not accept the review.
    """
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
    with TemporaryDirectory() as folder:
        payload = Path(folder) / "review.json"
        payload.write_text(json.dumps(review), encoding="utf-8")
        result = run_gh("api", endpoint, "-X", "POST", "--input", str(payload))
    if result.returncode:
        text = result.stderr.strip() or result.stdout.strip()
        message = f"GitHub refused the review: {sanitize_failure_detail(text)}"
        raise VernacularError(_refusal_code(text), message)


def load_run(event: Path) -> WorkflowRun:
    """Read the finished gate run from a GitHub event file.

    Returns:
        The ``workflow_run`` object.

    Raises:
        VernacularError: Exit 2 when the file holds no usable run.
    """
    try:
        run: WorkflowRun = json.loads(event.read_text(encoding="utf-8"))["workflow_run"]
        run["head_sha"], run["head_branch"], run["head_repository"]["owner"]["login"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        message = f"{event} is not a workflow_run event: {exc!r}"
        raise VernacularError(EXIT_CONFIG, message) from exc
    return run


def post_new(event: Path, repository: str, root: Path) -> str:
    """Post a comment for each finding that has none yet.

    Args:
        event: The ``workflow_run`` event file.
        repository: The ``owner/name`` of the base repository.
        root: The default-branch checkout.

    Returns:
        A one-line result.
    """
    run = load_run(event)
    pull = find_pull_request(run, repository)
    if pull is None:
        return "No single open pull request is still at the checked commit; nothing to post."
    if is_bypassed(pull):
        return f"The {BYPASS_LABEL} label is on the pull request; nothing to post."
    findings = scan_pull_request(root, pull, run["head_sha"])
    comments = new_comments(findings, posted_markers(repository, pull["number"]))
    if comments:
        post_review(repository, pull["number"], run["head_sha"], comments[:MAX_COMMENTS])
    return (
        f"Pull request {pull['number']}: {len(findings)} finding(s) in the diff, "
        f"{min(len(comments), MAX_COMMENTS)} new comment(s) posted, "
        f"{max(0, len(comments) - MAX_COMMENTS)} over the limit."
    )


def main(argv: list[str] | None = None) -> int:
    """Run the poster.

    Returns:
        The process exit code.
    """
    parser = argparse.ArgumentParser(description="Post vernacular findings as suggestions")
    parser.add_argument("--event", type=Path, required=True, help="workflow_run event file")
    parser.add_argument("--repository", required=True, help="owner/name")
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        print(post_new(args.event, args.repository, args.repo_root))
    except VernacularError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return exc.code
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
