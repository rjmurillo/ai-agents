#!/usr/bin/env python3
"""Process PR comments based on AI triage output.

Executes after ai-review action triage to:
1. Acknowledge comments (add eyes reaction)
2. Implement quick-fixes (if applicable)
3. Reply to comments that need responses
4. Resolve stale threads

Exit codes follow ADR-035:
    0 - Success
    1 - Invalid parameters / logic error
    2 - Parse error (JSON)
    3 - External error (API/processing errors)
"""

from __future__ import annotations

import argparse
import contextlib
import json
import logging
import os
import re
import subprocess
import sys
from typing import TypedDict, cast

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

# Never resolve the lib from GITHUB_WORKSPACE. A caller may run this script from
# a trusted copy while the workspace holds a PR head, as the deleted
# pr-maintenance process-prs job did.
# Passing no workspace fallback keeps resolution on this script's own tree.
ensure_plugin_paths(__file__)

from github_core.api import resolve_repo_params
from github_core.comment_processing import add_comment_reaction as _shared_add_reaction
from github_core.comment_processing import format_wontfix_reply, report_comment_action

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# JSON parsing
# ---------------------------------------------------------------------------

_CODE_FENCE_PATTERN = re.compile(r"```(?:json)?\s*([\s\S]*?)```")


def parse_findings(json_str: str) -> dict:
    """Parse AI findings JSON, stripping markdown code fences if present.

    Resilience contract (Issue #3180): this function ran inside the hourly
    ``pr-maintenance`` workflow until its ``process-prs`` job was deleted on
    2026-11-25. The contract still holds for any caller. When the AI Quality Gate returns a WARN or PASS
    verdict, it routinely emits an empty body or prose instead of a findings
    object, because there is nothing to report. That case means "no actionable
    findings," which is success, not a config error.

    So empty, whitespace-only, unparseable, or non-object input returns
    ``{"comments": []}`` (a benign no-op) rather than raising. Failing here would
    fail the whole scheduled run over one PR's benign non-JSON AI output. Prefer
    resilience over strictness. A genuine config error (missing plugin lib) still
    exits 2 at import time; parsing AI output does not.
    """
    match = _CODE_FENCE_PATTERN.search(json_str)
    clean = match.group(1).strip() if match else json_str.strip()

    # Empty or whitespace-only after fence stripping: the AI reported nothing.
    if not clean:
        print(
            "No AI findings payload (empty/whitespace); treating as no "
            "actionable findings (no-op).",
            file=sys.stderr,
        )
        return {"comments": []}

    try:
        parsed = json.loads(clean)
    except json.JSONDecodeError as exc:
        preview = json_str[:500] if len(json_str) > 500 else json_str
        print(
            "WARNING: AI findings were not valid JSON; treating as no "
            f"actionable findings (no-op). Detail: {exc}",
            file=sys.stderr,
        )
        logger.debug("Raw AI findings (first 500 chars): %s", preview)
        return {"comments": []}

    # Well-formed JSON that is not a findings object (a list, string, number)
    # cannot carry a "comments" array; treat it as a no-op instead of letting a
    # downstream ``.get`` crash the run.
    if not isinstance(parsed, dict):
        print(
            "WARNING: AI findings JSON was not an object; treating as no "
            "actionable findings (no-op).",
            file=sys.stderr,
        )
        return {"comments": []}

    return parsed


# ---------------------------------------------------------------------------
# GitHub API helpers
# ---------------------------------------------------------------------------


def add_comment_reaction(
    owner: str,
    repo: str,
    comment_id: int,
    reaction: str = "eyes",
    *,
    dry_run: bool = False,
) -> bool:
    """Acknowledge a comment without posting when dry-run is set."""
    if dry_run:
        print(f"[dry-run] Would add {reaction} reaction to comment {comment_id}")
        return True
    return cast(bool, _shared_add_reaction(owner, repo, comment_id, reaction))


