"""Constants for instruction budget validation."""

from __future__ import annotations

import re

INSTRUCTIONS_SUBDIR = ".github/instructions"
INSTRUCTION_GLOB = "*.instructions.md"
DEFAULT_RESERVE_BYTES = 600

# Issue #4871: a skill outside .claude/rules/ can still be effectively
# always-on if its own frontmatter `description` declares unconditional
# loading (for example "Load at the start of EVERY task."). Such a skill is
# behaviorally indistinguishable from a rule matched by a universal `applyTo`,
# so it must count toward the same budget instead of dodging it by living in
# .claude/skills/ rather than .github/instructions/. Matches only the
# `description` field text (checked by the caller), never the skill body:
# body prose like "Every task has a done definition" is not a loading
# instruction and must not trigger this pattern.
# The pattern leans toward over-counting: a router such as autoplan, whose
# description says it routes "any request", is counted because the root
# instructions send most tasks through it.
SKILLS_SUBDIR = ".claude/skills"
SKILL_FILE_NAME = "SKILL.md"
ALWAYS_ON_SKILL_PATTERN: re.Pattern[str] = re.compile(
    r"""
    \b(every|each|any|all)\s+(\w+\s+)?(tasks?|sessions?|turns?|requests?|prompts?|conversations?)\b
    | \balways\s+load(ed)?\b
    | \bload(ed)?\s+first\b
    | \bat\s+(the\s+)?(start\s+of\s+(every|each)|session\s+start)\b
    | \bbefore\s+answering\s+(any|every)\s+((user|incoming|new)\s+)?
      (questions?|requests?|prompts?|messages?)\b
      (?!\s+(about|on|for|regarding|involving|related|concerning)\b)
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Non-regression ratchet ceilings in bytes, seeded just above current measured
# values (see module docstring). Lower these as the corpus shrinks.
DEFAULT_CEILINGS_BYTES: dict[str, int] = {
    ".py": 39_500,
    ".cs": 39_500,
    ".ps1": 39_500,
    # Lowered from 83,000 to 34,600 when `voice` and `builder-ethos` left the
    # always-on set for the skill-authoring scope and the `core` rule joined it. The
    # measured `.md` corpus is 33,708 bytes. The behavior evidence is
    # evals/reports/rule-activation-always-on-core-2026-11-26.md.
    ".md": 34_600,
}

# Per-fixture activated-bytes ratchet for `instruction_bytes` (issue #5400).
# Each value is the bytes a scripted routing scenario loads on the Claude Code
# path: harness context for the edited path (root and nested guides, scoped
# rules), always-on skills, skill and agent entrypoints, and their capability
# dependencies. F1..F6 are defined in `instruction_bytes_fixtures.FIXTURES`.
# Seeded just above the measured bytes, the same way DEFAULT_CEILINGS_BYTES is.
# Lower a ceiling when a fixture shrinks; never raise one without recording why
# in the same change. `test_instruction_ceiling_ratchet.py` blocks a raise
# against origin/main.
FIXTURE_CEILINGS_BYTES: dict[str, int] = {
    "F1": 194_100,
    "F2": 178_500,
    "F3": 49_100,
    "F4": 68_300,
    "F5": 79_900,
    "F6": 94_700,
}

# Per-agent file ceilings for `instruction_bytes_agents` (spawn cost). Each value
# is the bytes of one shipped agent file under `src/claude/agents`, the part of a
# subagent spawn that no fixture ceiling sees unless a fixture routes to that agent.
# Seeded 200 to 300 bytes above the size measured on 2026-12-04, then rounded up
# to the next 100. Lower a ceiling when an agent shrinks; never raise one without
# recording why in the same change. `test_instruction_ceiling_ratchet.py` blocks
# a raise against origin/main. A new agent needs an entry, and a removed agent
# needs its entry removed: `instruction_bytes --ci` fails on either gap.
AGENT_CEILINGS_BYTES: dict[str, int] = {
    "analyst": 16_400,
    "architect": 27_100,
    "code-reviewer": 8_200,
    "code-simplifier": 6_400,
    "comment-analyzer": 7_200,
    "critic": 20_800,
    "devops": 17_000,
    "failure-analyst": 2_700,
    "failure-mode-judge": 3_200,
    "high-level-advisor": 10_900,
    "implementer": 42_700,
    "independent-thinker": 12_000,
    "merge-resolver": 14_100,
    "orchestrator": 30_000,
    "pr-test-analyzer": 7_200,
    "qa": 30_100,
    "retrospective": 21_200,
    "roadmap": 7_100,
    "security": 31_300,
    "silent-failure-hunter": 11_900,
    "type-design-analyzer": 5_600,
}

# Minimum headroom a pull request may leave on a fixture it grew (issue #6480).
# Headroom is `FIXTURE_CEILINGS_BYTES[id]` minus the fixture's activated bytes.
# Each PR passes against its own base, so two green PRs can merge into a union
# that breaches a ceiling and reddens main for every contributor. The floor keeps
# a margin: `instruction_bytes --ci --base-ref REF` fails a PR that grows a
# fixture and leaves between 0 and this many bytes free (a fixture over its
# ceiling is a ceiling failure, not a floor failure). The author trims the added
# bytes, or raises the ceiling and records why in the same change. A fixture
# already under the floor does not fail a PR that leaves it the same size or
# smaller. Without `--base-ref` growth is unknown, so the floor is not enforced.
# Override per run with `--reserve BYTES` or INSTRUCTION_BYTES_RESERVE; 0 disables.
# Unrelated to DEFAULT_RESERVE_BYTES, which `instruction_budget` uses and this floor does not.
FIXTURE_HEADROOM_FLOOR_BYTES = 100
