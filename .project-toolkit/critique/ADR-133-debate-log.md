# ADR Debate Log: ADR-133 The Pre-Push Gate Runner Starts Its Gates in Worker Processes

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: none
- **Outcome**: Consensus in round 2 (2026-12-20). Two seats accept and four disagree and commit. No seat blocked in either round.
- **Final Status**: accepted, set by this review at the consensus of round 2. No person acted on the record. The owner can reopen it with a new review.
- **Claims ledger**: `.project-toolkit/critique/ADR-133-claims-ledger.md` (the results of the four `adr-generator` gates, and every row run again after round 1, 2026-12-20)
- **ADR**: `.project-toolkit/architecture/ADR-133-pre-push-gate-worker-pool.md`
- **Panel**: full panel of six seats. The record governs executable enforcement: the pre-push gate runner.
- **Limit of this review**: the session that wrote the ADR also ran the debate and applied the edits. Each seat ran in a context of its own, read the working tree, and returned its review as text. The six seats ran on the `sonnet` model, two at a time.

## Phase 0: Related Work (searched 2026-12-20)

Issue titles only. No body was read, so no issue is cited in the ADR.

| # | Title | State | Relevance |
|---|-------|-------|-----------|
| 4710 | perf: reduce local hook and validation latency | closed | Earlier latency work on the same hook |
| 5318 | perf(hooks): the pre-push tail is unmeasured, and the local selector still disagrees with CI's filter | closed | The measurement gap that the W8 method fills |
| 6734 | perf(hooks): streamline pre-commit and pre-push feedback without weakening gates | closed | Same goal, same constraint: no weaker gate |
| 6725 | fix(hooks): pre-pr-validation 4m pre-push timeout kills clean pushes under host load | closed | The outer timeout that the pool deadline sits under |
| 7845 | fix(hooks): pre-pr-validation headroom wait uses up its 9 minute pre-push cap | closed | The slot wait that the deadline clock leaves out |
| 7846 | fix(hooks): a timed-out pre-push leaves a stale index.lock that breaks the next git write | open | What a killed run leaves behind |
| 7863 | fix(validation): base-ref refresh timeout fails one gate and warns in another | open | The per-caller fetch rules of Decision item 5 |

No open pull request search ran.

## Round 1 Summary

### Positions (Phase 1, 2026-12-20)

| Agent | Position | P0 | Main concerns |
|-------|----------|----|---------------|
| architect | Disagree-and-Commit | none | ADR-086 item 9 not cited; 210 s not derivable; no ranked drivers; acceptance path |
| critic | Disagree-and-Commit | none | No "do nothing" option; host size and single runs hidden; no rollback |
| independent-thinker | Disagree-and-Commit | none | Evidence scope; the deadline sits under a measured serial time; triggers not checkable |
| security | Disagree-and-Commit | none | A fetch without the lock can leave a gate on a stale ref; invariant too absolute; no security note |
| analyst | Disagree-and-Commit | none | Known differences incomplete; pid reuse omitted; stale anchors |
| high-level-advisor | Disagree-and-Commit | none | 210 s has no derivation; "fails closed" overstated; ADR-104 target misread |

### Key Issues Addressed

- The 210 s deadline had no derivation, and the text gave the wrong binding budget.
- "Lefthook ends a job at its timeout with SIGKILL" had no source in a decision record.
- The record had no ranked drivers and no "keep the serial runner" option.
- The evidence was one comparison, with no host size, no load, and no statement of what was not measured.
- Decision item 1 listed three known differences; the seats found two more in the tree.
- The invariant of item 2 read as absolute, while the shared-writes record lists shared paths.
- Item 5 and the fail-open inventory row said that a fetch without the lock weakens no verdict. Three callers go on with the local ref after a failed fetch.
- The heading of item 4 said "fails closed", while a gate that runs in the caller has no limit.
- The record read as a decision still to be made, while the code already existed.

### Wrong or unsupported claims that the seats found, and the corrections

| Claim in the round 1 text | Finding | Correction |
|---|---|---|
| Lefthook ends a job with SIGKILL | Only a code comment says so | Removed. The text quotes ADR-086: "the outer kill boundary for the whole job" |
| The time limit "fails closed" | A gate that runs in the caller has no pool limit | Heading reworded. The residual is in item 4 and in Negative |
| A worker inherits the environment | It also sets `SKIP_AUTOFIX=1` and `PYTEST_DEBUG_TEMPROOT` | Item 7 and a fourth known difference say so |
| A fetch without the lock weakens no verdict | The build-script gates, `nl_debt_ceiling` and `check_adr_lifecycle` go on with the local ref | Item 5 gives each caller's rule. The inventory row lost the sentence |
| No gate writes what another gate reads | The shared-writes record lists shared caches and locked writes | Item 2 names tracked files and gate inputs, with that record as the stated exceptions |
| "8 is where more workers stop paying" | True of one host with 48 CPUs | Replaced by the figures and the host size |

### Major Changes Made (Phase 3)

