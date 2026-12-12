# ADR-057 Amendment 2026-12-08: Noise-aware regression gate for agent receipts

Decision-maker: rjmurillo, 2026-12-08. Owner decision D9 = B: fix the gate before more passes are bought, instead of buying more passes against the exact gate. Owner decision D10 = A: use the rule in this amendment (the `shipped` row of the replay, which gives the same results as the row named r3) and keep 3 runs per case. Scope: agent receipts on the non-security tier. Skill receipts and the agent security tier are unchanged. [Amendment 2026-12-12](ADR-057-amendment-2026-12-12-noise-aware-skill-regression.md) extends this rule to skill receipts.

## Context

The receipt gate compares a baseline pass with a candidate pass through `compare` in `scripts/validation/skill_rewrite_case_stats.py`. Every rule in it is an exact count or rate test. ADR-057 Amendment 2026-11-28 item 5 keeps the measured noise floor out of the regression gate: "The floor binds the keep decision of a hillclimb, not the regression gate." The same amendment states the effect: "A null edit can still be blocked or kept by chance, and no override flag exists."

PR A3 (#8009) bought orchestrator passes to close the receipt boxes of PR #7944. All passes ran with `claude-sonnet-5-5`, judge `haiku`, 3 runs per case, Claude Code 2.1.337, under the safety reviews of 2026-12-06 and 2026-12-07. The orchestrator tree has 35 gated cases at both commits below.

- Passes at `50d3bb4824` (2026-12-06): baseline, rerun, probe, and candidate of an unchanged `orchestrator.md`. Receipt floor 0.0438.
- Passes at `aa8d78c8d4` (2026-12-07): the same four, after PR #8070 fixed two cases. Receipt floor 0.0286.

A same-agent pair is an ordered pair of two passes of the unchanged agent: baseline, rerun, and candidate give 6 ordered pairs per commit. Observed, from the stored aggregates:

1. `compare` returned FAIL on all 12 ordered same-agent pairs (6 per commit). The agent file did not change between the two sides of any pair.
2. The rule that failed most often is ADR-127 decision 7 item 7 (ADR-127 line 197): "Each scenario of either kind must pass every scored run on the after side." A case that passes 2 of 3 baseline runs is unstable, and it then fails the gate on any after-side miss.
3. With verdict-S24 removed, 3 of the 6 pairs at `aa8d78c8d4` still failed, on verdict-S2 and verdict-S19.
4. Raising the run count does not help. A replay of `compare` at 5 runs per case gave a same-agent PASS rate of 0.0% on both commits.

An agent gate that blocks an unchanged agent at about 100% gives no information. A contributor cannot tell a real regression from noise.

## Decision

1. **Scope.** For a gated agent whose case tree is not on the security tier, the repository check uses `compare_noise_aware` (`scripts/validation/skill_rewrite_case_stats.py:239`). The routing is at `scripts/validation/skill_rewrite_receipt.py:334-338`. Skill receipts and the agent security tier keep `compare` and every rule in it (Amendment 2026-12-12 moves skill receipts that are not on the security tier to this rule).
   - The tier is the security tier when `split.json` says `"tier": "security"` at the head or at the merge base (`scripts/validation/skill_rewrite_cases.py:292`). A PR that removes the tier next to a gated change is blocked and still gets the strict gate. A tier drop lands in its own PR.
   - For an agent case tree (Amendment 2026-12-12 adds skill trees), a `tier` value other than `"security"` or absent blocks the pass (`skill_rewrite_cases.py:288-290`).
2. **Blocking rules.** Let n be the minimum scored runs per case: 3, or 5 on the security tier. A case passes when it passes at least `ceil(2n/3)` of its scored runs (`required_passes`, `skill_rewrite_case_stats.py:43`). These rules block the pass:
   - The gated-case floor and carried-case floor (`floor_findings`, `skill_rewrite_receipt.py:333`), unchanged.
   - The stable-base fraction of ADR-057 Amendment 2026-09-30, unchanged.
   - A case with fewer than n scored runs on the after side (`skill_rewrite_case_stats.py:258`), unchanged.
   - A flip (`skill_rewrite_case_stats.py:257`): a case that passed every one of its n baseline runs passes fewer than `ceil(2n/3)` after runs. At n = 3, a case at 3 of 3 flips at 0 or 1 of 3. A drop to 2 of 3 is not a flip, and a case at 2 of 3 on the baseline cannot flip.
   - A drop in the mean per-case pass rate larger than the noise floor: `drop > floor + 1e-9` (`skill_rewrite_case_stats.py:263`). The mean runs over every gated case, stable or not; `compare` scored stable cases only. A case pass rate is the fraction of its scored runs passing the declared deterministic grader set. This is the quantity the Noise floor row of Amendment 2026-11-28 item 5 measures.
3. **Report-only rules.** For this scope, two rules print as `note (does not block)` lines and no longer block:
   - The 40 percent flake block. With it kept blocking, the replay gives a same-agent PASS of 47.5% (`50d3bb4824`) and 49.9% (`aa8d78c8d4`).
   - ADR-127 decision 7 item 7, which requires a case that fails or is unstable on the baseline to pass every after run. Its purpose (ADR-127 lines 194 to 197): the runner excludes such a case from the flip set, so without item 7 it can regress with no gate. Under this amendment, the mean-drop test covers those cases in aggregate only. For this scope, this item supersedes ADR-127 line 197.

   The exact after-score test (reason text "after score X is below baseline Y") is replaced by the mean-drop test in item 2.
4. **Floor source.** The floor is `trust.floor.floor` of the deciding (candidate) receipt. That is the value `skillopt trust floor` writes with the formula of Amendment 2026-11-28 item 5. A value that is missing, not a number, a boolean, NaN, or outside (0, 0.1] blocks the pass (`skill_rewrite_receipt.py:194`, `FLOOR_MAX` at line 69). The ceiling is about 2.3 times the larger measured floor, so a receipt cannot switch the drop test off. For this scope, this item supersedes two sentences of Amendment 2026-11-28: "The floor binds the keep decision of a hillclimb, not the regression gate" (ADR-057 line 437) and "no override flag exists" (line 455) as it applies to the exact gate.
5. **Run count.** The agent tier keeps 3 runs per case. The security tier keeps 5.
6. **Holdout.** The rule was chosen on the passes listed in Context, all of the orchestrator.
   - The holdout is the first set of orchestrator passes bought after this amendment merges, for the receipts of PR #7944: baseline, rerun, and candidate of the unchanged agent. The passes at `50d3bb4824` and `aa8d78c8d4` are not the holdout.
   - Both checks pass together about 76% of the time at about 87% each, so a failure on noise alone is likely about 1 time in 4. A failure does not by itself falsify the rule.
   - The check: `compare_noise_aware` on baseline to rerun and on baseline to candidate.
   - If either check fails, the result goes to the owner (rjmurillo), who keeps the rule or reverts it (see Reversibility). The rule is not tuned on that data.
   - Other agents have no holdout of their own. Their first receipts run under this rule. A FAIL on an unchanged agent goes to the owner in the same way.

## Evidence

A free replay modeled each case as a Bernoulli source and drew both sides of a pair from it, with 4000 trials per row. Each row called `compare_noise_aware` as committed. No pass was bought for the replay. The script is `replay_rules.py`, a session artifact outside Git; the pass aggregates are also outside Git.

Same-agent PASS depends on how the replay sets each case rate. The plug-in model uses the pooled rate over baseline, rerun, and candidate (9 runs per case). The pooled-class model gives all cases at 9 of 9 one shared rate, drawn from their joint record of 270 (`50d3bb4824`) or 288 (`aa8d78c8d4`) passing runs. It gives each other case its own Jeffreys rate. The per-case Jeffreys model gives every case its own Jeffreys rate. It assumes each case at 9 of 9 fails about 5% of runs, which predicts about 13 failures in those 270 runs where 0 occurred. It is a worst-case bound.

| Commit | Plug-in | Pooled-class | Per-case Jeffreys |
|---|---|---|---|
| `50d3bb4824` (floor 0.0438) | 90.2% | 86.9% | 62.1% |
| `aa8d78c8d4` (floor 0.0286) | 86.6% | 87.2% | 61.4% |
| `compare`, either commit, any model | 0.0% | 0.0% | 0.1% or less |

In the plug-in and pooled-class models, 95% to 99% of same-agent failures include a flip of a stable case.

Regressions caught, plug-in model, 3 runs:

| Commit | Probe pass | One stable case at 0 of 3 | Two stable cases at a 1/3 pass rate |
|---|---|---|---|
| `50d3bb4824` | 100% | 100% | 95.0% |
| `aa8d78c8d4` | 100% | 100% | 95.7% |

The second column follows from the flip rule and is not a measurement. The replay tested no regression of a case that is unstable on the baseline, and no diffuse drop below the floor.

Fit check on the stored passes (the same passes that set the rates, so not out of sample): `compare_noise_aware` passed all 6 ordered pairs at `50d3bb4824`. At `aa8d78c8d4` it passed 4 of 6: it failed baseline to candidate on a verdict-S19 flip (3 of 3 to 1 of 3), and rerun to candidate on flips of verdict-S19 and verdict-S2. That is 10 of 12 ordered pairs, and 4 of 6 forward pairs (baseline or rerun first, candidate last). It failed every pair against the probe.

## Alternatives

| Alternative | Benefit | Cost or reason rejected |
|---|---|---|
| Keep `compare` for agents | No change; catches every tested regression | Same-agent PASS 0.0% at 3 and 5 runs, so a red gate carries no signal. |
| Keep `compare` at 5 runs | Uses the security-tier run count | Same-agent PASS stays 0.0% in the replay; 5 runs cost 5/3 of 3 runs per pass. |
| This amendment with the flake block kept blocking | Keeps one more exact rule | Same-agent PASS 47.5% to 49.9%. |
| Mean within the floor and no stable case at 0, only (r2) | Same-agent PASS 97% to 98% | Two stable cases dropping to a 1/3 pass rate escape 28% to 36% of the time. |
| This amendment at 5 runs | Two-case partial regression caught 99.9% | Same-agent PASS 85%, no better than 3 runs, at 5/3 of the cost. |
| Amend ADR-127 decision 7 in place | One record holds the rule | ADR-127 governs skills too; this change is agent-only. Item 3 names the superseded line. |

## Consequences

Positive:

- An unchanged agent passes the gate in about 87% to 90% of pairs under the models that fit the data (61% under the worst-case model). A red result is weak evidence of a change, not proof.
- The tested regression shapes are caught at 95% or more, and a full collapse of a stable case at 100%.
- The floor that `skillopt` already measures now has an effect in the repository check.

Negative:

- About 1 pair in 8 still fails on noise for an unchanged agent, mostly through a flip of a stable case. The fit check failed 2 of 6 forward pairs.
- A case that fails or flakes on the baseline no longer blocks. A candidate can leave a failing case failing, or take a case from 2 of 3 to 0 of 3 (a mean drop of 0.019 over 35 cases, below both floors), and only a note records it.
- A stable case that slides from 3 of 3 to 2 of 3 is invisible: it is not a flip, and it moves the mean by about 0.0095.
- Gains offset losses in the mean. A case that improves from 0 of 3 to 3 of 3 can hide a lost unstable case.
- Each merge compares with its own baseline, so repeated drops just under the floor can add up. Nothing anchors to an older reference.
- The replay treats runs and cases as independent. A judge or API incident that fails many cases at once makes the real noise larger than the replay shows.
- The rule was selected on the same orchestrator passes it was measured on. Decision item 6 bounds that risk; it does not remove it.
- The floor is attested by the author's tool, as every trust value is (Amendment 2026-11-28 item 5). Within (0, 0.1], a wrong floor changes the verdict. A reviewer reads it.
- The ceiling of 0.1 fits a corpus of about 35 cases. A small corpus with an honest floor above 0.1 blocks with the message "not a number in (0, 0.1]" until the owner raises `FLOOR_MAX`.
- Skills and agents now use two different regression rules. Amendment 2026-12-12 removes this split.

## Reversibility

Revert the PR that adds `compare_noise_aware`, the routing, the floor ceiling, and the tier checks. No receipt format changes. Receipts written under this amendment stay valid under `compare`; they can fail it.
