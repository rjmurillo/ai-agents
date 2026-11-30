"""Run the locked scb-check pattern catalog, with a fail-closed tool adapter.

Use the rule resource supplied by the upstream package directly. Its default
ast-grep runner returns an empty result on execution or JSON errors; this
adapter verifies rule and file coverage before counting the original matches.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

_RULE_SUMMARY = re.compile(r"effectiveRuleCount=(\d+),skippedRuleCount=(\d+)")
_FILE_SUMMARY = re.compile(r"scannedFileCount=(\d+),skippedFileCount=(\d+)")


def _count_batch(binary: str, rules: Path, batch: list[str], counts: Counter[str]) -> None:
    # Empty files cannot contain AST matches. ast-grep marks them as skipped.
    batch = [name for name in batch if Path(name).stat().st_size]
    if not batch:
        return
    result = subprocess.run(
        [
            binary,
            "scan",
            "--rule",
            str(rules),
            "--error",
            "--json=stream",
            "--inspect",
            "summary",
            "--threads",
            "4",
            "--no-ignore",
            "hidden",
            "--no-ignore",
            "dot",
            "--no-ignore",
            "vcs",
            "--no-ignore",
            "global",
            "--no-ignore",
            "exclude",
            "--",
            *batch,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=120,
    )
    if result.returncode not in {0, 1}:
        raise RuntimeError(f"ast-grep exited {result.returncode}: {result.stderr}")
    rule_summary = _RULE_SUMMARY.search(result.stderr)
    file_summary = _FILE_SUMMARY.search(result.stderr)
    if rule_summary is None or tuple(map(int, rule_summary.groups())) != (len(counts), 0):
        raise RuntimeError(f"ast-grep did not load every upstream rule: {result.stderr}")
    if file_summary is None or tuple(map(int, file_summary.groups())) != (len(batch), 0):
        raise RuntimeError(f"ast-grep did not scan every input file: {result.stderr}")
    if result.returncode and not result.stdout.strip():
        raise RuntimeError(f"ast-grep failed without diagnostics: {result.stderr}")
    for line in result.stdout.split("\n"):
        if not line.strip():
            continue
        rule_id = json.loads(line)["ruleId"]
        key = f"py:scb:{rule_id}"
        if key not in counts:
            raise RuntimeError(f"unexpected ast-grep rule: {rule_id}")
        counts[key] += 1


def scan(batches: list[list[str]]) -> dict[str, int]:
    """Count the exact upstream rule IDs supplied by scb-check."""
    # This dependency belongs to the isolated project, not the root environment.
    from scb_check.resources import load_rule_severities, rules_file

    binary = shutil.which("ast-grep", path=str(Path(sys.executable).parent))
    if binary is None:
        raise RuntimeError("ast-grep is missing from the locked scb-check environment")
    with rules_file() as rules:
        counts = Counter({f"py:scb:{rule_id}": 0 for rule_id in load_rule_severities(rules)})
        for batch in batches:
            _count_batch(binary, rules, batch, counts)
    return dict(counts)


if __name__ == "__main__":
    print(json.dumps(scan(json.load(sys.stdin))))
