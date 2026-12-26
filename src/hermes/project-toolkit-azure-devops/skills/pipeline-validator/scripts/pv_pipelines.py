"""Find and classify the Azure DevOps pipelines of one repository.

Detection picks pipelines by name. The run script checks an id against the same rule
before it queues, and the record script checks the type of each run, so a wrong id
cannot start another pipeline or be recorded as a pass of the wrong type.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from pv_ado import Target, as_dict, as_list, az

if TYPE_CHECKING:
    from pv_protocol import JsonValue

PIPELINE_TYPES = ("PR", "BUDDY_BUILD", "BUDDY_RELEASE")
# "PR" as a word in any case, or as a capital pair inside a joined name such as
# TelemetryPR or PRBuild. Not the "PR" in EXPRESS or PRODUCT.
PR_NAME_RE = re.compile(
    r"(?i:(?<![a-z0-9])pr(?![a-z0-9])|pull[ ._-]?request)"
    r"|(?<![A-Z])PR(?=[A-Z][a-z]|[^A-Za-z]|$)"
)


def classify_pipeline(name: JsonValue, repo: str) -> str | None:
    """Classify a pipeline of ``repo`` by its name.

    The repository name says nothing about the type: PR-Tools-Official is no PR build.

    Returns:
        ``PR``, ``BUDDY_BUILD``, ``BUDDY_RELEASE``, or None.
    """
    rest = re.sub(re.escape(repo), " ", str(name), count=1, flags=re.IGNORECASE)
    lowered = rest.lower()
    if "buddy" in lowered:
        return "BUDDY_RELEASE" if "release" in lowered else "BUDDY_BUILD"
    return "PR" if PR_NAME_RE.search(rest) else None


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
