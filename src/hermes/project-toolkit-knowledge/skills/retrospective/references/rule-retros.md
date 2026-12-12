<!-- Folded from the `retros` path rule. Former `paths:` scope: `.project-toolkit/retrospective/**`, `docs/retros/**`. -->

# Retrospective File Rules

<!-- vendor-portability: contributor-facing rule for the rjmurillo/ai-agents repo
     itself; it points at the upstream failure-mode taxonomy and retrospective
     directory. None of these exist in a consumer install (issue #5298). Paths:
     .agents/governance/FAILURE-MODES.md, .project-toolkit/retrospective -->

Retrospectives exist so the same failure does not happen twice. They feed future governance and instruction changes, so the format matters.

## When To Write One

Event-triggered, never scheduled. Four triggers warrant a full retrospective:

1. A reflect-mode pass (`references/reflect.md`) produced a HIGH-confidence finding.
2. `main` went red.
3. A merge was reverted or force-fixed.
4. The user corrected the work explicitly.

The Post-PR Retrospective workflow used to fire on PR close as a fifth trigger. It was deleted on 2026-11-25, so only the four triggers above start an analysis.

A day on which none of those fired owes no retrospective. A pre-push gate used to demand one per calendar day or per session; it was removed because the artifact it produced on a quiet day recorded nothing and cost every push. A retro written to satisfy a counter is worse than no retro: it dilutes the corpus the failure canon and the `retrospective` skill read.

## MUST

1. **Filename convention**. New retros MUST use `YYYY-MM-DD-<slug>.md` (e.g., `2026-04-21-instruction-files-rollout.md`).
2. **Failure mode classification**. Each retro MUST classify the failure against `.agents/governance/FAILURE-MODES.md`. If no existing class matches, MUST propose a new class in a linked ADR.
3. **Evidence**. MUST include links to the offending commits, PRs, issues, or CI runs. No hand-waving.
4. **Remediation**. MUST list concrete follow-up actions (governance change, ADR, instruction update, skill change) with owners or issues.
5. **No blame**. MUST critique processes and artifacts, never individuals.

## SHOULD

1. **Impact table**. SHOULD include an `Impact` table with severity (High / Medium / Low) per affected area.
2. **Root cause**. SHOULD apply the five-whys or timeline analysis and write the root cause explicitly.
3. **Learning capture**. SHOULD use reflect mode (`references/reflect.md`) to extract patterns and persist HIGH-confidence learnings to Serena memory.

## MUST NOT

1. MUST NOT delete or edit landed retros to soften criticism. Corrections append a new section with a date and rationale.
2. MUST NOT ship remediation commits without linking the retro in the commit body or PR.

## References

- `.agents/governance/FAILURE-MODES.md`. Failure mode taxonomy
- `.claude/skills/retrospective/references/reflect.md`. Learning-capture workflow (reflect mode)
- `.project-toolkit/retrospective/`. Historical examples
