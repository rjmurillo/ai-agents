# Thresholdout noise does not pay at 4 to 200 held-out tasks, and one hidden number does the same job

**Category**: Eval design, held-out gates
**Source**: Issue #7685, ADR-087 Open Requirement 8, 2026-12-25.

## Question

Should the held-out gate add Thresholdout noise so one held-out group can answer more candidates?

## Conventional answer

ADR-087 called Thresholdout the principled version of the consultation cap, and left it open only because nobody had picked its parameters.

## First-principles position

Noise protects a held-out group by blurring the number a proposer climbs on. Showing one bit removes that number. Until the first accept every answer is REJECT, so there is nothing to climb on and nothing to blur.

## Evidence with limits

- Theorem 25 needs at least 6,731 held-out tasks for one query at beta 0.05 and tau 1, an accuracy that says nothing.
- Over 80 simulated cells with the no-loss clause kept, the best noisy setting averaged 0.275 power within a 0.05 false-accept ceiling. Zero noise averaged 0.272, and zero noise with a one-bit answer averaged 0.287.
- With 50 candidates on 80 tasks, noise raised power from 0.42 to 0.82. A zero-noise accept bar that tuning rejected reaches 0.64. The one-bit answer reached 0.98 with zero noise. It needs many looks and a tuned accept bar.
- Private noise (epsilon at most 2) was usable in 9 of 160 cells, all with 80 or more tasks and a deterministic scorer.
- Limits: simulated loops with assumed churn, drafts, and loop length. No live eval ran.
- Study traps, each of which flattered noise or a control: no memorizing proposer, a coarse control grid, a tuner that kept unsafe finalists, and a proposer that repeated one edit when it saw only one bit.

## Decision

Surprise: noise is not the fix for held-out reuse at these sizes. Keep the consultation cap by decision: the study did not test the shipped gate without it. Keep the one-bit answer, and give every new mechanism a zero-noise twin before you credit it. Full numbers: `.project-toolkit/analysis/7685-thresholdout-noise-parameter-study.md`.

## Related

- `.serena/memories/eval/eval-held-out-gated-optimization.md`
