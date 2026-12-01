# Golden Principles

Mechanically enforced invariants for the ai-agents repository.
Each principle has a unique ID, rationale, enforcement mechanism, and exception process.

Inspired by [OpenAI Harness Engineering](https://openai.com/index/harness-engineering/):

> "We started encoding what we call 'golden principles' directly into the repository
> and built a recurring cleanup process."

## How to Use

1. Reference by ID (e.g., GP-001) in PRs, ADRs, and commit messages.
2. Run `python3 .claude/skills/review/scripts/scan_principles.py` to check compliance.
3. Violations include remediation instructions agents can act on directly.

## Principles

### GP-001: Python for New Scripts

New automation scripts MUST use Python. No new `.sh` or `.bash` files.
PowerShell is grandfathered for existing scripts only.

- **Rationale**: ADR-042 standardized on Python for cross-platform consistency and testability.
- **Enforcement**: `scan_principles.py` rule `script-language`
- **Exception**: Add `# golden-principle: ignore script-language` in file header with justification.

### GP-002: Atomic Commits

Each commit addresses a single logical change. A rough five-files guideline is
author judgment, not a measured number.

- **Rationale**: Small commits are easier to review, revert, and bisect. Issue #934 retrospective.
- **Enforcement**: none. `check_atomic_commit`, the pre-commit advisory that used to report over-five-file commits, was deleted outright (ADR-100, issue #5241). PR review checklist only.

### GP-003: Skill Frontmatter Required

Every SKILL.md MUST have valid YAML frontmatter with `name`, `version`, `description`, and `license`. The `model` field is optional per ADR-080: omitting it inherits the harness default, which is the correct default. When `model` is present it MUST be a bare rolling alias (`sonnet`, `opus`, or `haiku`) accompanied by a `model-rationale:` field. Versioned model ids (e.g. `claude-opus-4-6`) are forbidden for skills. The `model-rationale:` field is a cost exception: per ADR-080 rule 3, only an alias that resolves to a version priced below the harness default qualifies; in practice that means `haiku`. Pins to `sonnet` or `opus` are not cost exceptions and should omit the `model:` field to inherit the harness default instead.

- **Rationale**: Consistent metadata enables tooling, discovery, and validation. ADR-080 removes versioned model pins from skills to eliminate format drift, version drift, and CI-break risk from model retirement.
- **Enforcement**: `scan_principles.py` rule `skill-frontmatter`
- **Exception**: None. All skills must comply.

### GP-004: Agent Design Compliance

Agent definitions MUST follow the six principles in `agent-design-principles.md`:
non-overlapping specialization, clear entry criteria, explicit limitations,
composability, verifiable success, and consistent interface.

- **Rationale**: Prevents agent sprawl and ensures agents work together.
- **Enforcement**: `scan_principles.py` rule `agent-definition`
- **Exception**: Requires ADR with architect review.

### GP-005: No Logic in YAML

GitHub Actions workflows MUST NOT contain inline logic. Logic belongs in scripts
referenced by workflow steps.

- **Rationale**: ADR-006. YAML logic is untestable, hard to debug, and brittle.
- **Enforcement**: `scan_principles.py` rule `yaml-logic`
- **Exception**: Simple conditionals (`if: github.event_name == 'push'`) are permitted.

### GP-006: Pin Actions to SHA

GitHub Actions MUST reference actions by full SHA, not tags or branches.

- **Rationale**: Tags are mutable. SHA pinning prevents supply-chain attacks.
- **Enforcement**: `scan_principles.py` rule `actions-pinned`
- **Exception**: First-party actions (`actions/checkout`) may use version tags with Dependabot.

### GP-007: Structured Naming

Files follow language-specific naming conventions:
Python = `snake_case`, Skills/YAML = `kebab-case`, PowerShell = `PascalCase`.

- **Rationale**: Consistent naming reduces cognitive load and enables automated tooling.
- **Enforcement**: `review` skill, `resources/taste-lints.md` (rule: `naming`).
- **Exception**: Add `# taste-lint: ignore naming` with justification.

### GP-008: File Size Limits

Source files MUST NOT exceed 500 lines. Warning at 300 lines.

- **Rationale**: Large files indicate poor cohesion. Smaller files are easier to navigate and test.
- **Enforcement**: `review` skill, `resources/taste-lints.md` (rule: `file-size`).
- **Exception**: Add `# taste-lint: ignore file-size` with justification.

## Garbage Collection Cadence

| Frequency | Scan | Action |
|-----------|------|--------|
| Per-commit | Taste lints on staged files | Block commit on errors |
| Per-PR | Full principle scan | Block merge on violations |
| Weekly | Deep scan across all files | Open fix-up issues |

## Adding a New Principle

1. Assign the next GP-NNN ID.
2. Write the principle with rationale, enforcement, and exception process.
3. Add a corresponding rule in `scan_principles.py`.
4. Update this document.
5. Announce in PR description with `golden-principle: new` label.

## Cross-References

- [PROJECT-CONSTRAINTS.md](PROJECT-CONSTRAINTS.md): Operational constraints (superset).
- [agent-design-principles.md](agent-design-principles.md): Agent-specific design rules.
- [taste-lints SKILL.md](../../.claude/skills/review/resources/taste-lints.md): Code-level linting.
- [quality-grades SKILL.md](../../.claude/skills/quality-grades/SKILL.md): Domain grading.
