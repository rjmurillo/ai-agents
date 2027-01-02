# Skill-First: Incident Log

The skill-first rule itself is canonical in [`AGENTS.md`](../../AGENTS.md) (the **Never** line, "Raw `gh`") and its `Routing` line (moved there from `CLAUDE.md`). An `invoke_skill_first_guard.py` PreToolUse hook previously enforced it, but ADR-085 (#3217) retired that hook: it self-neutered outside this repo and Copilot CLI ignores repo-committed permission surfaces, so it enforced only Claude sessions in ai-agents and shipped dead to every consumer. ADR-085 retired only the blocking hook, not the rule: the MUST-level convention still stands in the canonical prose above, now carried by documentation rather than a runtime guard. This memory keeps only the episodic incidents that motivated the rule.

## PR Review Comment Routing (session 1187, 2026-02-08)

**Specific failure mode**: PR review comments with CWE-* bypassed security-scan skill

**User correction**: "just use the security-scan skill to fix these"

- Context: 12 bot comments about CWE-22 path traversal
- What happened: Manual path validation instead of running security-scan
- Why it matters: Skills encode validated patterns; manual fixes led to linting iterations

**Checkpoint**: Before responding to security bot comments, ask:
"Is this a CWE-* pattern? If yes, route to security-scan skill"

## Memory Alone Is Insufficient (PR #226)

An agent read this memory and then violated it with raw `gh` commands in the same session. Reading guidance does not enforce it. At the time, the `invoke_skill_first_guard` hook was the enforcement layer; ADR-085 later retired that hook, so this memory is advisory context rather than a runtime gate. The skill-first convention itself remains a MUST in the canonical prose above; only the hook enforcement was removed.

## Pre-PR Validation (Issue #934, PR #908)

Before creating any PR, verify no blocking design review exists: a `.project-toolkit/architecture/DESIGN-REVIEW-*.md` file with `status` `NEEDS_CHANGES` or `BLOCKED` at `priority` `P0` or `P1` (ADR-051, "CI Gate Logic"). The `blocking` field does not decide. To check, run `uv run --frozen python .github/scripts/check_design_review_gate.py`. User rejects PRs with an unresolved blocking review.
