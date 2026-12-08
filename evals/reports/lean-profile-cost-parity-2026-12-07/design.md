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

Method: one run is `claude -p "Reply with the single word OK." --model claude-sonnet-5-5 --effort high --output-format json --max-turns 1 --dangerously-skip-permissions --disallowedTools WebFetch WebSearch`, plus `--plugin-dir <tree>` for a plugin configuration. Each run has a fresh, empty `HOME` and no inherited Claude config. Claude Code 2.1.339, 3 runs per configuration. Prompt tokens are input plus cache read plus cache creation, from `modelUsage`. Listed skills and agents come from the session transcript. All 18 runs exited 0 and were served by `claude-sonnet-5-5` only. Script: scratch `measure_lean.py` (not in the repository; it needs the scratch eval runner), SHA-256 `b7cbeff6f57858b71fe99b733432cbf736787803a50097fd3b0c5f3ea49fe556`. Result lines: `measure-reps3b.jsonl` (first five rows), SHA-256 `f0c371992d6bde98d4f28f1a7acc7cc63d9d622dd3e638f63f0ba4b922301675`, and `measure-lean-script.jsonl` (last row), SHA-256 `8b6fa56ba9d56764aeb61f1a1bd1ab80cc7342fccf6f9d401325e179791ff17f`.

Trees: `src/claude` at main `e166159954` (2026-12-07). The first five rows use hand-made copies of that tree: one with the key added to every `SKILL.md` frontmatter, one with the agents folder moved out, and one with both. The last row is the output of `scripts/build_lean_plugin.py` at this PR's head. It differs from the hand-made "skills user-started" copy only in where the key sits in each frontmatter and in the reinstall hint, and it measures the same.

| Configuration | Prompt tokens, 3 runs | Median | Added over base | Token ratio | Dollar ratio | Skills listed | Agents listed |
|---|---|---|---|---|---|---|---|
| base (no plugin) | 16,836 / 16,839 / 16,836 | 16,836 | 0 | 1.000 | 1.000 | 0 | 0 |
| full plugin | 25,897 / 25,891 / 25,897 | 25,897 | 9,061 | 1.538 | 2.530 | 87 | 19 |
| skills user-started (hand-made) | 19,134 / 19,137 / 19,137 | 19,137 | 2,301 | 1.137 | 1.388 | 0 | 19 |
| agents removed | 23,602 / 23,608 / 23,605 | 23,605 | 6,769 | 1.402 | 2.143 | 87 | 0 |
| both | 16,854 / 16,857 / 16,857 | 16,857 | 21 | 1.001 | 1.004 | 0 | 0 |
| lean, script output | 19,134 / 19,140 / 19,134 | 19,134 | 2,298 | 1.136 | 1.388 | 0 | 19 |

The skill listing costs about 6,760 tokens per request and the agent listing about 2,290. The dollar ratio is the median CLI-reported cost per run over the base median. It is higher than the token ratio; this report does not split the cost by token type. R in the paired A/B is a token ratio (`swe-bench-paired-ab-h1-2026-12-06/registration.md`, Measures), so the choice below uses tokens.

Consumer install check: the output of `scripts/build_lean_plugin.py` at this PR's head (plugin tree digest `a6527fec9e7eb76f2fc877e6f7735f13ff96c67f44ace5831932cafa05d7bd96`), installed in a fresh `HOME` with `claude plugin marketplace add` and `claude plugin install project-toolkit@ai-agents-lean` (both exit 0). One run: 19,143 prompt tokens, `claude-sonnet-5-5` only, 0 skills and 19 agents listed. Script: scratch `lean_install_check.py`, SHA-256 `022cfdd4f07f08c863ee86388707fe84176b7e4fd91fb57d55332ffa6fa15214`. Result line: `lean-install-check.jsonl`, SHA-256 `602e5ceb9bce7b66e44aad26885c242e71575ebfa194dbb4d6ad5d1250927e92`.

## What the lean profile breaks (2026-12-07)

One run each on the hand-made lean tree, same client and model, fresh `HOME`, `--max-turns 3 --dangerously-skip-permissions --plugin-dir <tree>`. The three prompts:

1. `/project-toolkit:prose-self-check Check this sentence: The cat sat.`
2. `Use the Skill tool to load the project-toolkit:prose-self-check skill, then say DONE.`
3. `Use the Agent tool with subagent_type project-toolkit:analyst to answer: what is 2+2? Then say DONE.`

Script: scratch `lean_breaks.py`, SHA-256 `95b9524775d1957ed6c6a95034a7c41d236f8478e0001433b63390ae9bfa7752`.

| Test | Result |
|---|---|
| User types `/project-toolkit:prose-self-check ...` | Works. The skill ran its scripts. |
| Model calls `Skill` for `project-toolkit:prose-self-check` | Refused: "cannot be used with Skill tool due to disable-model-invocation". |
| Model calls `Agent` with `project-toolkit:analyst` | Works. |

So in the lean profile every `Skill` call for a toolkit skill gets this refusal, and the user must start that skill. At main `e166159954`, `grep -rl 'Skill(skill=' src/claude`, run from the repository root, finds 15 files. Thirteen hold a call step. The other two, `skills/review/scripts/select_axes.py` and `skills/review/scripts/validate_review_marker.py`, name the call only in a comment or docstring.

