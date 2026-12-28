#!/usr/bin/env python3
"""Audit skill modularity based on SkillsBench research findings.

SkillsBench (Feb 2026) measured skill shape against task-macro pass rate. Two to
three skills scored +19.0 pp against one skill's +18.0 pp, while four or more fell
to +10.1 pp. On length, standard beat compact (+21.5 vs +19.0 pp) and exhaustive
documentation collapsed to +0.7 pp. The finding is focused over exhaustive, not
shorter is always better. See references/modularity-guidelines.md.

This script audits all skills in .claude/skills/ and produces a report with
modularity scores and refactoring recommendations. Its length curve has two sides:
it subtracts 1 point per 10 lines above 300 and 1 point per 10 lines below 100, at
most 40 points above and 10 below. The lower side came from
https://github.com/rjmurillo/ai-agents/issues/4327.

Modularity scoring:
    - Lines: penalized above 300 and below 100; flagged above 300 (warning) and
      500 (oversized, unless the skill declares a size exception)
    - Section density: high h2 count relative to size signals mixed concerns
    - Progressive disclosure: rewarded for using scripts/, references/, templates/
    - Focus: penalized for excessive top-level sections (>10 h2 headings)

Usage:
    python skill_modularity_audit.py                    # every skill under .claude/skills
    python skill_modularity_audit.py --path skills      # every skill under skills/
    python skill_modularity_audit.py skills/my-skill/   # one skill

A path that itself holds a SKILL.md audits that one skill. Any other path is
treated as a directory of skills.

Exit codes follow ADR-035:
    0 - Success, at least one skill audited
    1 - Oversized skills found (CI mode)
    2 - Nothing audited: unsafe or missing path, no skills found under it, or
        every SKILL.md was unreadable (any unreadable SKILL.md in CI mode)

Related: Issue #1267 (SkillsBench-informed skill modularity audit)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent


def _load_has_size_exception():
    frontmatter_path = _SCRIPT_DIR / "frontmatter.py"
    if not frontmatter_path.is_file():
        raise ImportError(f"SkillForge frontmatter helper not found: {frontmatter_path}")
    spec = importlib.util.spec_from_file_location("skillforge_frontmatter", frontmatter_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load SkillForge frontmatter helper: {frontmatter_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.has_size_exception


has_size_exception = _load_has_size_exception()

DEFAULT_SKILLS_PATH = ".claude/skills"

# Thresholds aligned with skill_size.py
LINE_LIMIT: int = 500
LINE_WARNING: int = 300

# Modularity thresholds
MAX_H2_SECTIONS: int = 10
IDEAL_MAX_LINES: int = 300
# SkillsBench (Feb 2026) measured standard-length skills at +21.5 pp versus compact at
# +19.0 pp.  The scoring curve now has a floor at IDEAL_MIN_LINES: skills below this
# threshold are penalised symmetrically to skills above IDEAL_MAX_LINES.  The boundary
# is calibrated against this repo's own distribution (98 skills, p25=154, mean=238)
# rather than against the study's named buckets, which carry no numeric thresholds.
IDEAL_MIN_LINES: int = 100


@dataclass
class SkillAuditResult:
    """Audit result for a single skill."""

    name: str
    file_path: str
    line_count: int
    h2_count: int
    h3_count: int
    has_scripts: bool
    has_references: bool
    has_templates: bool
    has_modules: bool
    has_size_exception: bool
    modularity_score: int  # 0-100, higher is better
    rating: str  # "good", "warning", "oversized", "error"
    recommendations: list[str] = field(default_factory=list)


def _count_headings(content: str) -> tuple[int, int]:
    """Count h2 and h3 headings in markdown content."""
    h2 = len(re.findall(r"^## ", content, re.MULTILINE))
    h3 = len(re.findall(r"^### ", content, re.MULTILINE))
    return h2, h3


def _score_modularity(
    line_count: int,
    h2_count: int,
    has_scripts: bool,
    has_references: bool,
    has_templates: bool,
    has_modules: bool,
) -> int:
    """Calculate modularity score (0-100).

    Higher score means better modularity. Factors:
    - Size band: full marks inside [IDEAL_MIN_LINES, IDEAL_MAX_LINES]; penalty on both sides
    - Section focus: too many h2 sections reduce score
    - Progressive disclosure bonus: subdirectories add score
    """
    score = 100

    # Size penalty above ideal: -1 point per 10 lines above IDEAL_MAX_LINES
    if line_count > IDEAL_MAX_LINES:
        overage = line_count - IDEAL_MAX_LINES
        score -= min(overage // 10, 40)

    # Size penalty below ideal: -1 point per 10 lines below IDEAL_MIN_LINES.
    # SkillsBench measured standard length (+21.5 pp) above compact (+19.0 pp),
    # so very short skills should not score at par with standard-length ones.
    if line_count < IDEAL_MIN_LINES:
        shortfall = IDEAL_MIN_LINES - line_count
        score -= min(shortfall // 10, 40)

    # Section focus penalty: -3 per h2 above threshold
    if h2_count > MAX_H2_SECTIONS:
        score -= (h2_count - MAX_H2_SECTIONS) * 3

    # Progressive disclosure bonus
    if has_scripts:
        score += 5
    if has_references:
        score += 5
    if has_templates:
        score += 3
    if has_modules:
        score += 5

    return max(0, min(100, score))


def _generate_recommendations(result: SkillAuditResult) -> list[str]:
    """Generate refactoring recommendations for a skill."""
    recs: list[str] = []

    if result.line_count > LINE_LIMIT and not result.has_size_exception:
        recs.append(
            f"Exceeds {LINE_LIMIT}-line limit ({result.line_count} lines). "
            f"Extract reference material to references/ subdirectory."
        )

    if result.line_count > LINE_WARNING and not result.has_references:
        recs.append(
            "Add references/ subdirectory for lookup tables, examples, and detailed documentation."
        )

    if result.h2_count > MAX_H2_SECTIONS:
        recs.append(
            f"Has {result.h2_count} top-level sections (target: <={MAX_H2_SECTIONS}). "
            f"Consider splitting into focused sub-skills."
        )

    if result.line_count > LINE_WARNING and not result.has_scripts:
        recs.append("Extract procedural logic to scripts/ subdirectory.")

    return recs


def _error_result(skill_dir: Path, error_msg: str) -> SkillAuditResult:
    """Return a result representing an unreadable skill."""
    return SkillAuditResult(
        name=skill_dir.name,
        file_path=str(skill_dir / "SKILL.md"),
        line_count=0,
        h2_count=0,
        h3_count=0,
        has_scripts=False,
        has_references=False,
        has_templates=False,
        has_modules=False,
        has_size_exception=False,
        modularity_score=0,
        rating="error",
        recommendations=[error_msg],
    )


def audit_skill(skill_dir: Path) -> SkillAuditResult | None:
    """Audit a single skill directory.

    Returns None only when the directory has no SKILL.md (not a skill).
    Returns an error-rated result when SKILL.md exists but cannot be read.
    """
    skill_file = skill_dir / "SKILL.md"
    if not skill_file.exists():
        return None

    try:
        content = skill_file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Warning: Cannot read {skill_file}: {exc}", file=sys.stderr)
        return _error_result(skill_dir, f"Cannot read SKILL.md: {exc}")

    line_count = len(content.splitlines())
    h2_count, h3_count = _count_headings(content)
    has_exception = has_size_exception(content)

    has_scripts = (skill_dir / "scripts").is_dir()
    has_references = (skill_dir / "references").is_dir()
    has_templates = (skill_dir / "templates").is_dir()
    has_modules = (skill_dir / "modules").is_dir()

    modularity_score = _score_modularity(
        line_count,
        h2_count,
        has_scripts,
        has_references,
        has_templates,
        has_modules,
    )

    if line_count > LINE_LIMIT and not has_exception:
        rating = "oversized"
    elif line_count > LINE_WARNING or modularity_score < 60:
        rating = "warning"
    else:
        rating = "good"

    result = SkillAuditResult(
        name=skill_dir.name,
        file_path=str(skill_file),
        line_count=line_count,
        h2_count=h2_count,
        h3_count=h3_count,
        has_scripts=has_scripts,
        has_references=has_references,
        has_templates=has_templates,
        has_modules=has_modules,
        has_size_exception=has_exception,
        modularity_score=modularity_score,
        rating=rating,
    )
    result.recommendations = _generate_recommendations(result)
    return result


def audit_all_skills(skills_path: Path) -> list[SkillAuditResult]:
    """Audit every skill in a directory, or the one skill the path names.

    When skills_path itself holds a SKILL.md it is a skill directory and is
    audited alone. Otherwise each child directory with a SKILL.md is audited.
    """
    results: list[SkillAuditResult] = []
    if (skills_path / "SKILL.md").exists():
        single = audit_skill(skills_path)
        return [single] if single else results
    if not skills_path.is_dir():
        return results

    for skill_dir in sorted(skills_path.iterdir()):
        if not skill_dir.is_dir():
            continue
        result = audit_skill(skill_dir)
        if result:
            results.append(result)

    return results


def _print_recommendation_group(
    title: str,
    results: list[SkillAuditResult],
    *,
    sort_by_lines: bool = False,
) -> None:
    """Print one recommendation group when it has entries."""
    if not results:
        return

    print("-" * 60)
    print(title)
    print("-" * 60)
    ordered = sorted(results, key=lambda x: -x.line_count) if sort_by_lines else results
    for result in ordered:
        if result.rating == "error":
            print(f"  {result.name}: {result.file_path}")
        else:
            print(f"  {result.name}: {result.line_count} lines, score={result.modularity_score}")
        for recommendation in result.recommendations:
            print(f"    -> {recommendation}")
    print()


def print_report(results: list[SkillAuditResult]) -> None:
    """Print a human-readable audit report."""
    if not results:
        print("No skills found to audit.")
        return

    oversized = [r for r in results if r.rating == "oversized"]
    warnings = [r for r in results if r.rating == "warning"]
    good = [r for r in results if r.rating == "good"]
    errors = [r for r in results if r.rating == "error"]

    print("=" * 60)
    print("Skill Modularity Audit Report")
    print("=" * 60)
    print(f"Total skills: {len(results)}")
    print(f"Good:         {len(good)}")
    print(f"Warning:      {len(warnings)}")
    print(f"Oversized:    {len(oversized)}")
    if errors:
        print(f"Errors:       {len(errors)}")
    print()

    _print_recommendation_group("ERRORS (unreadable skills)", errors)
    _print_recommendation_group(
        "OVERSIZED (exceed 500-line limit)",
        oversized,
        sort_by_lines=True,
    )
    _print_recommendation_group(
        "WARNING (300-500 lines or low modularity score)",
        warnings,
        sort_by_lines=True,
    )

    print("-" * 60)
    print("ALL SKILLS (sorted by modularity score)")
    print("-" * 60)
    for r in sorted(results, key=lambda x: x.modularity_score):
        marker = {
            "oversized": "[!]",
            "warning": "[~]",
            "good": "[+]",
            "error": "[E]",
        }[r.rating]
        print(
            f"  {marker} {r.name:40s} "
            f"{r.line_count:4d} lines  "
            f"score={r.modularity_score:3d}  "
            f"h2={r.h2_count}"
        )
    print()


def build_parser() -> argparse.ArgumentParser:
    """Build argument parser."""
    parser = argparse.ArgumentParser(
        description="Audit skill modularity based on SkillsBench research.",
        epilog=(
            "Exit codes: 0 at least one skill audited, 1 oversized skills in "
            "--ci mode, 2 nothing audited (unsafe or missing path, no skills found, or "
            "unreadable SKILL.md)."
        ),
    )
    parser.add_argument(
        "skill_dir",
        nargs="?",
        default=None,
        help="Skill directory to audit (same argument as quick_validate.py). "
        "Cannot be combined with --path.",
    )
    parser.add_argument(
        "--path",
        default=None,
        help="Skills directory, or one skill directory holding SKILL.md (default: .claude/skills)",
    )
    parser.add_argument(
        "--ci",
        action="store_true",
        help="CI mode: exit non-zero if oversized skills found",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output results as JSON",
    )
    return parser


def validate_path_safety(raw_path: str) -> Path | None:
    """Validate a CLI path argument against traversal attacks (CWE-22).

    Allows absolute paths (resolved). Blocks '..' in relative paths.

    Returns:
        Resolved Path if safe, None if traversal detected or path invalid.
    """
    if not raw_path or "\x00" in raw_path:
        return None
    try:
        input_path = Path(raw_path)
        if input_path.is_absolute():
            return input_path.resolve()
        if ".." in input_path.parts:
            return None
        return (Path.cwd() / input_path).resolve()
    except (OSError, ValueError):
        return None


def _select_raw_path(skill_dir: str | None, path: str | None) -> str:
    """Pick the supplied path argument, falling back to the default only if none.

    An empty string is a supplied value, not a missing one. It must reach
    validate_path_safety and fail, so a gate with an unset variable cannot
    silently audit the default directory and pass.
    """
    if skill_dir is not None:
        return skill_dir
    if path is not None:
        return path
    return DEFAULT_SKILLS_PATH


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.skill_dir is not None and args.path is not None:
        parser.error("give either a skill directory or --path, not both")
    raw_path = _select_raw_path(args.skill_dir, args.path)

    skills_path = validate_path_safety(raw_path)
    if skills_path is None:
        print(
            f"Error: Invalid or unsafe path: '{raw_path}'.",
            file=sys.stderr,
        )
        return 2

    if not skills_path.is_dir():
        print(f"Skills directory not found: {skills_path}", file=sys.stderr)
        return 2

    results = audit_all_skills(skills_path)

    if not results:
        # Auditing nothing is a bad path, not a clean result: a gate pointed at
        # the wrong directory must not pass.
        print(
            f"No skills found under {skills_path} (0 examined). Pass a skills "
            "directory, or a skill directory that holds SKILL.md.",
            file=sys.stderr,
        )
        if args.json_output:
            print("[]")
        return 2

    if args.json_output:
        print(json.dumps([asdict(r) for r in results], indent=2))
    else:
        print_report(results)

    oversized = [r for r in results if r.rating == "oversized"]
    if oversized and args.ci:
        return 1

    # An unreadable SKILL.md is an error-rated result, not an audited skill.
    # When every result is one, nothing was audited. In CI mode a single
    # unreadable skill also fails, so a gate cannot pass over a skill it
    # could not read.
    unreadable = [r for r in results if r.rating == "error"]
    if unreadable and (args.ci or len(unreadable) == len(results)):
        print(
            f"Error: {len(unreadable)} of {len(results)} SKILL.md file(s) could not be read.",
            file=sys.stderr,
        )
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
