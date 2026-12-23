#!/usr/bin/env python3
# taste-lint: ignore complexity -- pre-existing debt, unlinted before the ADR-119 source classification
# taste-lint: ignore file-size (ruff format pushed this file past 500 lines)
"""
discover_skills.py - Scan all skill sources and build a searchable index

Part of the skillrecommender skill.

Responsibilities:
- Scan custom skills, superpowers, and plugin marketplaces
- Scan plugin-installed skills: CLAUDE_PLUGIN_ROOT, COPILOT_PLUGIN_ROOT, the
  skills folder that holds this script, --extra-root, SKILLFORGE_EXTRA_ROOTS
- Extract skill metadata (name, triggers, keywords, domain)
- Keep one entry per skill name, from the lowest-priority-number source
- Build searchable JSON index for fast matching

Usage:
    python discover_skills.py
    python discover_skills.py --verbose
    python discover_skills.py --output custom_path.json
    python discover_skills.py --extra-root /opt/plugins/acme/skills

Exit Codes:
    0  - Success
    1  - General failure
    3  - Every skill source is missing and no skill was found. The folder that
         holds this script is always a source, so the CLI does not reach this
         code while that folder exists.
"""

import argparse
import json
import os
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from _inflection import has_term as _has_term
from _packs import sibling_pack_roots

# ADR-047 keeps this bootstrap inline because imports need sys.path first.
# This file's own plugin lib wins when it holds the shared frontmatter parser,
# so a foreign or older plugin root in the environment cannot shadow it. The
# environment root is the fallback for a script copied outside its plugin.
_PLUGIN_ROOT = os.environ.get("COPILOT_PLUGIN_ROOT") or os.environ.get("CLAUDE_PLUGIN_ROOT")
_LIB_DIR = Path(__file__).resolve().parents[3] / "lib"
if _PLUGIN_ROOT and not os.path.isfile(_LIB_DIR / "hook_utilities" / "frontmatter_block.py"):
    _LIB_DIR = Path(_PLUGIN_ROOT) / "lib"

if not os.path.isdir(_LIB_DIR):
    raise RuntimeError(
        "Expected portability helper lib directory not found: "
        f"{_LIB_DIR}. Set COPILOT_PLUGIN_ROOT or CLAUDE_PLUGIN_ROOT to the "
        "plugin root, or run from an ai-agents checkout."
    )
if str(_LIB_DIR) not in sys.path:
    sys.path.insert(0, str(_LIB_DIR))

from hook_utilities.frontmatter_block import load_frontmatter, split_frontmatter  # noqa: E402

# Import shared constants (optional - used for validation if available)
try:
    from _constants import SEMVER_REGEX, VALID_AGENT_TYPES

    HAS_CONSTANTS = True
except ImportError:
    HAS_CONSTANTS = False
    SEMVER_REGEX = r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-(0|[1-9][0-9]*|[0-9]*[a-zA-Z-][0-9a-zA-Z-]*)(\.(0|[1-9][0-9]*|[0-9]*[a-zA-Z-][0-9a-zA-Z-]*))*)?(\+[0-9a-zA-Z-]+(\.[0-9a-zA-Z-]+)*)?\Z"
    VALID_AGENT_TYPES = {"Explore", "Plan", "general-purpose"}


# ===========================================================================
# RESULT TYPES
# ===========================================================================


@dataclass
class Result:
    """Standard result object for script operations."""

    success: bool
    message: str
    data: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "message": self.message,
            "data": self.data,
            "errors": self.errors,
            "warnings": self.warnings,
            "timestamp": datetime.now().isoformat(),
        }


# ===========================================================================
# SKILL SOURCES
# ===========================================================================

SKILL_SOURCES: list[dict[str, Any]] = [
    {
        "name": "custom",
        "path": Path.home() / ".claude" / "skills",
        "pattern": "*/[Ss][Kk][Ii][Ll][Ll].[Mm][Dd]",  # Case-insensitive: SKILL.md or skill.md
        "priority": 1,
    },
    {
        "name": "superpowers",
        "path": Path.home() / ".claude" / "plugins" / "cache" / "superpowers" / "skills",
        "pattern": "*/*.md",
        "priority": 2,
    },
    {
        "name": "anthropic-agent-skills",
        "path": Path.home() / ".claude" / "plugins" / "marketplaces" / "anthropic-agent-skills",
        "pattern": "skills/*/skill.md",
        "priority": 3,
    },
    {
        "name": "claude-code-workflows",
        "path": Path.home() / ".claude" / "plugins" / "marketplaces" / "claude-code-workflows",
        "pattern": "plugins/*/skills/*/skill.md",
        "priority": 4,
    },
    {
        "name": "claude-code-plugins",
        "path": Path.home() / ".claude" / "plugins" / "marketplaces" / "claude-code-plugins",
        "pattern": "*/skills/*/skill.md",
        "priority": 5,
    },
]

