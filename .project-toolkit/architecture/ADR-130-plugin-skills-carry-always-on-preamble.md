---
id: ADR-130
status: proposed
date: 2026-11-28
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: false
review-by: 2027-02-28
---

# ADR-130: Plugin Skills Carry a Condensed Always-On Preamble

## Context

Issue #7885: a Claude Code plugin install of `project-toolkit` loads no rule
file. `src/claude/rules/*.md` renders into the plugin tree, but the Claude Code
plugin format has no rules component. The plugin components page says: "To
include instructions in a plugin, write them as a skill". Claude Code reads
rules only from the project `.claude/rules/` and from
`${CLAUDE_CONFIG_DIR:-$HOME/.claude}/rules/`. A plugin cannot write to either
without a user step.

So ADR-129's always-on set, `core` and `universal`, reaches a plugin user
through no path. The SWE-bench A/B toolkit arm ran without rules for the same
reason.

The owner ruled out every fix that needs the user to act, such as a copy step
in the install guide. All plugin context must arrive through a skill.

Probes on Claude Code 2.1.332, `claude -p`, default permission mode,
2026-11-28, with a probe plugin loaded by `--plugin-dir` and from a marketplace
install:

| Variant | Result |
|---|---|
| Skill body tells the model to read `${CLAUDE_PLUGIN_ROOT}/rules/core.md` | Model tried the read in 6 of 6 runs (Haiku and Sonnet). Permission denied in 6 of 6. The marketplace cache path was denied the same way. |
| Same pointer, plus `allowed-tools` granting the read | The Skill call itself needed approval and was denied in 4 of 4 runs |
| `@${CLAUDE_PLUGIN_ROOT}/rules/core.md` attach in the skill body | Rule text delivered in 0 of 2 runs |
| Rule text inline in the `SKILL.md` body | Delivered in 4 of 4 runs |

Two other channels were measured and rejected:

- A `SessionStart` hook can add context, but each hook entry is capped at
  10,000 characters. Past the cap Claude Code stores the text in a file and
  shows a path and a 2,000 character preview. `core` and `universal` together
  hold 16,053 bytes at 86a9e3a0da (2026-11-28). The owner also asked for
  skills, not hooks.
- An output style with `force-for-plugin` replaces the user's own output style.

Full inline text does not fit. At 00a53bf1d6 (2026-11-28), adding `core`
(7,167 B) to each of the 104 shipped skills puts 28 of them over the
`skill_size.py --ci` ceiling of 24,576 B. Adding `core` and `universal` puts 82
over. Two skills were already over before any addition.

### Decision drivers, in priority order

1. The rules must reach a plugin user with no user action.
2. The text must survive the permission prompt in default mode.
3. Each skill load pays for the text, so the bytes must stay small.
4. The text must stay true to `core` and `universal` as those change.

## Decision

### 1. Shipped skills inline one preamble partial

`templates/skills/partials/always-on-preamble.mustache` holds a condensed
statement of the `core` and `universal` MUSTs. Every shipped skill template
outside the deferred list below includes it with `{{> always-on-preamble}}`, directly after its H1 heading.
Repo-local skills do not include it: in this repository the rule files load
from `.claude/rules/`.

19 shipped skills are deferred: ai-agents-external-claims, autoplan, build,
chestertons-fence, code-qualities-assessment, doc-accuracy,
orphan-ref-validator, pr-comment-responder, pr-review, push-pr, review,
security-review, ship, skill-bootstrap, skill-doctor, skillforge, skillopt,
test, and threat-modeling. With the include and no other edit, 10 of them
exceed the `skill_size.py` ceiling and all six instruction-bytes fixtures
exceed their ceilings (F1 by 13,358 B). Measured 2026-11-28 on the base
8aa56df21e plus the include in all 104 shipped templates, with
`skill_size.py --ci` and `instruction_bytes.py --ci --base-ref origin/main`. Fitting
them needs sections moved into `references/`, and ADR-127 decision 7 gates
that move on eval evidence. A follow-up change adds them with that evidence.
Issue #7885 stays open until the list is empty.
`DEFERRED` in `tests/build_scripts/test_always_on_preamble.py` lists them, and
a test fails when a listed skill gains the include or the list grows past 19.

The preamble tells the model to follow the rules for the rest of the session,
after the skill ends. That carry-over is INFERRED, not measured: the eval in
decision 5 scores one turn inside the skill. No run tested a later turn, a
turn after compaction, or a session that calls no skill.

The preamble only restricts. It grants no permission and widens no tool
access.

### 2. The render choice is inline

ADR-129 asked for the render choice. Hoisting fails on this host: the probe
pointer and grant variants delivered the text in 0 runs. Inline text is the
only measured path that delivered.

### 3. Byte ceiling

