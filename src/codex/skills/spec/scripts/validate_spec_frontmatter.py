#!/usr/bin/env python3
"""Validate spec frontmatter against the canonical spec schema enums.

Canonical source: ``references/spec-schemas.md`` of this skill (S-003 requirement,
S-004 design, S-005 task). The enum sets and id patterns below conform to that
schema. ``tests/skills/spec/test_validate_spec_frontmatter_conformance.py``
reads the schema and fails when any constant differs, so this file carries no
copy of the schema's tables.

Stricter/looser/different than canonical: this validator checks frontmatter
enum membership, required-field presence, and id pattern only. It does NOT
check cross-file traceability (orphan detection), date ordering, or section
completeness; those remain the responsibility of the spec author and the
existing traceability tooling. It is therefore looser than the full schema and
never blocks on anything the schema marks optional.

Exit codes (AGENTS.md contract): 0 = all valid, 1 = one or more validation
failures (logic), 2 = configuration error (no input, unreadable file).

Usage:
    validate_spec_frontmatter.py FILE [FILE ...]
"""

from __future__ import annotations

import argparse
import importlib
import os
import re
import sys
from pathlib import Path

# ADR-047 keeps this bootstrap inline because imports need sys.path first.
# This file's own plugin lib wins when it holds the shared frontmatter parser,
# so a foreign or older plugin root in the environment cannot shadow it. The
# environment root is the fallback for a script copied outside its plugin.
_PLUGIN_ROOT = os.environ.get("COPILOT_PLUGIN_ROOT") or os.environ.get("CLAUDE_PLUGIN_ROOT")
_LIB_DIR = Path(__file__).resolve().parents[3] / "lib"
if _PLUGIN_ROOT and not (_LIB_DIR / "hook_utilities" / "frontmatter_block.py").is_file():
    _LIB_DIR = Path(_PLUGIN_ROOT) / "lib"

if not _LIB_DIR.is_dir():
    _LIB_MISSING = (
        "Expected portability helper lib directory not found: "
        f"{_LIB_DIR}. Set COPILOT_PLUGIN_ROOT or CLAUDE_PLUGIN_ROOT to the "
        "plugin root, or run from an ai-agents checkout."
    )
    raise RuntimeError(_LIB_MISSING)
if str(_LIB_DIR) not in sys.path:
    sys.path.insert(0, str(_LIB_DIR))

split_frontmatter = importlib.import_module("hook_utilities.frontmatter_block").split_frontmatter

# --- Enum contracts, checked against references/spec-schemas.md -------

_STATUS_BY_TYPE: dict[str, frozenset[str]] = {
    "requirement": frozenset({"draft", "review", "approved", "implemented", "rejected"}),
    "design": frozenset({"draft", "review", "approved", "implemented", "rejected"}),
    "task": frozenset({"todo", "in-progress", "blocked", "done", "cancelled"}),
}
_PRIORITY = frozenset({"P0", "P1", "P2"})
_CATEGORY = frozenset({"functional", "non-functional", "constraint"})
_COMPLEXITY = frozenset({"XS", "S", "M", "L", "XL"})
_ID_PATTERN: dict[str, re.Pattern[str]] = {
    "requirement": re.compile(r"^REQ-\d{3}$"),
    "design": re.compile(r"^DESIGN-\d{3}$"),
    "task": re.compile(r"^TASK-\d{3}$"),
}

# Required frontmatter fields per type (schema "Required = Yes" rows).
_REQUIRED: dict[str, tuple[str, ...]] = {
    "requirement": ("type", "id", "title", "status", "priority", "category", "created", "updated"),
    "design": ("type", "id", "title", "status", "priority", "related", "created", "updated"),
    "task": (
        "type",
        "id",
        "title",
        "status",
        "priority",
        "complexity",
        "related",
        "created",
        "updated",
    ),
}

_VALID_TYPES = frozenset(_STATUS_BY_TYPE)


class SpecValidation:
    """Result of validating one spec file's frontmatter."""

    def __init__(self, path: str) -> None:
        """Start an empty result for one file.

        Args:
            path: The spec file the result describes.
        """
        self._path = path
        self._errors: list[str] = []
        self._config_error = False

    @property
    def path(self) -> str:
        """Return the spec file the result describes.

        Returns:
            The path given at construction.
        """
        return self._path

    @property
    def errors(self) -> list[str]:
        """Return the recorded validation errors.

        Returns:
            The live error list. Append to it to record an error.
        """
        return self._errors

    @property
    def config_error(self) -> bool:
        """Report whether the validator could not read the file.

        Returns:
            True when the file was unreadable.
        """
        return self._config_error

    def mark_config_error(self) -> None:
        """Record that the file could not be read."""
        self._config_error = True

    @property
    def ok(self) -> bool:
        """Report whether the file has no validation error.

        Returns:
            True when no error was recorded.
        """
        return not self._errors


def _strip_scalar(value: str) -> str:
    """Normalize a scalar frontmatter value.

    A quoted value is returned with its quotes removed and its contents intact,
    so an inner ``#`` (e.g. ``title: "Spec #2001"``) is preserved. An unquoted
    value has a trailing `` # inline comment`` stripped.

    Args:
        value: The raw scalar text after the colon.

    Returns:
        The normalized scalar.
    """
    if value and value[0] in "\"'":
        quote = value[0]
        end = value.find(quote, 1)
        if end != -1:
            return value[1:end]
    return re.sub(r"\s+#.*$", "", value).strip()


