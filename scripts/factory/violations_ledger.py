"""Check the factory violation ledger.

The ledger at ``.project-toolkit/factory/violations.yaml`` records repeated
factory failures. Its closure rule is the reason this check exists: a fix that
lives only in prose does not close a violation. The schema next to the ledger
makes a ``closed`` entry name at least one ``enforcement`` path and the PR in
``closed_by``. This module adds the checks a schema cannot make: every path
exists, every enforcement path is an executable check and not prose, every
rule anchor is a real heading, and every date is a real calendar date.

Usage::

    uv run python -m scripts.factory.violations_ledger [--ledger PATH]

Exit codes: 0 the ledger is valid, 1 the ledger breaks a rule, 2 the ledger
or its schema cannot be read or parsed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, NotRequired, TypedDict, cast

import yaml
from jsonschema import Draft202012Validator

if TYPE_CHECKING:
    from scripts.factory.loop_core import Json

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LEDGER = REPO_ROOT / ".project-toolkit/factory/violations.yaml"
SCHEMA_PATH = REPO_ROOT / ".project-toolkit/factory/violations.schema.json"

# A test, script, or hook. A path with any other suffix, Markdown included, is
# prose or data and cannot close a violation. YAML counts only as a workflow or
# a hook configuration.
EXECUTABLE_SUFFIXES = frozenset({".py", ".ps1", ".psm1", ".js", ".mjs", ".ts"})
EXECUTABLE_YAML_DIR = ".github/workflows/"
EXECUTABLE_YAML_FILES = frozenset({"lefthook.yml", ".pre-commit-config.yaml"})
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*$", re.MULTILINE)


class Occurrence(TypedDict):
    """One dated occurrence of a violation."""

    date: str
    evidence: str
    refs: list[str]
    count: NotRequired[int]


class Violation(TypedDict):
    """One ledger entry, after the schema accepts it."""

    id: str
    title: str
    rule: str
    status: str
    occurrences: list[Occurrence]
    prose_fix: list[str]
    enforcement: list[str]
    closed_by: NotRequired[str]


class Ledger(TypedDict):
    """The whole ledger document."""

    schema: str
    violations: list[Violation]


def is_executable(path: str) -> bool:
    """Tell whether ``path`` names an executable check rather than prose or data.

    Args:
        path: A repository-relative path.

    Returns:
        True for a script, a test, a workflow, or a hook configuration.
    """
    suffix = Path(path).suffix.lower()
    is_hook_yaml = path.startswith(EXECUTABLE_YAML_DIR) or path in EXECUTABLE_YAML_FILES
    return suffix in EXECUTABLE_SUFFIXES or (suffix in {".yml", ".yaml"} and is_hook_yaml)


def _slug(heading: str) -> str:
    return re.sub(r"[^a-z0-9 -]", "", heading.lower()).replace(" ", "-")


def _rule_errors(entry: Violation, repo_root: Path) -> list[str]:
    path, _, anchor = entry["rule"].partition("#")
    target = repo_root / path
    if not target.is_file():
        return [f"{entry['id']}: rule file {path} does not exist"]
    slugs = {_slug(h) for h in HEADING.findall(target.read_text(encoding="utf-8"))}
    unknown = [anchor] if anchor and anchor not in slugs else []
    return [f"{entry['id']}: rule anchor #{a} is not a heading in {path}" for a in unknown]


def _date_errors(entry: Violation) -> list[str]:
    errors: list[str] = []
    for number, occurrence in enumerate(entry["occurrences"], start=1):
        try:
            date.fromisoformat(occurrence["date"])
        except ValueError:
            errors.append(
                f"{entry['id']} occurrence {number}: {occurrence['date']} is not a calendar date"
            )
    return errors


def _path_errors(entry: Violation, repo_root: Path) -> list[str]:
    paths = [*entry["prose_fix"], *entry["enforcement"]]
    missing = [
        f"{entry['id']}: path {p} does not exist" for p in paths if not (repo_root / p).is_file()
    ]
    prose = [
        f"{entry['id']}: enforcement path {p} is prose or data, not an executable check"
        for p in entry["enforcement"]
        if not is_executable(p)
    ]
    return missing + prose


def schema_errors(document: Json, schema: Json) -> list[str]:
    """Return one message per schema violation, sorted by location.

    Args:
        document: The parsed ledger.
        schema: The parsed JSON schema.

    Returns:
        Messages that name the failing location and the reason.
    """
    validator = Draft202012Validator(schema)
    located = [
        ("/".join(str(part) for part in e.absolute_path), e.message)
        for e in validator.iter_errors(document)
    ]
    return [f"{where or 'ledger'}: {message}" for where, message in sorted(located)]


def validate(document: Json, schema: Json, repo_root: Path = REPO_ROOT) -> list[str]:
    """Return every rule the ledger breaks; an empty list means it is valid.

    Args:
        document: The parsed ledger.
        schema: The parsed JSON schema.
        repo_root: The checkout that rule, prose, and enforcement paths resolve against.

    Returns:
        One message per broken rule.
    """
    # Semantic checks read typed fields, so they run only on a ledger the schema accepts.
    return schema_errors(document, schema) or _semantic_errors(cast("Ledger", document), repo_root)


def _semantic_errors(ledger: Ledger, repo_root: Path) -> list[str]:
    ids = [entry["id"] for entry in ledger["violations"]]
    errors = [f"{vid}: duplicate id" for vid in sorted({v for v in ids if ids.count(v) > 1})]
    for entry in ledger["violations"]:
        errors += (
            _rule_errors(entry, repo_root) + _date_errors(entry) + _path_errors(entry, repo_root)
        )
    return errors


def load(path: Path) -> Json:
    """Parse a YAML or JSON file.

    Args:
        path: The file to read.

    Returns:
        The parsed document.
    """
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return cast("Json", json.loads(text))
    return cast("Json", yaml.safe_load(text))


def main(argv: list[str] | None = None) -> int:
    """Check the ledger and print each broken rule.

    Args:
        argv: Command-line arguments, without the program name.

    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(description="Check the factory violation ledger.")
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    args = parser.parse_args(argv)
    try:
        document = load(args.ledger)
        schema = load(SCHEMA_PATH)
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(f"ERROR: cannot read the ledger or its schema: {error}", file=sys.stderr)
        return EXIT_CONFIG
    errors = validate(document, schema)
    for message in errors:
        print(f"ERROR: {message}", file=sys.stderr)
    if errors:
        return EXIT_LOGIC
    entries = cast("Ledger", document)["violations"]
    open_count = sum(entry["status"] == "open" for entry in entries)
    print(f"OK: {len(entries)} violation(s), {open_count} open")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