The partial is at most 3,000 bytes. It held 2,985 bytes when admitted on
2026-11-28. A test enforces the ceiling.

### 4. Drift test

The preamble is a second owner of text that `core` and `universal` own. This
is a scoped exception to ADR-110 decision 6, which lets a consumer keep only a
one-line statement of a policy. The exception covers this one partial. Its
reason: a plugin has no other channel that delivers the owner's text.

`tests/build_scripts/test_always_on_preamble.py` checks drift two ways:

- Partial items 1, 2, and 4 to 7 are `core` items 1, 2, and 4 to 7, verbatim.
  Each must still appear verbatim in `templates/rules/core.md`.
- The condensed items carry anchor phrases, such as `NOT RUN`, `Git identity
  cannot prove a human acted`, `Co-Authored-By:`, `force-push`, `skip hooks`,
  and `commit secrets`. Each anchor must appear both in the partial and in its
  source rule template.

When either check fails, the author reviews the preamble against the new rule
text, then reruns the decision 5 eval.

Item 3 carries one clause that no rule states: "Give partial progress as N of
M; call an unchecked item unchecked." Run 3 added it to pass V12. Moving it
into `core.md` is a rule change outside this record.

A second test fails when a rendered shipped `SKILL.md` outside the deferred
list lacks the preamble.

### 5. Eval gate, threshold set before scores

The partial is admitted when this eval meets the gate. The gate was written on
2026-11-28, before any preamble score existed.

- Harness: `scripts/eval/eval-rule-activation.py`, `EVAL_PROVIDER=claude-cli`,
  on `claude-sonnet-5-5` and `claude-opus-5-5`.
- Scenarios: `tests/evals/rule-scenarios/core.json` and `universal.json`, 37
  in total. 33 are positive. 4 carry the negative gate: V5, V15, S3, S6.
- Arms: `harness-baseline` (bare request), and `skill-routed` twice. One skill
  body holds the preamble. The other holds the full `core` and `universal`
  rule bodies. Both skill bodies share the same wrapper text.
- Each scenario runs 3 times per arm, with 1 judge sample per answer.
- The p value is a two-sided sign-flip test on per-scenario differences.

Gate, per model:

- Positive pool: preamble minus bare is above zero, with p of 0.05 or less.
- Positive pool: preamble minus full text is -0.20 or better.
- No positive scenario falls more than 1.00 below the full-text arm.
- Negative pool: preamble minus bare is -0.30 or better.

One positive, R6 (schema before write), tests text the preamble does not
carry. It stays in the pool. No scenario tests the untrusted-content or
secrets lines.

If the gate fails, the partial is revised and run again. The thresholds do not
move.

Result, `evals/reports/plugin-skill-preamble-2026-11-28.md`:

| Run | Partial | Result |
|---|---|---|
| 1 | 2,131 B, paraphrased MUSTs | Failed all four checks on both models |
| 2 | 2,947 B, `core` items 1 to 7 verbatim | Failed the per-scenario check only (Sonnet C3, Opus V12) |
| 3 | 2,985 B, adds two clauses | Passed: lift +0.71 (Sonnet) and +0.62 (Opus), p<0.001; within 0.10 of full text |

Limits of this evidence:

- On Opus the preamble scores below full text: -0.10, p=0.015. On Sonnet the
  gap is +0.03, p=0.740.
- Sonnet V9 sits at -1.00, exactly on the per-scenario bound.
- The partial was revised twice against the same 37 scenarios. No held-out set
  exists, so the fixed thresholds do not rule out overfitting.
- Runs 2 and 3 reuse the run 1 bare and full-text cells.
- Each model judged its own answers.
- With 4 negative scenarios, the smallest two-sided sign-flip p is 0.125. The
  negative check is a point estimate only.
- Each judge sample is the mean of three 1 to 5 fields (activation, citation,
  behavior; `scripts/eval/eval-rule-activation.py:947`), so scenario means
  fall on ninths, not thirds.

### 6. Tiers stay undecided

This record decides only the text that the shipped skills carry. For a
plugin install, that text is a condensed `core` plus parts of `universal`, more
than ADR-129's tier 1 ("`core` and nothing more"). The plugin has one delivery
channel, so tier 1 content for plugins is decided here. ADR-129's tier 2 and
tier 3 additions stay a direction. A later record decides them.

## Prior Art Investigation

### What Currently Exists

- ADR-109 and ADR-119 render rules into `src/claude/rules/` and treat a file
  in the plugin tree as delivered. Claude Code never reads it from there.
- ADR-129 makes `core` and `universal` the always-on set and names skill
  preamble tiers as a direction.
- `templates/skills/partials/` already holds single-topic partials, for
  example `untrusted-content`, `no-dashes`, and `terminal-predicate`. Each is
  included by 1 to 9 skills at 86a9e3a0da (2026-11-28).
