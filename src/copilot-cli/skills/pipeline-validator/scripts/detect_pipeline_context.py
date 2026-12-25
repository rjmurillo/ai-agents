"""Detect the repository, branch, active PR, and pipelines for pipeline-validator.

Phase 1 of the pipeline-validator driver (ADR-127). Read-only: it runs ``git``
and the Azure CLI and changes nothing.

Exit codes (ADR-035): 0 ``NEXT: run-pipelines``; 1 a logic STOP (detached HEAD,
no active PR, no pipelines); 2 a config STOP (bad arguments, missing tool, not
a repository, wrong remote); 3 an Azure DevOps error; 4 an auth failure.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

# The locator runs this under python3 -I, which leaves the script folder out of sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pv_ado import (
    COMMON_REASONS,
    Parser,
    StopError,
    Target,
    as_dict,
    as_list,
    az,
    az_dict,
    int_field,
    script_main,
)

if TYPE_CHECKING:
    import argparse

    from pv_protocol import Result

SCRIPT = "detect_pipeline_context.py"
REASONS = COMMON_REASONS | {"no-active-pr", "no-pipelines"}
PIPELINE_TYPES = ("PR", "BUDDY_BUILD", "BUDDY_RELEASE")
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
# What each required section must hold.
SECTION_NEEDS = {
    "Summary": re.compile(r"\S"),
    "Changes": re.compile(r"^\s*[-*+]\s+\S", re.MULTILINE),
    "Validation": re.compile(r"^\s*[-*+]\s+\[[ xX]\]", re.MULTILINE),
}
# "PR" as a word in any case, or as a capital pair inside a joined name such as
# TelemetryPR or PRBuild. Not the "PR" in EXPRESS or PRODUCT.
PR_NAME_RE = re.compile(
    r"(?i:(?<![a-z0-9])pr(?![a-z0-9])|pull[ ._-]?request)"
    r"|(?<![A-Z])PR(?=[A-Z][a-z]|[^A-Za-z]|$)"
)


def missing_sections(description: str) -> list[str]:
    """Find the required description sections that are absent or hold no content.

    Returns:
        Their names.
    """
    sections: dict[str, str] = {}
    current = ""
    for line in description.splitlines():
        match = HEADING_RE.match(line)
        if match:
            current = match.group(1).lower()
        elif current:
            sections[current] = sections.get(current, "") + line + "\n"
    return [
        name
        for name, need in SECTION_NEEDS.items()
        if not need.search(sections.get(name.lower(), ""))
    ]


def classify_pipeline(name: str) -> str | None:
    """Classify a pipeline by its name.

    Returns:
        ``PR``, ``BUDDY_BUILD``, ``BUDDY_RELEASE``, or None.
    """
    lowered = name.lower()
    if "buddy" in lowered:
        return "BUDDY_RELEASE" if "release" in lowered else "BUDDY_BUILD"
    return "PR" if PR_NAME_RE.search(name) else None


def active_pr(target: Target, branch: str, result: Result) -> int:
    """Find the newest active PR of ``branch`` in this repository.

    Returns:
        Its id.

    Raises:
        StopError: The branch has no active PR.
    """
    listed = az(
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
    # An answer of another shape stays one odd entry: that is an error, not a missing PR.
    entries = listed if isinstance(listed, list) else [listed]
    # A fork can use the same branch name. Its PR is not this branch's PR.
    own = [entry for entry in map(as_dict, entries) if not entry.get("forkSource")]
    if not own:
        raise StopError(1, "no-active-pr", f"no active PR for refs/heads/{branch}")
    pr_id: int = int_field(own[0], "pullRequestId", "the PR list entry")
    result.add("PR_COUNT", len(own))
    result.add("PR_ID", pr_id)
    return pr_id


def add_pr_details(target: Target, pr_id: int, result: Result) -> None:
    """Print the PR state and the description sections it lacks."""
    # `az repos pr show` is scoped by PR id: it rejects --project and --repository.
    details = az_dict(["repos", "pr", "show", f"--id={pr_id}", f"--organization={target.org}"])
    result.add("PR_TITLE", details.get("title", ""))
    result.add("PR_STATUS", details.get("status", ""))
    result.add("PR_DRAFT", str(bool(details.get("isDraft"))).lower())
    result.add("PR_TARGET", details.get("targetRefName", ""))
    result.add("PR_URL", target.pr_url(pr_id))
    missing = missing_sections(str(details.get("description") or ""))
    result.add("DESCRIPTION_MISSING", ",".join(missing) or "none")


def list_pipelines(target: Target) -> list[tuple[int, str]]:
    """List the enabled pipelines that build this repository and carry its name.

    Returns:
        The id and name of each, by id.
    """
    # The filter matters: a name alone can belong to a pipeline of any other repository.
    listed = az(
        [
            "pipelines",
            "list",
            f"--repository={target.repo}",
            "--repository-type=tfsgit",
            *target.scope,
        ]
    )
    return sorted(
        (number, str(entry.get("name", "")))
        for entry in map(as_dict, as_list(listed))
        if isinstance(number := entry.get("id"), int)
        and entry.get("queueStatus") != "disabled"
        and target.repo.lower() in str(entry.get("name", "")).lower()
    )


def add_pipelines(target: Target, result: Result) -> None:
    """Print the pipeline with the lowest id for each type, then any second match.

    Raises:
        StopError: No pipeline matches a type.
    """
    typed = [
        (classify_pipeline(name), f"{number} {name}") for number, name in list_pipelines(target)
    ]
    chosen = {kind: [text for found, text in typed if found == kind] for kind in PIPELINE_TYPES}
    if not any(chosen.values()):
        detail = f"no PR or Buddy pipeline of {target.repo} is named after it"
        raise StopError(1, "no-pipelines", detail)
    for kind, texts in chosen.items():
        result.add(f"PIPELINE_{kind}", (texts or ["none"])[0])
    # Extras print last, so an overflow never moves a chosen pipeline to the detail file.
    for kind, texts in chosen.items():
        for text in texts[1:]:
            result.add("PIPELINE_EXTRA", f"{kind} {text}")


def detect(_args: argparse.Namespace, target: Target, result: Result) -> Result:
    """Print everything phase 2 needs.

    Returns:
        The ended result.
    """
    result.add("REPO", target.repo)
    result.add("ORG", target.org)
    result.add("PROJECT", target.project)
    branch = target.branch()
    result.add("BRANCH", branch)
    result.add("HEAD_SHA", target.head())
    add_pr_details(target, active_pr(target, branch, result), result)
    add_pipelines(target, result)
    return result.next("run-pipelines")


if __name__ == "__main__":
    sys.exit(script_main(Parser(SCRIPT), REASONS, detect, sys.argv[1:]))
