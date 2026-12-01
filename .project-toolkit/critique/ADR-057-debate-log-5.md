# ADR Debate Log 5: ADR-057 Amendment 2026-12-01, agent corpus migration

## Summary

- **Rounds**: 3 of 10 complete
- **Prior debate log**: `.project-toolkit/critique/ADR-057-debate-log-4.md`
- **Outcome**: consensus (round 2, confirmed in round 3): 5 Accept, 1 Disagree-and-Commit (critic). Closed.
- **Final Status**: accepted (unchanged; the review covers the amendment only)
- **Panel**: full six-seat panel. The amendment defines gate, receipt, and runner behavior for PR A2, which is executable enforcement.
- **Claims ledger**: `.project-toolkit/critique/ADR-057-claims-ledger.md`, section "Amendment 2026-12-01 (agent corpus migration)" and its round 1 revision.
- **Out of debate**: the three owner decisions of 2026-12-01 (full migration of the agent corpus, no spend cap for agent passes, the owner read of the 119 cases). The panel debated how the amendment records and implements them.
- **Date**: 2026-12-01

## Pre-review gates

- Refuting seat (analyst, Haiku): 2 factual findings, fixed before hand-off. F1: a quote of the $50 rule that ADR-057 does not hold. F2: decision labels D1 to D3 that collide with Amendment 2026-11-28.
- Documentation accuracy, Phase 4 (Sonnet): every present-tense claim PASS. One Low finding (no command for the read hash), fixed.
- Self-consistency: VERIFIED.

## Round 1

| Seat | Vote | Main issues |
|---|---|---|
| Architect | Block | P0: spend waiver has no end and conflicts with line 160; P0: item 3 math needs a split the agents lack. P1: no interim contract, present tense for unwritten code, no owner check below the floor. |
| Critic | Block | P0: split and `sel` minimum silent; `tier` silent for the `security` agent; freeze and `retired.json` not carried. P1: judge paths incomplete, items 4 and 6 not carried, single-file hash overclaims, no `--max-cost-usd` rule. |
| Independent-thinker | Disagree-and-Commit | P1: the single-file hash misses the staged plugin tree the session loads; the freshness key omits the plugin root; the no-agent probe is undefined. P2: cases are still label matches. |
| Security | Block | P0: the owner read binds a hash no code checks, and `git ls-files -s` reads the index, not the copied working tree. P1: judge paths omit the runners; a skill receipt could replay as an agent receipt; no security tier. P2: `--publish` prefix forms pass. |
| Analyst | Disagree-and-Commit | P0: the trigger gates agents with no case tree. P1: no `sel` split for the noise floor; the no-agent arm is unspecified. P2: hash row encoding; critic sits at the floor. |
| High-level-advisor | Disagree-and-Commit | P0: PR A3 spends before PR C2 measures the noise floor. P1: no end condition on the waiver; passes for the 5 agents below the floor are waste. P2: state that PR A2 carries no agent prompt edit. |

### Round 1 resolutions (applied to the amendment text)

1. **Tense and scope.** The amendment now says it changes no code beyond PR A1, and every PR A2 or PR A3 mechanism is in the future tense. Interim contract stated: between the PR A1 and PR A2 merges, no automated check gates an agent prompt change.
2. **Split order.** PR A2 carries no agent prompt edit and no receipt; PR A3 edits no judge path.
3. **Hashes.** `prompt_surface_sha256` hashes the agent file as one row relative to `src/claude/agents/`. `skill_tree_sha256` hashes the staged plugin tree without the agent file. A baseline and a candidate that differ on it are not compared. `--agent-file` must be `src/claude/agents/<name>.md`; a replayed skill receipt fails the hash check.
4. **Carried rules.** Amendment 2026-11-28 items 4 and 6 carry over on the agent paths, including the freeze, `retired.json`, and the hand-built aggregate limit.
5. **Gate scope.** An agent with no case tree is not gated. Agent passes in this migration are regression passes only, so the `sel` minimum binds only a hillclimb manifest, and the noise floor and probe take m over the whole corpus. The `security` agent takes `"tier": "security"` through a `split.json` that PR A2 adds. Judge paths gain `evals/agents/_trust/`, `evals/agents/run.py`, and `evals/skills/run.py`.
6. **Spend.** The waiver covers PR A3 passes only and ends when PR A3 closes; line 160 now says so. PR A1 trust passes ($0.235463) count toward the $260. Each pass sets `--max-cost-usd` to 1.5 times its projection. PR A3 buys passes only for the 6 agents at or above the floor.
7. **Probe.** The probe root is the same staged root with the `agent` key removed and the agent file kept. Consequences state that the probe does not prove the host loaded the file.
8. **Execution trust.** The read now binds the 464 case and grader files (hash `f4f35cd45d3bdb5d1a6b46c586e970523dbda124`). PR A2 records it in `evals/agents/owner-read.json`, and the runner refuses a paid pass on a hash mismatch or a dirty or untracked tree. `_trust/` cases need their own owner read before a later paid run. The adapter refuses any host argument that starts with `--publish`.
9. **Sequencing against PR C2 (high-level-advisor P0).** Not adopted as a wait: the owner's full-migration decision moved the spec trigger forward, and waiting for PR C2 reverses it. Adopted instead: PR A3 starts with one smoke pass that records the per-run rate, the served model, and the probe-root behavior, and the other passes run only after it is clean. The residual risk is a Consequences line that names this log as the dissent record.
10. **Alternatives and reversibility.** Alternatives state criteria and name the capped budget the owner rejected. Reversibility states that reverting PR A1 first orphans `evals/agent-rewrites/` and the PR A2 gate code.

