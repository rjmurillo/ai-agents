# ADR Debate Log: ADR-115 Decision 6, technical-writing pack move, 2026-12-08

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus after fixes
- **Final Status**: unchanged (accepted)
- **Scope**: `.project-toolkit/architecture/ADR-115-native-plugin-support-per-host.md`, the `## Amendment 2026-12-08` section before `## Consequences`. Frontmatter `date` set to 2026-12-08.
- **Panel**: reduced, architect and critic. The edit records one pack move. It changes no executable enforcement; `templates/platforms/hermes.yaml` and `build/scripts/hermes_pack_checks.py` already enforce the layout.
- **Prior debate logs**: `ADR-115-debate-log.md` through `ADR-115-debate-log-10.md`, all closed.
- **Trigger**: the critic seat on the ADR-131 `technical-writing` fold row (`ADR-131-technical-writing-fold-2026-12-08-debate-log.md`, round 1) found that the fold moves `technical-writing` from the quality pack to the delivery pack. ADR-115 Decision 6 says a pack move "needs an owner decision recorded as an amendment to this decision".

## Evidence

- Fold commit `6f3f0ccd7` (2026-12-08) changes `templates/platforms/hermes.yaml`: `technical-writing` leaves quality and joins delivery.
- `src/claude/skills/test/references/doc-accuracy-gate.md` lines 47, 66, and 70 run `skills/technical-writing/scripts/doc_accuracy.py` by path. `test` ships in delivery.
- `build/scripts/hermes_pack_checks.py` `check_references` fails a cross-pack path reference with "keep them in one pack".
- Pack file counts: delivery 347 and quality 135 at `4e3b747cc` (2026-12-08), against `packMaxFiles` 399 (`templates/platforms/hermes.yaml:21`). On `origin/main` `57ec46508`: delivery 304, quality 159. Critic recount matched.
- Precedent: every earlier ADR-115 pack change cites an owner direction (D10, D11, PR #7552). No owner ruling exists for this move. The brief for the fold and the sibling fold PR #8012 say nothing about pack moves.

## Round 1 Summary

### Agent Positions

| Agent | Position | Rationale |
|---|---|---|
| architect | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Stating "derived from the fold, no separate owner ruling" is accurate and reversible. Leaving ADR-115 untouched breaks Decision 6 and its precedent. Claiming the fold direction covers the pack would invent an owner ruling. Add that the owner may overrule the derivation. |
| critic | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Pack counts and mechanism match. The amendment must not read as if it satisfies the owner-decision rule. Mark the move provisional until the owner confirms it or orders the reverse. |

### Fixes applied

- The preamble states that Decision 6 requires an owner decision for a pack move, that none exists for this one, and that the move is provisional until the owner confirms it or orders the reverse.
- The bullet states that the derived move does not satisfy the owner-decision requirement, that the owner may overrule it, and that rollback is a revert of the fold pull request plus `build_all.py`.
- Both seats flagged that this debate log was cited before it existed. This file clears that finding.

### Open items, not changed

- The owner decision itself. Owner: the repository owner. The PR body and the hand-back name it, so the owner sees it before merge.
- The proposed 2026-11-25 job layout (issue #7591) already lists `technical-writing` under `authoring`. That text is a proposal, not in force, and this amendment leaves it alone.

## Post-consensus edit, 2026-12-08

- Where the text sits. Round 1 reviewed a preamble paragraph in `## Status` and a bullet in the Decision 6 list. Pre-PR `Citation Freshness (reverse pass)` then failed: ADR-131 cites ADR-115 by line number (lines 128, 137, 138, 140, 207, and 209), and the inserted lines shifted them. The same text now sits in a dated `## Amendment 2026-12-08` section before `## Consequences`, the adr-generator Amend-mode shape. No cited line moves.
- Paths. Pre-PR `ADR Lifecycle Frontmatter` (cited-paths-exist) failed on the short paths `references/doc-accuracy-gate.md` and `skills/technical-writing/scripts/doc_accuracy.py`. The amendment now names `src/claude/skills/test/references/doc-accuracy-gate.md` and `src/claude/skills/technical-writing/scripts/doc_accuracy.py`. The check is back at its baseline, 57 of 57.
- No claim changed, so no new round ran.
