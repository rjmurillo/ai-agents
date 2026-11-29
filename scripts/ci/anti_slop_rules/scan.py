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

from scb_check.resources import load_rule_severities, rules_file
from scb_check.rules.runner import run_rules
from scb_check.tree_walking.dispatch import parse_source_file
from scb_check.tree_walking.models import SymbolKind
from scb_check.tree_walking.semantic import build_project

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
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        rule_id = json.loads(line)["ruleId"]
        key = f"py:scb:{rule_id}"
        if key not in counts:
            raise RuntimeError(f"unexpected ast-grep rule: {rule_id}")
        counts[key] += 1


def _structural_counts(paths: list[Path]) -> dict[str, int]:
    """Use upstream's whole-project structural runner and symbol metrics.

    The clone detector is redundant with the existing jscpd gate. Build the
    same semantic project as upstream's analysis pipeline without running it.
    The default registry leaves the opt-in low-use-short-function disabled.
    """
    counts = Counter(
        {
            "py:scb:trivial-wrapper": 0,
            "py:complexity:high": 0,
            "py:complexity:extreme": 0,
            "py:complexity:high-cognitive": 0,
        }
    )
    if not paths:
        return dict(counts)
    modules = tuple(
        parse_source_file(path, path.read_text(encoding="utf-8")).module for path in paths
    )
    project = build_project(modules)
    for finding in run_rules(project):
        key = f"py:scb:{finding.rule_id}"
        if key not in counts:
            raise RuntimeError(f"unexpected structural rule: {finding.rule_id}")
        counts[key] += 1
    functions = [
        symbol
        for symbol in project.symbols_by_qualified_name.values()
        if symbol.kind in {SymbolKind.FUNCTION, SymbolKind.METHOD}
    ]
    counts["py:complexity:high"] = sum(symbol.is_high_cc() for symbol in functions)
    counts["py:complexity:extreme"] = sum(symbol.cyc_complexity > 30 for symbol in functions)
    counts["py:complexity:high-cognitive"] = sum(symbol.is_high_cog() for symbol in functions)
    return dict(counts)


def scan(batches: list[list[str]]) -> dict[str, int]:
    """Count the exact upstream rule IDs supplied by scb-check."""
    binary = shutil.which("ast-grep", path=str(Path(sys.executable).parent))
    if binary is None:
        raise RuntimeError("ast-grep is missing from the locked scb-check environment")
    with rules_file() as rules:
        counts = Counter({f"py:scb:{rule_id}": 0 for rule_id in load_rule_severities(rules)})
        for batch in batches:
            _count_batch(binary, rules, batch, counts)
    # The upstream structural parser supports .py files, excluding .pyi stubs.
    # Ruff and ast-grep still scan the stub files.
    paths = [Path(name) for batch in batches for name in batch if name.endswith(".py")]
    return dict(counts) | _structural_counts(paths)


if __name__ == "__main__":
    print(json.dumps(scan(json.load(sys.stdin))))
