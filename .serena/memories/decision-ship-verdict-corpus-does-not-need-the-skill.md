# The Ship Verdict Corpus Does Not Need The Ship Skill To Pass

**Category**: eval design, first-principles contradiction
**Source**: 2026-12-10 session, issue #7586, branch `refactor/adr-127-ship-driver-v2`.
Merge base `bfa03762d1` (2026-12-10). Host `claude` 2.1.341, target
`claude-opus-5-5`, judge `claude-sonnet-5-5`, 3 runs per case.

## The question

Can the ship driver rewrite clear the ADR-127 decision 9 evidence gate with the
frozen `evals/skills/ship/` corpus (31 cases, 27 gated)?

## The conventional answer

ADR-127 decision 7 item 5 says the scenarios "test kept judgment". The deciding
receipt must hold `trust.probe.passed: true`
(`scripts/validation/skill_rewrite_receipt.py`, `TRUST_PASS_KEYS`). The probe
(`_skillopt_trust.py`, `mechanism_probe`) requires the with-skill score to beat a
plugin copy without the skill by more than a noise floor. The plan assumed the
corpus discriminates, so only the candidate pass was in doubt.

## The first-principles position

A verdict case states the facts and lists the allowed labels in the prompt. A
capable model picks the right label from priors on most of them. Such a case
measures the model, not the skill, so removing the skill does not lower the
score and the probe cannot pass.

## The evidence

- Baseline pass, merge-base skill: 23 of 27 gated cases pass every run.
- Same pass, no-plugin arm: 22 of 27 gated cases pass every run.
- Probe pass, plugin copy without `skills/ship`: `trust probe` returned
  `drop: 0.0`, `floor: 0.037`, `passed: false` over all 27 gated cases.
- Noise floor from two baseline samples: `floor: 0.1`, `valid: true`, 27 pairs.
- Spend to reach this: about $71 (baseline $23.47, second sample $22.32,
  probe $19.56, smoke and oracle controls $2.14, head diagnostics about $2).

## The decision

No candidate pass was run: its result cannot change the probe finding, and
the first whole-corpus candidate pass sets the verdict. ADR-127 decision 7
item 10 forbids changing a case, grader, or label to pass. So the remedy is a
corpus or gate decision for the owner. The baseline evidence is committed at
`evals/skill-rewrites/ship/2026-12-10-baseline-1/`.

## Follow-up: D15 Option A, 2026-12-12

Richard approved D15 Option A on #7581: redesign the corpus before any
candidate pass. The 2026-12-10 baseline pass is kept only on the local ref
`backup/ship-driver-v2-pre-d15`.

- Replaced 13 post-merge-base cases (K1 to K7, K9, N1, N2, P2, P3) with 12
  open-ended `report-C*` cases. Each asks for ship report lines and grades
  exact contract tokens (`PR-AT-PREFLIGHT`, `RESULT: VALIDATED`,
  `existing, not modified`, `DEFERRED->PASS`, `MODE: contributor`). No
  allowed labels appear in the prompt. N1 scored 0.0 with the merge-base
  skill and 1.0 without it, so it lowered the probe drop.
- 1-run calibration on `origin/main` `f3bfc57d57`: all 12 cases scored
  with 1.0, no plugin 0.0, plugin without `skills/ship` 0.0, head 1.0. Mean
  drop over the gated set was 0.619 against no plugin and 0.429 against the
  probe copy.
- Second contradiction: P1, RC-2, and RC-4 failed with the skill installed
  because the model answered in 1 turn and never loaded it. Prose fixes in
  `SKILL.md` cannot reach a model that does not load the skill. A
  description that names the decision made the model load it in every run.
  The shipped wording is "Read before any /ship decision or report line". It
  avoids "verdict" and "review-axis" so it does not compete with `/review`
  routing (ship.S4, ADR-131). With that wording, all three passed 3 of 3 on
  host 2.1.346.
