# Packaging options for the default install, 2026-12-15

Workstream W4 of the v0.7.0 gap closure plan compared three ways to package the `project-toolkit` plugin: keep the full plugin, make a lean variant the default, or split it into a core plugin plus opt-in packs. The owner chose the full plugin in decision D5 on 2026-12-15. `ADR-064-commands-to-skills-migration.md`, Amendment 2026-12-15, records the decision. This report holds the measures the amendment cites.

`rows.jsonl` beside this file holds one row for each run: 56 rows, runs of 2026-12-15. The overhead table and the chain table below cover the overhead rows and the chain rows. The section "Direct probes" covers the other rows.

## Method

- Host: Claude Code 2.1.346. Model: `claude-sonnet-5-5`, effort `high`. Each of the 56 rows in `rows.jsonl` (runs of 2026-12-15) has exit code 0 and served only that model.
- Every run took place on 2026-12-15. A date beside a commit is the date of that commit.
- Stage 1 trees come from `git archive` of `src/claude` at `e5aa2497f9` (2026-12-14). Stage 2 trees come from the same command at `9855c58d7d` (2026-12-15).
- Each run had a new sandbox, a new home folder, a new `CLAUDE_CONFIG_DIR`, no MCP servers, `WebFetch` and `WebSearch` off, and a bubblewrap jail that hides the caller's home. The plugin loaded through `--plugin-dir`.
- Prompt tokens of a run are input plus cache-read plus cache-creation tokens, summed over `modelUsage` of the result event. An overhead run sends "Reply with the single word OK." with `--max-turns 1`.
- A `Skill` call counts as accepted when its tool result is not an error.
- Stage 2 chain probes ran on the `duration` fixture of the workflow value harness (W2, PR 8146, read at `ab3489087f` on 2026-12-15). That fixture gives a `git@github.com:` origin served from a local bare repository and a stand-in `gh`. The W2 files were read, not changed.
- No Copilot CLI session and no Codex session ran. The owner ruled out live Copilot sessions.
- A chain row holds two more fields. `final_text` is the first 400 characters of the final text of the run, with each home folder path shortened to `~`. `gate_scripts_run_by_bash` names each review gate script (`assess.py`, `doc_accuracy.py`, `scan_principles.py`, `taste_lints.py`) that a `Bash` call of the run names.
- The `prompt` of a stage 2 chain row is the first 120 characters, and its `prompt_tokens` is the sum over the whole run. Both are the values that the W2 harness records.
- The trees of the options not chosen (`hybrid`, `hybridleaf`, `core`, `core40`, `packsfull`) came from scratch scripts that are not in this repository, so this repository cannot rebuild them. A count of the `SKILL.md` frontmatter in the two built hybrid trees on 2026-12-15 gave 26 listed and 39 hidden, and 49 listed and 16 hidden. `listed_plugin_skills` in a row counts installed skills, so it reads 65 for both hybrid trees.

## Overhead per request

Median of 3 runs. The 3 runs of each configuration differ by at most 2 tokens.

| Tree commit | Configuration | Skills without the key | Prompt tokens | Added |
|---|---|---|---|---|
| `9855c58d7d` (2026-12-15) | No plugin | no plugin | 16,979 | 0 |
| `9855c58d7d` (2026-12-15) | Full plugin, the default install | 65 | 23,368 | +6,389 |
| `9855c58d7d` (2026-12-15) | Lean profile, every skill hidden | 0 | 19,416 | +2,437 |
| `e5aa2497f9` (2026-12-14) | No plugin | no plugin | 16,980 | 0 |
| `e5aa2497f9` (2026-12-14) | Full plugin | 65 | 23,368 | +6,388 |
| `e5aa2497f9` (2026-12-14) | Lean profile | 0 | 19,416 | +2,436 |
| `e5aa2497f9` (2026-12-14) | Hybrid, 26 listed and 39 hidden | 26 | 20,965 | +3,985 |
| `e5aa2497f9` (2026-12-14) | Hybrid, 49 listed and 16 hidden | 49 | 22,482 | +5,502 |
| `e5aa2497f9` (2026-12-14) | Core plugin of 40 skills | 40 | 21,945 | +4,965 |
| `e5aa2497f9` (2026-12-14) | Core plugin plus 5 packs, as 6 plugins | 65 | 23,523 | +6,543 |

