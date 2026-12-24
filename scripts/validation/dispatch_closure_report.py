"""Turn a dispatch closure result into log lines and a job output.

`scripts/ci/verify_dispatch_closure.py` loads this module by path from the base
checkout. `explain_dispatch_closure.py` reads the job output in a separate job and
posts it as one pull request comment, so the job that reads the pull request head
never needs a write token (issue #7852).
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Mapping

# The code and link rules that decide the findings. The job uses the base branch's
# copy, so a pull request that changes one of these cannot change its own result.
CHECKER_FILES = (
    "scripts/ci/verify_dispatch_closure.py",
    "scripts/ci/_link_exemption.py",
    "scripts/ci/_ref_links.py",
    "scripts/validation/dispatch_closure_report.py",
    "src/claude/skills/github/scripts/pr/run_completion_gate.py",
    "templates/platforms/binplace.yaml",
)
REGISTRY = ".project-toolkit/pr-checks/dispositions.json"
POLICY = "src/claude/skills/github/references/required-vs-optional-checks.md"
STALE_REMEDY = (
    "dispatch-closure: STALE files match every merge base but not the base ref. "
    "STALE findings alone do not fail the check"
)
FINDING_REMEDY = (
    "dispatch-closure: a deliberate change to these files is reported here by design. "
    "Do not revert it only to turn this check green. "
    f"{POLICY} says what to do next"
)
CHECKER_REMEDY = (
    "dispatch-closure: this pull request changes the checker itself. "
    "This run used the base branch's copy, so the change does not affect this result"
)
OUTPUT_KEY = "report"
# The largest of 71 red pull requests had 22 findings (2026-12-23). The caps keep a
# hostile head from growing the output past the size limit of one environment variable.
MAX_ITEMS = 30
MAX_ITEM_CHARS = 200

_LABELS = {
    "DIFFERS": "changed",
    "REMOVED": "removed",
    "SYMLINK": "symlinks",
    "NEW": "added",
    "UNRESOLVED": "unresolved",
    "STALE": "stale",
    "EXEMPT": "exempt_links",
    "CHECKER": "checker_changed",
}


class ClosurePayload(NamedTuple):
    """The bounded, printable form of the result that crosses to the comment job."""

    clean: bool
    registry_changed: bool
    found: dict[str, list[str]]
    totals: dict[str, int]


def plain(line: str) -> str:
    """Make ``line`` safe to print in a workflow log.

    A head file name reaches this output through a literal dynamic load. A line
    feed followed by `::error::` or `::stop-commands::` would start a workflow
    command at the beginning of a log line, so a name is never printed raw. The
    runner also reads the older `##[command]` form anywhere in a line: a file named
    `##[add-mask]clean` would mask that word and make the runner drop the report.

    Returns:
        ASCII with every control character and `##[` escaped.
    """
    ascii_line = line.encode("ascii", "backslashreplace").decode("ascii")
    escaped = re.sub(r"[\x00-\x1f\x7f]", lambda m: f"\\x{ord(m.group()):02x}", ascii_line)
    return escaped.replace("##[", "#\\x23[")


def print_findings(found: Mapping[str, list[str]], *, examined: int, clean: bool) -> None:
    """Print the counts, each finding, then what a reader has to do about them."""
    print(
        f"dispatch-closure: {examined} files examined; {len(found['changed'])} differ, "
        f"{len(found['removed'])} removed, {len(found['added'])} not in the base ref, "
        f"{len(found['symlinks'])} new symlinks, {len(found['unresolved'])} unresolved loads, "
        f"{len(found['stale'])} stale, {len(found['exempt_links'])} exempt install links"
    )
    for label, key in _LABELS.items():
        for item in found[key]:
            print(plain(f"dispatch-closure: {label} {item}"))
    if found["stale"]:
        print(STALE_REMEDY)
    if not clean:
        print(FINDING_REMEDY)
        if found["checker_changed"]:
            print(CHECKER_REMEDY)


def payload(found: Mapping[str, list[str]], *, clean: bool) -> ClosurePayload:
    """Bound the findings for the comment job.

    Returns:
        ``found`` with each list and each name cut to its cap.
    """
    return ClosurePayload(
        clean=clean,
        registry_changed=REGISTRY in found["changed"],
        found={
            key: [plain(item)[:MAX_ITEM_CHARS] for item in items[:MAX_ITEMS]]
            for key, items in found.items()
        },
        totals={key: len(items) for key, items in found.items()},
    )


def write_job_output(found: Mapping[str, list[str]], *, clean: bool) -> None:
    """Append the payload to ``$GITHUB_OUTPUT`` as one line; never change the verdict."""
    line = json.dumps(payload(found, clean=clean)._asdict())
    try:
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as stream:
            stream.write(f"{OUTPUT_KEY}={line}\n")
    except (KeyError, OSError) as exc:
        print(plain(f"note: the report was not written: {exc!r}"), file=sys.stderr)
