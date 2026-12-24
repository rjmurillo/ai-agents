#!/usr/bin/env python3
"""Investigate historical context of existing code or patterns.

Performs git archaeology, PR/ADR search, and dependency analysis
to document why something exists before proposing changes.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ADR-047 keeps this bootstrap inline because imports need sys.path first.
# This file's own plugin lib wins when it holds the path helper, so a foreign or
# older plugin root in the environment cannot shadow it. The environment root is
# the fallback for a script copied outside its plugin.
_PLUGIN_ROOT = os.environ.get("COPILOT_PLUGIN_ROOT") or os.environ.get("CLAUDE_PLUGIN_ROOT")
# Chained .parent stops at the filesystem root, where parents[3] raises IndexError.
_LIB_DIR = Path(__file__).resolve().parent.parent.parent.parent / "lib"
_PATH_HELPER = Path("hook_utilities", "path_safety.py")
if _PLUGIN_ROOT and not (_LIB_DIR / _PATH_HELPER).is_file():
    _LIB_DIR = Path(_PLUGIN_ROOT) / "lib"

if os.path.isdir(_LIB_DIR) and (_LIB_DIR / _PATH_HELPER).is_file():
    if str(_LIB_DIR) not in sys.path:
        sys.path.insert(0, str(_LIB_DIR))
    from hook_utilities.path_safety import validate_path_no_traversal
else:
    # A standalone copy has no plugin lib. Keep the CWE-22 guard on with the same
    # rules and messages as hook_utilities.path_safety;
    # test_standalone_guard_matches_the_shared_helper compares the two.
    def validate_path_no_traversal(path: Path, context: str = "path") -> Path:
        """Reject '..' and any relative path that resolves outside the cwd.

        Returns:
            The resolved path.

        Raises:
            PermissionError: The path breaks either rule.
        """
        reason = None
        if ".." in str(path):
            reason = "contains prohibited '..' sequence"
        elif not path.is_absolute() and not path.resolve().is_relative_to(Path.cwd().resolve()):
            reason = "resolves outside the working directory"
        if reason:
            message = f"Path traversal attempt detected in {context}: '{path}' {reason}."
            raise PermissionError(message)
        return path.resolve()


@dataclass
class InvestigationResult:
    """Result of a Chesterton's Fence investigation."""

    target: str
    proposed_change: str
    origin_commit: str = ""
    origin_date: str = ""
    origin_author: str = ""
    origin_message: str = ""
    related_prs: list[str] = field(default_factory=list)
    related_adrs: list[str] = field(default_factory=list)
    dependents: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


_GIT_FLAG_ALLOWLIST = frozenset(
    {"log", "grep", "show", "diff", "rev-parse", "rev-list", "ls-files", "cat-file"}
)
"""Git subcommands the script is permitted to invoke.

Allowlisting the leading positional protects against future callers
slipping in destructive verbs (push, reset, fetch, clone) or transport
options (`--upload-pack=`, `--exec=`) that git itself treats as
arbitrary command execution. Read-only verbs only.
"""


