# Skill-bootstrap past-bug replay

**2026-12-20.** The [historical replay](#historical-results) rejected the
project rule. The evaluator recognized transfer on the controlled history
and the skill improved [capability](#capability-comparison) on frozen tasks.
Only the evaluation process belongs in the distributed skill.

**Diff-only decision on 2026-12-19.** Stop under plan section 7.3, item 1.
The second and final draft gained six training catches and lost seven
held-out catches. The aggregate gate rejected it. See [the final run](#second-draft-results)
for the controls, counts and reproduction steps. No gate shipped in that run.

Initial result, 2026-12-12, at `9e5b10e408` (2026-12-12): **abort condition 2 of the
plan fired.** A byte-identical rerun of the no-skill reviewer disagreed with
the first run on 6 of 11 held-out cases by catch rate (0.5455) and on 4 of 11
by majority vote (0.3636). The plan's abort line is 20% at 2 trials per case.
At this noise level a 2-trial held-out replay cannot tell a skill that
generalizes from one that does not. The stage was not shipped.

Plan: `.project-toolkit/plans/active/2026-12-12-skill-bootstrap-past-bug-replay-eval-plan.md`
(section 7.3, abort condition 2).

## What ran

| Step | Command | Output |
|---|---|---|
| Convert | `scripts/eval/skill_bootstrap_replay.py convert` on `evals/code-review-catch-rate/corpus.json` (32 vetted pairs, PR #7302) | `vetted.json` (not committed, see below) |
| Freeze | `bootstrap_replay.py freeze --seed skill-bootstrap-replay-2026-12-12` (stratified, sel ratio 1/3) | `frozen.json`, `train_view.json` (not committed): 21 train, 11 sel |
| Author | `skill_bootstrap_replay.py author`: one `claude-sonnet-5-5` call, no tools, whose whole input is `train_view.json` | `runs/2026-12-12-rule-v1.md` (850 words) |
| Leak check | `bootstrap_replay.py validate --skill rule-v1.md` | 0 held-out leaks |
| Replay | `skill_bootstrap_replay.py run`, `EVAL_PROVIDER=claude-cli`, model `claude-sonnet-5-5`, 1 trial train, 2 trials sel, arms `baseline`, `with_skill`, `null_control` (sel only) | `runs/2026-12-12-claude-sonnet-5-5-rows.jsonl`: 108 calls, 0 errors, 190,187 output tokens |
| Score | `bootstrap_replay.py score` | `results/2026-12-12-claude-sonnet-5-5.json` |

## Reproduce the frozen corpus

The corpus files are not committed. The `structured-cardinality-policy`
pre-commit hook reads count words in quoted historical commit subjects (for
example "4 post-merge defects") as claims about the sibling `defect_files`
array. The freeze is deterministic, so regenerate it outside the checkout:

```bash
OUT=$(mktemp -d)
uv run python scripts/eval/skill_bootstrap_replay.py convert \
  --corpus evals/code-review-catch-rate/corpus.json --out "$OUT/vetted.json"
python3 src/claude/skills/skill-bootstrap/scripts/bootstrap_replay.py freeze \
  --vetted "$OUT/vetted.json" --repo . --seed skill-bootstrap-replay-2026-12-12 \
  --out "$OUT/frozen.json" --train-out "$OUT/train_view.json"
```

Expected on 2026-12-12: `cases_sha256`
`977f82f051b099245bf0a2f6d9f79f2138e89f38cad5d372c837953fe02b9799` and
`split_fingerprint`
`54a61fa110056f4005ac7371c9c55da0a3c04b6218e4aef9f57f97935dfea27f`. A second
freeze in the same session produced both values again. Then rescore from the repository root with
`python3 src/claude/skills/skill-bootstrap/scripts/bootstrap_replay.py score --frozen "$OUT/frozen.json" --results evals/skill-bootstrap-replay/runs/2026-12-12-claude-sonnet-5-5-rows.jsonl`.

## Scores (2026-12-12, `9e5b10e408`)

| Split | Arm | Strict catch rate | Same-file hit rate | Wilson 95% (trials) |
|---|---|---|---|---|
| train (21) | baseline | 0.667 | 0.952 | 0.454 to 0.828 |
| train (21) | with_skill | 0.667 | 0.952 | 0.454 to 0.828 |
| sel (11) | baseline | 0.591 | 0.864 | 0.387 to 0.767 |
| sel (11) | with_skill | 0.545 | 0.864 | 0.347 to 0.731 |

Verdict printed by the tool: `regression` (exit 1), on one held-out case
(CR08: baseline 2 of 2, with_skill 1 of 2). On train the rule gained 5 cases
and lost 5, for a delta of 0.0. Both results sit inside the measured noise.

## Validity checks

- No output contains a fix SHA prefix or a fix subject (0 of 108).
- The `claude-cli` provider runs with `--tools ""`, empty `--setting-sources`,
  and an empty MCP config, so the reviewer cannot read the repository.
- Three held-out cases rerun from an empty directory
  (`runs/2026-12-12-empty-cwd-probe-rows.jsonl`) caught CR04 1 of 2, CR16 2
  of 2, CR26 2 of 2: the same range as the in-repository arms. CR04 flipped
  again.

## Surprise

The no-skill baseline caught 59% of held-out bugs (13 of 22 trials). The
2026-11-10 catch-rate run on the same 32 pairs caught 3 of 32 (9%) with
`claude-sonnet-5`, the `code-reviewer` agent prompt, and about 18,000 output
tokens per call. This run used `claude-sonnet-5-5`, the generic reviewer prompt
in `replay_split.DEFAULT_SYSTEM`, and about 1,760 output tokens per call. The
plan sized the gate for a low baseline with room to lift. The measured
baseline leaves less headroom, and its run-to-run noise matches memory E014
(two identical baselines disagreed on 14 of 81 defects).

## Higher-trial escape clause (checked 2026-12-13)

Abort condition 2 aborts single and double trial gating "unless a cheaper
deterministic/lower-variance verifier is feasible". More trials per case is
the lower-variance route. The check used only rows already in `runs/`: every
no-skill row on a sel case (baseline, null_control, and the empty-cwd probe),
graded with `replay_score.grade`. No new model calls.

Per-case no-skill catch rate (2026-12-13, rows from 2026-12-12):

| Case | Trials | Caught | Case | Trials | Caught |
|---|---|---|---|---|---|
| CR02 | 4 | 1 | CR26 | 6 | 4 |
| CR04 | 6 | 4 | CR28 | 4 | 2 |
| CR08 | 4 | 4 | CR29 | 4 | 1 |
| CR13 | 4 | 0 | CR30 | 4 | 4 |
| CR16 | 6 | 5 | CR32 | 4 | 2 |
| CR18 | 4 | 0 | | | |

Seven of 11 cases (2026-12-13) give mixed results with no change to the
reviewer. Monte Carlo projection (40,000 runs per row, seed 7) for a skill
that changes nothing: each arm draws each case as a Bernoulli source at the
rate above.

- `replay_score` columns: the gate as built. It compares per-case pass
  rates. A case where the null rerun rate differs from the reference rate is
  noise for gains and regressions. "Accept" is no regression, at least one
  gain, and a positive mean sel delta.
- `pair-gate` columns: skillopt's gate on `export-skillopt` output. It
  compares majority-vote booleans (rate above 0.5). Any regression blocks.
  The null control removes gains only.

| Trials per sel case | Sel calls (3 arms) | `replay_score` P(regression) | `replay_score` P(accept) | `pair-gate` P(regression) | `pair-gate` P(ACCEPT_PARETO) |
|---|---|---|---|---|---|
| 2 | 66 | 0.57 | 0.18 | 0.74 | 0.16 |
| 5 | 165 | 0.50 | 0.17 | 0.69 | 0.15 |
| 7 | 231 | 0.47 | 0.17 | 0.65 | 0.15 |
| 15 | 495 | 0.38 | 0.15 | 0.54 | 0.15 |

Across the two gates and four trial counts, a simulated no-op skill earned
acceptance in 15% to 18% of runs and a regression verdict in 38% to 74%.
These simulations cannot estimate how often a real improvement would fail.
We stopped the per-case experiment and skipped the live 5-trial rerun.
We later tested the [aggregate gate](#aggregate-gate-test-pre-registered-2026-12-13-before-any-model-call).

Each input rate came from 4 to 6 trials. With independent trials the
estimated rate converges, but near 50% a few outcomes can change a
majority vote at the counts we tested.

## Options considered on 2026-12-13

- A larger held-out set: needs a second vetted corpus; the miner found 35
  blame-confirmed candidates in the last 600 commits alone (2026-12-12).
- An aggregate gate (mean sel delta, not a per-case Pareto check): a new gate
  design. It must pass its own null-control test on live data first. At 7
  trials on these 11 cases, the mean sel delta of a no-op skill has a
  standard deviation of 0.059 (sqrt(2 * sum(p(1-p)) / k) / 11 over the rates
  above), so it detects a lift of about 0.12 at best.

At that point the replay scripts and 109 tests were on the branch.
The skill first integrated historical replay on 2026-12-20.

## Aggregate gate test (pre-registered 2026-12-13, before any model call)

The owner asked for a live test of an aggregate mean-delta gate. This section
fixes the gate and the test before the run. Nothing here changes
`replay_score.py`. The gate copies two rules the repository already has,
and adds no rule of its own:

- The noise floor of ADR-057 (Amendment, the "Noise floor" row):
  `floor = max(t(0.975, df) * s / sqrt(m), 1/m)`. Here `s` is the standard
  deviation of the per-case differences between two unchanged no-skill
  arms, `m` is the number of sel cases, and `df = m - 1`.
- The two structural blocks of `compare_noise_aware` in
  `scripts/validation/skill_rewrite_case_stats.py`: the stable-case flip and
  the stable-baseline fraction.

Gate (sel split, 11 cases, 7 trials per case per arm, trials 0 to 6):

1. Per-case rate: caught trials over valid trials.
2. `s` comes from `null_control - baseline` over the 11 cases. `df` is 10.
3. `D = mean(with_skill) - mean(baseline)`.
4. A baseline case is unstable when its rate is above 0.5 and below 1.0.
   Fewer than 6 stable cases makes the verdict `inconclusive`.
5. A stable-case flip is a case with baseline rate 1.0 and with_skill rate
   at or below 0.5.
6. The verdict is `regression` when `-D > floor` or a stable case flips. It
   is `accept` when `D > floor`. Otherwise it is `no_transfer`.

The run adds trials 2 to 6 to the recorded trials 0 and 1, for `baseline`,
`null_control`, and `with_skill` (rule v1) on sel. That is 165 calls, with the
same model, provider, and prompts as the 2026-12-12 run. No train calls.

The test reports:

1. False accept: the gate verdict and the z-score of `null_control` scored as
   the candidate against `baseline`. It also reports a permutation rate:
   pool the 14 no-skill trials per case and split them at random into two
   arms of 7, 10,000 times.
2. Power: the probability of `accept` for a true lift of 0.10, 0.15, and
   0.20, simulated from the pooled no-skill rates. Each sim draws its own
   floor. The lift goes to each case in proportion to its headroom.
3. The verdict on rule v1, with a bootstrap interval over the 11 cases.
4. Drift: trials 0 and 1 (2026-12-12) against trials 2 to 6 (2026-12-13), per
   arm.

Added on 2026-12-20, after the registration and the run: the script reports a candidate `accept` as `inconclusive` when the null rerun is not `no_transfer`. The rule covers the `caught` and `file_hit` verdicts. It fires when the `caught` null rerun returns any other verdict: `accept`, `regression`, or `inconclusive`, which includes too few stable baselines. In each case the rerun gives no clean reference. The shipped `replay_aggregate.py` gate is broader: it turns every candidate verdict into `inconclusive` in that case. This script changes only an `accept` and keeps the other verdicts as registered.
Added on 2026-12-22: a `file_hit` `accept` also becomes `inconclusive` when the `file_hit` null rerun is not `no_transfer`. A null review can name the right file with a wrong class, which is a file hit and not a catch, so the `caught` null rerun does not show it. The report gains no field; the reason text on the verdict records the change.
Neither archived verdict was `accept`, so no archived report changes. The power and permutation figures below describe the registered rule. The added rule can only lower the accept rate and raise the `inconclusive` rate.

## Aggregate gate test: results (run 2026-12-14)

Run: 165 calls from 05:39 to 05:50 UTC on 2026-12-14, 0 errors, 334,314
output tokens, `EVAL_PROVIDER=claude-cli`, requested model
`claude-sonnet-5-5` (the rows do not record the served model). Rows:
`runs/2026-12-14-aggregate-gate-rows.jsonl`. Report:
`results/2026-12-14-aggregate-gate-report.json`, from
`scripts/eval/skill_bootstrap_replay_aggregate.py` (seed 7, 10,000
iterations). 77 graded trials per arm (2026-12-14). The pre-registration
commit `23a62b3ee6` is dated 2026-12-14T05:39:17Z, 19 seconds before the run
started at 05:39:36Z. The null prompts are byte-identical to the baseline
prompts (`system` and `user`) on 11 of 11 sel cases (2026-12-14).

| Arm | Mean sel catch rate (7 trials per case) |
|---|---|
| baseline | 0.571 |
| null_control | 0.519 |
| with_skill (rule v1) | 0.571 |

Pre-registered verdicts:

| Candidate | D | Floor | z | Stable baselines | Verdict |
|---|---|---|---|---|---|
| null_control | -0.052 | 0.144 | -0.80 | 5 of 11 | `inconclusive` |
| with_skill (rule v1) | 0.000 | 0.144 | 0.00 | 5 of 11 | `inconclusive` |

Both verdicts are `inconclusive` for the same reason: the stable-baseline
rule copied from `compare_noise_aware` needs 6 stable cases, and this corpus
has 5 on this draw (2026-12-14): CR08, CR13, CR18, and CR30 at 1.0 or 0.0, and
CR32 below 0.5. The rule binds as registered; this test does not drop it after
the fact.

Outside the registered verdict, for reading only: without the stable rule,
both D values sit inside the floor, so both would be `no_transfer`. The null
rerun does not false-accept, and rule v1 shows no lift on `caught` (case
bootstrap 95% interval -0.143 to 0.169). On `file_hit` (abort condition 1
names both), rule v1 moves from 0.883 to 0.948, a delta of 0.065 against a
`file_hit` floor of 0.091 from the same null pair: also inside the floor.
Rule v1 moves cases in both directions. CR13 rises from 0.00 to 0.57 and CR02
from 0.57 to 0.86. CR32 falls from 0.29 to 0.00 and CR04 from 0.86 to 0.57.

Permutation over the 14 pooled no-skill trials per case (two arms of 7,
floor and D from the same pair): accept 0.022, regression 0.042,
inconclusive 0.243, no_transfer 0.693.

Power (binomial simulation from the pooled no-skill rates, mean 0.545,
three independent arms of 7 trials, each sim draws its own floor):

| True lift | P(accept) | P(regression) | P(inconclusive) |
|---|---|---|---|
| 0.00 | 0.021 | 0.051 | 0.172 |
| 0.10 | 0.275 | 0.017 | 0.174 |
| 0.15 | 0.521 | 0.010 | 0.171 |
| 0.20 | 0.696 | 0.007 | 0.172 |

Drift, trials 0 and 1 (2026-12-12) against trials 2 to 6 (2026-12-14): baseline
0.591 to 0.564, null_control 0.409 to 0.564, with_skill 0.545 to 0.582. The
shifts go both ways and sit inside the trial noise; no batch effect shows.

Result:

1. The aggregate gate controls false verdicts, where the per-case gate does
   not. A no-op skill is accepted about 2% of the time, blocked about 5%,
   and ends `inconclusive` about 17%. On the same pooled 14-trial rates at 7
   trials per case, the per-case `replay_score` gate accepts a no-op skill
   0.156 of the time and blocks it 0.555 (20,000 simulations, seed 7).
2. The live verdicts were `inconclusive`, but that is one draw, not a
   property of the corpus: the simulation ends `inconclusive` 17% of the time
   and the permutation 24%. The stable count is itself noisy, because CR02,
   CR26, and CR32 sit near 0.5 and move in and out of "stable" between
   draws.
3. Power is low at 231 sel calls per verdict: a true lift of 0.15 is
   accepted about half the time. The floor (0.144) is larger than most lifts
   a single review rule is likely to give.
4. Rule v1 shows no held-out lift on `caught` (delta 0.000) or on `file_hit`
   (delta 0.065, floor 0.091). This is the input to plan abort condition 1
   (zero held-out transfer), after 1 of the 2 allowed authoring iterations.

Limits: one live null pair cannot confirm a 2% false-accept rate; that rate
rests on the binomial model and the permutation, plus no sign of a batch
effect. The case bootstrap shows how wide the case-sampling interval is with
11 cases.

## Second and final draft, protocol fixed on 2026-12-19

Keep the frozen split and the aggregate gate above. The author gets only
the training examples through the original author prompt, in an empty
working directory with tools disabled. Append this instruction to the
system prompt for the second draft.

> Write a compact review procedure under 400 words. For each common failure,
> give a concrete input or event sequence to trace through a diff, and a
> tie-breaker for overlapping defect classes. Prioritize reproducible failures.
> Do not pad findings or report one defect under multiple labels.

Use fresh, interleaved baseline, identical null and candidate calls on
the same 11 held-out cases, seven trials per arm. Reusing the first baseline
would fix the verdict in advance. Run one trial per training case for the
baseline and candidate for the overfit check. Request claude-sonnet-5-5
through claude-cli for all calls. Do not pool the earlier run or repeat
the experiment to obtain a favorable draw.

Apply the registered gate to strict catches and report same-file hits
against their own noise floor. A file hit alone cannot establish a correct
diagnosis. Check for stable flips, loss of quality, and a false verdict on
the null before claiming transfer. Report the result even if inconclusive.

## Second draft results

On 2026-12-19 Pacific time, the second draft improved training results
and lost ground on both held-out measures. The no-skill rerun returned
`no_transfer`. The aggregate gate returned **regression** for the draft.

| Measure | No skill | Identical rerun | Draft 2 | Draft change |
|---|---:|---:|---:|---:|
| Training catches | 12/21 | Unscored | 18/21 | +28.57 points |
| Held-out catches | 48/77 | 47/77 | 41/77 | -9.09 points |
| Held-out file matches | 74/77 | 72/77 | 69/77 | -6.49 points |

The held-out denominators count repeated reviews of 11 bugs on 2026-12-19.
Six cases met the baseline stability rule. CR26 fell from 7/7 to 3/7
catches, with 6/7 on the unchanged rerun. That flip triggered the
registered regression rule. The average drop alone was below the
10.02-point noise floor. The case bootstrap interval for the change
spans -29.87 to +10.39 points, so the run does not establish a population
decline. File matches also fell within their own 9.09-point noise floor.

The per-case scorer also returned `regression` (exit 1). It flagged CR32
and discounted CR26 because the rerun differed there. The training gain
exceeded the held-out change by 37.66 points. Neither draft demonstrated
transfer. The original brief rules out shipping a reduced diagnostic.

### Run integrity

- Protocol commit `f170439439` on 2026-12-19 preceded authorship. The
  direct login returned HTTP 429 before generating a draft. The author
  and every scored review used the same Claude CLI through the configured
  T3 gateway. The runner requested `claude-sonnet-5-5`. Rows omit the
  served model. The CLI does not enforce a maximum output token count.
- The author saw only the training examples and the fixed prompt. The
  draft has 597 words despite the request for fewer than 400. We scored
  the original output without editing it. The prompt check found no
  held-out leaks. No answer contained its fix subject or SHA prefix.
- Baseline and null prompts matched byte for byte. Each candidate saw
  the same diff with the draft added to the system prompt. We shuffled
  case groups and the arms within each group with Python Random seed 7.
  Twelve workers completed 273 reviews with zero errors on 2026-12-19.
  The reviews used 600,460 output tokens and authorship used 1,465.
- The scorer now rejects incomplete trial sets, duplicate rows and
  changes to the frozen split. Commit `9ca492b1a8` on 2026-12-19 also
  corrected floating-point comparisons at exact ties. Both original
  live verdicts remain inconclusive. Rescoring the earlier simulations
  changes the no-op acceptance estimate from 2.08% to 2.04%. The earlier
  report preserves the original numbers.

### Reproduce the verdicts

Rebuild the frozen corpus as above. Run these commands from the repository
root with the same `OUT`. Commit `ea0d7f367a` recorded the original results.
The current grader rejects six malformed replies on CR08, CR28 and CR32.
The first command now returns `incomplete` (exit 1). The second reports
the missing valid trials (exit 2). Keep the original rows unchanged.

```bash
python3 src/claude/skills/skill-bootstrap/scripts/bootstrap_replay.py score \
  --frozen "$OUT/frozen.json" \
  --results evals/skill-bootstrap-replay/runs/2026-12-19-v2-rows.jsonl
python3 scripts/eval/skill_bootstrap_replay_aggregate.py \
  --frozen "$OUT/frozen.json" \
  --results evals/skill-bootstrap-replay/runs/2026-12-19-v2-rows.jsonl \
  --out "$OUT/v2-aggregate.json"
```

The [exact draft](runs/2026-12-19-rule-v2.txt), [per-case report](results/2026-12-19-v2-score.json)
and [aggregate report](results/2026-12-19-v2-aggregate.json) accompany the rows. The text extension preserves the authored whitespace.
The draft SHA-256 is `12c2137ee89d7d25a57a8b2e2745307795d93799306bf88d6b5d1aed0e862712`.

## Historical context protocol, 2026-12-20

After the diff-only abort, the owner directed us to continue. Section 7.3
of the plan names an alternate test with a checkout of the introducing
commit. This test measures whether the existing draft transfers when
both reviewers can see more source context. It does not authorize another
draft or another attempt at diff-only promotion.

Freeze the existing corpus with the original seed. Keep the exact second
draft and the same requested Claude CLI model. Fetch each introducer into
a fresh detached repository with history depth one. Give both arms the
same bounded excerpts of the files at that revision, with no live shell,
network tools or access to the source checkout. No file selection depends
on the later fix. Shuffle case groups and arms with seed 7. Record a
digest of each actual prompt to check the null and all three arms.

Repeat the registered aggregate design with fresh calls. Run one training
trial each for the baseline and candidate. Run seven trials on each held-out
case for the baseline, unchanged null and candidate. Keep the previous
noise floor, stable-case protections and strict file-plus-class criterion.
An inconclusive run, a false verdict on the null, or a failed quality check
cannot earn promotion. Record negative results. Judge the replay mechanism
separately by its ability to reject memorization and leakage and recognize
a real general rule in the controlled history. Never ship the proposed
project rule inside the skill.

## Historical results

The [historical scorer](results/2026-12-20-historical.json) returned
`memorized_overfit` (exit 1). The [independent calculation](results/2026-12-20-aggregate.json)
on the scored held-out rows agreed on all strict per-case rates, both
mean deltas, floors and verdicts. Neither version of the rule qualifies.

| Measure | No guidance | Unchanged repeat | Draft | Draft minus baseline |
| --- | ---: | ---: | ---: | ---: |
| Training catches | 12/21 | Unscored | 18/21 | +28.57 points |
| Held-out catches | 47/77 | 47/77 | 43/77 | -5.19 points |
| Held-out file matches | 70/77 | 68/77 | 69/77 | -1.30 points |

Seven of 11 baseline cases were stable. None flipped. The unchanged
control and draft both returned `no_transfer` under the 20.58-point
floor. The case bootstrap interval was -24.68 to +12.99 points. This
does not establish a population decline. The report gives descriptive
Wilson intervals and flags the 33.77-point overfit gap. Repeated trials
on one bug are correlated. Split summaries subtract rounded rates, while
the aggregate decision uses unrounded paired differences.

The protocol at commit `e23d478640` (2026-12-20) preceded the calls.
The original run reproduced both hashes above. During review we disabled
local Git blame exclusions. Line 36 of the CR24 training file then traced
to formatting commit `27d61634b6` instead of the introducer. This removed
one diagnostic line and changed `cases_sha256` to
`183f638a60ba325bedeed0e4e003d7f42580352d57d63440d4c5c929ad47d8a8`.
All 32 case assignments, prompt digests and catch rates stayed the same.
The December 20 reports below use this portable attribution.

CR03 is
a training case whose additive fix needs manual verification. Commit
`700f5dfa` introduced the Git subprocess in `_ignored_paths` and
`87eb9275` added a scrubbed environment to prevent inherited Git location
variables from directing it elsewhere.

The first 273 calls returned `claude-sonnet-5-5` and used 608,789 output
tokens. The CLI supplied no metered cost or enforced token limit. Two
answers violated the format. We retained both originals and repeated
each affected trial once with the same prompt digest and model.

- [CR19 baseline trial 0](runs/2026-12-20-invalid-training.jsonl) used
  an unsupported class. The [first score](results/2026-12-20-incomplete.json)
  returned `incomplete`. The retry used 5,919 output tokens.
- [CR32 candidate trial 4](runs/2026-12-20-invalid-held-out.jsonl) added
  prose after three findings. The stricter grader caught this during PR
  review. The [second score](results/2026-12-20-incomplete-held-out.json)
  returned `incomplete`. A direct provider request failed before returning
  an answer. The original gateway returned two findings and used 2,150
  output tokens. Both answers missed the expected class. The catch rates,
  file matches and verdict stayed the same after the retry.

The [scored rows](runs/2026-12-20-historical-rows.jsonl) preserve the other
271 responses. No answer contained its fix subject or first seven SHA
digits. To reproduce the second refusal, substitute the original CR32
answer for its matching row. Restore CR19 as well for the first refusal.

Regenerate the frozen corpus above. Expect exit 1 from the first command.

```bash
E=evals/skill-bootstrap-replay
python3 src/claude/skills/skill-bootstrap/scripts/bootstrap_replay.py score \
  --aggregate --repo . --frozen "$OUT/frozen.json" \
  --skill "$E/runs/2026-12-19-rule-v2.txt" \
  --results "$E/runs/2026-12-20-historical-rows.jsonl"
python3 scripts/eval/skill_bootstrap_replay_aggregate.py \
  --frozen "$OUT/frozen.json" --results "$E/runs/2026-12-20-historical-rows.jsonl" \
  --out "$OUT/historical-aggregate.json"
```

## Capability comparison

We froze [three exact-set tasks](runs/2026-12-20-capability.json) before
calling the same model twice per condition with no tools. The baseline
system message was "Answer the user's question directly. Follow the requested format. You have no tools."
The other condition appended the skill body including frontmatter and its
replay reference, separated by blank lines. The agent saw only the prompt
field as the user message. The [score](results/2026-12-20-capability.json)
rose from 2/6 to 6/6 on the [12 replies](runs/2026-12-20-capability-rows.jsonl).
Eligibility and isolation improved. Both arms passed promotion. These
measure use of the workflow, separate from the historical rule's quality.

```bash
python3 src/claude/skills/skill-bootstrap/scripts/bootstrap_eval.py score \
  --frozen "$E/runs/2026-12-20-capability.json" \
  --results "$E/runs/2026-12-20-capability-rows.jsonl"
```

We also ran S22 through S24 twice per arm under those system messages,
using the prompt body without frontmatter. An independent judge read the
[answers](runs/2026-12-20-behavior.jsonl) in shuffled order without arm
labels. With guidance, all six met the committed rubrics. Without guidance,
none met all requirements. These are narrow checks. In an initial run and
again after we clarified the threshold, S23 answers with guidance inferred
total corpus size from 10 held-out cases. Both correctly rejected promotion.
Use the actual training plus held-out count. The training count in that
scenario is unknown.