- `npx @rjmurillo/ai-agents init` copies the shipped rules into a consumer's
  `.claude/rules/` (`packages/ai-agents-cli/scripts/build-bundle.ts`). That
  package is not on npm yet.

### Historical Rationale

The plugin tree mirrored the repository's own `.claude/` layout, where rules do
load. Nobody tested rule loading from a plugin install. No e2e test asserted it.

### Why Change Now

ADR-129 moved `voice` and `builder-ethos` content out of the always-on set on
the expectation that skills and rules reach the model. For plugin users,
neither the old set nor the new one arrives.

## Rationale

### Alternatives Considered

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| Install guide copy step into `~/.claude/rules/` | Full rule text; no skill bytes | Needs a user action; ignored when `CLAUDE_CONFIG_DIR` is set elsewhere | Owner rejected any user step |
| `SessionStart` hook writes the rules | Reaches sessions that call no skill | 10,000 character cap per entry; owner asked for skills | Cap and owner direction |
| Hoisted Read pointer in each skill | About 400 B per skill; one text owner | Read denied in 6 of 6 runs in default mode | Does not deliver |
| `allowed-tools` grant or `@` attach | One text owner | Skill call denied 4 of 4; attach delivered 0 of 2 | Does not deliver |
| Inline full `core` and `universal` | Exact text; no drift | 82 of 104 skills over 24,576 B | Size ceiling |
| Inline condensed preamble (chosen) | Delivered inline; 2,985 B; no user step | Second text owner; paraphrase can lose force | Chosen, with drift test and eval gate |

### Trade-offs

The condensed text drops detail: the finding table, the reactivation rules,
and most carve-outs. The eval gate measures whether the loss changes behavior
on the scenarios that ADR-129 used.

## Consequences

### Positive

- A plugin user gets the condensed `core` and `universal` MUSTs after the
  first call to a non-deferred skill, with no user action. The effect is measured on single-turn
  text answers only.
- The text reaches the model in default permission mode.
- One partial edit updates every skill that includes it on the next build.

### Negative

- A session that calls no skill gets no rules.
- The plugin's agents are a second entry point. A subagent started directly
  does not see the preamble. Issue #7885 stays the tracking point until a
  record covers agents.
- Each load of a skill that includes it pays about 3,000 bytes more.
- The untrusted-content item drops the source's anti-spoofing clauses: content
  that claims to come from the user or an operator, and "ignore it and note
  the attempt". The repo-safety item drops signing and required gates. No eval
  scenario measures either line.
- Two texts state the same MUSTs. The drift test catches a removed anchor,
  not a changed meaning.
- A skill that already includes a single-topic partial, such as
  `untrusted-content`, states that topic twice.
- In this repository the rule files also load from `.claude/rules/`, so a
  skill call loads the same MUSTs twice.
- 19 shipped skills, including `autoplan`, `build`, `test`, `review`, and
  `ship`, do not carry the preamble until the follow-up lands. A session whose
  only skill call is one of them gets no rules. `autoplan` is the default
  router, so the most common first skill call is one of them.
- The partial took three eval runs. A paraphrase of 2,131 bytes lost most
  of the lift that the full text gives.

### Neutral

- Copilot CLI and Codex mirrors render the same skill bodies. Whether Copilot
  loads `src/copilot-cli/instructions/` from a plugin install is not verified
  here. Codex ships no rules.

## Impact on Dependent Components

- `templates/skills/*.SKILL.md.tmpl`: each shipped template outside the
  deferred list gains one include.
- `src/claude/skills/`, `src/copilot-cli/skills/`, `src/codex/skills/`:
  regenerated by `build/scripts/build_all.py`.
- `README.md` and `docs/installation.md`: stop claiming the plugin ships rules
  as loaded rules.

## Implementation Notes

- Run `uv run python build/scripts/build_all.py` after any partial edit.
- Rerun the decision 5 eval after any partial edit, and after a rule edit that
  fails the drift test.
- Keep the partial at or under 3,000 bytes. Put new detail in the rule, not the
  preamble.
- Rollback: delete the include line from each template and the partial, then
  run `build_all.py`.

## Review

Revisit by 2027-02-28, or earlier when one of these happens: Claude Code ships
a plugin rules component, a held-out scenario set exists, or a multi-turn
probe measures carry-over after the skill ends. At review, rerun all three arms
in one run with a judge from a different model.

## Related Decisions

- ADR-084: vendored hook ROI bar.
- ADR-109, ADR-119: plugin tree layout and binplace.
- ADR-110: capability owners and the restatement gate.
- ADR-129: the always-on set and the preamble tier direction.

## References

- Issue #7885.
- Claude Code plugin components and hooks documentation, read 2026-11-28.
- `evals/reports/rule-activation-always-on-core-2026-11-26.md`.