def run_git(args: list[str]) -> str:
    """Run a git command and return stdout.

    Defense-in-depth against semgrep ``dangerous-subprocess-use-tainted-env-args``:
    ``args`` originates from internal callers in this script (not env or
    HTTP), but we still validate the leading subcommand against
    :data:`_GIT_FLAG_ALLOWLIST` and reject any token that begins with
    ``--upload-pack=`` or ``--exec=`` (git's two known argv-level RCE
    vectors). List-form subprocess.run blocks shell metacharacter
    injection at the OS level; the allowlist blocks git-level abuse.
    """
    if not args or args[0] not in _GIT_FLAG_ALLOWLIST:
        raise ValueError(f"run_git: subcommand {args[0] if args else '(empty)'!r} not in allowlist")
    for tok in args[1:]:
        if isinstance(tok, str) and (tok.startswith("--upload-pack=") or tok.startswith("--exec=")):
            raise ValueError(f"run_git: forbidden git option {tok!r}")
    # List form (CWE-78 shell injection blocked) + read-only verb allowlist
    # + transport-flag denylist + 30s timeout. Defense-in-depth complete.
    result = subprocess.run(  # nosemgrep: dangerous-subprocess-use-tainted-env-args
        ["git"] + args,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return result.stdout.strip()


def find_origin_commit(target: str) -> tuple[str, str, str, str]:
    """Find when a file or pattern was first introduced.

    Returns:
        Tuple of (commit_hash, date, author, message)
    """
    path = Path(target)
    if path.exists():
        log_output = run_git(
            [
                "log",
                "--diff-filter=A",
                "--follow",
                "--format=%H%x00%aI%x00%an%x00%s",
                "--",
                target,
            ]
        )
        if log_output:
            lines = log_output.strip().split("\n")
            last_line = lines[-1]
            parts = last_line.split("\x00", 3)
            if len(parts) == 4:
                return parts[0], parts[1], parts[2], parts[3]

    return "", "", "", ""


def find_recent_changes(target: str, limit: int = 5) -> list[str]:
    """Find recent commits that modified the target."""
    log_output = run_git(
        [
            "log",
            "-n",
            str(limit),
            "--format=%h %aI %s",
            "--",
            target,
        ]
    )
    if log_output:
        return log_output.strip().split("\n")
    return []


def _read_utf8_adr(adr_file: Path) -> str:
    """Read an ADR as UTF-8 and identify the file when decoding fails."""
    try:
        return adr_file.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise UnicodeError(f"Cannot decode ADR file '{adr_file}' as UTF-8: {error}") from error


def find_related_adrs(target: str) -> list[str]:
    """Search ADR files for references to the target."""
    adrs_dir = Path(".project-toolkit/architecture")
    if not adrs_dir.exists():
        return []

    target_name = Path(target).stem
    related = []
    for adr_file in sorted(adrs_dir.glob("ADR-*.md")):
        content = _read_utf8_adr(adr_file)
        if target_name in content or target in content:
            title_match = re.search(r"^# (.+)$", content, re.MULTILINE)
            title = title_match.group(1) if title_match else adr_file.name
            related.append(f"{adr_file.name}: {title}")

    return related


_DEPENDENT_PATHSPECS = (
    # Docs and configuration
    "*.md",
    "*.yaml",
    "*.yml",
    # Scripts
    "*.bash",
    "*.ps1",
    "*.psm1",
    "*.py",
    "*.rb",
    "*.sh",
    # JavaScript and TypeScript
    "*.cjs",
    "*.js",
    "*.jsx",
    "*.mjs",
    "*.ts",
    "*.tsx",
    # Other source languages
    "*.c",
    "*.cc",
    "*.cpp",
    "*.cs",
    "*.go",
    "*.h",
    "*.hpp",
    "*.java",
    "*.kt",
    "*.php",
    "*.rs",
    "*.swift",
)
"""Tracked files that `find_dependents` searches.

JSON and JSONL stay out: they are mostly data and logs, and their hits bury the
source files that break when the target changes.
"""


def find_dependents(target: str) -> list[str]:
    """Find files that reference the target."""
    target_path = Path(target)
    search_term = target_path.stem if target_path.exists() else target

    # `git grep -e <pattern> --` treats the term as a literal regex pattern,
    # never as a flag (the `-e` and `--` separator both prevent flag
    # interpretation). List form blocks shell injection. 30s timeout
    # bounds blocking. search_term is used as a needle, not as a path.
    result = subprocess.run(  # nosemgrep: dangerous-subprocess-use-tainted-env-args
        ["git", "grep", "-l", "-e", search_term, "--", *_DEPENDENT_PATHSPECS],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if result.returncode == 0 and result.stdout.strip():
        files = result.stdout.strip().split("\n")
        # './helper.js' and 'helper.js' name the same file.
        cwd = Path.cwd()
        return [f for f in files if cwd / f != cwd / target]
    return []


def investigate(target: str, proposed_change: str) -> InvestigationResult:
    """Run a full Chesterton's Fence investigation."""
    result = InvestigationResult(target=target, proposed_change=proposed_change)

    commit, date, author, message = find_origin_commit(target)
    result.origin_commit = commit
    result.origin_date = date
    result.origin_author = author
    result.origin_message = message

    if not commit:
        result.warnings.append(
            f"Could not find origin commit for '{target}'. "
            "File may be untracked or the target may not be a file path."
        )

    result.related_adrs = find_related_adrs(target)
    result.dependents = find_dependents(target)

    if result.dependents:
        result.warnings.append(
            f"Found {len(result.dependents)} files referencing this target. "
            "Changes may have cascading effects."
        )

    return result


def generate_report(result: InvestigationResult) -> str:
    """Generate a markdown investigation report from results."""
    # Resolve the report template relative to this skill so it works in both the
    # source repo and a vendored plugin install (issue #2050). The template
    # ships inside the skill at ``chestertons-fence/templates/``.
    template_path = (
        Path(__file__).resolve().parent.parent / "templates" / "chestertons-fence-investigation.md"
    )
    if not template_path.exists():
        return _generate_inline_report(result)

    try:
        report = template_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise UnicodeError(
            f"Cannot decode report template '{template_path}' as UTF-8: {error}"
        ) from error
    report = report.replace("[Component/System Name]", result.target)

    return report + _generate_findings_appendix(result)


def _generate_inline_report(result: InvestigationResult) -> str:
    """Generate a report without using the template."""
    lines = [
        f"# Chesterton's Fence Investigation: {result.target}",
        "",
        "## Proposed Change",
        "",
        result.proposed_change,
        "",
        "## Git Archaeology",
        "",
    ]

    if result.origin_commit:
        lines.extend(
            [
                f"- **Origin commit**: {result.origin_commit}",
                f"- **Date**: {result.origin_date}",
                f"- **Author**: {result.origin_author}",
                f"- **Message**: {result.origin_message}",
            ]
        )
    else:
        lines.append("- No origin commit found.")

    lines.extend(["", "## Related ADRs", ""])
    if result.related_adrs:
        for adr in result.related_adrs:
            lines.append(f"- {adr}")
    else:
        lines.append("- None found.")

    lines.extend(["", "## Dependents", ""])
    if result.dependents:
        for dep in result.dependents:
            lines.append(f"- {dep}")
    else:
        lines.append("- None found.")

    if result.warnings:
        lines.extend(["", "## Warnings", ""])
        for warning in result.warnings:
            lines.append(f"- {warning}")

    return "\n".join(lines) + "\n"


def _generate_findings_appendix(result: InvestigationResult) -> str:
    """Generate an appendix with automated findings."""
    lines = [
        "",
        "---",
        "",
        "## Automated Findings (investigate.py)",
        "",
        f"**Target**: {result.target}",
        f"**Proposed Change**: {result.proposed_change}",
        "",
        "### Git Archaeology",
        "",
    ]

    if result.origin_commit:
        lines.extend(
            [
                f"- **Origin commit**: `{result.origin_commit[:12]}`",
                f"- **Date**: {result.origin_date}",
                f"- **Author**: {result.origin_author}",
                f"- **Message**: {result.origin_message}",
            ]
        )
    else:
        lines.append("- No origin commit found.")

    lines.extend(["", "### Related ADRs", ""])
    if result.related_adrs:
        for adr in result.related_adrs:
            lines.append(f"- {adr}")
    else:
        lines.append("- None found.")

    lines.extend(["", "### Dependents", ""])
    if result.dependents:
        for dep in result.dependents:
            lines.append(f"- `{dep}`")
    else:
        lines.append("- None found.")

    if result.warnings:
        lines.extend(["", "### Warnings", ""])
        for warning in result.warnings:
            lines.append(f"- {warning}")

    return "\n".join(lines) + "\n"


_HELP_EPILOG = """\
examples:
  %(prog)s --target app/validate.py --change "remove unused validation"
  %(prog)s --target docs/adr-005.md --change "allow bash scripts" --format json

exit codes:
  0  investigation report printed
  1  target path contains '..' or resolves outside the working directory, or an
     ADR or the report template is not UTF-8
"""


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Investigate historical context before changing existing systems",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=_HELP_EPILOG,
    )

    parser.add_argument(
        "--target",
        required=True,
        help="File path, ADR number, or component to investigate",
    )
    parser.add_argument(
        "--change",
        required=True,
        help="Description of the proposed change",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text)",
    )

    args = parser.parse_args()

    try:
        validate_path_no_traversal(Path(args.target), "target")
    except PermissionError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    try:
        result = investigate(args.target, args.change)
    except UnicodeError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    if args.format == "json":
        output = {
            "target": result.target,
            "proposed_change": result.proposed_change,
            "origin": {
                "commit": result.origin_commit,
                "date": result.origin_date,
                "author": result.origin_author,
                "message": result.origin_message,
            },
            "related_adrs": result.related_adrs,
            "dependents": result.dependents,
            "warnings": result.warnings,
        }
        print(json.dumps(output, indent=2))
    else:
        try:
            report = generate_report(result)
        except UnicodeError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        print(report)

    return 0


if __name__ == "__main__":
    sys.exit(main())
