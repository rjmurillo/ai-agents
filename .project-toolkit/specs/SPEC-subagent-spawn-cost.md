# Spec: make each subagent spawn cheaper

Status: parts 1 and 3 approved by the owner on 2026-12-04 and built. Part 2, the trial trim, waits for spawn counts per agent. Date: 2026-11-26. Numbers updated 2026-12-03.

## Owner decisions, 2026-12-04

- D1, option A: build the size check and the install guide section. The size check holds each agent file under its own ceiling inside the existing `Instruction Bytes (per-fixture)` pre-PR step. It reports the spawn total (agent file plus always-on context) and does not gate it, because the always-on files already have their own ceilings.
- D2, option A: `.claude/AGENTS.md` tells sessions in this repository to set `model` on every `Agent` call. The text replaced the existing sentence, because fixture F2 had 18 bytes of headroom on 2026-12-04 and an added line did not fit. The line first went into `.claude/CLAUDE.md`. Main deleted that file on 2026-12-04 (`913f39f147`) and moved its text to `.claude/AGENTS.md`, so the line moved with it.


## Bottom line

Every subagent we start pays to load its instructions from scratch. Those instructions are large. Before part 1, no check limited the size of an agent file. This spec proposes three small changes:

1. **Measure.** Add a check that reports how many bytes each agent loads at start. Each agent file gets a ceiling a little above its size on 2026-12-04. The check fails when a file passes its ceiling (criterion 2). Growth below the ceiling passes.
2. **Trim one agent as a trial.** Move reference material out of one agent's instructions into files it opens when needed. Merge the change only if a before-and-after test shows the agent still does its job.
3. **Tell plugin users about two settings.** Two settings on the user's machine cut cost, and the plugin cannot set them. The install guide should name them.

The owner decides whether to build any of this. One more idea needs a separate decision: running simple agents on a cheaper model. See "Decision for the owner".

## Why this is worth doing

Evidence comes from the request log for 2026-11-15 to 2026-11-26. It covers one person's usage.

- About 6,900 subagents started in that window.
- Each one loaded 39,000 to 74,000 tokens of instructions at the median.
- Each one reused about 15,000 tokens from the cache. It paid full price for the rest.
- Those loads total about 420 million tokens.
- The most expensive model started more than half of them (3,668).

Two things set most of that size, and the plugin controls both:

- The agent's own instruction file. The 29 agent files total 395,659 bytes as of 2026-11-26 (commit `4d104e9a8f`). The largest is the implementer agent at 42,618 bytes as of 2026-11-26.
- Three rule files that load in every session. They total 33,872 bytes as of 2026-11-26.

Update 2026-12-03, on main at `3deec4cffb`: other pull requests already cut both. The 19 agent files total 322,425 bytes. The implementer agent is still the largest at 42,416 bytes. Two rule files load in every session, `core.md` (7,186 bytes) and `universal.md` (8,961 bytes), for 16,147 bytes. So a spawn now loads about 17,700 fewer rule bytes than the request log shows. No new request log measures the effect yet.

## What we learned from the last attempt

On 2026-11-24 an earlier thread tried the same idea on rule files. It moved 21 rules out of the text that loads every time and into files the agent opens on demand. It then tested the agent before and after each move.

**Eleven of the 21 moves made the agent worse.** The moved text still existed. The agent stopped opening it.

That result shapes this spec. Trim one agent first, test it, and decide the rest from the result.

Source: that thread's own report, read on 2026-11-26. No file in this repository records the count. The long-term memory service was out of credits, so I could not confirm the count there.

## What to build

### 1. Size check for agent start cost

A script reports, for each agent, the bytes a spawn loads: the agent's instruction file plus the rule files that load in every session. Each agent gets a limit set a little above today's size. The script fails when an agent passes its limit. It passes on today's code.

The script copies an existing check that limits the always-loaded rule files (`scripts/validation/instruction_budget.py`).

### 2. Trial: trim one agent

Pick one agent. Move its reference material into files it opens on demand. The implementer agent already uses this approach for part of its material, so a working example exists.

Choose the agent by cost: spawn count multiplied by file size. The request log omits the agent type, so the spawn counts must come from session transcripts.

The repository has a before-and-after test runner (`scripts/eval/eval-prompt-change.py`). The change merges only when that runner reports a pass. After the merge, lower that agent's limit in the size check.

### 3. Two settings in the install guide

Add a short section to `docs/installation.md`. It names two settings on the user's machine and says the plugin does not set them:

- A cap on how much command output enters the conversation. This repository uses 4,000 characters.
- The conversation size at which the tool summarizes older history. The owner uses 300,000 tokens.

