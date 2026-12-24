#!/usr/bin/env python3
"""Generate docs/agent-catalog.md from templates/agents/*.shared.md.

Reads each shared agent source under templates/agents/, parses its YAML
frontmatter for the agent description and role, derives the agent name from
the filename, counts the file's lines of code, and emits a single markdown
table to docs/agent-catalog.md.

The generated file is a derived artifact: templates/agents/ is the system of
record. Run this script and commit the output whenever an agent template
changes. scripts/validation/validate_agent_catalog.py regenerates to a buffer
and fails on drift so a stale catalog cannot ship.

Agent name is derived from the filename (the ``<name>.shared.md`` stem) because
the templates carry no ``name:`` field; the description and role come from the
frontmatter.

EXIT CODES (ADR-035):
  0  - Success (or --check passed with no drift)
  1  - Logic error (--check found drift)
  2  - Configuration error (templates directory missing)
  3  - External error (a template could not be read or parsed)

This generator follows the conventions in build/generate_agents.py.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

if TYPE_CHECKING:
    from collections.abc import Sequence

_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent

sys.path.insert(0, str(_SCRIPT_DIR / "scripts"))
sys.path.insert(0, str(_REPO_ROOT))

from agent_templates import RENDER_ERRORS, read_shared_source  # noqa: E402
from atomic_write import publish_bytes_preserving_mode  # noqa: E402

from scripts.hook_utilities.frontmatter_block import (  # noqa: E402
    FrontmatterStatus,
    parse_frontmatter,
)

_TEMPLATE_GLOB = "*.shared.md"
_OUTPUT_RELATIVE = Path("docs") / "agent-catalog.md"

_HEADER = (
    "# Agent Catalog\n"
    "\n"
    "> [!NOTE]\n"
    "> Generated file. Do not edit by hand.\n"
    "> Source: `templates/agents/*.shared.md`.\n"
    "> Regenerate: `uv run python build/generate_agent_catalog.py`.\n"
    "> Validated by: `scripts/validation/validate_agent_catalog.py`.\n"
    "\n"
    "Auto-generated index of every agent template under `templates/agents/`.\n"
    "Each row links the agent name to its role, line count, and description.\n"
    "Run `uv run python build/generate_agent_catalog.py` to refresh after a template\n"
    "change; CI fails if this file drifts from the templates.\n"
    "\n"
)

_TABLE_HEADER = "| Agent | Role | LOC | Description |\n| --- | --- | --- | --- |\n"


@dataclass(frozen=True, slots=True)
class AgentEntry:
    """One row of the catalog, derived from a single agent template."""

    name: str
    role: str
    loc: int
    description: str


class CatalogError(Exception):
    """A template could not be read or parsed."""


def _escape_cell(text: str) -> str:
    """Make ``text`` safe to place in a single markdown table cell.

    Collapses internal whitespace to single spaces and escapes the pipe so a
    description containing ``|`` cannot break the table structure.
    """
    collapsed = " ".join(text.split())
    return collapsed.replace("|", "\\|")


def _agent_name_from_path(template: Path) -> str:
    """Derive the agent name from a ``<name>.shared.md`` filename."""
    # Path.stem on "analyst.shared.md" yields "analyst.shared"; strip the
    # trailing ".shared" suffix the convention adds.
    name = template.name
    suffix = ".shared.md"
    if name.endswith(suffix):
        return name[: -len(suffix)]
    return template.stem


def _count_loc(content: str) -> int:
    """Count lines of code in the file content.

    Counts every line including frontmatter and blanks so the number is a
    stable, reproducible measure of template size. A trailing newline does not
    add a phantom empty line.
    """
    if not content:
        return 0
    normalized = content.replace("\r\n", "\n")
    lines = normalized.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return len(lines)


def _parse_frontmatter(content: str, template: Path) -> dict[str, object]:
    """Extract and parse the YAML frontmatter block.

    Uses ``scripts/hook_utilities/frontmatter_block.py`` for the fence and the
    YAML load; a repeated key keeps the last value, as ``yaml.safe_load`` does.

    Raises CatalogError if the file has no frontmatter, the YAML is invalid,
    or required catalog fields are malformed.
    """
    result = parse_frontmatter(content.replace("\r\n", "\n"), yaml, allow_duplicate_keys=True)
    if result.status in (FrontmatterStatus.ABSENT, FrontmatterStatus.UNTERMINATED):
        raise CatalogError(f"no YAML frontmatter found in {template}")
    if result.status is FrontmatterStatus.MALFORMED:
        detail = (result.error or "").removeprefix("invalid YAML frontmatter: ")
        raise CatalogError(f"invalid YAML frontmatter in {template}: {detail}")
    if result.status is FrontmatterStatus.NOT_A_MAPPING:
        raise CatalogError(f"frontmatter in {template} is not a mapping")
    return result.metadata or {}


def _require_frontmatter_string(frontmatter: dict[str, object], key: str, template: Path) -> str:
    """Return a required non-empty string field from template frontmatter."""
    value = frontmatter.get(key)
    if not isinstance(value, str):
        raise CatalogError(f"frontmatter field '{key}' in {template} must be a non-empty string")
    stripped = value.strip()
    if not stripped:
        raise CatalogError(f"frontmatter field '{key}' in {template} must be a non-empty string")
    return stripped


# Must stay in sync with _KNOWN_ROLES in scripts/openclaw_bridge.py and
# _KNOWN_ROLES in scripts/validation/validate_copilot_agent_frontmatter.py.
_KNOWN_ROLES = frozenset({"strategic", "coordinator", "executor", "support"})


def _require_role(frontmatter: dict[str, object], template: Path) -> str:
    """Return a role from the closed set, or raise CatalogError.

    The Copilot frontmatter validator constrains this field and this generator
    did not, so a typo passed here and rendered into docs/agent-catalog.md as
    though it were a real role. Two consumers disagreeing about what counts as
    valid is how a stale value survives one gate by going through the other.
    Refs #5130 review.
    """
    role = _require_frontmatter_string(frontmatter, "role", template)
    if role not in _KNOWN_ROLES:
        known = ", ".join(sorted(_KNOWN_ROLES))
        raise CatalogError(
            f"frontmatter field 'role' in {template} is {role!r}; expected one of: {known}"
        )
    return role


def build_entry(template: Path) -> AgentEntry:
    """Build a catalog entry from one agent template file."""
    try:
        content = read_shared_source(template)
    except (*RENDER_ERRORS, OSError) as exc:
        raise CatalogError(f"cannot read {template}: {exc}") from exc

    frontmatter = _parse_frontmatter(content, template)
    description = _require_frontmatter_string(frontmatter, "description", template)
    role = _require_role(frontmatter, template)

    return AgentEntry(
        name=_agent_name_from_path(template),
        role=role,
        loc=_count_loc(content),
        description=description,
    )


def collect_entries(templates_dir: Path) -> list[AgentEntry]:
    """Collect catalog entries for every template, sorted by agent name."""
    templates = sorted(templates_dir.glob(_TEMPLATE_GLOB))
    entries = [build_entry(template) for template in templates]
    return sorted(entries, key=lambda entry: entry.name)


def render_catalog(entries: Sequence[AgentEntry]) -> str:
    """Render the full markdown catalog from the collected entries."""
    rows = [
        f"| [{entry.name}](../templates/agents/{entry.name}.shared.md) "
        f"| {_escape_cell(entry.role)} "
        f"| {entry.loc} "
        f"| {_escape_cell(entry.description)} |"
        for entry in entries
    ]
    plural = "" if len(entries) == 1 else "s"
    count_line = f"\n_{len(entries)} agent template{plural} indexed._\n"
    table = _TABLE_HEADER + ("\n".join(rows) + "\n" if rows else "")
    return _HEADER + table + count_line


def generate(templates_dir: Path, output_path: Path) -> str:
    """Generate the catalog content from templates and write it to disk."""
    content = render_catalog(collect_entries(templates_dir))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    publish_bytes_preserving_mode(output_path, content.encode("utf-8"))
    return content


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        description="Generate docs/agent-catalog.md from templates/agents/*.shared.md.",
    )
    parser.add_argument(
        "--templates-path",
        type=Path,
        default=None,
        help="Path to templates/agents directory. Defaults to templates/agents/ in repo root.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output path. Defaults to docs/agent-catalog.md in repo root.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="CI mode: regenerate to a buffer and exit non-zero on drift; do not write.",
    )
    return parser


def _resolve_paths(args: argparse.Namespace) -> tuple[Path, Path]:
    """Resolve the templates directory and output path from parsed args."""
    if args.templates_path is not None:
        templates_dir = _resolve_cli_path(args.templates_path)
        candidate_agents_dir = templates_dir / "agents"
        if candidate_agents_dir.is_dir() and not any(templates_dir.glob(_TEMPLATE_GLOB)):
            templates_dir = candidate_agents_dir
    else:
        templates_dir = _REPO_ROOT / "templates" / "agents"

    output_path = (
        _resolve_cli_path(args.output)
        if args.output is not None
        else (_REPO_ROOT / _OUTPUT_RELATIVE)
    )
    return templates_dir, output_path


def _resolve_cli_path(path: Path) -> Path:
    """Resolve CLI paths relative to the repository root, not the caller CWD."""
    if path.is_absolute():
        return path.resolve()
    return (_REPO_ROOT / path).resolve()


def _run_check(templates_dir: Path, output_path: Path) -> int:
    """Compare the committed catalog to freshly generated content."""
    generated = render_catalog(collect_entries(templates_dir)).replace("\r\n", "\n")
    if not output_path.exists():
        print(f"MISSING: {output_path} does not exist", file=sys.stderr)
        print("To fix: uv run python build/generate_agent_catalog.py", file=sys.stderr)
        return 1

    committed = output_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if committed != generated:
        print(f"DRIFT: {output_path} differs from generated output", file=sys.stderr)
        print("To fix: uv run python build/generate_agent_catalog.py", file=sys.stderr)
        return 1

    print(f"OK: {output_path} matches templates/agents/")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for catalog generation. Returns an ADR-035 exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    templates_dir, output_path = _resolve_paths(args)

    if not templates_dir.is_dir():
        print(f"Error: templates directory not found: {templates_dir}", file=sys.stderr)
        return 2

    try:
        if args.check:
            return _run_check(templates_dir, output_path)
        generate(templates_dir, output_path)
    except (CatalogError, OSError, UnicodeDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 3

    print(f"Generated: {output_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