- skills (`SKILL.md`): `adr-generator`, `build` (`pre-mortem` at line 98, the `test` authorize step at line 123, exit gates at lines 275 to 278), `plan`, `pr-comment-responder`, `review` (local axes at lines 125 and 126), `ship` (security check at line 138), and `test`;
- agents: `architect` (line 527, `adr-review`);
- reference files that a skill tells the model to read: `spec/references/spec-prior-art-schema.md` (lines 238 and 239: `adr-generator`, then `adr-review` as a blocking gate; `spec` has no call in its own `SKILL.md`, so it was missing from an earlier count of 8 files that covered only `SKILL.md` and agent files), `spec/references/step-0-5-memory-gate.md`, `test/references/doc-accuracy-gate.md`, and `pr-comment-responder/references/templates.md` and `workflow.md`.

Steps that name another skill in prose are not in that count. The test covered a direct call only: the model reported the refusal and named the command to type. A refusal in the middle of a longer skill was not tested.

## Choice: skills user-started, agents kept

- The skill change alone gives a predicted per-request ratio of 1.137, under the 1.25 target.
- Agents stay callable. They cost about 2,290 tokens per request and keep delegation working.
- With agents also removed, the lean arm adds 21 tokens per request. That A/B would compare base with almost base, and it removes agent delegation, which no criterion asks for.

Predicted task ratio: if each request adds 2,301 tokens and the lean arm makes as many requests per task as base, R is about 1 + 2,301 / (base tokens per request). On the measure above that is 1.137; on a longer task where history makes base requests larger, R is lower. The equal-request assumption is not measured. If the lean arm makes more requests (for example, more agent calls), R is higher. This is a prediction. The registered A/B measures R, and its report gives requests (turns) per task for each arm.

## Shipped change

- `scripts/build_lean_plugin.py`: writes the lean copy of `src/claude` and a local marketplace (`ai-agents-lean`). It also points the reinstall hint in the hook files to `project-toolkit@ai-agents-lean`. With `--json`, it prints a SHA-256 digest of the plugin tree (bytecode excluded) for a registration to record. The frontmatter rewrite and its YAML check are in `scripts/lean_frontmatter.py`; the copy helpers (UTF-8 reads, hint rewrite, tree digest) are in `scripts/lean_copy.py`. Tests: `tests/test_build_lean_plugin.py`, `tests/test_build_lean_plugin_edges.py`, and `tests/test_build_lean_plugin_frontmatter.py`, with shared helpers in `tests/lean_build_helpers.py`.
- `docs/installation.md`, "Lean profile (opt-in)": install steps and what changes.

Trade-off: the lean copy is a snapshot. It does not update itself, and no check compares it with `src/claude`. The docs give the refresh steps: build to a new path, swap it in, then `marketplace update` and `plugin update`. Checked 2026-12-07 in a fresh `HOME`: build, `marketplace add`, `plugin install`, a marker file added to the source copy, then the documented refresh. Every command exits 0, the swap runs, and the marker is in the installed plugin cache after the update and not before. Script: scratch `lean_refresh_content_check2.py`, SHA-256 `d6244bea6e0eff1cdea7eeb68aae77a0dbd4afdbbbbdf11a15fa2777b6214afb`. Result line: `lean-refresh-content-check2.jsonl`, SHA-256 `e8fbc857b07bfbca464aeddfbc94fdd8c8cc8ce17d6bc09d50dcdb7c8f5b52dd`. This fits an evaluation arm, where the registration records the tree digest, and users who start skills by name.

No `SKILL.md`, budget file, or default install changes. The catalog keeps all 87 skills. ADR-064 decision 5 keeps the shipped skills model-invocable; the lean profile is a separate, opt-in copy and does not change that default.

## Next step

Register the paired A/B (base against lean) on fresh ids before the first run, with the fixed runner SHA-256 `08d3dc19d7fd5cfb60eee5bc31b9e5765a20d9fbb5b6ac8c309fd5be5cd325c6` and the lean tree digest. The registration states the rules that govern the verdict before the first run: the D8 decision table of the H1 registration, unchanged (owner decision D8, B2: step 2 has no activation clause). Open owner item before registration: H1 step 2 reads "The availability entry condition fails (a shipped skill missing from the listing, a duplicate, or a name-only entry)" and gives "Measurement only. No verdict". The lean arm lists no skills on purpose, so that row, applied unchanged, makes every lean run unscorable. D8 B2 does not cover this: it removed only the activation clause from step 2, not the availability condition. The owner decides how step 2 applies to the lean arm before the first run. One proposal: for the lean arm, the condition passes when each lean transcript lists 0 toolkit skills and the 19 toolkit agents and the run loads the plugin tree with the registered digest, and step 2 reads "Measurement only. No verdict" when it fails. The registration records the owner's decision and does not change the table without it. The D11 target (R at most 1.25, pass rate not lower than base) is a separate reading. It does not change the D8 grid cell, so an Equal pass rate at R about 1.14 reads "Fail: no net improvement" on the grid and can still meet the D11 target.

## Limits

- One client version, one model, one effort. A client change to listing rules changes these numbers.
- The per-request measure uses a one-word prompt. Task requests carry more history; the ratio on tasks is a prediction.
- The break tests are one run each.
