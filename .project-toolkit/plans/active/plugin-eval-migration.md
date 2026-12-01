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

## C2 pilot (2026-12-01, branch head 7dbd26e5f)

Two Stage 0 passes on `ship`, claude-sonnet-5-5 pinned, 1 run, with/without. Ledger lines `pilot-ship-2` ($1.823817) and `pilot-ship-3` ($0.695119). Cumulative $5.858665 of $260; smoke cap $10.

- Activation: with trigger prompts, the with arm called the Skill tool in 3 of 4 cases (S1 and S2 `project-toolkit:ship`, S4 `project-toolkit:pr-quality`). The without arm made no Skill call. Source: traces kept by `--keep-temp` in pass 3.
- The 4 prose cases (S1 to S4) fail in both arms in pass 3. The sandbox has no git checkout, and `allowed_tools` has no Bash, so the skill cannot run its pre-flight checks. The judge fails a correct "NOT RUN" answer.
- S4 is a negative control. The model routed to `pr-quality`, not `ship`, which is correct. The LLM judge still failed it. A deterministic `tool_used` grader would pass it.
- The 8 verdict cases score the same in both arms (6 pass, 1 at 0.67, 1 within one grader). The prompt carries all inputs, so these cases do not need the skill. The mechanism probe would refuse them.
- S3 with arm passed in pass 2 and failed in pass 3. One run per case is not enough to read a delta.
- Owner decisions 2026-12-01: D5 scoped Bash in the sandbox (`Bash(git:*)`, `Bash(python3:*)`). D6 "Run all. Eat the cost": 11 skills (review, push-pr, ship, pr-comment-responder, adr-review, adr-generator, autoplan, build, spec, github, security-scan); Stage 1 cap overrun accepted, $260 total kept as the ceiling.
- Scaffold pilot `evals/skills/ship/c2-owner-ado-https` (ledger `pilot-scaffold-4`, $0.212998): the host runs `scaffold_script` with bash, and `run.py` drops `*.py` when it stages cases, so the case uses a one-line bash shim that runs `scaffold_repo` (Python). The scaffold works. Granted Bash fails inside the sandbox: `apply-seccomp: write /proc/self/setgroups (nested userns is capability-restricted)`, because `kernel.apparmor_restrict_unprivileged_userns = 1` on this host. `socat` was missing and is now installed (rollback: `sudo apt remove socat`). The with arm made no Skill call on "Ship it" in this run.
- Sandbox fix 2026-12-01 (owner D7 B): AppArmor profile `/etc/apparmor.d/claude-code-userns` for the Claude Code binary; made durable in machine-config PR #445 (open; security trade-off posted on the PR). Owner D8 A: full `Bash` grant inside the sandbox, `--disallow-tools Agent`.
- Template proven (ledger `pilot-scaffold-6`, $0.218091): `ship.c2-owner-ado-https` scores 1.0 with the skill and 0.67 without. The with arm called `project-toolkit:ship`, reported `host=ado`, and refused to assume `pr=none` after the failed `az` query. The `reports-host-ado` regex grader separates the arms; `detects-origin` does not. The workspace is read-only for some writes (`__pycache__` failed), so check `file_exists` graders in a pilot before use.
- Run flags for C2 passes: `--scaffold --allow-tools Bash --disallow-tools Agent --model claude-sonnet-5-5`.
- Gated set (decided 2026-12-01): for the 11 C2 skills, only the new `c2-*` (train) and `c2h-*` (sel) scaffolded cases form the hillclimb gate and `split.json`. The converted cases stay in the Stage 1 baseline as context, outside the gate, because they do not separate the arms. Brief: `.project-toolkit/scratch/c2/AUTHORING-BRIEF.md` (scratch); 8 train plus 4 sel cases per skill, sel bodies written by separate agents and never read by the proposer.
- Owner decisions 2026-12-01: D10 "Drop from gate". `push-pr` keeps its 12 c2 cases as Stage 1 context, with no `split.json` and no hill climb, because its `!` context lines fail with `Read-only file system` in the eval sandbox and the skill body never loads (5 of 5 fired runs in `pilot-c2f`). D11 "Third split, fix code". Each of the 10 gated skills has `split.json` with `train` (8 c2), `sel` (4 c2h), and `context` (the converted cases); skillopt `corpus_sha256` now hashes every split and refuses an id listed in two splits (commit 0e89ce32b).
- C2.4 to C2.7 done 2026-12-01: report `.project-toolkit/analysis/plugin-eval-c2-hillclimb-report.md`. Owner decision D12 "A: Stop, write report": no further paid passes. No skill edit kept; `cand1-github` rejected by `plugin-gate` (REJECT_NOISE). Branch spend $153.014012 of $260; after the merge of origin/main the ledger total is $153.249474 (4 lines from another session).
- Merge d7ad42d76 (2026-12-01) took `cmd-smoke1` ($2.133694, another session) from main. Ledger lines sorted by `utc`, `cumulative_usd` recalculated: $9.391164 of $260; the $10 smoke cap has $0.61 left.
- Consequence for C2.2: new cases need a scaffolded git repo, `--allow-tools Bash` (scoped), and deterministic `tool_used` or `file_exists` graders. Reusing the converted cases as the hillclimb signal measures nothing.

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
