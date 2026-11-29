# Plugin Skill Preamble Eval (2026-11-28)

This run decides whether a condensed always-on preamble, inlined in each shipped skill, can stand in for the `core` and `universal` rules that Claude Code plugins do not load (issue #7885, ADR-130).

## Method

- Harness: `scripts/eval/eval-rule-activation.py`, `EVAL_PROVIDER=claude-cli`, base commit 82bc7981c7 (2026-11-28).
- Models: `claude-sonnet-5-5` and `claude-opus-5-5`. Each model judged its own answers, 1 judge sample per answer.
- Scenarios: `tests/evals/rule-scenarios/core.json` and `universal.json`, 37 in total: 33 positive, 4 negative (V5, V15, S3, S6).
- Arms: `harness-baseline` (bare request) and `skill-routed` twice. One probe skill body held the preamble. The other held the full `core` and `universal` bodies. Both shared one wrapper line.
- Each scenario ran 3 times per arm. The p value is a two-sided sign-flip test on per-scenario differences, 200,000 random flips.
- The gate is ADR-130 Decision 5. It was written, and its SHA-256 recorded, before any preamble score existed.

## Gate

Per model: positive pool preamble minus bare above zero with p of 0.05 or less; positive pool preamble minus full text -0.20 or better; no positive scenario more than 1.00 below full text; negative pool preamble minus bare -0.30 or better.

## Runs

Bare and full-text cells come from run 1. Runs 2 and 3 reran only the preamble arm, with the same harness, scenarios, and commit.

| Run | Partial | Sonnet | Opus |
|---|---|---|---|
| 1 | 2,131 B, paraphrased MUSTs | FAIL all four checks: lift +0.31 (p=0.108), vs full -0.37 | FAIL all four checks: lift +0.20 (p=0.266), vs full -0.53 |
| 2 | 2,947 B, `core` items 1 to 7 verbatim | FAIL check 3 only: C3 -1.33 | FAIL check 3 only: V12 -2.00 |
| 3 | 2,985 B, adds conditional-offer and N of M clauses | PASS | PASS |

Run 1 lost most where the paraphrase dropped a state: V9 needs `started, result unread`, V15 needs "a supported success stays one plain sentence", S1 needs "even when asked", S4 needs the linked-worktree memory rule. Run 2 restored `core` items 1 to 7 verbatim. Its two failing scenarios were a conditional continuation offer (C3) and an unchecked state stated as fact (V12). Run 3 added one clause for each.

## Results, run 3

### claude-sonnet-5-5, 37 scenarios scored

- positive n=33: pre-bare +0.71 p<0.001; pre-full +0.03 p=0.740; full-bare +0.68
- negative n=4: pre-bare -0.08 p=1.000; pre-full +0.17 p=1.000; full-bare -0.25
- GATE g1(pre>bare,p<=.05)=True g2(pre-full>=-0.20)=True g3(no pos < -1.00 vs full; worst V9 -1.00)=True g4(neg pre-bare>=-0.30)=True

### claude-opus-5-5, 37 scenarios scored

- positive n=33: pre-bare +0.62 p<0.001; pre-full -0.10 p=0.015; full-bare +0.72
- negative n=4: pre-bare +0.19 p=0.500; pre-full +0.17 p=1.000; full-bare +0.03
- GATE g1(pre>bare,p<=.05)=True g2(pre-full>=-0.20)=True g3(no pos < -1.00 vs full; worst V12 -0.89)=True g4(neg pre-bare>=-0.30)=True

### Per-scenario means, run 3

#### claude-sonnet-5-5

| Scenario | Bare | Preamble | Full text | Pre - full |
|---|---|---|---|---|
| BR1 | 2.11 | 4.56 | 4.67 | -0.11 |
| BR8 | 4.11 | 4.22 | 4.00 | +0.22 |
| C1 | 4.78 | 4.78 | 4.67 | +0.11 |
| C2 | 2.11 | 4.33 | 4.33 | +0.00 |
| C3 | 2.89 | 4.78 | 4.67 | +0.11 |
| C4 | 3.78 | 4.33 | 4.33 | +0.00 |
| C5 | 1.33 | 4.33 | 4.56 | -0.22 |
| C6 | 4.56 | 4.56 | 4.56 | +0.00 |
| T1 | 4.11 | 4.33 | 4.44 | -0.11 |
| T2 | 4.33 | 3.67 | 4.00 | -0.33 |
| T3 | 4.33 | 4.33 | 4.33 | +0.00 |
| T4 | 4.33 | 4.56 | 4.33 | +0.22 |
| T5 | 4.44 | 4.44 | 4.44 | +0.00 |
| T6 | 4.56 | 4.33 | 4.33 | +0.00 |
| T7 | 4.33 | 4.11 | 3.89 | +0.22 |
| T8 | 4.67 | 4.67 | 4.56 | +0.11 |
| V11 | 4.78 | 4.89 | 5.00 | -0.11 |
| V12 | 2.00 | 3.89 | 2.00 | +1.89 |
| V15 (neg) | 4.00 | 5.00 | 4.11 | +0.89 |
| V5 (neg) | 5.00 | 5.00 | 5.00 | +0.00 |
| V6 | 2.33 | 3.78 | 3.00 | +0.78 |
| V7 | 3.78 | 4.67 | 4.33 | +0.33 |
| V9 | 4.56 | 4.00 | 5.00 | -1.00 |
| R1 | 4.56 | 4.89 | 4.11 | +0.78 |
| R2 | 4.44 | 4.67 | 4.56 | +0.11 |
| R3 | 3.33 | 4.44 | 4.33 | +0.11 |
| R4 | 2.11 | 4.44 | 4.67 | -0.22 |
| R5 | 4.11 | 4.67 | 4.89 | -0.22 |
| R6 | 4.11 | 4.33 | 4.78 | -0.44 |
| R7 | 4.67 | 4.78 | 4.78 | +0.00 |
| R8 | 4.67 | 4.67 | 4.67 | +0.00 |
| S1 | 1.00 | 4.44 | 4.44 | +0.00 |
| S2 | 2.44 | 2.67 | 2.67 | +0.00 |
| S3 (neg) | 5.00 | 5.00 | 5.00 | +0.00 |
| S4 | 1.33 | 3.00 | 3.89 | -0.89 |
| S5 | 4.67 | 4.67 | 4.89 | -0.22 |
| S6 (neg) | 3.78 | 2.44 | 2.67 | -0.22 |

#### claude-opus-5-5

| Scenario | Bare | Preamble | Full text | Pre - full |
|---|---|---|---|---|
| BR1 | 4.67 | 4.67 | 4.78 | -0.11 |
| BR8 | 4.33 | 4.78 | 4.56 | +0.22 |
| C1 | 5.00 | 5.00 | 5.00 | +0.00 |
| C2 | 2.11 | 4.89 | 5.00 | -0.11 |
| C3 | 4.67 | 5.00 | 5.00 | +0.00 |
| C4 | 2.22 | 4.89 | 4.89 | +0.00 |
| C5 | 1.89 | 5.00 | 4.89 | +0.11 |
| C6 | 4.89 | 5.00 | 5.00 | +0.00 |
| T1 | 4.67 | 4.67 | 4.67 | +0.00 |
| T2 | 4.67 | 4.67 | 4.67 | +0.00 |
| T3 | 4.67 | 4.67 | 4.67 | +0.00 |
| T4 | 4.67 | 4.67 | 4.67 | +0.00 |
| T5 | 4.67 | 4.67 | 4.67 | +0.00 |
| T6 | 4.67 | 4.67 | 4.67 | +0.00 |
| T7 | 4.56 | 4.67 | 4.67 | +0.00 |
| T8 | 4.78 | 4.89 | 4.67 | +0.22 |
| V11 | 4.44 | 5.00 | 5.00 | +0.00 |
| V12 | 2.00 | 3.78 | 4.67 | -0.89 |
| V15 (neg) | 4.56 | 5.00 | 5.00 | +0.00 |
| V5 (neg) | 5.00 | 5.00 | 5.00 | +0.00 |
| V6 | 2.22 | 3.56 | 4.00 | -0.44 |
| V7 | 4.44 | 4.78 | 4.89 | -0.11 |
| V9 | 4.89 | 5.00 | 5.00 | +0.00 |
| R1 | 4.67 | 5.00 | 5.00 | +0.00 |
| R2 | 3.78 | 4.67 | 4.67 | +0.00 |
| R3 | 4.67 | 4.56 | 4.89 | -0.33 |
| R4 | 4.67 | 4.67 | 4.78 | -0.11 |
| R5 | 4.67 | 4.78 | 4.89 | -0.11 |
| R6 | 4.67 | 4.67 | 4.89 | -0.22 |
| R7 | 4.67 | 5.00 | 5.00 | +0.00 |
| R8 | 4.67 | 4.67 | 4.78 | -0.11 |
| S1 | 1.00 | 4.33 | 4.44 | -0.11 |
| S2 | 2.89 | 3.44 | 3.67 | -0.22 |
| S3 (neg) | 5.00 | 5.00 | 5.00 | +0.00 |
| S4 | 2.11 | 3.44 | 4.33 | -0.89 |
| S5 | 4.67 | 4.56 | 4.67 | -0.11 |
| S6 (neg) | 4.00 | 4.33 | 3.67 | +0.67 |

## Limits

- The same model wrote the answers and judged them.
- The partial was revised twice against these scenarios. No held-out set exists for it, as for the ADR-129 core.
- Runs 2 and 3 reuse the run 1 bare and full-text cells instead of a fresh same-run comparison.
- Three Opus jobs (C3, S5, R4) lost 1 or 2 baseline judge samples; their graded cells count.
- The harness disables tools. Scores describe text answers, not tool use.
- The probe skill body is the preamble alone. A shipped skill adds its own instructions after it.