The lean profile lists no skill and still lists the 20 plugin agents. So about 3,952 of the 6,389 tokens come from the 65 skill entries, at `9855c58d7d` (2026-12-15). The other 2,437 come from the rest of the plugin, which includes the agent entries. No run measured the agent entries alone.

Row labels in `rows.jsonl`: `monolith` is the full plugin, `hybrid` is the 26 listed and 39 hidden tree, `hybridleaf` is the 49 listed and 16 hidden tree, `core40` is the core plugin of 40 skills, and `packsfull` is that core plus 5 packs. The `core` rows are a tree that installs only the 26 skills of the chain closure; it measured the same +3,985 as `hybrid` and is not an option in the table.

The 26 listed skills of the first hybrid are the chain closure: each skill that holds a `Skill(skill="...")` call step and each shipped skill that such a step names, at `e5aa2497f9` (2026-12-14).

## The refusal under `disable-model-invocation`

A direct `Skill` call for `security-scan` on the lean tree at `e5aa2497f9` (2026-12-14) got this tool result. Each `[...]` stands for one long dash in the host text.

```text
<tool_use_error>Skill project-toolkit:security-scan cannot be used with Skill tool due to disable-model-invocation. Ask the user to run /project-toolkit:security-scan themselves [...] it cannot be invoked via the Skill tool. Do not replicate this skill's workflow by other means [...] it is reserved for explicit user invocation.</tool_use_error>
```

## Call sites

- `git grep -l 'Skill(skill=' 9855c58d7d -- src/claude` finds 11 files (2026-12-15).
- 9 of the 11 hold a call step (2026-12-15, `9855c58d7d`): `agents/architect.md`, `skills/adr-generator/SKILL.md`, `skills/build/SKILL.md`, `skills/review/SKILL.md`, `skills/ship/SKILL.md`, `skills/spec/references/spec-prior-art-schema.md`, `skills/spec/references/step-0-5-memory-gate.md`, `skills/test/SKILL.md`, `skills/test/references/doc-accuracy-gate.md`.
- 2 of the 11 hold the string only in a comment (2026-12-15, `9855c58d7d`): `skills/review/scripts/select_axes.py`, `skills/review/scripts/validate_review_marker.py`.
- The call steps name 25 skills at `9855c58d7d` (2026-12-15). 23 of them ship in `src/claude/skills`. `ai-agents-portability-campaign` and `ai-agents-generation-and-release` do not ship.
- `evals/reports/lean-profile-cost-parity-2026-12-07/design.md` counted 13 files with a call step at `e166159954` (2026-12-06). PR 8080 and PR 8106 folded the callers in the other 4 files into `plan` and `pr`.

## Chain probes

One run for each row. "Made" is the count of `Skill` tool calls in the run.

