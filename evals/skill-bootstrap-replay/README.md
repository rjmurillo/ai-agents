# Skill-bootstrap past-bug replay: proving run (aborted)

Result, 2026-12-12, at `9e5b10e408` (2026-12-12): **abort condition 2 of the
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
freeze in the same session produced both values again. Then rescore with
`bootstrap_replay.py score --frozen "$OUT/frozen.json" --results runs/2026-12-12-claude-sonnet-5-5-rows.jsonl`.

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

Result: with a per-case verdict, no trial count inside the spend limit
(plan 7.3 item 4) makes the gate usable. A skill that changes nothing is
accepted about 15% of the time, and a real lift is blocked by a noise
regression 38% to 74% of the time. More trials do not settle a case whose
true rate is near 50%. The per-case route of the escape clause fails, and the
abort stands. The live 5-trial rerun was not run, because the projection from
measured rows already fails.

Not tested: an aggregate verifier (see the owner options). The escape clause
is closed only for per-case verdicts.

Limit of this check: each case rate comes from 4 to 6 trials, so each rate is
an estimate. The seven mixed cases are observed facts, not estimates, and any
case whose true rate is near 50% keeps a per-case gate unstable.

## Owner options (not taken)

- A larger held-out set: needs a second vetted corpus; the miner found 35
  blame-confirmed candidates in the last 600 commits alone (2026-12-12).
- An aggregate gate (mean sel delta, not a per-case Pareto check): a new gate
  design. It must pass its own null-control test on live data first. At 7
  trials on these 11 cases, the mean sel delta of a no-op skill has a
  standard deviation of 0.059 (sqrt(2 * sum(p(1-p)) / k) / 11 over the rates
  above), so it detects a lift of about 0.12 at best.

The shipped-skill scripts (`replay_mine.py`, `replay_split.py`,
`replay_score.py`, `bootstrap_replay.py`) and their 109 tests are on this
branch, unshipped: SKILL.md does not name them.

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