# Case-insensitive: SKILL.md or skill.md, one folder below the root.
RUNTIME_SKILL_PATTERN = "*/[Ss][Kk][Ii][Ll][Ll].[Mm][Dd]"

# Runtime roots rank after the fixed sources above.
RUNTIME_PRIORITY_START = len(SKILL_SOURCES) + 1

# Environment variable holding extra skill roots, separated by os.pathsep.
EXTRA_ROOTS_ENV = "SKILLFORGE_EXTRA_ROOTS"


def _runtime_roots(
    extra_roots: Sequence[Path] | None,
    env: Mapping[str, str],
    script_path: Path,
) -> list[tuple[str, Path]]:
    """Return (name, skills directory) pairs found at run time, in rank order."""
    roots: list[tuple[str, Path]] = []

    for var, name in (
        ("CLAUDE_PLUGIN_ROOT", "plugin-claude"),
        ("COPILOT_PLUGIN_ROOT", "plugin-copilot"),
    ):
        value = env.get(var, "").strip()
        if value:
            roots.append((name, Path(value).expanduser() / "skills"))

    # <skills dir>/skillforge/scripts/discover_skills.py -> <skills dir>
    roots.append(("plugin-local", script_path.resolve().parents[2]))
    # Hermes installs the other packs beside this one; their skills are local too.
    for pack in sibling_pack_roots(script_path.resolve().parents[3]):
        roots.append((f"pack-{pack.name}", pack / "skills"))

    for index, root in enumerate(extra_roots or [], start=1):
        roots.append((f"extra-{index}", Path(root).expanduser()))

    env_value = env.get(EXTRA_ROOTS_ENV, "")
    env_entries = [e.strip() for e in env_value.split(os.pathsep) if e.strip()]
    for index, entry in enumerate(env_entries, start=1):
        roots.append((f"env-extra-{index}", Path(entry).expanduser()))

    return roots


