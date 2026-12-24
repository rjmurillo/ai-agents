"""Turn a dispatch-closure report into log lines and a step output.

`verify_dispatch_closure.py` loads this module by path from the base checkout, as
it loads `_ref_links.py` and `_link_exemption.py`. `explain_dispatch_closure.py`
reads the step output in a separate job and posts it as one pull request comment.
The verifier's job never needs a write token for that (issue #7852).
"""

from __future__ import annotations

import json
import os
import re
import sys
from typing import Any

# The code and rules that decide the findings. The job uses the base branch's copy of
# each, so a pull request that changes one of these cannot change its own result.
CHECKER_FILES = (
    "scripts/ci/verify_dispatch_closure.py",
    "scripts/ci/_closure_report.py",
    "scripts/ci/_link_exemption.py",
    "scripts/ci/_ref_links.py",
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

_LABELS = (
    ("DIFFERS", "changed"),
    ("REMOVED", "removed"),
    ("SYMLINK", "symlinks"),
    ("NEW", "added"),
    ("UNRESOLVED", "unresolved"),
    ("STALE", "stale"),
    ("EXEMPT", "exempt_links"),
    ("CHECKER", "checker_changed"),
)


def plain(line: str) -> str:
    """ASCII with every control character escaped.

    A head file name reaches this output through a literal dynamic load. A line
    feed followed by `::error::` or `::stop-commands::` would start a workflow
    command at the beginning of a log line, so a name is never printed raw. The
    runner also reads the older `##[command]` form anywhere in a line: a file named
    `##[add-mask]clean` would mask that word and make the runner drop the report.
    """
    ascii_line = line.encode("ascii", "backslashreplace").decode("ascii")
    escaped = re.sub(r"[\x00-\x1f\x7f]", lambda m: f"\\x{ord(m.group()):02x}", ascii_line)
    return escaped.replace("##[", "#\\x23[")


def print_text(data: dict[str, Any], clean: bool) -> None:
    """Print the report ``data`` (``Report.to_json``) as log lines."""
    print(
        f"dispatch-closure: {data['examined']} files examined; {len(data['changed'])} differ, "
        f"{len(data['removed'])} removed, {len(data['added'])} not in the base ref, "
        f"{len(data['symlinks'])} new symlinks, {len(data['unresolved'])} unresolved loads, "
        f"{len(data['stale'])} stale, {len(data['exempt_links'])} exempt install links"
    )
    for label, key in _LABELS:
        for item in data[key]:
            print(plain(f"dispatch-closure: {label} {item}"))
    if data["stale"]:
        print(STALE_REMEDY)
    if not clean:
        print(FINDING_REMEDY)
        if data["checker_changed"]:
            print(CHECKER_REMEDY)


def payload(data: dict[str, Any], clean: bool) -> dict[str, Any]:
    """The bounded, printable form of the report that crosses to the comment job."""
    found = {
        key: [plain(item)[:MAX_ITEM_CHARS] for item in data[key][:MAX_ITEMS]] for _, key in _LABELS
    }
    totals = {key: len(data[key]) for _, key in _LABELS}
    return {
        "clean": clean,
        "examined": data["examined"],
        "found": found,
        "totals": totals,
        "registry_changed": REGISTRY in data["changed"],
    }


def write_step_output(data: dict[str, Any], clean: bool) -> None:
    """Append the payload to ``$GITHUB_OUTPUT`` as one line; never change the verdict."""
    target = os.environ.get("GITHUB_OUTPUT")
    if not target:
        print("note: GITHUB_OUTPUT is not set, so no report was written", file=sys.stderr)
        return
    try:
        with open(target, "a", encoding="utf-8") as stream:
            stream.write(f"{OUTPUT_KEY}={json.dumps(payload(data, clean))}\n")
    except OSError as exc:
        print(plain(f"note: the report was not written: {exc}"), file=sys.stderr)
