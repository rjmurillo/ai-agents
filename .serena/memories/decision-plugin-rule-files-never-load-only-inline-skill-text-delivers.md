# Plugin Rule Files Never Load; Only Inline Skill Text Delivers

**Atomicity**: 90%
**Category**: plugin delivery, first-principles contradiction
**Source**: issue #7885 session on branch `t3/bug-rules-not-loaded`, 2026-11-28.
Claude Code 2.1.332, `claude -p`, default permission mode. Repo at
`86a9e3a0da` (2026-11-28). The probes and scorer were written by the same
agent, and each eval model judged its own answers.

## The rule

A Claude Code plugin cannot deliver rule files. Text reaches the model from a
plugin only when it is inline in a `SKILL.md` body. ADR-130 inlines a 2,985 B
preamble of the `core` and `universal` MUSTs in 85 of 104 shipped skills
(2026-11-28); 19 wait on ADR-127 evidence for the moves that fit them.

## Conventional answer

ADR-109 and ADR-119 render `src/claude/rules/*.md` into the plugin tree and
treat a file there as delivered. ADR-129's preamble tier direction expected a
short pointer in each skill that tells the model to read the rule file.

## Evidence

| Variant | Result |
|---|---|
| Rule files in the plugin tree | Claude Code reads rules only from project `.claude/rules/` and the user config `rules/`; the plugin components page says to write instructions as a skill |
| Skill body tells the model to Read `${CLAUDE_PLUGIN_ROOT}/rules/core.md` | Read attempted 6 of 6, permission denied 6 of 6 |
| Same, plus an `allowed-tools` grant | Skill call denied 4 of 4 |
| `@` attach of the rule file | Delivered 0 of 2 |
| Rule text inline in `SKILL.md` | Delivered 4 of 4 |

A paraphrased 2,131 B preamble lost most of the full text's lift: Sonnet +0.31
(p=0.108) against full text +0.68. Restoring `core` items 1 to 7 verbatim and
two clauses gave +0.71 (Sonnet) and +0.62 (Opus), p<0.001, on 33 positive
scenarios (`evals/reports/plugin-skill-preamble-2026-11-28.md`).

## Update 2026-12-24: most deferred skills fit by trimming

ADR-130 says fitting the 19 deferred skills "needs sections moved into
`references/`", which ADR-127 decision 7 gates. Measured on `9ab622853b`
(2026-12-24): `autoplan`, `orphan-ref-validator`, `skill-doctor`, and
`skillforge` fit with the include after shorter wording alone. No text moved,
and none is a driver, so decision 7 did not gate them. Delivery went from 0 of
12 to 12 of 12 plugin calls (Claude Code 2.1.358, haiku 5.5). Label evals gave
37 of 37 before and after (sonnet 5.5): no regression seen, no gain shown.
Report: `evals/reports/plugin-preamble-four-skills-2026-12-24.md`.

Still deferred: `skill-bootstrap` (its tests pin one full command per
subcommand; the best trim tried was 558 B over the limit) and `skillopt` (a
driver, gap audit G-101). Try a trim before you plan a gated move.

## Limits

- Single-turn text answers only. Carry-over after the skill ends is not
  measured.
- Tuned on the gate scenarios; no held-out set.
- A session that calls no skill, and a plugin agent started directly, get no
  rules.

## Related

- `.project-toolkit/architecture/ADR-130-plugin-skills-carry-always-on-preamble.md`
- [decision-the-full-rule-body-beats-baseline-and-its-description-alone-does-not](decisions/decision-the-full-rule-body-beats-baseline-and-its-description-alone-does-not.md)
