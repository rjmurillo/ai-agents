#!/usr/bin/env python3
"""
_constants.py - Shared constants for skill validation scripts

These constants are used by:
- quick_validate.py (packaging validation)
- validate-skill.py (full structural validation)
- discover_skills.py (skill indexing)
"""

# ===========================================================================
# FRONTMATTER PROPERTIES
# ===========================================================================

# Required fields
REQUIRED_PROPERTIES = {
    "name",  # Skill identifier (hyphen-case, max 64 chars)
    "description",  # Discovery text (max 1024 chars, no angle brackets)
}

# Optional fields
OPTIONAL_PROPERTIES = {
    "license",  # Distribution license (MIT, Apache-2.0, etc.)
    "allowed-tools",  # Pre-approved tools; blocks nothing. Space-separated string (spec), comma-separated, or YAML list
    "disallowed-tools",  # Tools Claude Code denies while the skill is active
    "compatibility",  # Environment requirements (agentskills.io spec, 1-500 chars)
    "metadata",  # Custom fields (author, domains, etc.)
    "model",  # Optional model alias; omit to inherit, bare alias only, no versioned id
    "model-rationale",  # ADR-080: justification for a bare cost-tier alias pin
    "context",  # Execution context ('fork' for isolated sub-agent)
    "agent",  # Agent type when context: fork
    "background",  # false waits for a forked skill in the same turn (default: true)
    "hooks",  # Lifecycle hooks, keyed by event name
    "user-invocable",  # Slash menu visibility (default: true)
    "disable-model-invocation",  # true: only the user starts the skill
    "when_to_use",  # Extra trigger text appended to description in the listing
    "arguments",  # Named positional arguments for $name substitution
    "effort",  # Effort level for the rest of the turn
    "paths",  # Globs for the files that activate the skill
    "shell",  # bash or powershell, for inline command blocks
    "version",  # Semantic version (e.g., 1.0.0)
    "argument-hint",  # Slash-command argument hint(s) for user-invocable skills
    "size-exception",  # Opt out of the 500-line skill_size block (justified overage)
}

# The only fields that claude.ai uploads, the Skills API, and the strict packaging
# script accept. Any other field makes them reject the skill.
# Source: "Using skill frontmatter outside Claude Code",
# https://code.claude.com/docs/en/skills, read 2026-12-31.
UPLOAD_PROPERTIES = REQUIRED_PROPERTIES | {"license", "compatibility", "metadata", "allowed-tools"}

# All allowed properties
ALLOWED_PROPERTIES = REQUIRED_PROPERTIES | OPTIONAL_PROPERTIES

# Recommended but optional fields
RECOMMENDED_PROPERTIES = {"license"}

# ===========================================================================
# VALIDATION CONSTANTS
# ===========================================================================

# Source for the hook events and handler types:
# https://code.claude.com/docs/en/hooks, read 2026-12-31.
VALID_HOOK_TYPES = {"command", "http", "mcp_tool", "prompt", "agent"}
_NO_MODEL_TYPES = VALID_HOOK_TYPES - {"prompt", "agent"}

