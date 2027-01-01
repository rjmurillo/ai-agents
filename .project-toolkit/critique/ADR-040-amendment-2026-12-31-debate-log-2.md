# ADR Debate Log 2: `allowed-tools` Separator in ADR-040 (2026-12-31)

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: [ADR-040-amendment-2026-12-31-debate-log.md](ADR-040-amendment-2026-12-31-debate-log.md)
- **Outcome**: Consensus. 2 Accept, 0 Block
- **Final Status**: unchanged. ADR-040 stays `accepted`
- **Panel**: reduced (architect, critic). One checklist line in ADR-040 named only the comma form. It now names each form that Claude Code documents. The line sets no new decision, so ADR-040 gets no amendment entry
- **Date and base**: 2026-12-31, on `5b08821f6` (2026-12-31)

## Claims Ledger

| Claim | Kind | Evidence | Result |
|-------|------|----------|--------|
| Claude Code accepts a space- or comma-separated string, or a YAML list | quote | [Skills page](https://code.claude.com/docs/en/skills), frontmatter table, read 2026-12-31 | VERIFIED |
| Copilot CLI documents a comma-separated list or a YAML array | quote | [Copilot CLI command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference), read 2026-12-31 | VERIFIED |
| agentskills.io documents a space-separated string | quote | Both seats read the live specification on 2026-12-31 | VERIFIED |
| The repository validators accept all three forms | behavior | The critic ran `validate-skill.py`, `skill_frontmatter.py`, and `quick_validate.py` on each form | VERIFIED |

A test of the Copilot CLI parser with the space form: NOT RUN. The separate refuting seat: NOT RUN. The critic seat refuted the claims instead.

## Round 1 Summary

### Key Issues Addressed

- critic, P1: the text called spaces "portable" and commas "Claude Code only". GitHub documents commas for Copilot CLI.
- critic, P1: two mirrors of `validate-skill.py` were stale. `build_all.py` wrote them again.
- architect, P1: the quick-reference row in SKILL-STANDARDS-RECONCILED still named only spaces.
- critic, P2: the YAML list must use block style, as ADR-040 already says.

### Major Changes Made

- SKILL-STANDARDS-RECONCILED Conflict 4 names the host that documents each form. Section 7.3 no longer asks for a migration.
- ADR-040 and `docs/SKILL-AUTHORING.md` say "block-style YAML list".

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accept |
| critic | Block |

## Round 2 Summary

### Key Issues Addressed

- No seat raised a P0 or P1 finding.
- The P2 wording findings from both seats are in the text. The architect asked for a rule for skills that ship to both hosts, and Conflict 4 now has it.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accept |
| critic | Accept |

## Deferrals

- The Serena memory `claude-code-skill-frontmatter-standards` still says comma-separated. This repository keeps memory changes out of a pull request that changes skills, so the pull request lists it.
