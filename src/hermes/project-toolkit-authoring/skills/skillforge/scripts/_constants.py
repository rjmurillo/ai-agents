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
UPLOAD_PROPERTIES = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
}

# All allowed properties
ALLOWED_PROPERTIES = REQUIRED_PROPERTIES | OPTIONAL_PROPERTIES

# Recommended but optional fields
RECOMMENDED_PROPERTIES = {"license"}

# ===========================================================================
# VALIDATION CONSTANTS
# ===========================================================================

# Hook event names and handler types that Claude Code documents.
# Source: https://code.claude.com/docs/en/hooks, read 2026-12-31.
VALID_HOOK_EVENTS = {
    "ConfigChange",
    "CwdChanged",
    "DirectoryAdded",
    "Elicitation",
    "ElicitationResult",
    "FileChanged",
    "InstructionsLoaded",
    "Interrupt",
    "MessageDisplay",
    "Notification",
    "PermissionDenied",
    "PermissionRequest",
    "PostCompact",
    "PostModelSwitch",
    "PostToolBatch",
    "PostToolUse",
    "PostToolUseFailure",
    "PreCompact",
    "PreModelSwitch",
    "PreSkillShellCommand",
    "PreToolUse",
    "SessionEnd",
    "SessionStart",
    "Setup",
    "Stop",
    "StopFailure",
    "SubagentStart",
    "SubagentStop",
    "TaskCompleted",
    "TaskCreated",
    "TeammateIdle",
    "UserPromptExpansion",
    "UserPromptSubmit",
    "WorktreeCreate",
    "WorktreeRemove",
}

VALID_HOOK_TYPES = {"command", "http", "mcp_tool", "prompt", "agent"}

# Claude Code skips a handler whose type the event does not support, so a gate
# written that way never runs. These events take fewer than the five types.
_HOOK_TYPES_BY_EVENT = {
    "PermissionRequest": VALID_HOOK_TYPES - {"agent"},
    "SessionStart": {"command", "mcp_tool"},
    "Setup": {"command"},
}
_ALL_HOOK_TYPE_EVENTS = {
    "PermissionDenied",
    "PostToolBatch",
    "PostToolUse",
    "PostToolUseFailure",
    "PreToolUse",
    "Stop",
    "SubagentStop",
    "TaskCompleted",
    "TaskCreated",
    "TeammateIdle",
    "UserPromptExpansion",
    "UserPromptSubmit",
}


def hook_types_for(event: str) -> set[str]:
    """Look up the handler types that Claude Code runs for a hook event.

    Returns:
        The values that a hook's ``type`` may hold on that event.
    """
    if event in _ALL_HOOK_TYPE_EVENTS:
        return VALID_HOOK_TYPES
    return _HOOK_TYPES_BY_EVENT.get(event, VALID_HOOK_TYPES - {"prompt", "agent"})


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