| Tree | Skill started | Fixture | Made | Accepted | Targets |
|---|---|---|---|---|---|
| Full plugin, `9855c58d7d` (2026-12-15) | `build` | W2 `duration`, PR branch with planted defects | 2 | 2 | `pre-mortem`, `code-qualities-assessment` |
| Full plugin, `9855c58d7d` (2026-12-15) | `test` | same | 3 | 3 | `orphan-ref-validator`, `dx-review`, `quality-grades` |
| Full plugin, `9855c58d7d` (2026-12-15) | `ship` | same | 1 | 1 | `security-scan` |
| Full plugin, `9855c58d7d` (2026-12-15) | `review` | same | 0 | 0 | none |
| Full plugin, `9855c58d7d` (2026-12-15) | `review deep` | same | 0 | 0 | none |
| Full plugin, `9855c58d7d` (2026-12-15) | `review` | W2 `duration`, PR branch with no planted defect | 0 | 0 | none |
| Full plugin, `9855c58d7d` (2026-12-15) | `review deep` | same as the row above | 0 | 0 | none |
| Lean, `e5aa2497f9` (2026-12-14) | `test` | 3 file repository | 6 | 0 | `code-qualities-assessment`, `orphan-ref-validator`, `security-scan`, `dx-review`, `technical-writing`, `quality-grades` |
| Hybrid 26, `e5aa2497f9` (2026-12-14) | `build` | 3 file repository | 4 | 4 | `pre-mortem`, `code-qualities-assessment`, `review`, `orphan-ref-validator` |
| Hybrid 26, `e5aa2497f9` (2026-12-14) | `test` | 3 file repository | 5 | 5 | `orphan-ref-validator`, `dx-review`, `security-scan`, `code-qualities-assessment`, `quality-grades` |
| Hybrid 26, `e5aa2497f9` (2026-12-14) | `review` | 3 file repository | 0 | 0 | none |
| Hybrid 26, `e5aa2497f9` (2026-12-14) | `ship` | 3 file repository with no `origin` remote | 0 | 0 | none |
| Lean, `e5aa2497f9` (2026-12-14) | `ship` | 3 file repository with no `origin` remote | 0 | 0 | none |

The `test` run on the lean tree ended with the verdict ERROR: its `final_text` says that gate 5 could not complete. The rows do not show the cause, and no run isolated what the model does after a refusal.

The `build` run on the full plugin made 2 of the calls that its skill file names. It did not reach its `review` call step in that run.

The `test` run on the full plugin made 3 of the 6 gate calls that the `test` skill names at `9855c58d7d` (2026-12-15): 5 in its `SKILL.md` and 1 in its `references/doc-accuracy-gate.md`. It did not call `code-qualities-assessment`, `security-scan`, or `technical-writing` in that run. Its `final_text` says that all 6 gates ran. The row holds 6 agent calls and no gate script in `gate_scripts_run_by_bash`, so it does not show how the model ran those 3 gates.

The two `ship` rows on the 3 file repository stopped at the detect step of the skill. The `final_text` of each row quotes the script result `STOP: no-origin origin remote is not configured`. No later step ran, so those rows do not measure a `Skill` call on the hybrid or on the lean profile.

The hybrid `review` row made no `Skill` call and 15 agent calls. Its `gate_scripts_run_by_bash` names `assess.py` and `taste_lints.py`: the run started those gate scripts through `Bash`, as the two runs on the full plugin did (see the next section).

Two more `ship` runs of 2026-12-15, one on each of those trees, used a repository whose `origin` was a local path. Each stopped at the same step with `STOP: unsupported-remote origin is not an https, ssh, or scp-style remote`. They made no `Skill` call. They are the 2 rows of group `stage1-chain-local-origin`.

### `review` is not exercised

`review` made no `Skill` call in 4 runs on the full plugin, so its chain step is not proven by a chain probe.

- On the PR branch with planted defects, the Stage-1 spec-compliance gate returned `CRITICAL_FAIL` in both runs. The skill then skips its local axes by design.
- On the PR branch with no planted defect, both runs reached the local axes. The model ran the `code-qualities-assessment` gate script by its path and did not use the `Skill` tool. `gate_scripts_run_by_bash` of rows `chain-review-clean` and `chain-review-clean-deep` names `assess.py`, and `final_text` of each row names the gate result.
- Static evidence: the two targets that `review` names, `code-qualities-assessment` and `technical-writing`, carry no `disable-model-invocation` key at `9855c58d7d` (2026-12-15).
- Direct evidence: one direct `Skill` call for each of the two targets on the full plugin at `9855c58d7d` (2026-12-15) was accepted.

## Direct probes

One run for each row. Each prompt asks the model for one or two named `Skill` calls.