## Round 2

Every round 1 P0 and P1 is resolved in the text, by each raising seat's own check, except the high-level-advisor P0, which stays as recorded dissent by owner decision.

| Seat | Vote | New issues |
|---|---|---|
| Architect | Accept | P2: the Consequences line does not give the later cost of a stale baseline. |
| Critic | Disagree-and-Commit | P1: `skill_tree_sha256` moves with any `src/claude/` edit, and the text does not say that later gated agent changes pay a new baseline. P2: no one judges the smoke pass "clean". |
| Independent-thinker | Accept | P2: PR A2 needs a negative test for the agent-file exclusion from `skill_tree_sha256`. |
| Security | Disagree-and-Commit | P1: the owner read binds 464 files, but the runner copies the whole agent tree (`evals/agents/run.py:139`) and, by name, `.claude/skills/<name>` (`evals/skills/run.py:74-80`); the dirty check omits `.claude/skills/`. |
| Analyst | Accept | P2: no line says PR A2 parameterizes the gate roots and trigger patterns. |
| High-level-advisor | Accept | P2: "clean" has no stated criteria. |

Consensus: 6 of 6 Accept or Disagree-and-Commit.

### Round 2 resolutions (applied to the amendment text)

1. **Security P1.** Item 6 adds `.claude/skills/` to the dirty-tree refusal and refuses a paid pass when an agent tree holds a tracked file outside the 464 bound paths. Ledger row 20: no such file exists at 53e65aae06.
2. **Critic P1 and architect P2.** The Consequences line now says a PR A3 baseline goes stale when an edit under `src/claude/` merges first, and that after PR A3 each gated agent change pays a new baseline, noise-floor rerun, and probe under the $50 line.
3. **Smoke-pass "clean" (critic and high-level-advisor P2).** Item 5 defines clean as three recorded facts: the served model in the trace, the per-run rate in the ledger, and the probe-root outcome in the PR A3 body. Not adopted: an owner confirmation step. The owner is out of the loop for PR A3 passes under the full-send grant; the PR A3 body carries the record for the owner's later read.
4. **Independent-thinker P2.** Item 3 requires PR A2 tests for both sides of the agent-file exclusion.
5. **Analyst P2.** Item 4 says PR A2 makes the cases root, the evidence root, and the trigger patterns take the subject as a parameter.

## Round 3 (confirmation of the round 2 changes)

| Seat | Vote | New issues |
|---|---|---|
| Architect | Accept | None. |
| Critic | Disagree-and-Commit | P1: the item 6 extra-file refusal blocks every paid pass of the `security` agent, because the PR A2 `split.json` is outside the 464 bound paths. P2: "clean" needs a served model in the trace, but Amendment 2026-11-28 item 5 allows a pin when the trace has no model field. |
| Independent-thinker | Accept | None. |
| Security | Accept | None. Item 5 is the clause it would reread. |
| Analyst | Accept | Note: the same served-model fallback as the critic P2. |
| High-level-advisor | Accept | P2: the same `split.json` conflict as the critic P1. |

Consensus: 6 of 6 Accept or Disagree-and-Commit.

### Round 3 resolutions (applied to the amendment text)

1. **`split.json` (critic P1, high-level-advisor P2).** Item 6 exempts the item 4 `split.json` from the extra-file refusal and states that it is outside the owner-read hash; the receipt gate reads it.
2. **Served model (critic P2, analyst note).** Item 5 "clean" now takes the result of the Amendment 2026-11-28 item 5 served-model check, which includes the pin with `served_model_verified: false`.

Both changes adopt the smallest fix the raising seat proposed, and neither changes a decision. The debate closes at round 3 with consensus. Dissent on record: the high-level-advisor round 1 P0 (PR A3 runs before PR C2 measures the noise floor), kept by owner decision; the critic and security Disagree-and-Commit positions of rounds 1 to 3, each resolved in the text.
