# Handoff: skill evals to `claude plugin eval`

Spec: `.project-toolkit/specs/SPEC-plugin-eval-migration.md`. Plan: `.project-toolkit/plans/PLAN-plugin-eval-migration.md`. The PR A branch holds the current copies of both. The copies on `t3/hillclimb-eval-integration` (618dd41c0) are older.

## Owner decisions (2026-11-28)

- D1: amend ADR-057 and ADR-087. No new ADR.
- D2: convert all 59 skill-scenario files. Grow 8 skills to 12 or more cases with a train/sel split, baseline everything, hillclimb the 8.
- D4: total budget $260, which supersedes D3 ($150). Stage caps: $10 smoke, $60 baseline of the 8 skills, $100 other baselines, $75 hillclimb, $15 reserve.
- Every pass runs with `--no-publish`. The report publishes to claude.ai by default.
- Coordinator: pick the C2 skills using ROI inputs. Separate organic usage from eval activity, and respect capability form, JTBD ownership, and shipping constraints. Do not restructure the skill portfolio in this work.

## State

| PR | Branch | State |
|---|---|---|
| A, #7888 | `docs/plugin-eval-adr-amend` | Head a5729f016 (2026-11-28). The 7 Devin threads are fixed and resolved. CI is running. |
| B | `feat/skillopt-plugin-eval` | Not started. Blocked on A. |
| C1 | `feat/skill-cases-plugin-eval` | Not started. Blocked on A. Merges after B: the C1.5 gate reads only schema-2 receipts, and B6 is the only writer. |
| C2 | `feat/skill-cases-grow-hillclimb` | Not started. Needs B and C1. |

## Next steps

1. Merge A once its checks are green. Use the gated merge only, with no bypass.
2. Delegate B and C1 in parallel on Sonnet at medium effort. Use worktree isolation, and follow the plan tables.
3. C2: rank skills with `mine_sessions.py rank` plus the ROI inputs above. Then grow, baseline, and hillclimb within $260. Keep the spend in `evals/skills/ledger.jsonl`.

## Blockers and risks

- These threads could not be read. `t3_thread_read` returned thread_not_found on this host and on hermes, and TRX40 is unreachable:
  - ec20ee7c-91c2-4f61-a724-e579b1898d54
  - mcp:launch:9cc3c1c980e65223bf2802c1b050f6f9324006522454a3806ce2f78bc69cbeb9
  - mcp:launch:540eb92a098521e6dca39e815dc59e183006ca9638bd85c919dd84f61d576e18
- The PR A delegate asked for claude-sonnet-5-5, but the provider reported serving gpt-6.2-sol.
- Two branches may overlap with this work:
  - `origin/feat/script-first-surface-friction` may overlap C1 (`scripts/validation/`).
  - `origin/t3/ws6b-pytest-bytecode-cache` may overlap B (tests).
  - Check both before delegating.
- The ADR-087 lifecycle size cap is at baseline, 994 lines (2026-11-28). Further ADR-087 text must move detail into an analysis file. Do not raise the baseline.