The numbers are examples. Each user picks their own.

## How we know each part works

1. When the size check runs on the main branch, it exits with success and prints bytes and limit for every agent.
2. When an agent file passes its ceiling in `AGENT_CEILINGS_BYTES`, when an agent has no ceiling, or when a ceiling names no agent file, `instruction_bytes --ci` fails. It names the agent and, for an oversize file, how many bytes over. The always-on rule bytes keep their own per-language ceiling in `scripts/validation/instruction_budget.py`. This check only adds them to the reported spawn total.
3. The standard pre-pull-request script (`scripts/validation/pre_pr.py`) runs the size check inside the existing `Instruction Bytes (per-fixture)` step.
4. The trial pull request carries a test report with at least 8 scenarios and a passing result.
5. After the trial merges, the trimmed agent loads at least 30 percent fewer bytes than before.
6. If the test fails, the trial does not merge. The pull request records the failed result.
7. `docs/installation.md` names both settings and says the plugin does not set them.

## Decision for the owner

**Should simple agents default to a cheaper model?**

No agent names a model today, so each subagent runs on whatever model the session uses. For most of this log, that was the most expensive one.

One architecture decision covers who may pin an agent to a model (ADR-111). It allows a cost exception in one case: a model alias priced below the tool's default. Changing agent models is an architecture change, so the owner must approve it first. This spec leaves it out.

## Left out on purpose

| Item | Reason |
|---|---|
| Trimming the always-loaded rule files (main already cut them from three files to two by 2026-12-03) | Their size limit stays frozen until a planned test tool can show a cut is safe ([issue #4853](https://github.com/rjmurillo/ai-agents/issues/4853), "evaluator for always-on rule changes"). |
| A hook that blocks spawns with no model | An earlier decision removed every hook that runs on each tool call (ADR-097). A hook like this one existed before that decision. |
| Settings on the owner's own machines | The plugin cannot reach them. |
| Fixing citations of a replaced architecture decision | Another thread owns that work. |
| Trimming the other 18 agents (19 on main at `3deec4cffb`, 2026-12-03) | Wait for the trial result. |
| Restarting long pull-request watcher threads | Design and measurements are both missing. |
| Start cost of scripted reviewers | They make up 357 of 7,249 starts in the log. Too small to chase now. |

## Open questions

1. Which agent is the trial? Needs spawn counts per agent from session transcripts.
2. Does an environment variable for the default subagent model still work? A memory note names `CLAUDE_CODE_SUBAGENT_MODEL`. I checked no current documentation.
3. Do two subagents of the same type share cached instructions beyond the 15,000 tokens seen? Nobody has measured it.

## Process record

This section exists for the spec process. Skip it unless you audit the process.

### Step 0 First Principles

#### Q1 Demand Reality

The owner (rjmurillo) asked on 2026-11-26: "Think about how to apply the levers to the plugin so everyone benefits." One named requester, paired with Q3 and Q5.

#### Q2 Status Quo

The owner tunes two settings by hand on his own machines. Plugin users get neither. No tool measures what one spawn costs. Reframing: automation only.

#### Q3 Desperate Specificity

The owner's Claude budget. Each spawn writes its whole instruction prefix to the cache, and no check bounds that prefix.

#### Q4 Narrowest Wedge

The size check alone. About 3 hours with AI help. It changes no behavior and gives every later cut a baseline.

#### Q5 Observation

The request log figures under "Why this is worth doing".

#### Q6 Future-fit

At ten times the agents or users, spawn cost grows in step. The check matters more.

### Prior art

- `.serena/memories/hooks/require-subagent-model-gate.md`: the removed hook that denied spawns with no model.
- `.serena/memories/decision-a-host-output-cap-beat-the-posttooluse-hook-for-5851.md`: the owner chose the built-in output cap over a hook.
- `scripts/validation/instruction_budget.py` and `effective_context.py`: existing size checks with seeded limits.
- `scripts/validation/skill_size.py` limits skill files. A search of file names in `scripts/validation/` found no size check for agent files.
- The architecture-decision review skill already sends wording-only edits to a small review panel. That lever needs no work.

### Gate results

- The memory gate stopped once. Its blast-radius rule fires when a change touches two or more components. I answered by splitting the work into three pull requests.
- A new validator needs a prior-art citation. The list above supplies it.
- Memory search ran as repository searches plus one search of the long-term memory service. That search found no match.

### Classification

Build, do not buy: the size check extends a pattern the repository already owns. Size check and install guide are small and well understood. The trial carries real risk of capability loss, so the test gates it.