# Each hook event, with the handler types that run on it. Claude Code skips a
# handler of any other type, so a gate written that way never runs.
HOOK_TYPES_BY_EVENT = {
    "ConfigChange": _NO_MODEL_TYPES,
    "CwdChanged": _NO_MODEL_TYPES,
    "DirectoryAdded": _NO_MODEL_TYPES,
    "Elicitation": _NO_MODEL_TYPES,
    "ElicitationResult": _NO_MODEL_TYPES,
    "FileChanged": _NO_MODEL_TYPES,
    "InstructionsLoaded": _NO_MODEL_TYPES,
    "Interrupt": _NO_MODEL_TYPES,
    "MessageDisplay": _NO_MODEL_TYPES,
    "Notification": _NO_MODEL_TYPES,
    "PermissionDenied": VALID_HOOK_TYPES,
    "PermissionRequest": VALID_HOOK_TYPES - {"agent"},
    "PostCompact": _NO_MODEL_TYPES,
    "PostModelSwitch": _NO_MODEL_TYPES,
    "PostToolBatch": VALID_HOOK_TYPES,
    "PostToolUse": VALID_HOOK_TYPES,
    "PostToolUseFailure": VALID_HOOK_TYPES,
    "PreCompact": _NO_MODEL_TYPES,
    "PreModelSwitch": _NO_MODEL_TYPES,
    "PreSkillShellCommand": _NO_MODEL_TYPES,
    "PreToolUse": VALID_HOOK_TYPES,
    "SessionEnd": _NO_MODEL_TYPES,
    "SessionStart": {"command", "mcp_tool"},
    "Setup": {"command"},
    "Stop": VALID_HOOK_TYPES,
    "StopFailure": _NO_MODEL_TYPES,
    "SubagentStart": _NO_MODEL_TYPES,
    "SubagentStop": VALID_HOOK_TYPES,
    "TaskCompleted": VALID_HOOK_TYPES,
    "TaskCreated": VALID_HOOK_TYPES,
    "TeammateIdle": VALID_HOOK_TYPES,
    "UserPromptExpansion": VALID_HOOK_TYPES,
    "UserPromptSubmit": VALID_HOOK_TYPES,
    "WorktreeCreate": _NO_MODEL_TYPES,
    "WorktreeRemove": _NO_MODEL_TYPES,
}
VALID_HOOK_EVENTS = set(HOOK_TYPES_BY_EVENT)

# Known tool names for allowed-tools validation (warning only, not error)
KNOWN_TOOLS = {
    "Read",
    "Glob",
    "Grep",
    "Write",
    "Edit",
    "Bash",
    "PowerShell",
    "Monitor",
    "Agent",
    "Task",  # alias of Agent
    "Skill",
    "WebFetch",
    "WebSearch",
    "TodoWrite",
    "NotebookEdit",
    "AskUserQuestion",  # Claude Code tool name
}

# Field constraints
NAME_MAX_LENGTH = 64
DESCRIPTION_MAX_LENGTH = 1024
COMPATIBILITY_MAX_LENGTH = 500  # agentskills.io spec: compatibility is 1-500 chars
# agentskills.io progressive disclosure: keep the SKILL.md body under about 5,000
# tokens. Estimated as characters / 4, a conservative rule of thumb that
# needs no tokenizer dependency.
BODY_TOKEN_BUDGET = 5000
CHARS_PER_TOKEN_ESTIMATE = 4
# agentskills.io progressive disclosure: keep the main SKILL.md under 500 lines.
BODY_MAX_LINES = 500

# Skill name regex (unified across all validators), per the agentskills.io spec
# - Lowercase letters, digits, and hyphens only
# - May start with a letter or a digit (for example "3d-print")
# - Cannot start or end with a hyphen (the regex requires an alphanumeric at each end)
# - Cannot have consecutive hyphens (checked separately)
NAME_REGEX = r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$"

# SemVer 2.0.0 (https://semver.org): no leading zeros in numeric parts, hyphens
# allowed in pre-release and build identifiers (1.0.0-rc-hotfix). ASCII digits
# only, and \Z so a trailing newline does not pass. discover_skills.py and
# validate-skill.py keep a byte-identical fallback copy for when this module
# cannot be imported; tests/skills/skillforge/test_semver_regex.py pins them.
SEMVER_REGEX = r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-(0|[1-9][0-9]*|[0-9]*[a-zA-Z-][0-9a-zA-Z-]*)(\.(0|[1-9][0-9]*|[0-9]*[a-zA-Z-][0-9a-zA-Z-]*))*)?(\+[0-9a-zA-Z-]+(\.[0-9a-zA-Z-]+)*)?\Z"
