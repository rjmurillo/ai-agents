#!/usr/bin/env python3
# taste-lint: ignore file-size -- git diff-line helpers added for #4007 pushed
# this file past 500 lines, and the #7483 opt-in helpers added to it. They
# cannot be extracted without circular imports: they depend on git_root,
# _GIT_TIMEOUT_SECONDS, is_safe_path, and subprocess, all defined here. A
# further split is tracked separately.
"""Core types, utilities, and git helpers for the golden-principles scanner.

Split from ``scan_principles.py`` (issue #4028). Rule checkers and the CLI
entry point remain in ``scan_principles.py``; this module holds the shared
foundations that do not change when rules are added or modified.

Exit codes from ``scan_principles.py``:
    0 = clean, 1 = script error, 10 = violations detected.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

# ADR-047 keeps this bootstrap inline because imports need sys.path first.
# This file's own plugin lib wins when it holds the shared frontmatter parser,
# so a foreign or older plugin root in the environment cannot shadow it. The
# environment root is the fallback for a script copied outside its plugin.
_PLUGIN_ROOT = os.environ.get("COPILOT_PLUGIN_ROOT") or os.environ.get("CLAUDE_PLUGIN_ROOT")
_LIB_DIR = Path(__file__).resolve().parents[3] / "lib"
if _PLUGIN_ROOT and not os.path.isfile(_LIB_DIR / "hook_utilities" / "frontmatter_block.py"):
    _LIB_DIR = Path(_PLUGIN_ROOT) / "lib"

if not os.path.isdir(_LIB_DIR):
    _MISSING_LIB_MESSAGE = (
        "Expected portability helper lib directory not found: "
        f"{_LIB_DIR}. Set COPILOT_PLUGIN_ROOT or CLAUDE_PLUGIN_ROOT to the "
        "plugin root, or run from an ai-agents checkout."
    )
    raise RuntimeError(_MISSING_LIB_MESSAGE)
if str(_LIB_DIR) not in sys.path:
    sys.path.insert(0, str(_LIB_DIR))

from hook_utilities.frontmatter_block import FrontmatterStatus, split_frontmatter  # noqa: E402
from hook_utilities.scan_rules import parse_scan_rules  # noqa: E402

__all__ = [
    "AGENT_REQUIRED_SECTIONS",
    "ALL_RULES",
    "EXIT_ERROR",
    "EXIT_SUCCESS",
    "EXIT_VIOLATIONS",
    "FIRST_PARTY_ACTIONS",
    "GOVERNANCE_DOC",
    "REPO_POLICY_RULES",
    "REQUIRED_SKILL_FIELDS",
    "SHA_PIN_PATTERN",
    "SUPPRESSION_PATTERN",
    "TAG_PIN_PATTERN",
    "_ALLOWED_MODEL_ALIASES",
    "_COST_EXCEPTION_ALIASES",
    "_MODEL_FIELD_RE",
    "FrontmatterStatus",
    "ScanResult",
    "Violation",
    "as_advisory",
    "base_adopts_principles",
    "check_agent_definition",
    "check_script_language",
    "check_skill_model_adr080",
    "get_diff_files",
    "get_repo_files",
    "git_root",
    "has_suppression",
    "is_safe_path",
    "parse_scan_rules",
    "read_file_lines",
    "repo_adopts_principles",
    "run_git",
    "split_frontmatter",
]

EXIT_SUCCESS = 0
EXIT_ERROR = 1
EXIT_VIOLATIONS = 10

SUPPRESSION_PATTERN = re.compile(
    r"#\s*golden-principle:\s*ignore\s+([\w-]+)",
    re.IGNORECASE,
)

ALL_RULES = (
    "script-language",
    "skill-frontmatter",
    "agent-definition",
    "yaml-logic",
    "actions-pinned",
)

REQUIRED_SKILL_FIELDS = ("name", "version", "description", "license")

# ADR-111: agents inherit the host model by default, so model is not required.
AGENT_REQUIRED_SECTIONS = ("description",)
# ADR-080: skills inherit the harness model by default; model: is optional.
# When present it must be a bare rolling alias (no versioned id) with a
# model-rationale: field. Versioned ids like claude-opus-4-6 are forbidden.
# Per ADR-080 rule 3, model-rationale is a cost exception: only an alias
# priced below the harness default qualifies; in practice that is haiku.
_ALLOWED_MODEL_ALIASES: frozenset[str] = frozenset({"sonnet", "opus", "haiku"})
_COST_EXCEPTION_ALIASES: frozenset[str] = frozenset({"haiku"})
_MODEL_FIELD_RE = re.compile(r"^model:\s*(.*?)\s*$", re.MULTILINE)


# Path markers used to scope rules to their file-type domain. Defined once and
# reused by every checker so the marker appears a single time, keeping the
# upstream-path portability ratchet (issue #2050) at its existing baseline
# instead of growing one ref per checker.
_SKILLS_PATH_MARKER = ".claude/skills/"
_AGENTS_PATH_MARKER = ".claude/agents/"
_WORKFLOWS_PATH_MARKER = ".github/workflows/"

# SHA pattern for pinned actions
SHA_PIN_PATTERN = re.compile(r"uses:\s+[\w-]+/[\w.-]+@([a-f0-9]{40})")
TAG_PIN_PATTERN = re.compile(r"uses:\s+([\w-]+/[\w.-]+)@(v[\d.]+|[\w.-]+)")
FIRST_PARTY_ACTIONS = {"actions/checkout", "actions/setup-python", "actions/setup-node"}

# Bound git subprocess calls so a hung or wedged git process cannot stall the
# diff-scope pre-flight indefinitely.
_GIT_TIMEOUT_SECONDS = 30


@dataclass
class Violation:
    """A detected principle violation with remediation."""

    rule: str
    principle: str
    severity: str
    file: str
    line: int
    message: str
    remediation: str

    def to_dict(self) -> dict[str, str | int]:
        """Serialize fields in their declared order."""
        result: dict[str, str | int] = asdict(self)
        return result


@dataclass
class ScanResult:
    """Scan result container."""

    files_scanned: int = 0
    applicable_files: int = 0
    violations: list[Violation] = field(default_factory=list)
    principles_adopted: bool = True

    @property
    def error_count(self) -> int:
        return sum(1 for v in self.violations if v.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for v in self.violations if v.severity == "warning")


def is_safe_path(filepath: str) -> bool:
    """Check if a path is safe from path traversal attacks (CWE-22)."""
    return os.path.isabs(filepath) or ".." not in Path(filepath).parts


def _path_parts(filepath: str) -> tuple[str, ...]:
    """Return path components with Windows separators normalized."""
    return Path(filepath.replace("\\", "/")).parts


def _marker_parts(marker: str) -> tuple[str, ...]:
    """Return path marker components without adding duplicate path literals."""
    return tuple(marker.strip("/").split("/"))


def _has_path_parts(filepath: str, marker: tuple[str, ...]) -> bool:
    """Return True when marker appears as contiguous path components."""
    parts = _path_parts(filepath)
    width = len(marker)
    return any(parts[index : index + width] == marker for index in range(len(parts) - width + 1))


def read_file_lines(filepath: str) -> list[str]:
    """Read file lines, returning empty list on error."""
    try:
        with open(filepath, encoding="utf-8", errors="replace") as f:
            return f.readlines()
    except OSError:
        return []


def has_suppression(lines: list[str], rule: str) -> bool:
    """Check if file has a suppression comment for the given rule."""
    matches = (SUPPRESSION_PATTERN.search(line) for line in lines[:10])
    return any(match is not None and match.group(1) == rule for match in matches)


def get_repo_files(directory: str) -> list[str]:
    """Collect files, skipping hidden dirs except .claude, .agents, .project-toolkit, .github."""
    files = []
    for root, dirs, filenames in os.walk(directory):
        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".") or d in {".claude", ".agents", ".project-toolkit", ".github"}
        ]
        for filename in filenames:
            filepath = os.path.join(root, filename)
            if is_safe_path(filepath):
                files.append(filepath)
    return sorted(files)


def run_git(
    args: list[str], *, subject: str, unavailable: str, suffix: str = "", cwd: str | None = None
) -> str:
    """Run git with the shared timeout and return its standard output.

    Args:
        args: Arguments after ``git``.
        subject: Command label for the timeout and failure messages.
        unavailable: Message for the case that git is not installed.
        suffix: Text placed after the label in the timeout and failure messages.
        cwd: Directory to run in, or None for the current directory.

    Returns:
        The standard output text of the git command.

    Raises:
        RuntimeError: git is unavailable, times out, or exits non-zero.
    """
    try:
        result = subprocess.run(
            ["git", *args],
            capture_output=True,
            check=True,
            cwd=cwd,
            encoding="utf-8",
            errors="replace",
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(unavailable) from exc
    except subprocess.TimeoutExpired as exc:
        message = f"{subject} timed out{suffix}"
        raise RuntimeError(message) from exc
    except subprocess.CalledProcessError as exc:
        message = f"{subject} failed{suffix} (exit {exc.returncode})"
        raise RuntimeError(message) from exc
    return result.stdout


def git_root(*, cwd: str | None = None) -> str:
    """Return the absolute path of the git working tree root.

    A failure of git (unavailable, timeout, or a command failure such as a run
    outside a repository) surfaces as ``RuntimeError`` from ``run_git``.
    Surfacing it stops the gate from silently anchoring diff paths to the wrong
    place and scanning zero files.

    Returns:
        The absolute path of the git working tree root.
    """
    return run_git(
        ["rev-parse", "--show-toplevel"],
        cwd=cwd,
        subject="git rev-parse --show-toplevel",
        unavailable="git is not available to compute --diff-scope",
    ).strip()


def get_diff_files(base: str) -> list[str]:
    """Collect files changed in the diff against a base branch.

    Derives the list from `git diff --name-only <base>...HEAD`. Path traversal
    candidates (CWE-22) are dropped, paths are anchored to the git root so they
    resolve regardless of the process working directory, and the result is
    sorted.

    Git is unavailable or the diff command fails (for example an unknown base):
    ``run_git`` raises ``RuntimeError``. A git failure must not be mistaken for
    an empty diff, which would let a standards pre-flight pass without scanning.

    Returns:
        Sorted absolute paths of the changed files that pass the path safety check.

    Raises:
        ValueError: ``base`` is empty or starts with ``-`` (CWE-88 argument
            injection: a leading dash would be parsed by git as an option).
    """
    if not base or base.startswith("-"):
        message = f"invalid --diff-scope base: {base!r}"
        raise ValueError(message)
    root = git_root()
    stdout = run_git(
        ["diff", "--name-only", f"{base}...HEAD"],
        subject="git diff",
        unavailable="git is not available to compute --diff-scope",
        suffix=f" for base {base!r}",
    )
    files = [f for f in stdout.splitlines() if f]
    return sorted(os.path.join(root, f) for f in files if is_safe_path(f))


def _parse_hunk_header(header: str) -> tuple[int, int]:
    """Parse a unified-diff hunk header and return (start_line, line_count).

    The header format is ``@@ -a,b +c,d @@`` where ``c`` is the starting line
    in the new file and ``d`` is the number of lines in the hunk.  A missing
    comma means the hunk is exactly one line (implicit count of 1).
    """
    match = re.search(r"\+(\d+)(?:,(\d+))?", header)
    if not match:
        return 0, 0
    start = int(match.group(1))
    count = int(match.group(2)) if match.group(2) is not None else 1
    return start, count


def _run_git_diff(base: str) -> str:
    """Return the unified-diff output for *base*...HEAD.

    A git failure surfaces as ``RuntimeError`` from ``run_git`` so callers can
    treat an error as non-empty (fail safe: report violations rather than
    silently skip them).

    Returns:
        The unified diff text with zero context lines.

    Raises:
        ValueError: ``base`` is empty or starts with ``-``.
    """
    if not base or base.startswith("-"):
        message = f"invalid --diff-scope base: {base!r}"
        raise ValueError(message)
    return run_git(
        ["diff", "-U0", f"{base}...HEAD"],
        subject="git diff",
        unavailable="git is not available to compute diff lines",
        suffix=f" for base {base!r}",
        cwd=git_root(),
    )


def get_diff_line_numbers(base: str) -> dict[str, set[int]]:
    """Return a mapping of absolute file path to changed line numbers.

    Each value is the set of *new-file* line numbers that appear in a unified
    diff hunk for that file against ``base...HEAD``.  Only added or context
    lines are counted; removed lines (prefixed with ``-``) are not in the new
    file and are excluded.

    When ``base`` is empty or ``None`` the function returns an empty dict so
    callers treat every line as changed (no filtering).
    """
    if not base:
        return {}
    raw = _run_git_diff(base)
    result: dict[str, set[int]] = {}
    current_file: str | None = None
    current_line = 0
    root = git_root()
    for line in raw.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            path = path.removeprefix("b/")
            abs_path = os.path.join(root, path)
            current_file = abs_path if is_safe_path(path) else None
            current_line = 0
        elif line.startswith("@@ "):
            start, _ = _parse_hunk_header(line)
            current_line = start
        elif current_file is not None and line.startswith("-"):
            pass  # removed line; no position in new file
        elif current_file is not None:
            if current_line > 0:
                result.setdefault(current_file, set()).add(current_line)
            current_line += 1
    return result


# Re-export path-marker helpers for use by checkers in scan_principles.py.
# These are module-private in spirit but must be visible to the sibling module.


def check_script_language(filepath: str, lines: list[str]) -> list[Violation]:
    """GP-001: No new .sh or .bash files."""
    suffix = Path(filepath).suffix
    if suffix not in {".sh", ".bash"}:
        return []
    if has_suppression(lines, "script-language"):
        return []
    return [
        Violation(
            rule="script-language",
            principle="GP-001",
            severity="error",
            file=filepath,
            line=0,
            message=f"Shell script detected: {Path(filepath).name}",
            remediation=(
                "AGENT_REMEDIATION: Convert this shell script to Python per ADR-042.\n"
                "  1. Create a new Python file with the same base name\n"
                "  2. Use subprocess.run() for shell commands that have no Python equivalent\n"
                "  3. Use pathlib.Path for file operations\n"
                "  4. Add argparse for CLI arguments\n"
                "  5. Delete the original shell script"
            ),
        )
    ]


# GP-001 enforces the toolkit repository's own ADR-042 (Python-first scripts).
# A repository adopts that policy by carrying the governance document at its
# root. Elsewhere the rule reports a warning, never an error, so /review does
# not block a consumer repository on a policy it never adopted (issue #7483).
GOVERNANCE_DOC = ".agents/governance/golden-principles.md"
REPO_POLICY_RULES = frozenset({"script-language"})


def repo_adopts_principles(root: str | None) -> bool:
    """Return True when the repository root carries the governance document."""
    return root is not None and Path(root, GOVERNANCE_DOC).is_file()


def base_adopts_principles(base: str) -> bool:
    """Return True when the diff base commit carries the governance document.

    A branch that deletes the document must not exempt its own changes, so a
    diff-scoped scan treats the repository as adopting when either side does.
    ``base`` was already validated by ``get_diff_files``. Any git failure
    reads as "not adopted at base"; HEAD is still checked by the caller.
    """
    try:
        result = subprocess.run(
            ["git", "cat-file", "-e", f"{base}:{GOVERNANCE_DOC}"],
            capture_output=True,
            check=False,
            cwd=git_root(),
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def as_advisory(violation: Violation) -> Violation:
    """Downgrade a repository-policy violation to an advisory warning."""
    return replace(
        violation,
        severity="warning",
        remediation=(
            "AGENT_REMEDIATION: Advisory only. This repository has no "
            f"{GOVERNANCE_DOC}, so the golden-principles {violation.rule} policy "
            "does not bind it. No change is required."
        ),
    )


def check_skill_model_adr080(filepath: str, frontmatter: str) -> list[Violation]:
    """ADR-080: validate model field in skill frontmatter when present.

    Blank values, versioned ids, non-cost-exception aliases, and aliases
    missing a rationale are all errors. Returns [] when model is absent or valid.
    """
    model_match = _MODEL_FIELD_RE.search(frontmatter)
    if not model_match:
        return []
    model_value = model_match.group(1).strip()
    if not model_value:
        return [
            Violation(
                rule="skill-frontmatter",
                principle="GP-003",
                severity="error",
                file=filepath,
                line=1,
                message=(
                    "SKILL.md model field violates ADR-080: blank value;"
                    " omit the model: field to inherit the harness default"
                ),
                remediation=(
                    "AGENT_REMEDIATION: Per ADR-080, omitting model: inherits the harness"
                    " default, which is the correct default for skills.\n"
                    "  Remove the empty model: line."
                ),
            )
        ]
    if model_value not in _ALLOWED_MODEL_ALIASES:
        return [
            Violation(
                rule="skill-frontmatter",
                principle="GP-003",
                severity="error",
                file=filepath,
                line=1,
                message=(
                    f"SKILL.md model field violates ADR-080: '{model_value}' is a versioned"
                    " id; use a rolling alias (sonnet / opus / haiku) or omit the field"
                ),
                remediation=(
                    "AGENT_REMEDIATION: Per ADR-080, skills must not carry a versioned"
                    " model id.\n"
                    "  Remove the model: field to inherit the harness default, or use a"
                    " rolling alias with a cost rationale:\n"
                    "    model: haiku\n"
                    "    model-rationale: Cost-sensitive; haiku suffices for this task."
                ),
            )
        ]
    if model_value not in _COST_EXCEPTION_ALIASES:
        return [
            Violation(
                rule="skill-frontmatter",
                principle="GP-003",
                severity="error",
                file=filepath,
                line=1,
                message=(
                    f"SKILL.md model field violates ADR-080: '{model_value}' is not a"
                    " cost-exception alias; per ADR-080 rule 3, only 'haiku' resolves"
                    " to a version priced below the harness default"
                ),
                remediation=(
                    "AGENT_REMEDIATION: Per ADR-080 rule 3, model-rationale is a cost"
                    " exception only for haiku.\n"
                    "  Omit the model: field to inherit the harness default, or replace"
                    " with haiku if this skill needs cost-tier pricing:\n"
                    "    model: haiku\n"
                    "    model-rationale: Cost-sensitive; haiku suffices for this task."
                ),
            )
        ]
    if "model-rationale:" not in frontmatter:
        return [
            Violation(
                rule="skill-frontmatter",
                principle="GP-003",
                severity="error",
                file=filepath,
                line=1,
                message=(
                    f"SKILL.md model field violates ADR-080: alias '{model_value}'"
                    " requires a model-rationale: field"
                ),
                remediation=(
                    "AGENT_REMEDIATION: Per ADR-080, a rolling alias requires a cost"
                    " rationale.\n"
                    "  Add model-rationale: explaining why this skill uses a cheaper"
                    " model:\n"
                    "    model-rationale: Cost-sensitive; haiku suffices for this task."
                ),
            )
        ]
    return []


def check_agent_definition(filepath: str, lines: list[str]) -> list[Violation]:
    """GP-004: Agent definitions must have required frontmatter."""
    if (
        not filepath.endswith(".md")
        or not _has_path_parts(filepath, _marker_parts(_AGENTS_PATH_MARKER))
        or Path(filepath).name == "CLAUDE.md"
        or has_suppression(lines, "agent-definition")
    ):
        return []

    split = split_frontmatter("".join(lines))
    if split.status is FrontmatterStatus.ABSENT:
        return [
            Violation(
                rule="agent-definition",
                principle="GP-004",
                severity="error",
                file=filepath,
                line=1,
                message="Agent definition missing YAML frontmatter",
                remediation=(
                    "AGENT_REMEDIATION: Add YAML frontmatter with required fields.\n"
                    "  ---\n"
                    "  name: agent-name\n"
                    "  description: What the agent does\n"
                    "  ---"
                ),
            )
        ]

    if not split.found:
        return []

    frontmatter = split.raw
    missing = [f for f in AGENT_REQUIRED_SECTIONS if f"{f}:" not in frontmatter]
    if missing:
        return [
            Violation(
                rule="agent-definition",
                principle="GP-004",
                severity="warning",
                file=filepath,
                line=1,
                message=f"Agent definition missing fields: {', '.join(missing)}",
                remediation=(
                    "AGENT_REMEDIATION: Add the missing frontmatter fields:\n"
                    + "\n".join(f"  {f}: <value>" for f in missing)
                ),
            )
        ]
    return []


_SKILLS_PATH_PARTS = _marker_parts(_SKILLS_PATH_MARKER)
_AGENTS_PATH_PARTS = _marker_parts(_AGENTS_PATH_MARKER)
_WORKFLOWS_PATH_PARTS = _marker_parts(_WORKFLOWS_PATH_MARKER)