def build_skill_sources(
    extra_roots: Sequence[Path] | None = None,
    env: Mapping[str, str] | None = None,
    script_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Return SKILL_SOURCES plus the roots found at run time.

    Runtime roots cover skills installed through a plugin cache: the plugin
    root named by CLAUDE_PLUGIN_ROOT or COPILOT_PLUGIN_ROOT, the skills folder
    that holds this script, each ``--extra-root``, and each SKILLFORGE_EXTRA_ROOTS
    entry. A root that resolves to an earlier source is dropped.
    """
    sources = [dict(s) for s in SKILL_SOURCES]
    seen = {_resolved(s["path"]) for s in sources}

    roots = _runtime_roots(
        extra_roots,
        os.environ if env is None else env,
        Path(__file__) if script_path is None else script_path,
    )
    priority = RUNTIME_PRIORITY_START
    for name, path in roots:
        key = _resolved(path)
        if key in seen:
            continue
        seen.add(key)
        sources.append(
            {"name": name, "path": path, "pattern": RUNTIME_SKILL_PATTERN, "priority": priority}
        )
        priority += 1

    return sources


def _resolved(path: Path) -> Path:
    """Resolve a path for comparison without requiring it to exist."""
    try:
        return path.resolve()
    except OSError:
        return path.absolute()


# ===========================================================================
# UNIVERSAL DOMAIN CLASSIFICATION
# ===========================================================================
# These domain names MUST match the DOMAIN_SYNONYMS in triage_skill_request.py
# for consistent matching across discovery and triage.

DOMAIN_KEYWORDS = {
    # Document types (aligns with spreadsheet, document, presentation, pdf domains)
    "spreadsheet": ["excel", "xlsx", "xls", "csv", "spreadsheet", "workbook", "tabular"],
    "document": ["word", "docx", "doc", "document", "report", "write"],
    "presentation": ["powerpoint", "pptx", "slides", "presentation", "deck", "keynote"],
    "pdf": ["pdf", "portable document"],
    # Development domains
    "debugging": [
        "debug",
        "error",
        "trace",
        "exception",
        "stack trace",
        "fix bug",
        "investigate",
        "root cause",
    ],
    "testing": [
        "test",
        "tdd",
        "coverage",
        "e2e",
        "unit",
        "integration",
        "cypress",
        "jest",
        "pytest",
        "spec",
    ],
    "security": ["security", "owasp", "vulnerability", "audit", "pentest", "xss", "injection"],
    "code_quality": [
        "review",
        "refactor",
        "lint",
        "code smell",
        "solid",
        "pr review",
        "code review",
    ],
    "database": [
        "database",
        "db",
        "sql",
        "postgres",
        "mysql",
        "mongodb",
        "migration",
        "schema",
        "orm",
    ],
    "api": ["api", "rest", "graphql", "openapi", "endpoint", "swagger", "http"],
    "frontend": ["ui", "ux", "frontend", "react", "vue", "angular", "component", "css", "styling"],
    "accessibility": ["accessibility", "a11y", "wcag", "screen reader", "aria"],
    "performance": ["performance", "optimize", "slow", "speed", "cache", "profiling", "bottleneck"],
    "authentication": ["auth", "login", "authentication", "oauth", "jwt", "session", "password"],
    "deployment": ["deploy", "release", "ship", "hosting", "production"],
    "devops": [
        "ci",
        "cd",
        "docker",
        "kubernetes",
        "k8s",
        "container",
        "helm",
        "terraform",
        "pipeline",
    ],
    "documentation": ["documentation", "docs", "readme", "changelog", "jsdoc"],
    "architecture": ["architecture", "system design", "microservices", "monolith", "pattern"],
    "workflow": ["flowchart", "diagram", "workflow", "process", "swimlane", "sequence"],
    # Specialized domains
    "ai_ml": ["ai", "ml", "llm", "rag", "langchain", "prompt", "embedding", "model"],
    "visual": ["visual", "image", "graphic", "art", "canvas", "brand"],
    "meta": ["orchestrate", "compose", "skill", "maker", "proactive", "chain"],
}


# ===========================================================================
# PARSING FUNCTIONS
# ===========================================================================


def extract_frontmatter(content: str) -> dict[str, Any]:
    """Extract YAML frontmatter from markdown content.

    The block comes from ``hook_utilities.frontmatter_block``. PyYAML loads it
    when installed, last-one-wins on a repeated key. Without PyYAML, or when
    the load yields no mapping, a basic ``key: value`` reader runs over the
    block text.
    """
    frontmatter: dict[str, Any] = {}

    split = split_frontmatter(content)
    if not split.found:
        return frontmatter
    yaml_content = split.raw.strip()

    # Try proper YAML parsing first
    try:
        import yaml

        parsed = load_frontmatter(content, yaml)
        if parsed:
            return parsed
    except ImportError:
        # PyYAML not installed - use fallback parser below
        pass
    except Exception:
        # Malformed YAML - use fallback parser below
        pass

    # Fallback to basic parsing if YAML parsing failed or returned no mapping
    current_key = None
    for line in yaml_content.split("\n"):
        if ":" in line and not line.startswith(" "):
            key, value = line.split(":", 1)
            current_key = key.strip()
            frontmatter[current_key] = value.strip()
        elif line.startswith("  ") and current_key == "metadata":
            # Basic nested parsing for metadata
            if "metadata" not in frontmatter or not isinstance(frontmatter["metadata"], dict):
                frontmatter["metadata"] = {}
            if ":" in line:
                key, value = line.strip().split(":", 1)
                frontmatter["metadata"][key.strip()] = value.strip()

    return frontmatter


def get_version(frontmatter: dict[str, Any]) -> str:
    """Extract version from frontmatter, checking both root and metadata."""
    # Root level is the canonical location (GP-003; ADR-040 reversed the
    # metadata move on 2026-04-30).
    if "version" in frontmatter:
        return str(frontmatter["version"])

    # Fall back to metadata.version, which older or third-party skills use.
    if "metadata" in frontmatter and isinstance(frontmatter["metadata"], dict):
        version = frontmatter["metadata"].get("version")
        if version:
            return str(version)

    # Default fallback
    return "1.0.0"


def extract_triggers(content: str) -> list[str]:
    """Extract trigger phrases from skill content."""
    triggers = []

    # Look for triggers in frontmatter or content
    trigger_patterns = [
        r"\*\*Triggers?:\*\*\s*`([^`]+)`",
        r"Triggers?:\s*`([^`]+)`",
        r"\|\s*`([^`]+)`\s*\|.*trigger",
        r"trigger[s]?.*`([^`]+)`",
    ]

    for pattern in trigger_patterns:
        matches = re.findall(pattern, content, re.IGNORECASE)
        triggers.extend(matches)

    # Also extract from trigger tables
    table_pattern = r"\|\s*`([^`]+)`\s*\|"
    trigger_start = content.find("Trigger")
    if trigger_start != -1:
        # Guard against find() returning -1
        end_marker = content.find("---", trigger_start)
        if end_marker == -1:
            end_marker = len(content)  # Use end of content if no delimiter found
        table_section = content[trigger_start:end_marker]
        matches = re.findall(table_pattern, table_section)
        triggers.extend(matches)

    return list(set(triggers))


# Body sections that say when a skill applies. Triage reads their text as topic
# evidence (issue #7800): the description loads in every session and stays
# short, but these sections load only when the skill runs. Whole-body text is
# not used: a long body explains almost any request, so unrelated requests
# matched it.
TRIGGER_SECTION_TITLES = frozenset(
    {
        "trigger",
        "triggers",
        "when to use",
        "when to use it",
        "when to use this skill",
        "when it applies",
        "when this skill fires",
        "quick start",
    }
)
TRIGGER_TEXT_LIMIT = 2000
# One Markdown heading line. "[ \t]+" then "\S" cannot overlap, so matching
# stays linear on long lines of spaces or hashes.
_HEADING_LINE = re.compile(r"(#{1,6})[ \t]+(\S.*)")
# A fence opens with 3 or more backticks or tildes, indented up to 3 spaces.
# It closes on a run of the same character, at least as long, with only
# whitespace after it, so a long fence can wrap a shorter one.
_FENCE_LINE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
# A line that says when not to use the skill, and a table row that answers
# "No". Their words name topics the skill does not cover ("Do NOT use for:
# writing prompts from scratch"), so they are not evidence for a request.
# "instead" counts only on a line that ends with ":" ("Use codeql-scan
# instead when:"); in running prose it is often positive.
_EXCLUSION_LINE = re.compile(
    r"\b(?:do not|don't|never)\s+(?:use|invoke)\b|\bnot for\b|\binstead\b[^:]*:\W*$",
    re.IGNORECASE,
)
_EXCLUSION_ROW = re.compile(r"\|\s*(?:no|never)\b", re.IGNORECASE)
# A line that keeps an exclusion list open: blank, indented, or a list item.
_LIST_CONTINUES = re.compile(r"\s|\s*(?:[-*+]|\d+[.)])\s|$")
# How extract_trigger_text treats one section line.
_KEEP = "keep"
_DROP = "drop"
_DROP_LIST = "drop-list"


def _heading(line: str) -> tuple[int, str] | None:
    """Parse one Markdown heading line.

    Returns:
        The level and lowercased title, or None when the line is not a heading.
    """
    match = _HEADING_LINE.fullmatch(line)
    if match is None:
        return None
    title = match.group(2).rstrip().rstrip("#").rstrip().lower()
    return len(match.group(1)), title


def _fence_state(line: str, fence: str) -> tuple[str, bool]:
    """Advance the open-fence marker over one line.

    Returns:
        The marker of the fence open after this line ("" when none), and whether
        this line is a fence marker or fenced code.
    """
    match = _FENCE_LINE.fullmatch(line)
    if not fence:
        return (match.group(1), True) if match is not None else ("", False)
    closes = (
        match is not None
        and match.group(1)[0] == fence[0]
        and len(match.group(1)) >= len(fence)
        and not match.group(2).strip()
    )
    return ("" if closes else fence), True


def _exclusion_state(line: str, *, in_list: bool) -> str:
    """Classify one section line against the exclusion patterns.

    An exclusion line that ends with ":" introduces a list of exclusions, so the
    list items, their indented continuation lines, and blank lines after it are
    exclusions too.

    Returns:
        _KEEP for evidence, _DROP for an exclusion, or _DROP_LIST for an
        exclusion that leaves an exclusion list open after it.
    """
    stripped = line.strip()
    if _EXCLUSION_LINE.search(stripped) is not None:
        return _DROP_LIST if stripped.rstrip("*").endswith(":") else _DROP
    if _EXCLUSION_ROW.search(stripped) is not None:
        return _DROP
    if in_list and _LIST_CONTINUES.match(line) is not None:
        return _DROP_LIST
    return _KEEP


def extract_trigger_text(content: str) -> str:
    """Return the text of the Triggers and When to Use sections, whitespace collapsed.

    A section starts at a level 2 or 3 heading whose title is in
    TRIGGER_SECTION_TITLES and runs to the next heading at the same or a higher
    level, level 1 included. Fenced code blocks are left out, markers and
    contents both: a sample command such as `src/services/auth.py` is not a
    topic the skill covers, and a "#" line inside a fence is not a heading.
    Exclusions are left out too: a "Do NOT use" line, the list it introduces,
    and a table row that answers "No". The result is cut at TRIGGER_TEXT_LIMIT
    characters.

    Returns:
        The section text with whitespace collapsed, or "" when no section matches.
    """
    parts: list[str] = []
    section_level = 0
    fence = ""
    in_exclusion = False
    for line in content.splitlines():
        fence, in_code = _fence_state(line, fence)
        if in_code:
            continue
        heading = _heading(line)
        if heading is not None:
            in_exclusion = False
            level, title = heading
            if section_level and level <= section_level:
                section_level = 0
            if not section_level and level in {2, 3} and title in TRIGGER_SECTION_TITLES:
                section_level = level
                continue
        if section_level:
            state = _exclusion_state(line, in_list=in_exclusion)
            in_exclusion = state == _DROP_LIST
            if state == _KEEP:
                parts.append(line)
    return " ".join(" ".join(parts).split())[:TRIGGER_TEXT_LIMIT]


def extract_keywords(content: str, name: str) -> list[str]:
    """Extract keywords from skill content."""
    keywords = []

    # Add name variations
    keywords.append(name.lower())
    keywords.extend(name.lower().replace("-", " ").split())

    # Look for keywords in tables
    keyword_pattern = r"\|\s*\*\*[^*]+\*\*\s*\|[^|]+\|\s*([^|]+)\s*\|"
    matches = re.findall(keyword_pattern, content)
    for match in matches:
        keywords.extend([k.strip().lower() for k in match.split(",")])

    # Extract from purpose/description. The label must start a word that no
    # hyphen joins, so "general-purpose" in body prose is not read as a label.
    purpose_pattern = r"(?<![\w-])(?:Purpose|Description)\b[:\s]+([^\n]+)"
    matches = re.findall(purpose_pattern, content, re.IGNORECASE)
    for match in matches:
        words = re.findall(r"\b[a-z]{4,}\b", match.lower())
        keywords.extend(words)

    return list(set(keywords))


def classify_domain(name: str, description: str, keywords: list[str]) -> list[str]:
    """
    Classify skill into domains from its name, description, and extracted keywords.

    Body prose in SKILL.md is not scanned. A meta-skill such as skill-creator
    mentions testing, deployment, and databases in examples, which would index it
    under domains it does not serve and make it match unrelated queries. Body text
    still reaches this function through keywords: extract_keywords collects
    keyword-table cells and the words after a Purpose or Description line.

    A domain term in the description or keywords scores 1. A term in the name
    scores 2 more. A domain needs 2 points.
    """
    domains = []
    name_text = name.lower().replace("-", " ").replace("_", " ")
    description_lower = description.lower()
    keyword_set = {k.lower() for k in keywords}

    for domain, domain_keywords in DOMAIN_KEYWORDS.items():
        score = 0
        for kw in domain_keywords:
            if kw in keyword_set or _has_term(description_lower, kw):
                score += 1
            if _has_term(name_text, kw):
                score += 2
        if score >= 2:
            domains.append(domain)

    if not domains:
        domains.append("general")

    return domains


def parse_skill_file(path: Path, source_name: str, priority: int) -> dict | None:
    """Parse a skill file and extract metadata."""
    try:
        content = path.read_text(encoding="utf-8")
    except Exception:
        return None

    # Extract skill name from path or frontmatter
    frontmatter = extract_frontmatter(content)
    # A blank or non-string `name:` (YAML None, int) falls back to the folder name.
    name = frontmatter.get("name")
    if not isinstance(name, str) or not name.strip():
        name = path.parent.name
    name = name.strip()

    # Extract metadata
    triggers = extract_triggers(content)
    keywords = extract_keywords(content, name)

    # Get description
    # YAML types a bare `description: 2024-01-01` as a date, which json.dumps
    # cannot serialize. Coerce any non-string scalar so save_index cannot crash.
    description = frontmatter.get("description")
    if description is None:
        description = ""
    elif not isinstance(description, str):
        description = str(description)
    if not description:
        # Try to extract from first paragraph
        lines = content.split("\n")
        for line in lines:
            if line.strip() and not line.startswith("#") and not line.startswith("-"):
                description = line.strip()[:200]
                break

    domains = classify_domain(str(name), str(description), keywords)

    return {
        "name": name,
        "source": source_name,
        "path": str(path),
        "priority": priority,
        "description": description,
        "triggers": triggers,
        "trigger_text": extract_trigger_text(content),
        "keywords": keywords,
        "domains": domains,
        "version": get_version(frontmatter),
    }


# ===========================================================================
# DISCOVERY
# ===========================================================================


def _skill_sort_key(skill: dict[str, Any]) -> tuple[int, str, bool, str, str]:
    """Order skills so the dedupe keeps the real SKILL.md within one source.

    A ``*/*.md`` source parses every markdown file in a skill folder, and a
    file with no frontmatter takes its folder name. Sibling files such as
    CREATION-LOG.md would then outrank SKILL.md by path order, so SKILL.md
    sorts first among entries with the same normalized name.
    """
    path = Path(str(skill["path"]))
    return (
        skill["priority"],
        str(skill["name"]).strip().lower(),
        path.name.lower() != "skill.md",
        str(skill["name"]),
        str(path),
    )


def _empty_root_warning(source: dict[str, Any]) -> str:
    """Explain why a runtime root that exists produced no skill files."""
    root = source["path"]
    try:
        holds_skill = any(c.is_file() and c.name.lower() == "skill.md" for c in root.iterdir())
    except OSError:
        holds_skill = False
    if holds_skill:
        hint = "it holds SKILL.md itself, so pass its parent directory"
    else:
        hint = "each skill must sit in a subfolder holding SKILL.md"
    return f"No skills found in {source['name']} ({root}): {hint}"


def _dedupe_by_name(skills: list[dict[str, Any]], verbose: bool = False) -> list[dict[str, Any]]:
    """Keep one entry per skill name: the one from the lowest priority number.

    ``skills`` must already be sorted by priority. Each hidden copy's path is
    recorded on the kept entry as ``shadowed_paths``, so one skill cannot fill
    several recommendation slots in triage_skill_request.py.
    """
    kept: dict[str, dict[str, Any]] = {}
    for skill in skills:
        key = str(skill["name"]).strip().lower()
        winner = kept.get(key)
        if winner is None:
            skill["shadowed_paths"] = []
            kept[key] = skill
            continue
        winner["shadowed_paths"].append(skill["path"])
        if verbose:
            print(
                f"  Shadowed: {skill['name']} ({skill['source']}) by {winner['source']}",
                file=sys.stderr,
            )
    return list(kept.values())


def discover_skills(
    verbose: bool = False, sources: Sequence[dict[str, Any]] | None = None
) -> Result:
    """Scan all skill sources and build index.

    ``sources`` defaults to ``build_skill_sources()``, the fixed sources plus
    the plugin and extra roots found at run time.
    """
    if sources is None:
        sources = build_skill_sources()

    skills = []
    errors = []
    warnings = []
    missing_sources = []
    seen_files: set[Path] = set()

    for source in sources:
        source_path = source["path"]

        if not source_path.exists():
            warnings.append(f"Source not found: {source['name']} ({source_path})")
            missing_sources.append(source["name"])
            continue

        if verbose:
            print(f"Scanning {source['name']}: {source_path}", file=sys.stderr)

        # Find skill files
        pattern_parts = source["pattern"].split("/")

        if len(pattern_parts) == 2:
            # Simple pattern like */skill.md or */[Ss][Kk][Ii][Ll][Ll].[Mm][Dd]
            skill_files = list(source_path.glob(source["pattern"]))
        else:
            # Complex pattern - use recursive glob (case-insensitive for skill files)
            skill_files = list(source_path.glob("**/*.md"))
            skill_files = [f for f in skill_files if f.name.lower() in ("skill.md", "skills.md")]

        if not skill_files and source["priority"] >= RUNTIME_PRIORITY_START:
            warnings.append(_empty_root_warning(source))

        for skill_file in skill_files:
            file_key = _resolved(skill_file)
            if file_key in seen_files:
                continue
            seen_files.add(file_key)
            skill_data = parse_skill_file(skill_file, source["name"], source["priority"])
            if skill_data:
                skills.append(skill_data)
                if verbose:
                    print(f"  Found: {skill_data['name']}", file=sys.stderr)
            else:
                warnings.append(f"Failed to parse: {skill_file}")

    # Sort by priority (lower = higher priority), then keep one entry per skill name.
    skills.sort(key=_skill_sort_key)
    skills = _dedupe_by_name(skills, verbose)

    # Build domain index
    domain_index = {}
    for skill in skills:
        for domain in skill["domains"]:
            if domain not in domain_index:
                domain_index[domain] = []
            domain_index[domain].append(skill["name"])

    return Result(
        success=True,
        message=f"Discovered {len(skills)} skills from {len(sources)} sources",
        data={
            "skills": skills,
            "domains": domain_index,
            "sources": {s["name"]: str(s["path"]) for s in sources},
            "source_count": len(sources),
            "missing_sources": missing_sources,
            "total_count": len(skills),
        },
        warnings=warnings,
        errors=errors,
    )


# ===========================================================================
# STATE MANAGEMENT
# ===========================================================================


def get_index_path() -> Path:
    """Get the skill index file path."""
    cache_dir = Path.home() / ".cache" / "skillrecommender"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / "skill_index.json"


def save_index(result: Result, output_path: Path | None = None) -> None:
    """Save skill index to disk."""
    path = output_path or get_index_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    index_data = {
        "version": "2.1.0",
        "generated_at": datetime.now().isoformat(),
        "skills": result.data["skills"],
        "domains": result.data["domains"],
        "sources": result.data["sources"],
        "total_count": result.data["total_count"],
    }

    path.write_text(json.dumps(index_data, indent=2))


# ===========================================================================
# CLI
# ===========================================================================


_HELP_EPILOG = """\
examples:
  %(prog)s --json
  %(prog)s --output skill-index.json

exit codes:
  0  index written
  1  general failure
  3  every skill source is missing and no skill was found
"""


def main():
    parser = argparse.ArgumentParser(
        description="Discover and index all available skills",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=_HELP_EPILOG,
    )

    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        help="Output file path (default: ~/.cache/skillrecommender/skill_index.json)",
    )

    parser.add_argument(
        "--extra-root",
        action="append",
        type=Path,
        default=[],
        metavar="PATH",
        help=(
            "Extra skills directory to scan: a directory whose subfolders hold SKILL.md. "
            f"Repeatable. {EXTRA_ROOTS_ENV} adds more, separated like PATH (: on Linux and macOS, ; on Windows)."
        ),
    )

    parser.add_argument("--verbose", "-v", action="store_true", help="Enable verbose output")

    parser.add_argument("--json", action="store_true", help="Output results as JSON")

    args = parser.parse_args()

    # Discover skills
    result = discover_skills(
        verbose=args.verbose, sources=build_skill_sources(extra_roots=args.extra_root)
    )

    # Save index
    save_index(result, args.output)

    # Output
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(f"Discovered {result.data['total_count']} skills")
        print(f"Domains: {', '.join(result.data['domains'].keys())}")
        print(f"Index saved to: {args.output or get_index_path()}")

        if result.warnings:
            print("\nWarnings:")
            for warning in result.warnings:
                print(f"  - {warning}")

    # Exit codes: 0 = success, 1 = general failure, 3 = no sources found
    if not result.success:
        sys.exit(1)
    elif (
        result.data["total_count"] == 0
        and len(result.data["missing_sources"]) == (result.data["source_count"])
    ):
        # All sources were missing - this is exit code 3 per docstring
        sys.exit(3)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
