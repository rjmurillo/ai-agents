#!/usr/bin/env python3
# taste-lint: ignore complexity -- pre-existing debt, unlinted before the ADR-119 source classification
"""
package_skill.py - Creates a distributable .skill file

Validates a skill using quick_validate.py, then packages it into a .skill
file (zip format) for distribution.

Usage:
    python package_skill.py <path/to/skill-folder> [output-directory]

Exit codes: 0 packaged, 1 validation or packaging failed, 2 bad arguments.

Example:
    python package_skill.py ~/.claude/skills/my-skill
    python package_skill.py ~/.claude/skills/my-skill ./dist
"""

import argparse
import fnmatch
import os
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class PackageResult:
    """Result of packaging a skill."""

    success: bool
    message: str
    output_path: Path | None = None


def load_skillignore(skill_path: Path) -> list[str]:
    """Load .skillignore patterns from a skill directory."""
    ignore_file = skill_path / ".skillignore"
    if not ignore_file.exists():
        return []

    patterns: list[str] = []
    for line in ignore_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            patterns.append(stripped)
    return patterns


def is_ignored(file_path: Path, skill_path: Path, patterns: list[str]) -> bool:
    """Check whether a file should be excluded by .skillignore."""
    rel_path = str(file_path.relative_to(skill_path))
    name = file_path.name

    for pattern in patterns:
        if fnmatch.fnmatch(name, pattern):
            return True
        if fnmatch.fnmatch(rel_path, pattern):
            return True
        # Handle directory-style patterns like "assets/images"
        if rel_path.startswith(pattern + "/") or rel_path == pattern:
            return True
    return False


# Import validation from quick_validate
try:
    import _constants
    from quick_validate import split_frontmatter, validate_skill
except ImportError:
    # If running from different directory, try relative import
    import os

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _constants
    from quick_validate import split_frontmatter, validate_skill


_TOP_LEVEL_KEY = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]*)[ \t]*:", re.MULTILINE)


def upload_note(skill_text: str) -> str | None:
    """Name the frontmatter fields that a claude.ai or Skills API upload rejects.

    Returns:
        The note to print, or None when an upload accepts every field.
    """
    raw = split_frontmatter(skill_text).raw or ""
    rejected = sorted(set(_TOP_LEVEL_KEY.findall(raw)) - _constants.UPLOAD_PROPERTIES)
    if not rejected:
        return None
    return (
        f"Note: Claude Code reads this skill, but claude.ai uploads and the Skills API reject "
        f"these frontmatter fields: {', '.join(rejected)}. Remove them from the copy you upload."
    )


def _print_upload_note(skill_md: Path) -> None:
    note = upload_note(skill_md.read_text(encoding="utf-8"))
    if note:
        print(note, file=sys.stderr)


def package_skill(skill_path, output_dir=None) -> PackageResult:
    """
    Package a skill folder into a .skill file.

    Args:
        skill_path: Path to the skill folder
        output_dir: Optional output directory for the .skill file (defaults to current directory)

    Returns:
        PackageResult with success status, message, and output path
    """
    skill_path = Path(skill_path).resolve()

    # SECURITY: Validate path stays within allowed base directory (CWE-22)
    skills_root = os.path.realpath(str(Path.home() / ".claude" / "skills"))
    resolved = os.path.realpath(str(skill_path))
    if not resolved.startswith(skills_root + os.sep) and resolved != skills_root:
        return PackageResult(False, f"Path traversal detected: {skill_path}")

    # Validate skill folder exists
    if not skill_path.exists():
        return PackageResult(False, f"Skill folder not found: {skill_path}")

    if not skill_path.is_dir():
        return PackageResult(False, f"Path is not a directory: {skill_path}")

    # Validate SKILL.md exists
    skill_md = skill_path / "SKILL.md"
    if not skill_md.exists():
        return PackageResult(False, f"SKILL.md not found in {skill_path}")

    # Run validation before packaging
    print("🔍 Validating skill...")
    valid, message = validate_skill(skill_path)
    if not valid:
        return PackageResult(False, f"Validation failed: {message}")
    print(f"✅ {message}\n")
    _print_upload_note(skill_md)

    # Determine output location
    skill_name = skill_path.name
    if output_dir:
        output_path = Path(output_dir).resolve()
        # SECURITY: Validate output path stays within cwd (CWE-22)
        cwd_real = os.path.realpath(os.getcwd())
        output_real = os.path.realpath(str(output_path))
        if not output_real.startswith(cwd_real + os.sep) and output_real != cwd_real:
            return PackageResult(False, f"Path traversal detected: {output_dir}")
        output_path.mkdir(parents=True, exist_ok=True)
    else:
        output_path = Path.cwd()

    skill_filename = output_path / f"{skill_name}.skill"
    ignore_patterns = load_skillignore(skill_path)

    # Create the .skill file (zip format)
    try:
        with zipfile.ZipFile(skill_filename, "w", zipfile.ZIP_DEFLATED) as zipf:
            # Walk through the skill directory
            for file_path in skill_path.rglob("*"):
                if file_path.is_file():
                    # Skip common exclusions
                    if file_path.name.startswith(".") or "__pycache__" in str(file_path):
                        continue
                    # Apply explicit .skillignore patterns
                    if is_ignored(file_path, skill_path, ignore_patterns):
                        continue
                    # Calculate the relative path within the zip
                    arcname = file_path.relative_to(skill_path.parent)
                    zipf.write(file_path, arcname)
                    print(f"  Added: {arcname}")

        return PackageResult(
            True, f"Successfully packaged skill to: {skill_filename}", skill_filename
        )

    except Exception as e:
        return PackageResult(False, f"Error creating .skill file: {e}")


_HELP_EPILOG = """\
examples:
  %(prog)s my-skill
  %(prog)s my-skill dist

exit codes:
  0  packaged
  1  validation or packaging failed
  2  bad arguments
"""


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="package_skill.py",
        description=(
            "Validate a skill with quick_validate.py, then package it as a .skill zip file."
        ),
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("skill_folder", help="path to the skill folder")
    parser.add_argument(
        "output_directory", nargs="?", default=None, help="where to write the .skill file"
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    args = _build_parser().parse_args(argv)
    skill_path = args.skill_folder
    output_dir = args.output_directory

    print(f"📦 Packaging skill: {skill_path}")
    if output_dir:
        print(f"   Output directory: {output_dir}")
    print()

    result = package_skill(skill_path, output_dir)

    if result.success:
        print(f"\n✅ {result.message}")
        sys.exit(0)
    else:
        print(f"❌ {result.message}", file=sys.stderr)
        print("   Please fix the errors before packaging.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
