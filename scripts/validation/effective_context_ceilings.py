"""Ratchet ceilings for path-local effective context (issue #4880).

`uv run python -m scripts.validation.effective_context --write-ceilings`
re-measures CEILINGS_BYTES and PATH_LOCAL_DIRECTORY_CEILINGS and rewrites
this module. Review that diff like any code change. FROZEN_TARGETS,
HARNESSES, and CEILING_LABEL come from the spec and are carried over.
effective_context.py imports these names, so a test that monkeypatches
them there reaches the functions that read them.
"""

from __future__ import annotations

# Frozen targets from SPEC-4880-path-local-effective-context.md, "Frozen
# targets" table. --write-ceilings never edits this tuple: adding or
# removing a frozen target is a spec decision, not a measurement.
FROZEN_TARGETS: tuple[str, ...] = (
    ".github/workflows/pr-validation.yml",
    "scripts/validation/pre_pr.py",
    "build/scripts/build_all.py",
    "templates/agents/analyst.shared.md",
    "src/claude/agents/analyst.md",
)

HARNESSES: tuple[str, ...] = ("claude", "copilot")

CEILING_LABEL: str = (
    "These are local, non-regression ceilings measured at the accepted "
    "state on the commit where they were set. No vendor (Anthropic, "
    "GitHub) publishes a size limit for CLAUDE.md or AGENTS.md; no "
    "vendor limit is implied by any ceiling value."
)

# Re-measured by --write-ceilings for every frozen target above, both
# harnesses. Issue #4880 AC7: PATH_LOCAL_DIRECTORY_CEILINGS below covers
# every OTHER git-tracked directory with a nested CLAUDE.md/AGENTS.md, so
# growth outside the five frozen targets is caught too. See
# CEILING_LABEL above: local, measured, no vendor limit implied.
CEILINGS_BYTES: dict[tuple[str, str], int] = {
    (".github/workflows/pr-validation.yml", "claude"): 4135,
    (".github/workflows/pr-validation.yml", "copilot"): 4135,
    ("build/scripts/build_all.py", "claude"): 5452,
    ("build/scripts/build_all.py", "copilot"): 5452,
    ("scripts/validation/pre_pr.py", "claude"): 3941,
    ("scripts/validation/pre_pr.py", "copilot"): 3941,
    ("src/claude/agents/analyst.md", "claude"): 5748,
    ("src/claude/agents/analyst.md", "copilot"): 5748,
    ("templates/agents/analyst.shared.md", "claude"): 5715,
    ("templates/agents/analyst.shared.md", "copilot"): 5715,
}

PATH_LOCAL_DIRECTORY_CEILINGS: dict[tuple[str, str], int] = {
    (".agents", "claude"): 3173,  # agents-write-target: historical -- dict key, not a path join
    (".agents", "copilot"): 3173,  # agents-write-target: historical -- dict key, not a path join
    (".claude", "claude"): 0,
    (".claude", "copilot"): 384,
    (".claude-mem/memories", "claude"): 1622,
    (".claude-mem/memories", "copilot"): 1622,
    (".claude/hooks", "claude"): 5585,
    (".claude/hooks", "copilot"): 5969,
    (".github", "claude"): 4135,
    (".github", "copilot"): 4135,
    ("build", "claude"): 5452,
    ("build", "copilot"): 5452,
    ("scripts", "claude"): 3941,
    ("scripts", "copilot"): 3941,
    ("src", "claude"): 2960,
    ("src", "copilot"): 2960,
    ("src/claude", "claude"): 5748,
    ("src/claude", "copilot"): 5748,
    ("templates", "claude"): 5715,
    ("templates", "copilot"): 5715,
    ("tests", "claude"): 5197,
    ("tests", "copilot"): 5197,
}
