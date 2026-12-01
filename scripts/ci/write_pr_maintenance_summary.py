"""Write final PR maintenance summary to GITHUB_STEP_SUMMARY.

Replaces the inline PowerShell block in pr-maintenance.yml (ADR-006).
Reads SUMMARY_JSON from the environment (routed through env to avoid
expression interpolation of PR-controlled content), finds agent-controlled
PRs, and appends a Next Steps table to GITHUB_STEP_SUMMARY.

EXIT CODES (ADR-035):
  0 - Success (includes "nothing to write" cases)
  2 - Configuration error (GITHUB_STEP_SUMMARY not set)
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any

EXIT_SUCCESS = 0
EXIT_CONFIG = 2


# The retired pr-review skill ran the full review procedure for a bare number.
# The merged skill routes a request to that procedure only when it asks for a
# merge verdict, and its context extractor accepts a PR only as "PR <number>".
REVIEW_REQUEST = "answer the review comments and give the merge verdict"


def _review_request(numbers: list[Any]) -> str:
    """Return the request that selects the full review procedure for the PRs."""
    return f"{', '.join(f'PR {number}' for number in numbers)}: {REVIEW_REQUEST}"


def build_next_steps(action_required: list[dict[str, Any]]) -> str:
    pr_numbers = ", ".join(f"#{pr['number']}" for pr in action_required)
    request = _review_request([pr["number"] for pr in action_required])
    print(f"::notice::Action required for PRs: {pr_numbers}")
    print(f"Run: /pr-comment-responder {request}")

    lines = [
        "",
        "---",
        "### Next Steps",
        "",
        "The following PRs require manual review via `/pr-comment-responder`:",
        "",
        "| PR | Reason | Action |",
        "|----|--------|--------|",
    ]
    for pr in action_required:
        num = pr.get("number", "")
        reason = pr.get("reason", "")
        lines.append(f"| #{num} | {reason} | `/pr-comment-responder {_review_request([num])}` |")
    return "\n".join(lines) + "\n"


def main() -> int:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY", "")
    if not summary_path:
        print("ERROR: GITHUB_STEP_SUMMARY not set", file=sys.stderr)
        return EXIT_CONFIG

    summary_json = os.environ.get("SUMMARY_JSON", "").strip()

    if not summary_json:
        print("No discovery results available")
        return EXIT_SUCCESS

    try:
        parsed = json.loads(summary_json)
    except json.JSONDecodeError:
        print("No discovery results available")
        return EXIT_SUCCESS

    prs = parsed.get("prs", []) if isinstance(parsed, dict) else []
    action_required = [pr for pr in prs if pr.get("category") == "agent-controlled"]

    if not action_required:
        return EXIT_SUCCESS

    output = build_next_steps(action_required)
    with open(summary_path, "a", encoding="utf-8") as f:
        f.write(output)

    return EXIT_SUCCESS


if __name__ == "__main__":
    sys.exit(main())