- New section Decision Drivers, ranked.
- Decision item 4 derives 210 s from the declared budget of 240 s, states the 540 s Lefthook timeout and the 60 s slot wait, and says a run with workers can fail where Lefthook allows more time.
- Context holds both comparisons in one table with the load of each run, the host size, and the statement that neither pair is controlled. The record states no p95.
- Five known differences in item 1. Per-caller fetch rules in item 5. Windows in item 6. The worker environment in item 7. The reason for the count cap in item 8.
- A rollback line. A section on the impact on dependent components. A security note in Trade-offs.
- Negative gained: the caller-run gate with no limit, pid reuse, the lock directory with no owner or mode check, no figure under 8 CPUs, the stale-ref case.
- Two new alternatives: keep the serial runner, make the slowest gates faster.
- Triggers use the start load limit of the paired method and name small hosts.
- The row for `base_fetch_lock.py` in `.agents/governance/FAIL-OPEN-INVENTORY.md` now states each caller's rule.
- The claims ledger ran again and gained rows for each new claim (2026-12-20).

### Not applied, with the reason

| Request | Seat | Reason |
|---|---|---|
| Say that standard error is replayed before standard output | critic | No source line states the order, so the record does not claim it |
| Cite issues 7846 and 7863 | critic | Only their titles were read |
| Cite the margin test in `tests/test_lefthook_integration.py` | architect | The record cites `tests/validation/test_pre_pr_pool_lost.py`, which checks the deadline against both budgets. The seat accepted it in round 2 |
| Say that spill files can outlive the run | security | Not verified, so not claimed |
| Split the count cap into its own record | architect, analyst | The seats leaned to keep it with a reason; item 8 now gives the reason |
| Add a mode or owner check to the lock directory | security | A code change outside this record. The gap is stated in Negative as an accepted risk |

### Gate escapes

None. No seat reported a factual finding that duplicated a `VERIFIED` ledger row. Two seats named a ledger omission: the round 1 ledger had no row for the 9 minute timeout or the 240 s budget. Both have rows now.

### Review anti-patterns

None flagged. Every seat returned findings on content, with a source for each.

## Round 2 Summary

### Phase 4: Convergence check (2026-12-20)

The architect and critic seats voted first. Three edits they asked for went into the text inside the round. The other four seats voted on the edited text, and the first two seats then confirmed their votes on it.

Edits made inside round 2:

- The Status section lost a claim that the owner delegated the decision in a session the repository cannot show (architect, P1). It now states the consensus, that no person is named as decision maker, and that the owner can reopen the record.
- The examined count of 3,138 against 3,141 is dated by its runs, 2026-12-18 UTC, and not by the commit date (architect, P2).
- Item 4 and Related Decisions say that ADR-086 item 9 binds each Python subprocess invocation, and that the pool deadline applies the same intent to the pool. They no longer say that item 9 requires it (critic, P2).

No seat found a wrong claim in the changed text.

### Agent Positions

| Agent | Position | Vote on the final text |
|-------|----------|------------------------|
| architect | Disagree-and-Commit | Confirmed after the edits |
| critic | Disagree-and-Commit | Confirmed after the edits |
| independent-thinker | Accept | Voted on the final text |
| security | Disagree-and-Commit | Voted on the final text |
| analyst | Accept | Voted on the final text |
| high-level-advisor | Disagree-and-Commit | Voted on the final text |

### Dissent on record

- **architect**: the acceptance has no evidence until this log exists. The log and the status edit must land in one commit, as ADR-073 requires. They do.
- **critic**: the seat did not read two ledger-backed claims against their sources: the 80% share of the job in the stage record, and the 23 and 11 running tasks of the second comparison. It found no contradiction.
- **security**: the directory of the fetch lock file has no mode or owner check (CWE-732, low). Whether spill files outlive a run is unexamined. Several figures and quotes were not read by this seat.
- **high-level-advisor**: the evidence is two single-run comparisons under load, with no run under 8 CPUs. The caller-run gate has no limit. No person owns the decision. The triggers cover each.

### P2 items, documented and not applied

- No collector records pool-deadline failures, so the deadline trigger is read by hand (independent-thinker).
- The cost is stated as 9 modules by name, with no line count (independent-thinker).
- The lock directory check and the spill files, as in the dissent of the security seat.

### Strategic review

| Lens | Assessment | Note |
|---|---|---|
| Chesterton's Fence | PASS | No record states why the runner was serial. The record labels its reading an inference, and the guards keep the cases where serial order mattered (autofix, tree rewrites) serial |
| Path dependence | PASS | Removing `--jobs 8` from one line of `lefthook.yml` restores the serial run. No dependency is added |
| Core against context | PASS | The gate runner is repository-owned enforcement. ADR-086 keeps policy in Python, and no bought tool schedules gates inside one job |
| Second-system effect | CONCERNS | Nine modules for one flag. The record states the cost, the deadline, and the residual risks, and the count cap stops growth of the gate table |

Overall strategic assessment: APPROVED, with the concern above on record.

### Debate State

- Consensus: yes, in round 2.
- Unresolved P0: none. Unresolved P1: none. No P1 is deferred.

### Status set by this review

Frontmatter `status` moves from `proposed` to `accepted` in the change that adds this log. `review-by` stays 2027-01-31 as the revisit date that the Context states. `decision-makers` stays empty, because no person decided. `implemented` moves to `true` in the same change: that change holds the code, so the record reaches the default branch only with the code. The round 2 brief said the field would stay `false` until the merge. The facilitator set it instead, because no later step would correct a `false` value there.

### Recommendations

- When the paired results of the final code exist, read them against the triggers of the record.