def extract_frontmatter(text: str) -> dict[str, str] | None:
    """Return the leading YAML frontmatter as a flat key->scalar map.

    Only scalar (single-line ``key: value``) fields are captured; list fields
    such as ``related`` are recorded as present with a sentinel non-empty value
    so required-field checks pass. Returns None when no complete frontmatter block
    is found (absent, or never closed). The fence rule is
    ``hook_utilities.frontmatter_block.split_frontmatter``.

    Args:
        text: The full spec file text.

    Returns:
        The key to scalar map, or None when no complete block exists.
    """
    split = split_frontmatter(text)
    if not split.found:
        return None
    fields: dict[str, str] = {}
    current_key: str | None = None
    for line in split.raw.splitlines():
        if re.match(r"^[ \t]*-\s+", line) and current_key is not None:
            # A list item under the most recent key: mark the key present.
            fields.setdefault(current_key, "[]")
            fields[current_key] = "[present]"
            continue
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*):[ \t]*(.*)$", line)
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()
        # Strip surrounding quotes and (for unquoted values) inline comments.
        value = _strip_scalar(value)
        current_key = key
        fields[key] = value
    return fields


def _check_enum(
    result: SpecValidation, fields: dict[str, str], key: str, allowed: frozenset[str]
) -> None:
    value = fields.get(key, "")
    # An empty or empty-list value is left to the required-field check.
    if value and value != "[]":
        if value == "[present]":
            result.errors.append(
                f"{key} must be a scalar value, not a list; allowed: {', '.join(sorted(allowed))}"
            )
        elif value not in allowed:
            result.errors.append(
                f"{key}={value!r} is not a valid value; allowed: {', '.join(sorted(allowed))}"
            )


def validate_fields(path: str, fields: dict[str, str]) -> SpecValidation:
    """Validate a parsed frontmatter map against the per-type schema.

    Args:
        path: The spec file the fields came from.
        fields: The parsed frontmatter map.

    Returns:
        The validation result for the file.
    """
    result = SpecValidation(path=path)
    spec_type = fields.get("type", "")
    if spec_type not in _VALID_TYPES:
        result.errors.append(
            f"type={spec_type!r} is not a valid spec type; allowed: {', '.join(sorted(_VALID_TYPES))}"
        )
        return result  # cannot validate type-specific rules without a valid type

    for required in _REQUIRED[spec_type]:
        value = fields.get(required, "")
        if not value or value in {"[]", "null"}:
            result.errors.append(f"missing required field {required!r} for type {spec_type!r}")

    _check_enum(result, fields, "status", _STATUS_BY_TYPE[spec_type])
    _check_enum(result, fields, "priority", _PRIORITY)
    if spec_type == "requirement":
        _check_enum(result, fields, "category", _CATEGORY)
    elif spec_type == "task":
        _check_enum(result, fields, "complexity", _COMPLEXITY)

    spec_id = fields.get("id", "")
    if spec_id and not _ID_PATTERN[spec_type].match(spec_id):
        result.errors.append(
            f"id={spec_id!r} does not match {_ID_PATTERN[spec_type].pattern} for type {spec_type!r}"
        )
    return result


def validate_file(path: str) -> SpecValidation:
    """Read and validate one spec file.

    Args:
        path: The spec file to read.

    Returns:
        The validation result, with config_error set when the file is unreadable.
    """
    result = SpecValidation(path=path)
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        # Unreadable input is a configuration error (exit 2), not a logic
        # failure (exit 1), per the module exit-code contract above.
        result.errors.append(f"cannot read file: {exc}")
        result.mark_config_error()
        return result
    fields = extract_frontmatter(text)
    if fields is None:
        result.errors.append("no YAML frontmatter block found (file must open with a --- fence)")
        return result
    return validate_fields(path, fields)


_HELP_EPILOG = """\
examples:
  %(prog)s spec.md
  %(prog)s specs/REQ-001.md specs/DESIGN-001.md

exit codes:
  0  all valid
  1  one or more validation failures
  2  no input, or an unreadable file
"""


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="validate_spec_frontmatter.py",
        description=(
            "Validate requirement, design, and task spec frontmatter against the "
            "canonical enums, required fields, and id patterns. Read-only. "
            "Prints one [PASS] or [FAIL] line per file on stdout."
        ),
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("files", nargs="*", metavar="FILE", help="spec file to validate")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(argv).files
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    if not args:
        print("usage: validate_spec_frontmatter.py FILE [FILE ...]", file=sys.stderr)
        return 2

    any_failed = False
    any_config_error = False
    for path in args:
        result = validate_file(path)
        if result.ok:
            print(f"[PASS] {path}")
        else:
            if result.config_error:
                any_config_error = True
            else:
                any_failed = True
            for err in result.errors:
                print(f"[FAIL] {path}: {err}")
    if any_config_error:
        return 2
    return 1 if any_failed else 0


if __name__ == "__main__":
    sys.exit(main())
