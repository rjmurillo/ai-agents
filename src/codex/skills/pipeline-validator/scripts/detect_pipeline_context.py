#!/usr/bin/env python3
"""Detect the repository, branch, active PR, and pipelines for pipeline-validator.

Phase 1 of the pipeline-validator driver (ADR-127). Read-only: it runs ``git``
and the Azure CLI and changes nothing.

Exit codes (ADR-035): 0 ``NEXT: run-pipelines``; 1 a logic STOP (detached HEAD,
no active PR, no pipelines); 2 a config STOP (bad arguments, missing tool, not
a repository, wrong remote); 3 an Azure DevOps error; 4 an auth failure.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

# The locator runs this under python3 -I, which leaves the script folder out of sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _pv_ado import COMMON_REASONS, Parser, StopError, Target, script_main
from _pv_protocol import Result

SCRIPT = "detect_pipeline_context.py"
REASONS = COMMON_REASONS | {"no-active-pr", "no-pipelines"}
PIPELINE_TYPES = ("PR", "BUDDY_BUILD", "BUDDY_RELEASE")
_HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
# What each required section must hold.
_SECTION_NEEDS = {
    "Summary": re.compile(r"\S"),
    "Changes": re.compile(r"^\s*[-*+]\s+\S", re.MULTILINE),
    "Validation": re.compile(r"^\s*[-*+]\s+\[[ xX]\]", re.MULTILINE),
}
# "PR" as a word in any case, or as a capital pair inside a joined name such as
# TelemetryPR or PRBuild. Not the "PR" in EXPRESS or PRODUCT.
_PR_NAME_RE = re.compile(
    r"(?i:(?<![a-z0-9])pr(?![a-z0-9])|pull[ ._-]?request)"
    r"|(?<![A-Z])PR(?=[A-Z][a-z]|[^A-Za-z]|$)"
)


def missing_sections(description: str) -> list[str]:
    """Return the required description sections that are absent or hold no content."""
    sections: dict[str, str] = {}
    current = ""
    for line in description.splitlines():
        match = _HEADING_RE.match(line)
        if match:
            current = match.group(1).lower()
        elif current:
            sections[current] = sections.get(current, "") + line + "\n"
    return [
        name
        for name, need in _SECTION_NEEDS.items()
        if not need.search(sections.get(name.lower(), ""))
    ]


def classify_pipeline(name: str) -> str | None:
    """Classify a pipeline name as PR, BUDDY_BUILD, BUDDY_RELEASE, or None."""
    lowered = name.lower()
    if "buddy" in lowered:
        return "BUDDY_RELEASE" if "release" in lowered else "BUDDY_BUILD"
    return "PR" if _PR_NAME_RE.search(name) else None


def _active_pr(target: Target, branch: str, result: Result) -> int:
    prs = target.az(
        [
            "repos",
            "pr",
            "list",
            f"--source-branch=refs/heads/{branch}",
            f"--repository={target.repo}",
            "--status=active",
            *target.scope,
        ]
    )
    if isinstance(prs, list):
        # A fork can use the same branch name. Its PR is not this branch's PR.
        prs = [pr for pr in prs if not (isinstance(pr, dict) and pr.get("forkSource"))]
    if not prs:
        raise StopError("no-active-pr", 1, f"no active PR for refs/heads/{branch}")
    first = prs[0] if isinstance(prs, list) else None
    pr_id = first.get("pullRequestId") if isinstance(first, dict) else None
    if not isinstance(pr_id, int):
        raise StopError("ado-error", 3, "the PR list entry has no pullRequestId")
    result.add("PR_COUNT", len(prs))
    result.add("PR_ID", pr_id)
    return pr_id


def _pr_details(target: Target, pr_id: int, result: Result) -> None:
    # `az repos pr show` is scoped by PR id: it rejects --project and --repository.
    details = target.az_dict(
        ["repos", "pr", "show", f"--id={pr_id}", f"--organization={target.org}"]
    )
    result.add("PR_TITLE", details.get("title", ""))
    result.add("PR_STATUS", details.get("status", ""))
    result.add("PR_DRAFT", str(bool(details.get("isDraft"))).lower())
    result.add("PR_TARGET", details.get("targetRefName", ""))
    result.add("PR_URL", target.pr_url(pr_id))
    missing = missing_sections(str(details.get("description") or ""))
    result.add("DESCRIPTION_MISSING", ",".join(missing) or "none")


def _pipelines(target: Target, result: Result) -> None:
    # Only pipelines that build this repository: a name alone can belong to any other.
    listed = target.az(
        [
            "pipelines",
            "list",
            f"--repository={target.repo}",
            "--repository-type=tfsgit",
            *target.scope,
        ]
    )
    entries: list[dict[str, Any]] = [
        item
        for item in (listed if isinstance(listed, list) else [])
        if isinstance(item, dict)
        and isinstance(item.get("id"), int)
        and item.get("queueStatus") != "disabled"
    ]
    chosen: dict[str, tuple[int, str]] = {}
    extras: list[str] = []
    for entry in sorted(entries, key=lambda item: item["id"]):
        name = str(entry.get("name", ""))
        kind = classify_pipeline(name) if target.repo.lower() in name.lower() else None
        if kind in chosen:
            extras.append(f"{kind} {entry['id']} {name}")
        elif kind:
            chosen[kind] = (entry["id"], name)
    if not chosen:
        raise StopError(
            "no-pipelines", 1, f"no PR or Buddy pipeline of {target.repo} is named after it"
        )
    for kind in PIPELINE_TYPES:
        pipeline_id, name = chosen.get(kind, ("none", ""))
        result.add(f"PIPELINE_{kind}", f"{pipeline_id} {name}")
    # Extras print last, so an overflow never moves a chosen pipeline to the detail file.
    for line in extras:
        result.add("PIPELINE_EXTRA", line)


def detect(_args: argparse.Namespace, target: Target, result: Result) -> Result:
    result.add("REPO", target.repo)
    result.add("ORG", target.org)
    result.add("PROJECT", target.project)
    branch = target.branch()
    result.add("BRANCH", branch)
    result.add("HEAD_SHA", target.head())
    _pr_details(target, _active_pr(target, branch, result), result)
    _pipelines(target, result)
    return result.next("run-pipelines")


def main(argv: list[str] | None = None) -> int:
    return script_main(sys.argv[1:] if argv is None else argv, Parser(SCRIPT), REASONS, detect)


if __name__ == "__main__":
    sys.exit(main())