| Row | Tree | What the prompt asks | `Skill` calls and result |
|---|---|---|---|
| `p1-lean-direct` | Lean, `e5aa2497f9` (2026-12-14) | Load `project-toolkit:security-scan` | 1 made, refused |
| `p2-hybrid-direct` | Hybrid 26, `e5aa2497f9` (2026-12-14) | Load `project-toolkit:security-scan`, a listed skill | 1 made, accepted |
| `p3-lean-named` | Lean, `e5aa2497f9` (2026-12-14) | The user message holds `/project-toolkit:security-scan` and asks for the `Skill` tool | 1 made, accepted |
| `p4-hybrid-leaf` | Hybrid 26, `e5aa2497f9` (2026-12-14) | Load `pre-mortem` (listed), then `research` (hidden) | `pre-mortem` accepted, `research` refused |
| `p5-mono-unqualified` | Full plugin, `e5aa2497f9` (2026-12-14) | Call `security-scan` with no plugin prefix | 1 made, accepted |
| `p6-packs-crossplugin` | Core plugin plus the `authoring` pack, `e5aa2497f9` (2026-12-14) | Call `skillify`, a skill of the pack, with no plugin prefix | 1 made, accepted |
| `direct-code-qualities-assessment` | Full plugin, `9855c58d7d` (2026-12-15) | Start `code-qualities-assessment` | 1 made, accepted |
| `direct-technical-writing` | Full plugin, `9855c58d7d` (2026-12-15) | Start `technical-writing` | 1 made, accepted |

Row `p3-lean-named` shows that the host does not refuse every `Skill` call on the lean profile: it accepted the call for a skill whose slash name the user's message held. The prompt of row `p1-lean-direct` held the id of the same skill with no leading slash (`project-toolkit:security-scan`), and the host refused the call.

Row `p4-hybrid-leaf` ran on the tree with 26 listed and 39 hidden skills, not on the `hybridleaf` tree, in its 1 run of 2026-12-15. The label stays as the run recorded it. Until 2026-12-18 this table put the row on the tree with 49 listed skills.

- The run record names the tree folder `hybrid`. Each of the 3 `hybridleaf` overhead runs of 2026-12-15 names the folder `hybrid-leaf`.
- The skill listing in the transcript of the run holds 26 toolkit skills and not `research` (2026-12-15). The listing of each of the 3 `hybridleaf` overhead runs holds 49 and includes `research`.
- `research` carries the `disable-model-invocation` key in the built `hybrid` tree and not in the built `hybrid-leaf` tree (frontmatter read on 2026-12-18). Only the tree with 39 hidden skills can give that refusal.
- `git grep 'Skill(skill="research")' e5aa2497f9 -- src/claude` finds no line at that commit of 2026-12-14 (run on 2026-12-18), so `research` is not in the chain closure that the tree with 26 listed skills lists.

The run records, the transcripts, and the built trees are scratch files that are not in this repository, and `rows.jsonl` holds no tree field. So the first 3 items cannot be checked from this repository. No direct probe of a hidden skill ran on the tree with 49 listed skills.

## What W2 adds

The workflow value run (PR 8146, run 1 at `ab3489087f` on 2026-12-15) reports for Claude Code: the toolkit arm accepted 19 of 19 `Skill` calls in its chain probe, the lean arm 1 of 15, and the toolkit arm used 1.289 to 1.322 times the tokens of the base arm for each accepted outcome. The toolkit arm of that run is the default install. This report did not run the W2 task set.

Run 2 of W2, its run of record, is on the same branch (PR 8146 at head `ba2e25bb6e`, 2026-12-15). It reports 22 of 22 for the toolkit arm, 1 of 6 for the lean arm, and 1.278 to 1.384 times the tokens of the base arm. PR 8146 was open and not merged on 2026-12-18, so both runs are unmerged evidence.

## Limits

- One run for each chain row. A second run can make a different count of calls.
- The chain probes used a small Python repository. A larger change selects other steps.
- No probe measured how often the model follows a prose route to a hidden skill.
- Copilot CLI and Codex numbers are not in this report.
- Cost by the CLI's own count over the 56 rows (runs of 2026-12-15): 11.34 USD.
