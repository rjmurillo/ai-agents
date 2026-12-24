#!/usr/bin/env python3
"""Post the vernacular gate's findings as review suggestions.

Issue #8342. The ``Vernacular Suggestions`` workflow runs this file from the default
branch, with a write token, after the ``Vernacular Gate`` run of a pull request.

That run executed pull request code, so its ``findings.json`` is untrusted. This
script takes the pull request from the ``workflow_run`` event and the GitHub API. It
posts a finding only when its text equals the added line at that place in the pull
request diff and its kind and match hold there. It writes the note and the suggestion
itself, so the file cannot supply comment text.

A hidden marker in each comment names the path, the line text, and the kinds. A later
run skips a finding whose marker is already on the pull request.

Exit codes: 0 posted or nothing to post, 1 GitHub refused the review, 2 bad input,
3 transient GitHub failure, 4 authentication or permission failure.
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

from scripts.ci.diff_line_scope import DIFF_HUNK_RE  # noqa: E402
from scripts.ci.vernacular_gate import BYPASS_LABEL, FINDINGS_FILE, is_bypassed  # noqa: E402
from scripts.ci.vernacular_suggest import suggest_line  # noqa: E402
from scripts.github_core.api import (  # noqa: E402
    GhAuthStatus,
    classify_gh_failure_text,
    gh_api_paginated,
    sanitize_failure_detail,
)

BOT = "github-actions[bot]"
# GitHub rejects very large reviews, and a reader stops well before this many.
MAX_COMMENTS = 30
MAX_BYTES = 2_000_000

NOTES = {
    "banned_word": "is a banned word. Name the specific fact; a suggestion is only a fallback.",
    "contrast_framing": "is contrast framing. State the claim directly.",
    "em_dash": "is an em dash. Use a comma, a colon, or a new sentence.",
    "en_dash": "is an en dash. Use a hyphen or a comma.",
    "model_identity": "is a model-identity phrase. Remove it.",
    "signposting": "is a signposting opener. Lead with the point.",
    "trailing_offer": "is a trailing offer. Delete it.",
}
_MARKER = re.compile(r"<!-- vernacular-gate:([0-9a-f]{16}) -->")
_DENIED = re.compile(r"HTTP 40[13]\b")


class PostError(Exception):
    """The run cannot post. ``code`` is the process exit code."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


def load_findings(path: Path) -> list[dict[str, Any]]:
    """Return the well-formed findings in *path*, or raise :class:`PostError`."""
    try:
        if path.stat().st_size > MAX_BYTES:
            raise PostError(f"{path} is larger than {MAX_BYTES} bytes", 2)
        findings = json.loads(path.read_text(encoding="utf-8"))["findings"]
        return [
            {
                "path": str(item["path"]),
                "line": int(item["line"]),
                "column": int(item["column"]),
                "anchor": int(item["anchor"]),
                "kind": str(item["kind"]),
                "match": str(item["match"]),
                "text": str(item["text"]),
            }
            for item in findings
        ]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise PostError(f"{path} is not a findings file: {exc!r}", 2) from exc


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


def added_lines(patch: str) -> dict[int, str]:
    """Return the added lines of one file patch, keyed by line number at the head."""
    added: dict[int, str] = {}
    number = 0
    for row in patch.split("\n"):
        hunk = DIFF_HUNK_RE.match(row)
        if hunk:
            number = int(hunk.group("start"))
        elif row.startswith("+"):
            added[number] = row[1:]
            number += 1
        elif row.startswith(" "):
            number += 1
    return added


def is_genuine(item: dict[str, Any], diff: dict[str, dict[int, str]]) -> bool:
    """Return whether the pull request diff itself shows this finding."""
    text = diff.get(item["path"], {}).get(item["anchor"])
    if text is None or text != item["text"] or item["kind"] not in NOTES:
        return False
    if item["line"] != item["anchor"]:
        return bool(item["match"])
    words = item["match"].split()
    return bool(words) and item["column"] > 0 and text[item["column"] - 1 :].startswith(words[0])


def _code(text: str) -> str:
    """Show *text* in a code span that it cannot close."""
    return f"`{' '.join(text.replace('`', ' ').split())[:120]}`"


def build_comment(path: str, line: int, items: list[dict[str, Any]]) -> dict[str, Any]:
    """Return one review comment for every finding on one line."""
    text = items[0]["text"]
    kinds = sorted({item["kind"] for item in items})
    digest = hashlib.sha256("\0".join([path, text, *kinds]).encode()).hexdigest()[:16]
    body = [f"- {_code(item['match'])} {NOTES[item['kind']]}" for item in items]
    fixed = suggest_line(text, [(i["column"], i["match"]) for i in items if i["line"] == line])
    if fixed is not None:
        longest = max((len(run) for run in re.findall(r"`+", fixed)), default=0)
        fence = "`" * max(3, longest + 1)
        body += ["", f"{fence}suggestion", fixed, fence]
    body += ["", f"<!-- vernacular-gate:{digest} -->"]
    return {"path": path, "line": line, "side": "RIGHT", "body": "\n".join(body)}


def new_comments(
    findings: list[dict[str, Any]], diff: dict[str, dict[int, str]], posted: set[str]
) -> list[dict[str, Any]]:
    """Return a comment for each line with a genuine finding that has no marker yet."""
    by_line: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for item in findings:
        if is_genuine(item, diff):
            by_line.setdefault((item["path"], item["anchor"]), []).append(item)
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


def run(event_path: Path, findings_dir: Path, repository: str) -> str:
    """Post what is new and return a one-line result."""
    path = findings_dir / FINDINGS_FILE
    if not path.is_file():
        return "The gate run left no findings file; nothing to post."
    findings = load_findings(path)
    if not findings:
        return "The gate run reported no line findings; nothing to post."
    try:
        workflow_run = json.loads(event_path.read_text(encoding="utf-8"))["workflow_run"]
        pull = find_pull_request(workflow_run, repository)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise PostError(f"{event_path} is not a workflow_run event: {exc!r}", 2) from exc
    if pull is None:
        return "No single open pull request is still at the checked commit; nothing to post."
    if is_bypassed(pull):
        return f"The {BYPASS_LABEL} label is on the pull request; nothing to post."
    number = int(pull["number"])
    files = gh_api_paginated(f"repos/{repository}/pulls/{number}/files")
    diff = {file["filename"]: added_lines(file.get("patch") or "") for file in files}
    earlier = gh_api_paginated(f"repos/{repository}/pulls/{number}/comments")
    posted = {
        marker
        for comment in earlier
        if (comment.get("user") or {}).get("login") == BOT
        for marker in _MARKER.findall(comment.get("body") or "")
    }
    genuine = sum(is_genuine(item, diff) for item in findings)
    comments = new_comments(findings, diff, posted)
    if comments:
        post_review(repository, number, workflow_run["head_sha"], comments[:MAX_COMMENTS])
    return (
        f"Pull request {number}: {len(findings)} finding(s), {genuine} in the diff, "
        f"{min(len(comments), MAX_COMMENTS)} new comment(s) posted, "
        f"{max(0, len(comments) - MAX_COMMENTS)} over the limit."
    )


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(description="Post vernacular findings as suggestions")
    parser.add_argument("--event", type=Path, required=True, help="workflow_run event file")
    parser.add_argument("--findings-dir", type=Path, required=True)
    parser.add_argument("--repository", required=True, help="owner/name")
    args = parser.parse_args(argv)
    try:
        print(run(args.event, args.findings_dir, args.repository))
    except PostError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return exc.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
