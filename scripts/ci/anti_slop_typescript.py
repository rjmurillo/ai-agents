"""Count pinned Anti-slop and Factory findings in tracked JS/TS source.

The rules, configuration and locked Node dependencies come from this scanner's
checkout. The files and test inventory come from the tree under measurement.
This keeps the ruleset identical when comparing branches and merge trees.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import tree_sitter_typescript
from tree_sitter import Language, Parser

from scripts.ci.count_ratchet import chunk, git_environment, tracked_files
from scripts.validation.portability_baseline import find_symlinked_component

_RULE_ROOT = Path(__file__).with_name("anti_slop_ts").resolve()
_CONFIG = _RULE_ROOT / "oxlint.json"
_OXLINT = _RULE_ROOT / "node_modules" / "oxlint" / "bin" / "oxlint"
_GLOBS = ("*.js", "*.jsx", "*.mjs", "*.cjs", "*.ts", "*.tsx", "*.mts", "*.cts")
_THIRD_PARTY = frozenset(
    f"src/{host}/skills/skill-doctor/assets/pierre-diffs.js"
    for host in ("claude", "codex", "copilot-cli", "cursor", "muse")
)
_VENDOR_PREFIX = "scripts/ci/anti_slop_ts/"
_DISABLE_DIRECTIVE = re.compile(rb"(?://|/\*)\s*(?:eslint|oxlint)-disable\b")


def _source_paths(repo_root: Path) -> list[str]:
    paths = tracked_files(repo_root, _GLOBS, regular_only=True)
    if paths is None:
        raise RuntimeError("Could not enumerate tracked JavaScript and TypeScript files")
    return [p for p in paths if p not in _THIRD_PARTY and not p.startswith(_VENDOR_PREFIX)]


def _has_disable_comment(path: Path) -> bool:
    source = path.read_bytes()
    if not _DISABLE_DIRECTIVE.search(source):
        return False
    grammar = (
        tree_sitter_typescript.language_tsx
        if path.suffix in {".jsx", ".tsx"}
        else tree_sitter_typescript.language_typescript
    )
    pending = [Parser(Language(grammar())).parse(source).root_node]
    while pending:
        node = pending.pop()
        if node.type == "comment" and _DISABLE_DIRECTIVE.search(
            source[node.start_byte : node.end_byte]
        ):
            return True
        pending.extend(node.children)
    return False


def _check_input(repo_root: Path, paths: list[str]) -> None:
    # Oxlint honors inline disable directives and has no switch to ignore them.
    # Refuse them so a finding cannot disappear from the count by suppression.
    for path in paths:
        source = repo_root / path
        if find_symlinked_component(source, repo_root) is not None or not source.is_file():
            raise RuntimeError(f"Tracked JS/TS source is not a regular in-tree file: {path}")
        if _has_disable_comment(source):
            raise RuntimeError(f"Inline Oxlint/ESLint disable directive in {path}")


def _count_batch(
    stdout: str, expected_files: int, counts: dict[str, int], *, show_findings: bool
) -> int:
    report = json.loads(stdout)
    if not isinstance(report, dict) or report.get("number_of_files") != expected_files:
        raise RuntimeError("Oxlint did not examine every tracked file in its batch")
    diagnostics = report.get("diagnostics")
    if not isinstance(diagnostics, list):
        raise RuntimeError("Oxlint returned no diagnostics list")
    for finding in diagnostics:
        code = finding.get("code") if isinstance(finding, dict) else None
        if not isinstance(code, str) or "(" not in code or not code.endswith(")"):
            raise RuntimeError(f"Oxlint returned an unrecognized diagnostic: {finding!r}")
        plugin, rule = code[:-1].split("(", 1)
        key = f"ts/{plugin}/{rule}"
        if key not in counts:
            raise RuntimeError(f"Oxlint returned an unexpected diagnostic: {finding!r}")
        counts[key] += 1
        if show_findings:
            label = finding["labels"][0]["span"]
            print(
                f"{finding['filename']}:{label['line']}: {key}: {finding['message']}",
                file=sys.stderr,
            )
    return len(diagnostics)


def _scan_files(
    scan_root: Path, paths: list[str], counts: dict[str, int], *, show_findings: bool
) -> None:
    env = git_environment()
    env.pop("GH_TOKEN", None)
    env.pop("GITHUB_TOKEN", None)
    for batch in chunk(paths):
        proc = subprocess.run(
            [
                "node",
                str(_OXLINT),
                "--config",
                str(_CONFIG),
                "--format",
                "json",
                "--no-ignore",
                "--disable-nested-config",
                "--threads=1",
                "--",
                *batch,
            ],
            cwd=scan_root,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
        if proc.returncode not in {0, 1}:
            raise RuntimeError(f"Oxlint exited {proc.returncode}: {proc.stderr or proc.stdout}")
        findings = _count_batch(proc.stdout, len(batch), counts, show_findings=show_findings)
        if bool(findings) != (proc.returncode == 1):
            raise RuntimeError(
                f"Oxlint diagnostic count disagrees with exit status {proc.returncode}"
            )


def scan(repo_root: Path, *, show_findings: bool = False) -> dict[str, int]:
    """Return a count for each enabled JS/TS rule, or fail on incomplete scans."""
    paths = _source_paths(repo_root)
    rules = json.loads(_CONFIG.read_text(encoding="utf-8"))["rules"]
    counts = dict.fromkeys((f"ts/{rule}" for rule in rules), 0)
    if not paths:
        sys.stderr.write("anti-slop JS/TS: 0 findings in 0 files\n")
        return counts
    if not _OXLINT.is_file():
        raise RuntimeError(
            "Oxlint is not installed. Run npm ci --prefix scripts/ci/anti_slop_ts --ignore-scripts."
        )
    _check_input(repo_root, paths)
    # Factory's upstream test-file rule checks siblings with fs.existsSync.
    # A tracked-only tree keeps untracked tests from hiding findings locally.
    with tempfile.TemporaryDirectory(prefix="ai-agents-anti-slop-") as directory:
        scan_root = Path(directory)
        for path in paths:
            destination = scan_root / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(repo_root / path, destination)
        _scan_files(scan_root, paths, counts, show_findings=show_findings)
    sys.stderr.write(f"anti-slop JS/TS: {sum(counts.values())} findings in {len(paths)} files\n")
    return counts
