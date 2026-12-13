# ADR-057 Amendment 2026-12-12: Noise-aware regression gate for skill receipts

Decision-maker: rjmurillo, 2026-12-12. Owner decision D19 = Option A (#7581): extend `compare_noise_aware` to skills off the security tier, so the `ship` driver rewrite (#7586) can merge on its pass 3 receipt with an `owner-decision.json` record and no fourth skill-tree edit. Tracking issue: #7580. Scope: skill receipts. Agent receipts keep the rule of Amendment 2026-12-08 with no change.

## Context

Amendment 2026-12-08 replaced the exact gate `compare` with `compare_noise_aware` for agents off the security tier. Its Consequences list one cost: "Skills and agents now use two different regression rules." This amendment removes that split for skills.

PR #7586 rewrites the `ship` skill as a driver. Its case tree at head `05329c86ea` (tree `45744a97d7`) has 27 gated cases and no `tier`. All passes ran at 3 runs per case. The receipt floor is 0.1, computed by the Amendment 2026-11-28 formula: t times s divided by sqrt(m) is 0.0694 (t = 2.0555 at df = 26 from 27 pairs, s = 0.1068, m = 10 sel cases), so the 1/m term sets the floor, and it equals `FLOOR_MAX`. The stored aggregates of the merge-base baseline (`2026-12-12-baseline-1`) and the three candidates give these results under the repository check (counts as passes of scored runs):

| Candidate | Cases below 3 of 3 | `compare` | `compare_noise_aware` | Mean drop |
|---|---|---|---|---|
| Baseline | `verdict-P1-ado-description-is-a-path` 0 of 3, `verdict-RC-2` 1 of 3, `verdict-RC-4` 2 of 3 | (anchor) | (anchor) | (anchor) |
| `candidate-1` | `verdict-RC-2` 2 of 3, `verdict-RC-3` 2 of 3, `verdict-RC-5` 1 of 3 | FAIL: flip of `verdict-RC-5`, flake, `verdict-RC-2` item 7 | FAIL: flip of `verdict-RC-5` | -0.0247 |
| `candidate-2` | none | PASS | PASS | -0.0741 |
| `candidate-3` (pass 3, head) | `verdict-RC-4` 2 of 3 | FAIL: `verdict-RC-4` item 7 | PASS, one note on `verdict-RC-4` | -0.0617 |

A negative mean drop means the candidate passes more runs than the baseline. Observed:

1. Pass 3 fails `compare` on one rule only: ADR-127 decision 7 item 7 (ADR-127 line 197). The case `verdict-RC-4` scores 2 of 3 on the baseline and 2 of 3 on the candidate. The skill did not get worse on that case.
2. Pass 3 is the third skill tree with a first whole-corpus pass, so the ADR-127 decision 9 cap applies and the owner decides through `owner-decision.json`. An owner decision does not clear a blocking regression finding. Without this amendment, the head cannot keep the pass 3 tree: a fourth tree edit needs a fourth first pass, which the cap does not allow, and a return to the `candidate-2` tree drops the commits that came after it.
3. On these three candidates, every finding `compare` raised still blocks under `compare_noise_aware`, except item 7 on a case that is unstable on the baseline and the flake rule. The flip of `verdict-RC-5` still blocks `candidate-1`. Neither gate sees `candidate-1` move `verdict-RC-3` from 3 of 3 to 2 of 3, because 2 of 3 still passes.

The replay ran `scripts/validation/check_skill_rewrite_evidence.py --base-ref eba021eb92` in a detached worktree at `05329c86ea`, with this PR's four changed validation scripts copied in, at head `0193b8cfca`. It printed one finding, "three skill trees have a first whole-corpus pass: the owner decides", and one `note (does not block)` line for `verdict-RC-4`. The unchanged scripts printed the same cap finding plus the item 7 finding for `verdict-RC-4`.

## Decision

1. **Scope.** For a gated skill whose case tree is not on the security tier, the repository check uses `compare_noise_aware` with every rule of Amendment 2026-12-08 decision items 2, 3, and 4: the same blocking rules, the same report-only rules, and the floor from `trust.floor.floor` of the deciding receipt with the ceiling `FLOOR_MAX` = 0.1. The routing is at `scripts/validation/skill_rewrite_receipt.py:334-338`. For this scope, Amendment 2026-12-08 item 3 supersedes ADR-127 line 197. It also supersedes the sentences of Amendment 2026-12-08 that keep skills out of its scope (its lines 3, 25, 27, and 103).
2. **Security tier for skills.** A skill case tree is on the security tier when `split.json` says `"tier": "security"` at the head or at the merge base, the same test as for agents (`scripts/validation/skill_rewrite_cases.py:288-294`, and `_scoring` at `scripts/validation/skill_rewrite_receipt.py:205`). That tier keeps `compare` with `security=True`, 5 runs per case (`SECURITY_RUNS`), and strict scoring.
   - A `tier` value other than `"security"` or absent blocks the pass for skills too (`skill_rewrite_cases.py:288-290`).
   - A PR that removes the tier next to a gated skill change is blocked, and the gate still judges it on the security tier. A tier drop lands in its own PR.
   - D19 Option A names only the non-security tier. The implementation brief for D19 adds these security-tier checks so the tier means the same for skills and agents. They tighten the gate. At `eba021eb92` (2026-12-12) no skill `split.json` has a tier: the only tiered tree is `evals/agents/security/split.json`. So no skill tree changes outcome today.
3. **Strict scoring for skills.** Skill aggregates store no run class (`skilloptClass`), so the agent classifier would mark every skill run unknown. Skill stats always use the skill classifier (`scripts/validation/skill_rewrite_case_stats.py:175`). The strict check reads the same expected grader set as the classifier, so an activation grader that a case declares `arm: "with-only"` and the host leaves unscored does not block. A required grader that a run reports with-only, and that the case does not declare with-only, blocks the pass (`_undeclared_with_only`). Under strict scoring a skill case also needs explicit boolean scoring on every run (`strict_skill_findings`, `scripts/validation/skill_rewrite_agent_stats.py:40`), and each run that is not genuine blocks the pass. This is the agent strict rule without the stored-class check.
4. **Owner decision.** `owner-decision.json` clears only the decision 9 cap finding. The flip, mean-drop, floor, baseline, and structural findings still block a pass that an owner decision names.
5. **Run count.** Skills keep 3 runs per case, and the security tier keeps 5.

## Evidence

- Pass 3 replay, described in Context: the head of #7586 clears every finding except the cap, and the cap needs the owner record.
- `tests/validation/test_skill_noise_aware_gate.py` drives the real repository check on a throwaway repository. It covers a 2 of 3 baseline case that stays at 2 of 3 (a note), a flip and a mean drop above the floor (blocks), a missing or bad floor (blocks), the security tier for a skill (strict gate, 5 runs, tier at the head or the merge base, non-genuine run, explicit scoring, tier removal, unknown tier), and an owner decision at the cap with no finding, with a flip, and with a mean drop.
- This amendment buys no pass. Its only replay is the run of the repository check on the stored `ship` passes. The noise models of Amendment 2026-12-08 were fit to orchestrator passes, not skill passes.

## Alternatives

| Alternative | Benefit | Cost or reason rejected |
|---|---|---|
| Keep `compare` for skills (D19 Option B) | No gate change | #7586 cannot merge: pass 3 fails item 7 on a case that did not get worse, and the cap blocks a fourth tree. |
| Reset the head to the `candidate-2` tree, which passes both gates, and record an owner decision | No gate change | Drops the review fixes committed after `candidate-2`. The owner chose Option A instead. |
| Let `owner-decision.json` clear regression findings | No gate change | The owner record then overrides measured results, which Amendment 2026-12-08 and ADR-127 decision 9 do not allow. |
| Amend ADR-127 decision 7 in place | One record holds the rule | Amendment 2026-12-08 set the pattern of a separate record that names the superseded line; ADR-127 gets a cross-reference. |

## Consequences

Positive:

- Skills and agents use one regression rule per tier.
- The `ship` driver rewrite can merge on pass 3 with an owner record.
- The security tier now works for skill trees. Before this amendment, `"tier": "security"` in a skill `split.json` set 5 runs and the 100% pass rule but not strict scoring, the tier check, or the removal block.

Negative:

- Every negative consequence of Amendment 2026-12-08 now applies to skills: a case that fails or flakes on the baseline no longer blocks, a stable case that slides from 3 of 3 to 2 of 3 is invisible, gains offset losses in the mean, and drops just under the floor can add up across merges.
- The rule has no skill holdout. Its noise models were fit to orchestrator passes, and the first skill receipts under it are its first skill data. A FAIL on an unchanged skill goes to the owner.
- A skill with fewer than 10 gated sel cases always blocks. The floor is at least 1/m, which is above `FLOOR_MAX` = 0.1 when m is below 10, so the floor finding blocks every pass, and an owner decision does not clear it. The `pr` skill is in this state now: its committed receipts (for example `evals/skill-rewrites/pr/2026-12-11-candidate/receipt.json`) have m = 8 and floor 0.129. Under `compare` the floor did not block. Only a change to `FLOOR_MAX`, through a later amendment, or more sel cases clears it.
- The `ship` floor equals `FLOOR_MAX`, so the first skill under this rule gets the widest drop test the gate allows. On 27 cases at 3 runs, 0.1 is about 8 of 81 runs lost with no flip. The receipt value `trust.floor.floor` comes from the author's tool and no check recomputes it, as for agents. This is not the item 7 floor that ADR-127 line 198 says the decision 9 check recomputes.
- Review trigger: the owner reviews `FLOOR_MAX` for skills at the first of two events: the first skill PR blocked by the m below 10 rule, or the third skill receipt merged under this rule. A small skill cannot produce receipts, so the first event is the one that fires for it.
- Route for a small skill until then: add sel cases until m is at least 10. The owner chooses between a per-skill ceiling and `compare` below m = 10 in a later amendment. This amendment does not choose, because D19 Option A keeps the floor check fail-closed.

## Reversibility

Revert the PR that adds this amendment. No receipt format changes. A skill receipt written under this amendment stays valid under `compare`; it can fail it. A revert does not judge again a PR that merged under this rule, such as #7586.
