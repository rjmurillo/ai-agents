"""Check the factory violation ledger.

The ledger at ``.project-toolkit/factory/violations.yaml`` records repeated
factory failures. Its closure rule is the reason this check exists: a fix that
lives only in prose does not close a violation. A ``closed`` entry must name at
least one executable check in ``enforcement``, and no prose file may stand in
for one.

Usage::

    uv run python -m scripts.factory.violations_ledger [--ledger PATH]

Exit codes: 0 the ledger is valid, 1 the ledger breaks a rule, 2 the ledger
cannot be read or parsed.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

import yaml

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LEDGER = REPO_ROOT / ".project-toolkit/factory/violations.yaml"

SCHEMA = "factory-violations/v1"
STATUSES = frozenset({"open", "closed"})
ID_PATTERN = re.compile(r"^V\d{3}$")
PR_URL = re.compile(r"^https://github\.com/[^/]+/[^/]+/pull/\d+$")

# Executable checks. A path with any other suffix, Markdown included, is prose
# or data and cannot close a violation.
EXECUTABLE_SUFFIXES = frozenset({".py", ".ps1", ".psm1", ".js", ".mjs", ".ts", ".yml", ".yaml"})
EXECUTABLE_YAML_DIRS = (".github/workflows/",)
EXECUTABLE_YAML_FILES = frozenset({"lefthook.yml", ".pre-commit-config.yaml"})


def _is_executable(path: str) -> bool:
    suffix = Path(path).suffix.lower()
    if suffix not in EXECUTABLE_SUFFIXES:
        return False
    if suffix in {".yml", ".yaml"}:
        return path.startswith(EXECUTABLE_YAML_DIRS) or path in EXECUTABLE_YAML_FILES
    return True


def _heading_slugs(text: str) -> set[str]:
    slugs: set[str] = set()
    for line in text.splitlines():
        match = re.match(r"^#{1,6}\s+(.*?)\s*$", line)
        if match:
            slug = re.sub(r"[^a-z0-9 -]", "", match.group(1).lower()).replace(" ", "-")
            slugs.add(slug)
    return slugs


def _check_rule(prefix: str, rule: object, repo_root: Path) -> list[str]:
    if not isinstance(rule, str) or not rule:
        return [f"{prefix}: rule must name a checked-in file"]
    path, _, anchor = rule.partition("#")
    target = repo_root / path
    if not target.is_file():
        return [f"{prefix}: rule file {path} does not exist"]
    if anchor and anchor not in _heading_slugs(target.read_text(encoding="utf-8")):
        return [f"{prefix}: rule anchor #{anchor} is not a heading in {path}"]
    return []


def _check_occurrences(prefix: str, occurrences: object) -> list[str]:
    if not isinstance(occurrences, list) or not occurrences:
        return [f"{prefix}: occurrences must be a non-empty list"]
    errors: list[str] = []
    for index, item in enumerate(occurrences):
        where = f"{prefix} occurrence {index + 1}"
        if not isinstance(item, dict):
            errors.append(f"{where}: must be a mapping")
            continue
        try:
            date.fromisoformat(str(item.get("date")))
        except ValueError:
            errors.append(f"{where}: date must be an ISO date (YYYY-MM-DD)")
        count = item.get("count", 1)
        if not isinstance(count, int) or isinstance(count, bool) or count < 1:
            errors.append(f"{where}: count must be a positive integer")
        if not isinstance(item.get("evidence"), str) or not item["evidence"].strip():
            errors.append(f"{where}: evidence must be non-empty text")
        refs = item.get("refs")
        if (
            not isinstance(refs, list)
            or not refs
            or not all(isinstance(r, str) and r for r in refs)
        ):
            errors.append(f"{where}: refs must list at least one link")
    return errors


def _check_paths(prefix: str, field: str, paths: object, repo_root: Path) -> list[str]:
    if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
        return [f"{prefix}: {field} must be a list of repository paths"]
    return [
        f"{prefix}: {field} path {p} does not exist" for p in paths if not (repo_root / p).is_file()
    ]


def _check_closure(prefix: str, entry: dict[str, Any]) -> list[str]:
    enforcement = entry.get("enforcement") or []
    if entry.get("status") != "closed":
        if entry.get("closed_by") is not None:
            return [f"{prefix}: an open violation must not carry closed_by"]
        return []
    errors: list[str] = []
    if not enforcement:
        errors.append(
            f"{prefix}: a closed violation needs at least one executable check in enforcement"
        )
    errors.extend(
        f"{prefix}: enforcement path {p} is prose or data, not an executable check"
        for p in enforcement
        if isinstance(p, str) and not _is_executable(p)
    )
    if not isinstance(entry.get("closed_by"), str) or not PR_URL.match(entry["closed_by"]):
        errors.append(
            f"{prefix}: a closed violation needs closed_by set to the PR URL that added the check"
        )
    return errors


def validate(ledger: object, repo_root: Path = REPO_ROOT) -> list[str]:
    """Return every rule the ledger breaks; an empty list means it is valid.

    Args:
        ledger: The parsed YAML document.
        repo_root: The checkout that rule, prose, and enforcement paths resolve against.

    Returns:
        One message per broken rule.
    """
    if not isinstance(ledger, dict):
        return ["ledger: top level must be a mapping"]
    errors: list[str] = []
    if ledger.get("schema") != SCHEMA:
        errors.append(f"ledger: schema must be {SCHEMA}")
    entries = ledger.get("violations")
    if not isinstance(entries, list):
        return [*errors, "ledger: violations must be a list"]
    seen: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"violation {index + 1}: must be a mapping")
            continue
        vid = entry.get("id")
        prefix = str(vid) if isinstance(vid, str) else f"violation {index + 1}"
        if not isinstance(vid, str) or not ID_PATTERN.match(vid):
            errors.append(f"{prefix}: id must match V<three digits>")
        elif vid in seen:
            errors.append(f"{prefix}: duplicate id")
        else:
            seen.add(vid)
        if not isinstance(entry.get("title"), str) or not entry["title"].strip():
            errors.append(f"{prefix}: title must be non-empty text")
        if entry.get("status") not in STATUSES:
            errors.append(f"{prefix}: status must be one of {sorted(STATUSES)}")
        errors.extend(_check_rule(prefix, entry.get("rule"), repo_root))
        errors.extend(_check_occurrences(prefix, entry.get("occurrences")))
        errors.extend(_check_paths(prefix, "prose_fix", entry.get("prose_fix", []), repo_root))
        errors.extend(_check_paths(prefix, "enforcement", entry.get("enforcement", []), repo_root))
        errors.extend(_check_closure(prefix, entry))
    return errors


def load(path: Path) -> object:
    """Parse the ledger file.

    Args:
        path: The ledger path.

    Returns:
        The parsed YAML document.

    Raises:
        OSError: The file cannot be read.
        yaml.YAMLError: The file is not valid YAML.
    """
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    """Check the ledger and print each broken rule.

    Args:
        argv: Command-line arguments, without the program name.

    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    args = parser.parse_args(argv)
    try:
        ledger = load(args.ledger)
    except (OSError, yaml.YAMLError) as error:
        print(f"ERROR: cannot read {args.ledger}: {error}", file=sys.stderr)
        return EXIT_CONFIG
    errors = validate(ledger)
    for message in errors:
        print(f"ERROR: {message}", file=sys.stderr)
    if errors:
        return EXIT_LOGIC
    entries = ledger["violations"] if isinstance(ledger, dict) else []
    open_count = sum(1 for e in entries if e.get("status") == "open")
    print(f"OK: {len(entries)} violation(s), {open_count} open")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