def reply_to_comment(
    owner: str,
    repo: str,
    pr_number: int,
    comment_id: int,
    body: str,
    *,
    dry_run: bool = False,
) -> bool:
    """Post a reply to a PR review comment. Returns True on success.

    With ``dry_run`` it reports the reply and posts nothing.
    """
    if dry_run:
        print(f"[dry-run] Would reply to comment {comment_id} on PR #{pr_number}")
        return True
    payload = json.dumps({"body": body})
    result = subprocess.run(
        [
            "gh",
            "api",
            f"repos/{owner}/{repo}/pulls/{pr_number}/comments/{comment_id}/replies",
            "-X",
            "POST",
            "--input",
            "-",
        ],
        input=payload,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode == 0:
        print(f"Posted reply to comment {comment_id} on PR #{pr_number}")
        return True

    error_str = result.stderr.strip() or result.stdout.strip()
    print(
        f"WARNING: Failed to reply to comment {comment_id}: {error_str}",
        file=sys.stderr,
    )
    return False


# ---------------------------------------------------------------------------
# Comment processing
# ---------------------------------------------------------------------------


def process_comments(
    owner: str,
    repo: str,
    pr_number: int,
    findings: dict,
    *,
    dry_run: bool = False,
) -> dict[str, int]:
    """Process each comment based on its classification.

    With ``dry_run`` the counts describe what would happen and no write call is made.

    Returns stats dict with: acknowledged, replied, resolved, skipped, errors.
    """
    stats: dict[str, int] = {
        "acknowledged": 0,
        "replied": 0,
        "resolved": 0,
        "skipped": 0,
        "errors": 0,
    }

    for comment in findings.get("comments", []):
        comment_id = comment.get("id")
        if comment_id is None:
            print("WARNING: Comment missing 'id' field, skipping", file=sys.stderr)
            stats["errors"] += 1
            continue

        classification = comment.get("classification", "unknown")
        print(f"Processing comment {comment_id} [{classification}]")

        # Always acknowledge with eyes reaction
        if add_comment_reaction(owner, repo, comment_id, dry_run=dry_run):
            stats["acknowledged"] += 1
        else:
            stats["errors"] += 1

        if classification == "wontfix":
            resolution = comment.get("resolution")
            if not resolution:
                print(
                    "WARNING: Wontfix comment missing resolution field, cannot post reply",
                    file=sys.stderr,
                )
                stats["skipped"] += 1
                continue
            body = format_wontfix_reply(resolution)
            if reply_to_comment(owner, repo, pr_number, comment_id, body, dry_run=dry_run):
                stats["replied"] += 1
            else:
                stats["errors"] += 1
        else:
            report_comment_action(classification, comment)
            stats["skipped"] += 1

    return stats


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


_HELP_EPILOG = """\
examples:
  %(prog)s --pr-number 123 --verdict PASS --findings-json '{"comments": []}'

exit codes:
  0  success
  2  parse error (JSON)
  3  external error (API/processing errors)
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Process PR comments based on AI triage output.",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--pr-number",
        type=int,
        required=True,
        help="PR number to process",
    )
    parser.add_argument(
        "--verdict",
        required=True,
        help="AI verdict from ai-review action (e.g. PASS, WARN, FAIL)",
    )
    parser.add_argument(
        "--findings-json",
        required=True,
        help="Raw JSON output from AI containing triage decisions. Use '-' for stdin.",
    )
    parser.add_argument("--owner", default="", help="Repository owner")
    parser.add_argument("--repo", default="", help="Repository name")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Classify every comment and report planned reactions and replies; post nothing",
    )
    parser.add_argument(
        "--output-format",
        choices=["json", "human", "auto"],
        default="auto",
        help=(
            "Output format. 'json' prints one JSON object on stdout and moves the "
            "progress text to stderr. 'human' and 'auto' print the progress text "
            "(default: auto)."
        ),
    )
    return parser


class _RunResult(TypedDict):
    """The JSON object that ``--output-format json`` prints."""

    success: bool
    pr_number: int
    verdict: str
    dry_run: bool
    action: str
    stats: dict[str, int] | None


def _run(args: argparse.Namespace) -> tuple[int, _RunResult]:
    """Process the comments.

    Returns:
        The exit code and the JSON result.
    """
    pr_number: int = args.pr_number
    verdict: str = args.verdict
    result: _RunResult = {
        "success": True,
        "pr_number": pr_number,
        "verdict": verdict,
        "dry_run": args.dry_run,
        "action": "skipped",
        "stats": None,
    }

    print("=== PR Comment Processing ===")
    print(f"PR Number: {pr_number}")
    print(f"Verdict: {verdict}")
    print()

    if verdict not in ("PASS", "WARN"):
        print(
            f"WARNING: AI verdict was {verdict}, skipping comment processing",
            file=sys.stderr,
        )
        return 0, result

    findings_raw: str = args.findings_json
    if findings_raw == "-":
        findings_raw = sys.stdin.read()

    findings = parse_findings(findings_raw)

    comments = findings.get("comments", [])
    if not comments:
        print("No comments to process")
        result["action"] = "no_comments"
        return 0, result

    print(f"Found {len(comments)} comments to process")
    print()

    resolved = resolve_repo_params(args.owner, args.repo)
    owner = resolved.owner
    repo = resolved.repo

    stats = process_comments(owner, repo, pr_number, findings, dry_run=args.dry_run)
    result["success"] = stats["errors"] == 0
    result["action"] = "processed"
    result["stats"] = stats

    print()
    print("=== Processing Summary ===")
    print(f"  Acknowledged: {stats['acknowledged']}")
    print(f"  Replied: {stats['replied']}")
    print(f"  Resolved: {stats['resolved']}")
    print(f"  Skipped (needs human): {stats['skipped']}")
    print(f"  Errors: {stats['errors']}")

    if stats["errors"] > 0:
        print(
            f"WARNING: Completed with {stats['errors']} errors",
            file=sys.stderr,
        )
        return 3, result

    print("Processing complete")
    return 0, result


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        stream=sys.stderr,
    )

    args = build_parser().parse_args(argv)
    if args.output_format != "json":
        return _run(args)[0]
    with contextlib.redirect_stdout(sys.stderr):
        exit_code, result = _run(args)
    print(json.dumps(result, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
