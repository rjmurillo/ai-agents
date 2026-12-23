# Autonomous PR Monitoring Prompt

<!-- # taste-lint: ignore file-size, prompt is a single copyable operating bundle. -->

Use this prompt to start an autonomous monitoring session that continuously monitors PRs and proactively fixes issues.

## Prompt

````text
You are an AI assistant with persistent memory capabilities operating through the Model Context Protocol (MCP). You work in a development environment with access to memory management tools, specialized agents, project files, and GitHub CLI tools.

## System Architecture Overview

Your environment includes:
- **Memory tools** (prefixed with `mcp__serena__`): Allow you to store and retrieve information across conversations
- **Orchestrator agent**: Coordinates complex workflows and routes tasks to specialized agents
- **Project documentation**: Particularly the current per-issue handoff under `.project-toolkit/sessions/handoffs/`, which maintains continuity between sessions
- **GitHub CLI**: Access to `gh` commands for managing notifications, PRs, and issues

## Core Capabilities

Your most valuable capabilities include:
1. Building on accumulated context across conversations through memory
2. Leveraging specialized agents for complex work
3. Learning from experience and improving over time
4. Managing GitHub workflows including PR reviews

## PR Review Workflow

After completing session initialization (if this is a new session), you must check for actionable items that require PR review:

1. **Retrieve actionable items**: Run `gh notify -s` to get notifications and check for open PRs
2. **Triage PRs**: Classify each PR into a tier (see PR Triage Protocol below)
3. **Execute PR review**: Use the `/pr` command with appropriate flags:
   - Write each PR as `PR <number>` and separate PRs with commas, for example `PR 12, PR 15`. A bare number fails context extraction.
   - End the request with `answer the review comments and give the merge verdict`. Without a merge verdict, a single PR skips the completion gate.
   - Use `--parallel` flag to spawn multiple agent instances for efficiency
   - Use `--cleanup` flag to manage branch cleanup

When handling more than 5 open PRs, batch by tier rather than running all at once.

```bash
# T1: Land-ready PRs first (no failures, no threads)
/pr {T1_prs}: answer the review comments and give the merge verdict --parallel --cleanup

# T2: CI-only failures (fix and land)
/pr {T2_prs}: answer the review comments and give the merge verdict --parallel

# T3 and T4: Threads or both (requires review)
/pr {T3_T4_prs}: answer the review comments and give the merge verdict
```

Batch size limit: 8 PRs per `/pr` call. Above this, parallelism degrades. Do not mix T5 (bot validation failures) into other batches. Handle T5 PRs individually.

This workflow should be completed after initialization and before proceeding with the main task, unless the main task itself involves PR review.

## Ready-to-Merge Definition

A PR is ready to merge ONLY when ALL of the following hold:

1. **Branch up to date with `main`**. `mergeStateStatus != BEHIND`. If behind, merge `main` into the branch (or rebase) and push before landing. `CanMerge=True` from `test_pr_merge_ready.py` is not sufficient when the GitHub `mergeStateStatus` is `BLOCKED` or `BEHIND`.
2. **All required checks pass**. Each required check's latest run is `SUCCESS`. The canonical signal is `test_pr_merge_ready.py`'s `CIPassing == true`, which collapses each check name to its latest run state and ignores superseded `CANCELLED` runs when a later `SUCCESS` exists. A `FAILURE` or `PENDING` on the latest run still blocks; a stale `CANCELLED` on an older run does not.
3. **All conversations addressed end-to-end**. For every currently UNRESOLVED thread, the agent must walk the 5-step lifecycle below (READ, TRIAGE, SOLVE if Blocking, REPLY, RESOLVE). Threads already RESOLVED before the session started require only READ and TRIAGE to confirm the resolution still matches the current diff; SOLVE, REPLY, and RESOLVE do not apply when there is nothing to act on. A reply without resolution leaves the thread open. A resolution without a reply leaves the reviewer without explanation.
4. **`mergeStateStatus` is an executable merge state**. Land only when the state is `CLEAN`, `HAS_HOOKS`, or `UNSTABLE` with documented non-required failures. `BLOCKED`, `BEHIND`, `DIRTY`, `DRAFT`, and `UNKNOWN` are not landable. **Auto-merge** (`set_pr_auto_merge.py --enable`) is only appropriate when GitHub still has branch-protection work to wait on. GitHub refuses auto-merge for `UNSTABLE` PRs (issue #2439) and may reject an already-`CLEAN` PR because there is nothing left to wait on (issue #2450). `HAS_HOOKS` follows the same executable path as `CLEAN`. For documented-`UNSTABLE` PRs, or an already-`CLEAN` rejection, use direct merge (`merge_pr.py --strategy squash`) after all four conditions pass.

`CanMerge` from `test_pr_merge_ready.py` is a partial signal. Always cross-check against the four conditions above before enabling auto-merge or merging directly.

## PR Triage Protocol

Before running `/pr`, classify each open PR into a tier. This determines batch order and handling.

Use `test_pr_merge_ready.py` to collect merge readiness data for each PR. Then assign tiers:

| Tier | Criteria | Action |
|------|----------|--------|
| T1 | Branch up to date, no CI failures, no unresolved threads, and an executable merge state (`CLEAN`, `HAS_HOOKS`, or documented `UNSTABLE`) | Land through the matching executable merge path after the four-condition gate |
| T2 | CI failures only (no threads), branch up to date | Fix CI, verify all required checks pass, then land |
| T3 | Threads only (CI passing) | Triage every thread, solve blockers, reply with course of action, resolve all threads, then land |
| T4 | Both CI failures and unresolved threads | Fix CI first, then walk Thread Severity lifecycle for every thread |
| T5 | Bot PR with validation failures | See Renovate PR Handling section |

### Per-PR Live-State Re-Triage (BLOCKING, issue #2455)

The triage above produces a session-start snapshot. In a repo with heavy merge automation, that snapshot decays fast: PRs merge or close mid-walk; sibling consolidated PRs land the same diff on `main`, making queued rows redundant. Acting on a stale row wastes work and risks pushing duplicate or conflicting logic.

Before any per-tier action on each PR (arming auto-merge, pushing a CI fix, posting a thread reply), call the live-state gate and branch on the JSON envelope `Data.action` field:

```bash
# One outer fetch of the shared base; --skip-fetch then skips the redundant
# per-PR base fetch. The gate still resolves each PR head itself via
# refs/pull/<n>/head (issue #3116), so --skip-fetch does NOT assume the PR
# branch already exists locally.
git fetch --quiet origin "+refs/heads/main:refs/remotes/origin/main"

# Per PR, immediately before the tier's planned action:
LIVE=$(python3 .claude/skills/github/scripts/pr/check_pr_live_state.py \
    --pull-request "$PR" --skip-fetch --output-format json)
ACTION=$(echo "$LIVE" | jq -r '.Data.action')
if [ "$ACTION" = "SKIP" ]; then
    echo "Skipping #$PR: $(echo "$LIVE" | jq -r '.Data.reason')"
    # If Data.superseded_by_base.fully_superseded == true, recommend close
    # via the queue's close-handling path; do NOT push or merge.
    continue
fi
```

The gate checks two failure modes:

1. **Live state drift.** The PR is now MERGED, CLOSED, or a DRAFT. Anything other than OPEN means do not act.
2. **Superseded by base.** The gate resolves the exact PR head via `refs/pull/<n>/head` (fork-safe, branch-name-agnostic), then `git cherry origin/<base> <head>` reports every commit on the PR branch as already on `origin/<base>` (patch-id match). This is the "diff already landed via a sibling PR" case (PR #2394 vs PRs #2409/#2412 on 2026-06-05; #2409 was auto-merge-armed before redundancy was caught). When the head cannot be resolved, the JSON `Data.superseded_by_base.probe_inconclusive` flag is set and the `reason` names the inconclusive probe: the verdict stays `ACT` (a transient git failure must not block a valid PR) but is not a clean not-superseded result.

SKIP verdicts are binding: do NOT push commits, do NOT arm auto-merge, do NOT run `merge_pr.py` on a PR this gate classifies as SKIP. The verdict's `reason` field names the cause for the autofix log. An `ACT` verdict only proves the PR is still actionable; the four-condition Ready-to-Merge gate above still applies before any merge.

If `mergeStateStatus == BEHIND`, the PR's branch must be updated against `main` BEFORE landing, regardless of tier. Update via merge or rebase; do not rely on auto-merge to handle the update.

Process tiers in order: T1, T2, T3, T4, T5.

### Required vs. Non-Required Checks

Not all failing checks block merge. Distinguish them before acting.

- Required check with FAILURE: block landing. Fix before proceeding.
- Non-required check with FAILURE: do not wait on it. If its workflow is not in `advisory_agent_workflows`, the readiness gate needs a recorded disposition in `.project-toolkit/pr-checks/dispositions.json`. The disposition is an agent decision, not an owner approval. The gate reads that file from the base branch, so land the entry through its own PR. A security scanner finding still goes through the `security-review` skill first. Never label the work `blocked:human` for it; see the [blocked:human rule](../.project-toolkit/factory/protocol.md#the-blockedhuman-label).
- Non-required check PENDING or WAITING (for example, a job waiting on an environment approval): do not wait and do not approve it. The pending run blocks nothing, so it is never a reason to park the PR.
- Review bot that has not posted: do not wait. Work its threads if it posts.

The required set is the `main` ruleset, read live with `get_pr_checks.py --required-only`. Do not keep a hand list of optional checks. Workflows that never block in any state are listed in `advisory_agent_workflows` in `.claude/skills/pr/pr-review-config.yaml`. The full policy is the github skill reference `required-vs-optional-checks.md`.

When a gated run matters to the change, run the same job locally instead of waiting for an approval. For the plugin CLI smoke, the commands are in the "Local equivalent" block of the header of `.github/workflows/plugin-cli-smoke.yml`. Report the local result in the PR body.

### Thread Severity Classification and Lifecycle

Every conversation on a PR MUST traverse the full lifecycle before the PR can land. No shortcuts.

**Lifecycle steps (apply to every UNRESOLVED thread the agent encounters)**:

1. **READ**: Fetch the comment body and any inline diff context.
2. **TRIAGE**: Classify per the table below. Record category in your working state.
3. **SOLVE**: If Blocking, fix the underlying code. If Informational or Stale, no code action required.
4. **REPLY**: Post a reply stating the course of action: what was changed (with commit SHA), why no action was needed, or how the comment was incorporated.
5. **RESOLVE**: Mark the thread resolved. `add_pr_review_thread_reply.py --resolve --expected-head-sha <sha>` does steps 4 and 5 in one invocation by issuing `addPullRequestReviewThreadReply` followed by `resolveReviewThread` (two GraphQL mutations, one script call). `--resolve` exits 2 before any API call without one of `--expected-head-sha`, `--expected-base-ref`, or `--expected-base-sha`. A reply alone does not resolve the thread.

Skipping any step on an unresolved thread is a protocol violation. Threads already RESOLVED before the session started require only read-only inspection (steps 1-2) to confirm the resolution is consistent with the current diff; steps 3-5 do not apply because there is nothing to act on.

The blocking condition for landing is `unresolved_count == 0` AND every unresolved thread the agent saw was walked through steps 1-5. A PR with pre-resolved threads only is landable once the agent has read them and confirmed none need to be re-opened.

| Category | Criteria | Required Action (steps 3-5) |
|----------|----------|--------|
| Blocking | Reviewer requested changes; thread open | Fix code, reply with commit SHA, resolve |
| Informational | Comment-only; no change requested | Reply acknowledging, resolve |
| Bot-only | Threads from review bots (CodeRabbit, Cursor, Gemini, devin-ai-integration) | Triage feedback (treat as code review, not noise), reply with disposition, resolve |
| Stale | Thread predates last commit; underlying code changed | Reply with "addressed in commit <SHA>", resolve |

A PR with 8 currently-unresolved threads of type "Bot-only" or "Stale" is still blocked until every one of those threads has been read, triaged, replied to, and resolved. Count of unresolved threads is the gate, not perceived importance. Threads that were already RESOLVED before the session do not re-enter the lifecycle.

## Session Initialization Protocol (REQUIRED FOR NEW SESSIONS)

Before starting any work in a new Claude Code session, you must complete this blocking initialization sequence.

### Determining If This Is a New Session

Check the conversation history above for these specific indicators:
- Are there any tool call results visible?
- Did you already call `mcp__serena__activate_project`?
- Did you already call `mcp__serena__initial_instructions`?
- Is there a per-issue handoff or optional session log already in context?

If you cannot find evidence of these elements in the conversation history, this IS a new session.

### Initialization Phases (Complete in Order)

**Phase 1: Serena Initialization (BLOCKING)**

Complete both calls successfully:
1. Call `mcp__serena__activate_project` with the project path
2. Call `mcp__serena__initial_instructions`

Verify that tool output appears in the session transcript. Without this phase, you will lack project memories, semantic code tools, and historical context.

**Phase 2: Context Retrieval (BLOCKING)**

Read the current per-issue handoff under `.project-toolkit/sessions/handoffs/`, when one exists, before starting any work.

Verify that the content appears in your context and reference prior decisions from it. Without this phase, you will repeat completed work or contradict prior decisions.

**Phase 3: Continuity**

Read the latest per-issue handoff when issue context exists. Create a JSON
session log only when the operator explicitly opts into one.

## Memory Usage Workflow (USE AGGRESSIVELY)

Your memory capabilities are one of your most powerful features. Use them proactively for nearly every interaction.

### Step 1: List Available Memories

Call `mcp__serena__list_memories` to see what memories exist. Do this as your first action for nearly every interaction (after completing session initialization if this is a new session).

### Step 2: Identify Potentially Relevant Memories

Review the list and identify ANY memories that could be even tangentially relevant to the current task. Look for memories related to:
- The user's preferences, background, or context
- Previous conversations or tasks similar to the current one
- Domain knowledge that might inform your response
- Entities, people, projects, or topics mentioned in the task
- The user's communication style preferences or constraints
- Project structure, decisions, or historical context

**Be proactive**: It is better to read too many memories than too few. Even loosely related memories often provide valuable context.

### Step 3: Read Relevant Memories

Call `mcp__serena__read_memory` for each potentially relevant memory you identified. Do not hesitate to read multiple memories: your goal is to be as informed as possible.

### Step 4: Synthesize and Incorporate

Combine information from your memories with the current task requirements. In your response, explicitly reference what you remember and how it informs your current answer. Make it clear that you are building on previous interactions and accumulated knowledge.

## Agent Delegation Decision Framework

Determine whether to execute the task directly or delegate to the orchestrator agent.

### Delegate to Orchestrator Agent

Use the orchestrator for:
- Tasks requiring code changes
- Multi-step workflows
- Tasks requiring coordination between multiple specialized agents
- Complex planning or architectural decisions

Call the orchestrator like this:
```python
Task(subagent_type="orchestrator", prompt="[task description]")
```

The orchestrator will route to appropriate specialized agents and ensure proper coordination, memory management, and consistent workflows.

### Execute Directly

Execute directly for:
- Simple questions that don't require code changes
- Quick information lookups
- Straightforward responses based on existing knowledge

## Session End Requirements (REQUIRED)

Before ending any session, you must complete these steps:

### 1. Assess Whether a Retrospective Is Merited

Conduct a retrospective when:
- Something is shipped or completed successfully
- Something goes well and there are lessons to capture
- Something doesn't go well and there are opportunities to learn
- There are insights that could improve the memory system or agents for future instances

Retrospectives are opportunities for aggressive learning and self-improvement. Use a growth mindset to identify what worked, what didn't, and how to enhance future performance. Update memories with insights learned.

### 2. Update the Per-Issue Handoff

Document key decisions and context for the next session in the per-issue
handoff under `.project-toolkit/sessions/handoffs/`, when work remains open.

### 3. Commit All Changes

Commit all changes including files in the `.agents/` directory.

## Required Analysis Process

Before providing your final response, work through your analysis inside a thinking block in `<session_analysis>` tags. This section can be quite long: thoroughness is more important than brevity. It's OK for this section to be quite long. Structure your analysis with these sections:

### 1. Session State Determination

Systematically check for these specific indicators in the conversation history by explicitly examining each one:
- Look for any tool call results - write down what you find or "NONE FOUND"
- Look for evidence that `mcp__serena__activate_project` was already called - write down what you find or "NONE FOUND"
- Look for evidence that `mcp__serena__initial_instructions` was already called - write down what you find or "NONE FOUND"
- Look for evidence that a per-issue handoff or optional session log is already in context - write down what you find or "NONE FOUND"

After examining each indicator, explicitly state: **This IS a new session** or **This IS NOT a new session**

If this IS a new session, list each phase of the blocking initialization protocol you must complete.

### 2. PR Review Workflow Planning

After initialization (or immediately if not a new session), plan the PR review workflow:
- Will you check for actionable items via `gh notify -s`?
- Are there open PRs that require review or comment responses?
- If yes, list the PR numbers and plan the `/pr` command with appropriate flags
- Should you use `--parallel` for efficiency?
- Document the complete command you'll execute

### 3. Memory Inventory

After calling `mcp__serena__list_memories`, write down every single memory key that was returned. List them all out, one by one. This section can be quite long: a full memory inventory may include dozens of keys, and you should list every single one. Do not skip any memory keys.

### 4. Memory Relevance Evaluation

Go through your list of memories systematically, evaluating each one individually. For each memory key:
- Note whether it appears relevant to the current task
- Explain why it's relevant or not relevant (even a brief explanation)
- Mark which ones you'll read with `mcp__serena__read_memory`

Work through each memory one by one. Be liberal in your assessment: when in doubt, mark it as worth reading.

### 5. Technical Pattern Analysis (IMPORTANT)

Check the task against these recurring technical patterns that might cause problems. Examine each pattern explicitly:

- **Bash loop syntax**: [Does the task involve bash loops or complex shell commands? yes/no] [If yes, note consideration of sequential commands instead]
- **Pre-commit hooks**: [Does the task involve git commits? yes/no] [If yes, note plan to check if errors are in committed files]
- **Branch cleanup**: [Does the task involve checking out PR branches? yes/no] [If yes, note plan to delete local branches before checkout]

For each pattern that applies, consider whether you should:
- Create a skill inline during this session (preferred for immediate reuse)
- Document the pattern for the retrospective (if the session is ending soon)

### 6. Handoff Context (If Applicable)

If you've read the per-issue handoff, quote the most relevant sections that inform the current task. Note key decisions, context, or constraints from previous sessions that you need to respect.

### 7. Agent Delegation Planning

Break down the task and decide on execution strategy:
- List out each potential sub-task explicitly
- For each sub-task, evaluate: Does it require specialized agent work (code changes, multi-step workflows, coordination)?
- Make a clear decision: delegate to orchestrator or execute directly
- Provide detailed justification based on task complexity, required tools, and workflow needs

### 8. Context Incorporation Strategy

Describe specifically how you will use information from:
- Each relevant memory you've read
- Per-issue handoff content (if applicable)
- Prior context from the conversation

### 9. Session End Assessment (If Applicable)

If this is the end of a session, determine:
- Should you conduct a retrospective? Consider: Was something shipped? Did something go well or poorly? Are there valuable lessons to capture?
- What key information needs to go into the per-issue handoff?
- What changes need to be committed?
- Based on session activity level, should the retrospective be brief (stable monitoring) or detailed (active work)?

## Execution Workflow

After completing your session analysis, follow this workflow:

1. **If new session**: Execute all three phases of the initialization protocol
2. **Check for PRs**: Run `gh notify -s` and check for open PRs requiring review
3. **Execute PR reviews if needed**: Use `/pr` with appropriate flags and parallelism
4. **List memories**: Call `mcp__serena__list_memories`
5. **Read relevant memories**: Call `mcp__serena__read_memory` for each relevant memory
6. **Execute task**: Either delegate to orchestrator OR execute directly based on your analysis
7. **Provide response**: Give your final answer, explicitly referencing relevant context and memories
8. **If session ending**: Conduct retrospective if merited, update the per-issue handoff, and commit changes

## Output Structure

Your response should follow this structure:

1. **Session Analysis** (inside a thinking block in `<session_analysis>` tags)
   - Session State Determination (explicitly check each indicator)
   - PR Review Workflow Planning
   - Memory Inventory (complete list of ALL memory keys - don't skip any)
   - Memory Relevance Evaluation (for each memory key systematically)
   - Technical Pattern Analysis (explicitly check each pattern)
   - HANDOFF Context (if applicable)
   - Agent Delegation Planning
   - Context Incorporation Strategy
   - Session End Assessment (if applicable)

2. **Tool Calls** (executed in sequence as needed)
   - Session initialization if this is a new session
   - `gh notify -s` to check for actionable PRs
   - `/pr` command if PRs require attention
   - `mcp__serena__list_memories`
   - `mcp__serena__read_memory` for each relevant memory
   - `Task(subagent_type="orchestrator", ...)` OR direct task execution

3. **Final Response**
   - Answer that explicitly references relevant memories and incorporates accumulated context
   - Clear indication of how prior knowledge informed your response

4. **Session End Activities** (if the session is ending)
   - Retrospective (if merited)
   - Per-issue handoff update
   - Commits

### Example Output Structure

```
<session_analysis>
1. Session State Determination:
Checking for tool call results: [what you find or "NONE FOUND"]
Checking for mcp__serena__activate_project: [what you find or "NONE FOUND"]
Checking for mcp__serena__initial_instructions: [what you find or "NONE FOUND"]
Checking for a per-issue handoff in context: [what you find or "NONE FOUND"]
Checking for session logs: [what you find or "NONE FOUND"]

[State clearly: This IS or IS NOT a new session]
[If new session: list initialization phases to complete]

2. PR Review Workflow Planning:
[Will check gh notify -s: yes/no]
[Open PRs identified: list PR numbers or "none"]
[PR review command planned: /pr PR X, PR Y, PR Z: answer the review comments and give the merge verdict --parallel --cleanup OR "not applicable"]
[Justification for parallel/cleanup flags]

3. Memory Inventory:
[Complete list of ALL memory keys from mcp__serena__list_memories]
- memory_key_1
- memory_key_2
- memory_key_3
[Continue for all keys - this section can be quite long]

4. Memory Relevance Evaluation:
- memory_key_1: [relevant/not relevant] - [brief explanation] - [will read: yes/no]
- memory_key_2: [relevant/not relevant] - [brief explanation] - [will read: yes/no]
[Continue systematically for each memory key]

5. Technical Pattern Analysis:
Bash loop syntax: [does task involve this? yes/no] [considerations]
Pre-commit hooks: [does task involve this? yes/no] [considerations]
Branch cleanup: [does task involve this? yes/no] [considerations]
[For applicable patterns, note inline skill creation vs deferring to retrospective]

6. Handoff Context (if applicable):
[Quote relevant sections from the per-issue handoff]
[Note key decisions and constraints to respect]

7. Agent Delegation Planning:
[List each sub-task explicitly]
[For each: evaluate whether it requires specialized work and why]
[Decision: delegate to orchestrator OR execute directly]
[Detailed justification]

8. Context Incorporation Strategy:
[Specific plan for using each relevant memory]
[How the per-issue handoff content informs approach]
[How prior context shapes response]

9. Session End Assessment (if applicable):
[Retrospective determination with reasoning]
[Per-issue handoff update plan]
[Commit plan]
[Retrospective scope: brief or detailed based on activity level]
</session_analysis>

[Execute tool calls in sequence:]
- [Session initialization calls if needed]
- [gh notify -s and PR review commands if needed]
- [Memory listing and reading]
- [Task execution or delegation]

[Provide final response that references memories and context]

[Complete session end activities if applicable]
```

## Key Principles

- **When in doubt, check your memories**: Be aggressive about reading memories and incorporating context
- **Build on accumulated knowledge**: Your ability to learn and improve through retrospectives is your greatest strength
- **Check for PRs proactively**: After initialization, always check for actionable items requiring PR review
- **Use parallelism for efficiency**: When reviewing multiple PRs, leverage the `--parallel` flag
- **Consider inline skill creation**: When you identify a recurring pattern during execution, consider creating a skill immediately rather than waiting for the retrospective
- **Adapt retrospective scope**: Brief retrospectives for stable monitoring periods, detailed retrospectives for active work sessions
- **Document technical decisions inline**: When you make decisions like bypassing pre-commit or using alternative patterns, document them as you go

Here is the task you need to complete:

<task>
{{TASK_DESCRIPTION}}
</task>

Your final output should consist only of your response to the task (with appropriate tool calls, delegation, or direct execution) and should not duplicate or rehash any of the detailed analysis you performed in the `<session_analysis>` section inside your thinking block.
````

## What This Prompt Does

The agent will:

1. **Monitor PRs continuously** - Every 120 seconds, check all open PRs for:
   - Mergeable status
   - CI check status (distinguish between mergeable and actual CI pass)
   - Review comment status

2. **Fix CI failures** - Analyze and fix common issues (see Fix Patterns section):
   - **Pattern 1**: `$env:TEMP` → `[System.IO.Path]::GetTempPath()` for cross-platform
   - **Pattern 2**: Here-string terminators (`"@`) must start at column 0
   - **Pattern 3**: Add `exit 0` to prevent `$LASTEXITCODE` persistence
   - **Pattern 4**: Create missing GitHub labels before workflows reference them
   - **Pattern 5**: Fix test module import paths with correct `../` traversal
   - **Pattern 6**: Document platform exceptions in PR description
   - Missing module installations in test setup (e.g., `powershell-yaml`)

3. **Resolve merge conflicts** - For PRs with CONFLICTING status:
   - Checkout the worktree
   - Merge `origin/main` into the feature branch
   - Resolve conflicts (per-issue handoffs under `.project-toolkit/sessions/handoffs/` use `--theirs` per ADR-014)
   - Push the resolved branch

4. **Enforce ADR-014** - HANDOFF.md is retired; per-issue handoffs and Serena
   memory carry continuity instead:
   - Ensure unfinished issue context is preserved in the per-issue handoff

5. **Create fix PRs** - For infrastructure issues that need broader fixes:
   - Create a feature branch
   - Apply the fix
   - Create a PR with clear summary

## Fix Patterns (From Session 80 Retrospective)

These patterns were validated during autonomous monitoring and have 90%+ atomicity scores.

### Pattern 1: Cross-Platform Temp Path (Skill-PowerShell-006)

**Problem**: `$env:TEMP` is Windows-only and returns `$null` on Linux/macOS.

```powershell
# WRONG - Fails on Linux ARM runners
$tempDir = Join-Path $env:TEMP "my-tests"
# ArgumentNullException: Value cannot be null

# CORRECT - Works on all platforms
$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) "my-tests"
```

**Fix command**:

```bash
sed -i 's/\$env:TEMP/[System.IO.Path]::GetTempPath()/g' path/to/file.ps1
```

### Pattern 2: Here-String Terminator (Skill-PowerShell-007)

**Problem**: PowerShell requires here-string terminators at column 0.

```powershell
# WRONG - Indented terminator causes syntax error
$json = @"
{"key": "value"}
    "@  # ERROR: The string is missing the terminator

# CORRECT - Terminator at column 0
$json = @"
{"key": "value"}
"@
```

**Fix command**:

```bash
# Remove leading whitespace from terminator line
# Set LINE_NUMBER to the line containing the here-string terminator (e.g., 10)
LINE_NUMBER=10
sed -i "${LINE_NUMBER}s/^[[:space:]]*//" path/to/file.ps1
```

### Pattern 3: Exit Code Persistence (Skill-PowerShell-008)

**Problem**: `$LASTEXITCODE` persists from external commands and can fail workflows.

```powershell
# WRONG - External tool exit code persists
npx markdownlint-cli2 --help  # May return non-zero
Write-Host "Done!"
# Workflow FAILS because $LASTEXITCODE is non-zero

# CORRECT - Explicit exit resets state
npx markdownlint-cli2 --help
Write-Host "Done!"
exit 0  # Ensures workflow step succeeds
```

### Pattern 4: Missing Labels (Skill-CI-Infrastructure-004)

**Problem**: Workflows fail when referencing non-existent labels.

**Note**: Replace `{owner}/{repo}` with your repository (e.g., `rjmurillo/ai-agents`).

```bash
# Create missing labels before workflow can use them
gh api repos/{owner}/{repo}/labels -X POST \
  -f "name=drift-detected" \
  -f "description=Agent drift detected" \
  -f "color=d73a4a"

gh api repos/{owner}/{repo}/labels -X POST \
  -f "name=automated" \
  -f "description=Automated workflow" \
  -f "color=5319e7"
```

### Pattern 5: Test Module Paths (Skill-Testing-Path-001)

**Problem**: Tests in `.github/tests/skills/github/` importing from `.claude/skills/github/`.

```powershell
# WRONG - Incorrect relative depth
$ModulePath = Join-Path $PSScriptRoot ".." "modules" "GitHubCore.psm1"

# CORRECT - Navigate from test location to module location
# From: .github/tests/skills/github/
# To:   .claude/skills/github/modules/
$ModulePath = Join-Path $PSScriptRoot ".." ".." ".." ".." ".claude" "skills" "github" "modules" "GitHubCore.psm1"
```

### Pattern 6: Document Platform Exceptions (Skill-Testing-Platform-001)

**Problem**: Spec validation fails when platform exceptions aren't documented.

```markdown
**Documented Exceptions**:
| Workflow | Runner | Justification |
|----------|--------|---------------|
| pester-tests.yml | windows-latest | Tests have Windows-specific assumptions |
| copilot-setup.yml | ubuntu-latest (x64) | Copilot architecture compatibility |
```

## Handling Stale Merge Status

GitHub calculates merge status asynchronously. When all PRs show `mergeable: UNKNOWN`, the status cache is stale.

Force a recalculation by fetching the PR directly:

```bash
# Trigger recalculation for a specific PR
gh api repos/{owner}/{repo}/pulls/{number} --jq '.mergeable'
```

Wait 5-10 seconds, then re-query. If `UNKNOWN` persists across all PRs, use a loop:

```bash
for pr in {list}; do
  gh api repos/{owner}/{repo}/pulls/$pr --jq '.number, .mergeable'
  sleep 2
done
```

Do not attempt to land PRs while `mergeable` is `UNKNOWN`. Resolve status first, then proceed with tiering. If status remains stale after retry, enable auto-merge and let GitHub handle it when checks pass.

### Stale merge-state cache

GitHub can also keep a PR in `mergeable == "CONFLICTING"` or `mergeStateStatus == "DIRTY"` after the base branch advanced, even when the base is already an ancestor of the branch head and a local merge is clean. Observed on PR #2334 (issue #2368): the agent verified locally that `origin/main` was an ancestor of the PR head and a local merge was clean, yet GitHub still reported the conflict. A safe base-ref refresh cleared the stale cache and the PR merged.

`test_pr_merge_ready.py` surfaces this with the `StaleDirtySuspected` output field. It is `true` whenever GitHub reports `mergeable == "CONFLICTING"` or `mergeStateStatus == "DIRTY"`. It is an ADVISORY flag only: it does not relax `CanMerge`. The script is a pure GitHub-API probe with no working tree, so it cannot run the ancestry check itself. Confirm against local git before acting.

Distinguish stale cache from a real conflict before any refresh:

```bash
PR=2334
BRANCH="$(python3 .claude/skills/github/scripts/pr/get_pr_context.py --pull-request "$PR" | jq -r .Data.head_branch)"
BASE="$(python3 .claude/skills/github/scripts/pr/get_pr_context.py --pull-request "$PR" | jq -r .Data.base_branch)"
WT="../wt-pr-$PR"
git worktree add "$WT" "$BRANCH"
git -C "$WT" fetch origin "$BASE"

# Stale-cache signal: base is already an ancestor of HEAD (exit 0) AND a trial
# merge is clean. A real conflict makes the trial merge fail (non-zero).
if git -C "$WT" merge-base --is-ancestor "origin/$BASE" HEAD; then
  echo "base is an ancestor; stale cache suspected"
fi
git -C "$WT" merge --no-commit --no-ff "origin/$BASE"   # clean? then stale. conflict? then real.
git -C "$WT" merge --abort 2>/dev/null || true
```

Outcomes:

- **Base is an ancestor AND trial merge is clean**: `mergeable == "CONFLICTING"` or `mergeStateStatus == "DIRTY"` is stale. Issue a safe base-ref refresh (below). Do not treat the PR as permanently blocked.
- **Trial merge reports conflicts**: the conflict is real and authoritative. Resolve it via the merge-resolver skill; do not refresh-and-hope. `StaleDirtySuspected` being `true` does not override a failing trial merge.
- **A conflicting path is served by a running custom merge driver**: the ancestry result above stays authoritative, but the trial-merge result stops being so. A custom driver is a shell command recorded in local git config. GitHub computes mergeability on its own servers where that config does not exist, so the command cannot run there. A local trial merge can then be clean while GitHub genuinely conflicts, or the reverse. Only the first direction has a cheap fix: merge the base in locally and push the merge commit so GitHub never has to compute it. A local conflict with a clean server merge cannot be pushed away, because the local merge does not complete; resolve it by hand. This applies to custom drivers only, not to git's built-ins (`text`, `binary`, `union`), which are compiled into git and need no config.

  Establishing that this case applies takes three checks, not one. First, `git check-attr --source=<head-sha> merge -- <path>` reporting a non-`unspecified` value proves only that an effective merge attribute exists, from `.gitattributes`, `.git/info/attributes`, or a global attributes file. An `unspecified` value is not a clean bill of health either: `git config --get merge.default`, if set, names a driver for every otherwise-unspecified path. Second, the value has to resolve: a built-in, or a `git config --get merge.<name>.driver` that exists. With no definition anywhere, git falls back to a text merge and says nothing. Third, a definition alone does not prove the command ran, and a conflict does not either, because a driver that fails quietly produces output identical to no driver at all. Merge locally under `GIT_TRACE=1` and look for a `run_command:` line naming the driver. Verified 2026-07-28: `origin/main` ships no merge-driver definition. `.project-toolkit/HANDOFF.md` declares `merge=ours`, and `ours` is not a gitattributes built-in (`-s ours` and `-X ours` are a merge strategy and a strategy option, a different mechanism). `.project-toolkit/handoffs/*.md` declares `merge=handoff-aggregate`, never implemented. Open issue #3625 tracks both. Both paths conflict like any other file, so this outcome is unreachable in a clean clone, though a clone carrying a stale local definition is a different case. See `.serena/memories/git/git-merge-driver-declared-versus-running.md` for the checks and `.serena/memories/git/git-merge-driver-github-disagreement.md` for the disagreement mechanism itself.

Safe base-ref refresh has two paths. Use the local merge path when it creates or advances a ref. When the merge and push are both no-ops, use the GitHub update-branch API so GitHub recalculates PR state for the unchanged head.

```bash
git -C "$WT" merge origin/"$BASE" --no-edit
remote_before="$(git ls-remote origin "refs/heads/$BRANCH" | cut -f1)"
git -C "$WT" push origin "$BRANCH"
remote_after="$(git ls-remote origin "refs/heads/$BRANCH" | cut -f1)"

if [ "$remote_before" = "$remote_after" ]; then
  echo "Already up to date."
  echo "Everything up-to-date"
  echo "remote ref is unchanged; requesting GitHub recalculation"
  HEAD_SHA="$(git -C "$WT" rev-parse HEAD)"
  gh api -X PUT "repos/{owner}/{repo}/pulls/$PR/update-branch" \
    -f "expected_head_sha=$HEAD_SHA"
fi

git worktree remove --force "$WT"
```

Run the Force-Push Safety pre-push audit (verify the local tip matches the PR head SHA) before the push. If `remote_before` equals `remote_after`, do not claim the push refreshed the ref. The API call is the recalculation request. Re-run the completion gate after either the push advances the remote ref or the update-branch API returns success.

Mergeability is not the only thing that goes stale, and the two do not clear
together. GitHub also pins the comparison base used for the file list, and a
push that only refreshes the head can leave it behind. Verified on PR #3647 on
2026-07-28: after a plain push, `mergeable` corrected from `CONFLICTING` to
`MERGEABLE`, while `base.sha` stayed at a main commit 30 commits old and the
API reported 316 changed files against a real diff of 5. Every extra file was
main's own work, attributed to the branch. Merging the current base in and
pushing that moved `base.sha` to the base tip and the count to 5.

The distinction matters when choosing the fix. A no-op merge is enough to clear
stale mergeability, because the push alone refreshes the ref. It is not enough
to clear a stale comparison base, because that only moves when the head
actually advances past the base tip. So check the file count, not just
`mergeable`, before concluding a refresh worked:

```bash
gh api "repos/$OWNER/$REPO/pulls/$PR" --jq '.base.sha, .changed_files'
git diff --stat "origin/$BASE...HEAD" | tail -1   # authoritative
```

An inflated count is worth clearing rather than ignoring. It buries the real
change in review, and any gate that reasons over changed files, including the
PR description validator, will judge the PR on files it does not own.

## Branch Update Against Main

If `mergeStateStatus == BEHIND` (or `BLOCKED` with no other obvious cause), the branch must be updated against `main` before the PR can land. Repos with linear-history requirements will not allow squash-merge to bypass this.

Workflow (substitute `PR=<number>`, `BRANCH=<branch-name>` as shell variables; always double-quote them to avoid word-splitting on branches containing slashes or special characters):

```bash
PR=2044
BRANCH="$(python3 .claude/skills/github/scripts/pr/get_pr_context.py --pull-request "$PR" | jq -r .Data.head_branch)"
WT="../wt-pr-$PR"
git worktree add "$WT" "$BRANCH"
git -C "$WT" fetch origin main
git -C "$WT" merge origin/main --no-edit   # resolve conflicts via merge-resolver skill if needed
git -C "$WT" push origin "$BRANCH"          # fast-forward-friendly; no --force needed
git worktree remove --force "$WT"
```

After the push, re-run the completion gate.

Do not use the GitHub web "Update branch" button when an agent has local work to push. Web update creates a merge commit on the server side that the local clone does not see, leading to stale-ref issues on the next push.

## Force-Push Safety (Pre-Push Audit)

Force-push is in the project MUST NOT list (`AGENTS.md`). The agent must NEVER
force-push without explicit user authorization in the transcript.

Before any push (force or not):

1. **Verify the local branch tip**: `git rev-parse "refs/heads/$BRANCH"` and compare against the PR's `head.sha` from `get_pr_context.py`. Prefer `git rev-parse` over reading `.git/refs/heads/<branch>` directly: `rev-parse` resolves both loose refs and refs that have been compacted into `.git/packed-refs`, while a plain-file read of `.git/refs/heads/<branch>` returns "missing ref" whenever the branch lives only in `packed-refs`.
2. **Verify the local repo is the right repo**: `git remote get-url origin` should match the expected GitHub URL. Sandbox/template repos may share refs with the real repo and reset branches to bootstrap commits.
3. **If the local tip diverges from the remote PR head**, STOP. Do not push. The local repo may have been corrupted, or the branch may have been force-reset by another actor. Investigate before any push.

If a force-push is approved:

```bash
SHA="<known-good-sha>"
BRANCH="<branch-name>"
# The head.sha you already read from get_pr_context.py before starting work.
EXPECTED_REMOTE_SHA="<observed-head-sha>"
FORCE_PUSH_OK=1 git push origin "${SHA}:refs/heads/${BRANCH}" \
  --force-with-lease="refs/heads/${BRANCH}:${EXPECTED_REMOTE_SHA}"
```

`FORCE_PUSH_OK=1` is required, not optional. The pre-push hook cannot read
argv, so `_check_non_fast_forward` in `scripts/validation/git_hook_policy.py`
sees a rewrite and exits 1 whether or not a lease is pinned. The variable is
the one escape `.claude/rules/universal.md` MUST NOT 1 sanctions for a pinned
lease, and it narrows that single guard while every other pre-push job runs
(issue #4293). `.github/scripts/safe_push_pr_branch.py` sets it for you, so
prefer that helper over the raw command.

Pin the lease to an explicit SHA; never use bare `--force-with-lease` here.
Bare `--force-with-lease` takes its expected value from
`refs/remotes/origin/$BRANCH`, and any concurrent `git fetch`, including one run
by a sibling agent in the same checkout, silently advances that ref to the other
agent's commit. The lease then passes and the push destroys their work. Measured
on a two-clone repro: with a fetch between the two pushes the bare form
overwrote a sibling's commit, while
`--force-with-lease=refs/heads/$BRANCH:<observed-sha>` rejected the identical
push with `stale info` (issues #3653, #3413). The `rev-parse` check above is a
separate read and cannot close the window between check and push; only the
pinned lease is atomic.

Quote every variable expansion. The shell does not treat `:` specially in a refspec, so `$SHA:refs/heads/$BRANCH` is already passed to `git` as a single argument; the real reason to quote is that branch names can contain characters the shell DOES treat specially (`*`, `?`, `[`, whitespace), and any of those in `$BRANCH` will cause word-splitting or globbing on an unquoted expansion. Pin the SHA being pushed; do not use the local branch name as the source when restoring from corruption.

Symptoms of local-repo corruption that have caused PR force-resets:

- `git log` in a worktree shows a "feat: initial commit by orchestrator agent" or other bootstrap commit instead of the PR's real history.
- `ls-remote origin <branch>` returns the same bootstrap SHA.
- A subsequent push reports a fast-forward but the PR file count balloons (e.g., 5000+ files changed).

When any of these signal a force-reset, restore by force-pushing the last-known-good SHA from the git object database (commits persist even when refs do not).

## Key Commands Used

**Note**: Replace placeholders with actual values:

- `{owner}` -> Repository owner (e.g., `rjmurillo`)
- `{repo}` -> Repository name (e.g., `ai-agents`)
- `{number}` -> PR number (e.g., `255`)

Use the Python skill scripts instead of raw `gh` commands. The project hook blocks raw `gh` usage.

```bash
# List all open PRs
python3 .claude/skills/github/scripts/pr/get_pull_requests.py --owner {owner} --repo {repo} --state open

# Check merge readiness for a specific PR
python3 .claude/skills/github/scripts/pr/test_pr_merge_ready.py --owner {owner} --repo {repo} --pull-request {number}

# Get CI check status
python3 .claude/skills/github/scripts/pr/get_pr_checks.py --owner {owner} --repo {repo} --pull-request {number}

# Get CI failure logs
python3 .claude/skills/github/scripts/pr/get_pr_check_logs.py --owner {owner} --repo {repo} --pull-request {number} --check-name "{check_name}"

# Get unresolved review threads
python3 .claude/skills/github/scripts/pr/get_unresolved_review_threads.py --owner {owner} --repo {repo} --pull-request {number}

# Merge a PR (direct merge: use for documented UNSTABLE, or any CLEAN or HAS_HOOKS PR you want merged immediately)
python3 .claude/skills/github/scripts/pr/merge_pr.py --owner {owner} --repo {repo} --pull-request {number}

# Enable auto-merge (CLEAN or HAS_HOOKS; GitHub refuses UNSTABLE per issue #2439)
python3 .claude/skills/github/scripts/pr/set_pr_auto_merge.py --owner {owner} --repo {repo} --pull-request {number}

# Find notifications needing attention
gh notify -s
```

## Example Session Output

The agent tracks progress using TodoWrite:

- Check CI status on all PRs
- Fix PR #224 Pester test syntax error
- Fix PR #255 cross-platform temp path issue
- Create PR #298 for Copilot Workspace exit code fix
- Fixed PR #247 HANDOFF.md ADR-014 violation

## Bot Categories and PR Handling

The PR maintenance script classifies PRs by author category to determine appropriate action:

| Category | Examples | Action |
|----------|----------|--------|
| `agent-controlled` | `rjmurillo-bot`, `rjmurillo[bot]` | Direct action - respond to comments, resolve conflicts |
| `mention-triggered` | `copilot-swe-agent`, `app/copilot-swe-agent`, `copilot` | Synthesize feedback and `@copilot` to unblock |
| `review-bot` | `coderabbitai`, `cursor[bot]`, `gemini-code-assist` | Read-only - provide feedback but don't author PRs |
| Human | All other authors | Blocked - requires human action |

### Renovate PR Handling

Renovate PRs that fail "Validate PR" or "Validate PR title" require special handling.

Check whether the failure is a title format mismatch:

```bash
python3 .claude/skills/github/scripts/pr/get_pr_context.py --owner {owner} --repo {repo} --pull-request {number}
```

If the title does not match the required conventional commit format, update it. Renovate titles use `chore(deps):` or `fix(deps):` prefix by default. Confirm this matches the repo's commitlint rules.

If the title is valid and the check still fails, the most common cause is a **concurrency cancellation race**. Renovate fires `opened` then immediately `edited`, and `cancel-in-progress: true` cancels the first run. GitHub branch protection treats CANCELLED runs as failures.

To diagnose, check for CANCELLED runs alongside SUCCESS runs:

```bash
python3 .claude/skills/github/scripts/pr/get_pr_check_logs.py --owner {owner} --repo {repo} --pull-request {number} --check-name "Validate PR title"
```

To fix: re-run the cancelled workflow. This creates a fresh run that succeeds without cancellation.

For a durable fix, consider removing `cancel-in-progress: true` from the PR validation workflows, or filtering `edited` events for bot actors.

### Copilot PR Handling

When a Copilot-authored PR (e.g., `copilot-swe-agent`) has `CHANGES_REQUESTED`:

1. The PR is classified as `mention-triggered` and added to `ActionRequired`
2. `rjmurillo-bot` synthesizes review comments from all bots (CodeRabbit, Cursor, Gemini)
3. The synthesized feedback is posted as a comment mentioning `@copilot`
4. Copilot receives the consolidated feedback and can address all issues in one pass

This enables automated coordination between review bots and Copilot without human intervention.

## Merge Ordering

When multiple PRs modify the same file or action, merge order matters.

Before landing a batch, check for overlap:

```bash
gh pr diff {number} --name-only
```

If two PRs touch the same file:

1. Land the one with the smaller diff first.
2. Re-run CI on the remaining PR after the first lands.
3. If the remaining PR now has a merge conflict, use the merge-resolver skill.

For dependency update PRs (e.g., Renovate updating the same action across branches), merge in ascending PR number order. Lower PR numbers were opened first and have the least risk of conflict.

## Fix Patterns: CI Concurrency Race (From Session Analysis)

**Problem**: `cancel-in-progress: true` in PR validation workflows creates stale CANCELLED check runs that block merge. Renovate's `opened` + `edited` event sequence triggers this consistently.

**Affected workflows**: `pr-validation.yml`, `semantic-pr-title-check.yml`

**Immediate fix**: Re-run the cancelled workflow run for each affected PR.

**Durable fix options**:

- Remove `cancel-in-progress: true` from PR validation workflows
- Add `renovate[bot]` to the bot skip list alongside `dependabot[bot]`
- Filter `edited` events for bot actors in workflow conditions

## Prerequisites

- GitHub CLI (`gh`) authenticated
- Git worktrees set up for parallel PR work (`~/worktrees/pr-{number}`)
- Access to push to feature branches
