# A Corpus That Needs The Skill Still Protects Few Of Its Rules

**Category**: eval design, first-principles contradiction
**Source**: 2026-12-25 session, issue #8469. Host `claude` 2.1.358, target
`claude-opus-5-6`, judge `claude-sonnet-5-5`, held-out (`sel`) split.

## Question

If a corpus passes the whole-skill mechanism probe, does a level score show that
one rule of the skill is safe to cut?

## Conventional answer

The probe shows that the corpus needs the skill
([decision-ship-verdict-corpus-does-not-need-the-skill](decision-ship-verdict-corpus-does-not-need-the-skill.md)),
so its score was used to judge cuts inside the skill.

## First-principles position

The probe needs a few cases to fall when the whole skill is gone. It does not
say which rules those cases read. Each rule needs its own falling case.

## Evidence

Surprise: 4 of 100 rules (2026-12-25) have a held-out case that falls when the rule is deleted.

- `ship`: 2 of 34 rules (`5-discharge`, `6-report`). 4 of 10 scored cases fall
  without the whole skill (2026-12-25).
- `autoplan`: 1 of 29 (`phase-4-final-gate`). 3 of 9 cases (2026-12-25).
- `build`: 1 of 37 (`gate-failure-disposition`). 1 of 13 cases (2026-12-25).
- A gate on the mean score, with the `1/m` noise floor, would accept 97 of the
  100 deletions (2026-12-25). It misses `gate-failure-disposition`: one case of
  13 falls from 12 of 12 to 0 of 6, which moves the mean by the floor and no more.
- Control: `build/handoff` is unprotected on `sel` and protected on `train`,
  the only split with its case (6 of 6 to 0 of 6).
- Cost: $115.89 (2026-12-25), about $1.16 per rule. Most rules got one run per
  case; a fall got five more.

## Limits

One model and one host. A reworded copy of a rule can hide its effect. A case
that passes without the whole skill was not run per rule.

## Decision

Read the per-rule verdict, not the corpus score, before a cut. The check is
`scripts/eval/rule_survival.py`; its README is `evals/rule-survival/README.md`.
