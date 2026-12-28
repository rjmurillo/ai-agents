#!/usr/bin/env python3
"""Recheck a sample of merged pull requests under conditions the pre-merge gates lack.

Each merge gets the definitions of ``evals/post-merge-recheck/definitions.json`` that cover
its files: a restart, data that arrives late, a new clone, or the first scheduled run. A
merge that changed the recheck itself is judged by the copy on its parent.

Usage::

    python scripts/ci/post_merge_recheck.py --since-days 7 --sample 12 --out results.jsonl
    python scripts/ci/post_merge_recheck.py --pr 8522 --out results.jsonl
    python scripts/ci/post_merge_recheck.py --since-days 7 --out results.jsonl --reopen

Exit codes: 0 no recheck failed, 1 a recheck failed, 2 a definition or argument is not
usable, 3 GitHub or git did not answer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.recheck.check import FAIL, UNCOVERED, Merge, check_merge  # noqa: E402
from scripts.recheck.definitions import changed_files, is_protected  # noqa: E402
from scripts.recheck.report import evidence_comment, summary  # noqa: E402
from scripts.recheck.steps import clone_at, step_environment  # noqa: E402
from scripts.recheck.tools import OutsideError, RecheckError, gh, git  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Sequence

EXIT_OK, EXIT_FAILED, EXIT_CONFIG, EXIT_EXTERNAL = 0, 1, 2, 3
LISTED = 500
PARENT_TIMEOUT_SECONDS = 1800
GH_VARIABLES = ("GH_TOKEN", "GH_REPO")
FIELDS = "number,author,mergeCommit,mergedAt,closingIssuesReferences"


def merge_of(row: dict[str, Any]) -> Merge:
    """Read one listed pull request."""
    issues = tuple(item["number"] for item in row["closingIssuesReferences"])
    return Merge(row["number"], row["mergeCommit"]["oid"], row["mergedAt"], issues)


def named_merges(numbers: Sequence[int]) -> list[Merge]:
    """Return the named pull requests.

    Raises:
        RecheckError: One of them did not merge.
    """
    found = []
    for number in numbers:
        row = json.loads(gh("pr", "view", str(number), "--json", FIELDS))
        if not row["mergeCommit"]:
            message = f"pull request {number} did not merge"
            raise RecheckError(message)
        found.append(merge_of(row))
    return found


def sampled_merges(since_days: int, until_days: int, size: int, now: datetime) -> list[Merge]:
    """Return a sample of the merges in a window, without the dependency bots.

    The order is the hash of the merge commit, so nobody picks the sample.
    """
    start, end = (f"{now - timedelta(days=days):%Y-%m-%d}" for days in (since_days, until_days))
    listed = json.loads(
        gh(
            *("pr", "list", "--state", "merged", "--base", "main", "--limit", str(LISTED)),
            *("--search", f"merged:{start}..{end}", "--json", FIELDS),
        )
    )
    if len(listed) == LISTED:
        message = f"the window holds {LISTED} merges or more; use a shorter one"
        raise RecheckError(message)
    merges = [merge_of(row) for row in listed if not row["author"].get("is_bot")]
    merges.sort(key=lambda merge: hashlib.sha256(merge.commit.encode()).hexdigest())
    return merges[:size] if size else merges


def check_with_parent(repo: Path, merge: Merge) -> dict[str, Any]:
    """Judge a merge that changed the recheck with the copy from before it."""
    row = {"pr": merge.pr, "merge": merge.commit, "merged_at": merge.merged_at}
    row |= {"issues": list(merge.issues), "checks": [], "seconds": 0.0, "verdict": UNCOVERED}
    with tempfile.TemporaryDirectory(prefix="recheck-parent-") as folder:
        tree = clone_at(repo, f"{merge.commit}^1", Path(folder) / "tree")
        command = tree / "scripts/ci/post_merge_recheck.py"
        if not command.is_file():
            return row | {"note": "it adds the recheck; its parent has none to judge it with"}
        out = Path(folder) / "row.jsonl"
        try:
            done = subprocess.run(
                [sys.executable, str(command), "--pr", str(merge.pr), "--out", str(out)]
                + ["--repo-root", str(repo.resolve()), "--as-parent"],
                cwd=tree,
                env=step_environment(tree, Path.home())
                | {name: os.environ[name] for name in GH_VARIABLES if name in os.environ},
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=PARENT_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            message = f"the parent's recheck of pull request {merge.pr} took too long"
            raise RecheckError(message) from exc
        rows = out.read_text(encoding="utf-8").splitlines() if out.is_file() else []
        if not rows:
            message = (
                f"the parent's recheck gave no result for pull request {merge.pr}: "
                f"{done.stderr.strip()[-300:]}"
            )
            raise RecheckError(message)
        return dict(json.loads(rows[-1]))


def report_failure(row: dict[str, Any]) -> list[str]:
    """Reopen the issues a failed merge closed, once; without one, comment on the merge."""
    text = evidence_comment(row)
    marker = text.splitlines()[0]
    done = []
    with tempfile.TemporaryDirectory(prefix="recheck-comment-") as folder:
        body = Path(folder) / "comment.md"
        body.write_text(text, encoding="utf-8")
        for number in row["issues"] or [row["pr"]]:
            path = f"repos/{{owner}}/{{repo}}/issues/{number}/comments?per_page=100"
            if marker in gh("api", "--paginate", path):
                continue
            if row["issues"]:
                gh("issue", "reopen", str(number))
            gh("issue", "comment", str(number), "--body-file", str(body))
            done.append(f"#{number}")
    return done


def days_or_count(text: str) -> int:
    """Read a whole number that is not negative."""
    value = int(text)
    if value < 0:
        message = f"{value} is negative"
        raise argparse.ArgumentTypeError(message)
    return value


def build_parser() -> argparse.ArgumentParser:
    """Describe the command line."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--pr", type=int, action="append", default=[], help="a merged pull request")
    parser.add_argument(
        "--since-days", type=days_or_count, help="start of the window, in days before now"
    )
    parser.add_argument("--until-days", type=days_or_count, default=0, help="end of the window")
    parser.add_argument(
        "--sample", type=days_or_count, default=0, help="merges to check; 0 is all of them"
    )
    parser.add_argument("--out", type=Path, required=True, help="JSON lines, one per merge")
    parser.add_argument("--tip", default="origin/main", help="commit that holds the definitions")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT, help="repository to clone")
    parser.add_argument("--reopen", action="store_true", help="reopen the issue of a failed merge")
    parser.add_argument("--as-parent", action="store_true", help=argparse.SUPPRESS)
    return parser


