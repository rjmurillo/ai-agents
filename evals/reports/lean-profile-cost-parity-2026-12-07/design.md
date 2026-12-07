# Lean profile for cost parity: design and per-request measure

Written 2026-12-07, before any paid run. Owner decision D11 moved the skills program from activation to cost parity (Refs #7914).

Target: token ratio R <= 1.25 against base, with a pass rate not lower than base, on fresh ids, in a registered paired A/B.

Constraints from the brief: ship the change as an opt-in profile or install mode. Do not raise or lower any repository budget. Do not remove skills from the catalog.

## Lever

Per request, the plugin adds three things before the model's first tool call:

1. The skill listing: 87 `project-toolkit` entries, 18,235 characters.
2. The plugin agent listing: 19 entries in the `Agent` tool description.
3. Hook output. Only the `Stop` hook ran in these measures, and it adds no text to the request.

The lean profile removes item 1. Each skill sets `disable-model-invocation: true` in its frontmatter, so Claude Code leaves it out of the model's listing. The skill stays in the plugin and the user can start it with `/project-toolkit:<skill>`.

## Per-request measure (2026-12-07)

Method: one `claude -p "Reply with the single word OK." --max-turns 1` per run, in a fresh isolated `HOME`, Claude Code 2.1.339, `claude-sonnet-5-5`, `--effort high`, 3 runs per configuration. Prompt tokens are input plus cache read plus cache creation, from `modelUsage`. All 15 runs exited 0 and were served by `claude-sonnet-5-5` only. Script: scratch `measure_lean.py`, SHA-256 `b7cbeff6f57858b71fe99b733432cbf736787803a50097fd3b0c5f3ea49fe556`. Plugin tree: `src/claude` at main `e166159954` (2026-12-07).

| Configuration | Prompt tokens, 3 runs | Median | Added over base | Ratio | Skills listed | Agents listed |
|---|---|---|---|---|---|---|
| base (no plugin) | 16,836 / 16,839 / 16,836 | 16,836 | 0 | 1.000 | 0 | 0 |
| full plugin | 25,897 / 25,891 / 25,897 | 25,897 | 9,061 | 1.538 | 87 | 19 |
| skills user-started (lean) | 19,134 / 19,137 / 19,137 | 19,137 | 2,301 | 1.137 | 0 | 19 |
| agents removed | 23,602 / 23,608 / 23,605 | 23,605 | 6,769 | 1.402 | 87 | 0 |
| both | 16,854 / 16,857 / 16,857 | 16,857 | 21 | 1.001 | 0 | 0 |

The skill listing costs about 6,760 tokens per request and the agent listing about 2,290.

Consumer install check: `scripts/build_lean_plugin.py` output, installed with `claude plugin marketplace add` and `claude plugin install project-toolkit@ai-agents-lean` (both exit 0), one run: 19,140 prompt tokens, 0 skills and 19 agents listed.

## What the lean profile breaks (2026-12-07)

One run each on the lean tree, same client and model. Script: scratch `lean_breaks.py`, SHA-256 `95b9524775d1957ed6c6a95034a7c41d236f8478e0001433b63390ae9bfa7752`.

| Test | Result |
|---|---|
| User types `/project-toolkit:prose-self-check ...` | Works. The skill ran its scripts. |
| Model calls `Skill` for `project-toolkit:prose-self-check` | Refused: "cannot be used with Skill tool due to disable-model-invocation". |
| Model calls `Agent` with `project-toolkit:analyst` | Works. |

So in the lean profile a skill that tells the model to start another skill stops at that step, and the user must type the next command. Example: `ship` check 2 says "Invoke Skill(skill="security-scan")". At main `e166159954`, 7 of 87 `src/claude/skills/*/SKILL.md` files contain `Skill(skill=` (`grep -l`); skills that name another skill in prose are not in that count.

## Choice: skills user-started, agents kept

- The skill change alone gives a predicted per-request ratio of 1.137, under the 1.25 target.
- Agents stay callable. They cost about 2,290 tokens per request and keep delegation working.
- With agents also removed, the lean arm adds 21 tokens per request. That A/B would compare base with almost base, and it removes agent delegation, which no criterion asks for.

Predicted task ratio: the added tokens scale with the number of requests in a task, and so does the base. If each request adds 2,301 tokens, a task of n requests has R of about 1 + 2,301 / (base tokens per request). On the measure above that is 1.137; on a longer task where history makes base requests larger, R is lower. This is a prediction. The registered A/B measures it.

## Shipped change

- `scripts/build_lean_plugin.py`: writes the lean copy of `src/claude` and a local marketplace (`ai-agents-lean`). Prints a SHA-256 digest of the plugin tree for a registration to record. Tests: `tests/test_build_lean_plugin.py`.
- `docs/installation.md`, "Lean profile (opt-in)": install steps and what changes.

No `SKILL.md`, budget file, or default install changes. The catalog keeps all 87 skills. ADR-064 decision 5 keeps the shipped skills model-invocable; the lean profile is a separate, opt-in copy and does not change that default.

## Next step

Register the paired A/B (base against lean) on fresh ids before the first run, with the fixed runner SHA-256 `08d3dc19d7fd5cfb60eee5bc31b9e5765a20d9fbb5b6ac8c309fd5be5cd325c6` and the lean tree digest.

## Limits

- One client version, one model, one effort. A client change to listing rules changes these numbers.
- The per-request measure uses a one-word prompt. Task requests carry more history; the ratio on tasks is a prediction.
- The break tests are one run each.
