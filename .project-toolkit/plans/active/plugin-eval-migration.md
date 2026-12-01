# Handoff: skill evals to `claude plugin eval`

Spec: `.project-toolkit/specs/SPEC-plugin-eval-migration.md`. Plan: `.project-toolkit/plans/PLAN-plugin-eval-migration.md`. Both are on main through PR A (merge 2bd2ddacd, 2026-11-28).

## Owner decisions (2026-11-28)

- D1: amend ADR-057 and ADR-087. No new ADR.
- D2: convert all 59 skill-scenario files. Grow 8 skills to 12 or more cases with a train/sel split, baseline everything, hillclimb the 8.
- D4: total budget $260, which supersedes D3 ($150). Stage caps: $10 smoke, $60 baseline of the 8 skills, $100 other baselines, $75 hillclimb, $15 reserve.
- Every pass runs with `--no-publish`. The report publishes to claude.ai by default.
- Coordinator: pick the C2 skills using ROI inputs. Separate organic usage from eval activity, and respect capability form, JTBD ownership, and shipping constraints. Do not restructure the skill portfolio in this work.

## State

| PR | Branch | State |
|---|---|---|
| A, #7888 | `docs/plugin-eval-adr-amend` | MERGED as 2bd2ddacd (2026-11-28). |
| B | `feat/skillopt-plugin-eval` | MERGED as 22abf9ef7 (PR #7889, 2026-11-28). |
| C1 | `feat/skill-cases-plugin-eval` | PR #7891 (https://github.com/rjmurillo/ai-agents/pull/7891), 2026-11-28. B merged first, so the C1.5 gate reads the schema-2 receipts that B6 writes. |
| C2 | `feat/skill-cases-grow-hillclimb` | Not started. Needs B and C1. |
| Command corpus | `t3/cmd-scenario-corpus-migration` | PR #7948 (https://github.com/rjmurillo/ai-agents/pull/7948), 2026-11-30. 6 files and 35 scenarios converted at a220615c71 (2026-11-30). 2 files and 22 scenarios (`model-routing`, `serena-memory`) stay in `tests/evals` at a220615c71 (2026-11-30): their subject is an agent prompt or a repository instruction file, and the host case frontmatter has no key that binds an agent or a file as the subject under test (`append_system_prompt` takes inline text only). No schema-2 receipts exist for this slice at a220615c71 (2026-11-30): the plan writes no receipt for a baseline pass (C2.4), and `split.json` (C2.3) comes first. `build` has 6 gated cases, `review` 4, and `retrospective` 4 at deb5b5eab0 (2026-11-30), below the gate floor of 8 (`MIN_GATED`), and no plan task grows them. Owner decision (2026-11-30): accept this state, equal to C1, and let receipts come with the C2 grow and baseline tasks. |

## Next steps

1. Land B, then C1 (gated merges only, no bypass). Delegates run on Sonnet at medium effort with worktree isolation and follow the plan tables.
2. C1 merges origin/main after B merged and before its own merge (merge, not rebase).
3. C2: rank skills with `mine_sessions.py rank` plus the ROI inputs above. Then grow, baseline, and hillclimb within $260. Keep the spend in `evals/skills/ledger.jsonl`.

## Blockers and risks

- These threads could not be read. `t3_thread_read` returned thread_not_found on this host and on hermes, and TRX40 is unreachable:
  - ec20ee7c-91c2-4f61-a724-e579b1898d54
  - mcp:launch:9cc3c1c980e65223bf2802c1b050f6f9324006522454a3806ce2f78bc69cbeb9
  - mcp:launch:540eb92a098521e6dca39e815dc59e183006ca9638bd85c919dd84f61d576e18
- The PR A delegate asked for claude-sonnet-5-5, but the provider reported serving gpt-6.2-sol.
- Overlap checked 2026-11-28 against origin/main:
  - PR #7791 (`t3/ws6b-pytest-bytecode-cache`) edits `tests/skills/skillopt/test_skillopt_run_security.py`. B must not edit that file.
  - PR #7767 (`feat/script-first-surface-friction`) adds 46 lines of scenarios to `tests/evals/skill-scenarios/avoiding-manufactured-work.json` and `retrospective.json`. If #7767 merges before C1, C1 converts those scenarios too. If C1 merges first, #7767 must move its scenarios to `evals/skills/`. The C1 PR body names this.
- The ADR-087 lifecycle size cap is at baseline, 994 lines (2026-11-28). Further ADR-087 text must move detail into an analysis file. Do not raise the baseline.