def recheck(options: argparse.Namespace) -> int:
    """Check each merge, write the rows, and report."""
    repo = options.repo_root
    now = datetime.now(UTC)
    merges = (
        named_merges(options.pr)
        if options.pr
        else sampled_merges(options.since_days, options.until_days, options.sample, now)
    )
    rows = []
    options.out.write_text("", encoding="utf-8")
    for merge in merges:
        own = any(map(is_protected, changed_files(repo, merge.commit)))
        if own and not options.as_parent:
            row = check_with_parent(repo, merge)
        else:
            row = check_merge(repo, merge, options.tip)
        if row["verdict"] == FAIL and options.reopen:
            row["reported_on"] = report_failure(row)
        rows.append(row)
        with options.out.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        print(f"#{row['pr']}: {row['verdict']} in {row['seconds']} s", file=sys.stderr)
    text = summary(rows)
    print(text)
    if target := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(target).open("a", encoding="utf-8") as handle:
            handle.write(text + "\n")
    return EXIT_FAILED if any(row["verdict"] == FAIL for row in rows) else EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command."""
    parser = build_parser()
    options = parser.parse_args(argv)
    if bool(options.pr) == (options.since_days is not None):
        parser.error("give --pr or --since-days, one of them")
    if options.since_days is not None and options.since_days <= options.until_days:
        parser.error("--since-days must be more than --until-days")
    try:
        git(options.repo_root, "rev-parse", "--verify", "--quiet", f"{options.tip}^{{commit}}")
        return recheck(options)
    except RecheckError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL if isinstance(exc, OutsideError) else EXIT_CONFIG


if __name__ == "__main__":
    raise SystemExit(main())
