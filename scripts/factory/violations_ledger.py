"""Check the factory violation ledger.

The ledger at ``.project-toolkit/factory/violations.yaml`` records repeated
factory failures. Its closure rule is the reason this check exists: a fix that
lives only in prose does not close a violation. The schema next to the ledger
makes a ``closed`` entry name at least one ``enforcement`` path and a PR of
this repository in ``closed_by``. This module adds the checks a schema cannot
make: ids run from V001 with no gap, so an entry cannot quietly disappear;
every path is a regular file inside the checkout; every enforcement path is a
test, a hook, or a workflow, or a script that a hook or a workflow runs; every
enforcement path names its violation ID outside a comment; every rule anchor
is a real Markdown heading; and every date is a real calendar date.

The check runs offline. It cannot tell that the ``closed_by`` PR merged or
that a test asserts the rule it names; review checks both.

Usage::

    uv run python -m scripts.factory.violations_ledger [--ledger PATH] [--repo-root DIR]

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
# prose or data and cannot close a violation. YAML counts only as a workflow
# GitHub runs (top level of the workflows directory) or the lefthook config.
EXECUTABLE_SUFFIXES = frozenset({".py", ".ps1", ".psm1", ".js", ".mjs", ".ts"})
WORKFLOW = re.compile(r"^\.github/workflows/[^/]+\.ya?ml$")
HOOK_CONFIG = "lefthook.yml"
HEADING = re.compile(r"^#{1,6}[ \t]+(.*?)[ \t]*$", re.MULTILINE)
FENCE = re.compile(r"^(```|~~~).*?^\1", re.MULTILINE | re.DOTALL)
# The checker and its own test name every violation ID in fixtures, so they
# can never stand in as the enforcement for one.
SELF_CHECKS = frozenset(
    {"scripts/factory/violations_ledger.py", "tests/factory/test_violations_ledger.py"}
)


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
    return Path(path).suffix.lower() in EXECUTABLE_SUFFIXES or _is_runner(path)


def _is_runner(path: str) -> bool:
    return path == HOOK_CONFIG or WORKFLOW.match(path) is not None


def _is_wired(path: str, repo_root: Path) -> bool:
    """Tell whether something runs ``path``: pytest, lefthook, or a workflow.

    Returns:
        True for a test module, a runner file, or a file a runner names.
    """
    name = Path(path).name
    if _is_runner(path) or (path.startswith("tests/") and name.startswith("test_")):
        return True
    runners = [repo_root / HOOK_CONFIG, *sorted((repo_root / ".github/workflows").glob("*.y*ml"))]
    mention = re.compile(rf"(?<![\w./-]){re.escape(path)}(?![\w/-])")
    return any(
        mention.search(line)
        for runner in runners
        if runner.is_file()
        for line in _code_lines(runner.read_text(encoding="utf-8"))
    )


def _code_lines(text: str) -> list[str]:
    stripped = (line.strip() for line in text.splitlines())
    return [line for line in stripped if not line.startswith(("#", "//"))]


def _names_outside_comment(vid: str, text: str) -> bool:
    return any(vid in line for line in _code_lines(text))


def _slug(heading: str) -> str:
    return re.sub(r"[^a-z0-9 _-]", "", heading.lower()).replace(" ", "-")


def _contained(repo_root: Path, path: str) -> str | None:
    """Resolve ``path`` inside the checkout.

    Returns:
        The repository-relative POSIX path, or None when the path is a
        symlink, leaves the checkout, or names no regular file.
    """
    candidate = repo_root / path
    root = repo_root.resolve()
    resolved = candidate.resolve()
    inside = resolved.is_relative_to(root) and resolved.is_file()
    return resolved.relative_to(root).as_posix() if inside and not candidate.is_symlink() else None


def _rule_errors(entry: Violation, repo_root: Path) -> list[str]:
    path, _, anchor = entry["rule"].partition("#")
    real = _contained(repo_root, path)
    if not real or Path(real).suffix != ".md":
        return [f"{entry['id']}: rule file {path} is not a Markdown file inside the checkout"]
    text = FENCE.sub("", (repo_root / real).read_text(encoding="utf-8"))
    slugs = {_slug(h) for h in HEADING.findall(text)}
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
    vid = entry["id"]
    paths = [*entry["prose_fix"], *entry["enforcement"]]
    resolved = {p: _contained(repo_root, p) for p in paths}
    errors = [
        f"{vid}: path {p} is not a regular file inside the checkout"
        for p in paths
        if not resolved[p]
    ]
    checks = [(p, real) for p in entry["enforcement"] if (real := resolved[p])]
    for p, real in checks:
        if not is_executable(real) or real in SELF_CHECKS:
            errors.append(f"{vid}: enforcement path {p} is prose or data, not an executable check")
        elif not _is_wired(real, repo_root):
            errors.append(
                f"{vid}: enforcement path {p} is not a test, a hook, or a workflow,"
                " and no hook or workflow runs it"
            )
        elif not _names_outside_comment(vid, (repo_root / real).read_text(encoding="utf-8")):
            errors.append(
                f"{vid}: enforcement path {p} does not name {vid} outside a comment,"
                " so it is not tied to this violation"
            )
    return errors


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
    expected = [f"V{number:03d}" for number in range(1, len(ids) + 1)]
    # A gap means an entry was deleted; history stays in the ledger, closed or open.
    errors = [] if ids == expected else [f"ledger: ids must run {', '.join(expected)} in order"]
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
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    try:
        document = load(args.ledger)
        errors = validate(document, load(SCHEMA_PATH), args.repo_root)
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(
            f"ERROR: cannot read the ledger, its schema, or a cited file: {error}", file=sys.stderr
        )
        return EXIT_CONFIG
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
