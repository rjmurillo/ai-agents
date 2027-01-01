---
id: ADR-035
status: accepted
date: 2026-12-31
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: true
---

# ADR-035: Exit Code Standardization

<!-- # taste-lint: ignore file-size (long-form ADR; the 500-line code-cohesion limit does not apply to prose ADRs, cf. ADR-013 at 597, ADR-022 at 604, ADR-037 at 593, all accepted over the limit) -->

**Status**: Accepted
**Date**: 2025-12-30
**Deciders**: User, Architect Agent, ADR Review Protocol
**Context**: Issue #536 - Standardize exit codes across PowerShell scripts
**Amended**: 2026-12-31 (see [Amendment 2026-12-31](#amendment-2026-12-31))

---

> **Scope today.** This record began as a PowerShell standard. ADR-042 moved the repository to Python, and the code table now governs every first-party Python script. The Context, Considered Options, Migration Plan, and Current State Analysis sections are history. The Decision Outcome and Claude Code Hook Exit Codes sections are current.

## Context and Problem Statement

PowerShell scripts across the repository use inconsistent exit codes. Analysis of 50+ scripts reveals:

1. **Inconsistent semantics**: `exit 1` means "validation failed" in one script, "merged" in another
2. **Undocumented codes**: Scripts use exit codes 0-7 without documentation
3. **Cross-language contract risk**: Bash callers interpret exit codes; inconsistency causes bugs
4. **Test confusion**: Test assertions check exit codes but meanings vary by script

**Key Question**: What exit code standard should all PowerShell scripts follow?

---

## Decision Drivers

1. **Cross-Platform Contract**: PowerShell scripts called from bash/GitHub Actions must have predictable exit semantics
2. **Testability**: Pester tests need clear expectations for exit code assertions
3. **Debugging**: Operators need to interpret exit codes without reading source
4. **Consistency**: ADR-005 standardized language; this standardizes exit semantics
5. **Industry Practice**: Exit code conventions from POSIX, sysexits.h, PowerShell best practices

---

## Considered Options

### Option 1: POSIX-Style Standard (CHOSEN)

Standard exit code ranges with documented semantics:

| Code | Meaning | Examples |
|------|---------|----------|
| 0 | Success | Operation completed, idempotent skip |
| 1 | General error / Validation failure | Logic error, assertion failed |
| 2 | Usage/configuration error | Missing required param, invalid argument, not in git repo |
| 3 | External service error | GitHub API failure, network error |
| 4 | Authentication/authorization error | Token expired, permission denied |
| 5-99 | Reserved for future standard use | |
| 100+ | Script-specific errors | Must be documented in script header |

**Pros**:

- Exit 0 for success and exit 2 for a usage error match shell convention (familiar to operators)
- Clear separation: 1=logic, 2=config, 3=external, 4=auth
- Reserved range prevents collision
- Extensible via 100+ range

**Cons**:

- Requires updating existing scripts (migration effort)
- More granular than some scripts need

### Option 2: Binary Success/Failure

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | Any failure |

**Pros**:

- Simple
- Already common in some scripts

**Cons**:

- No diagnostic value (caller cannot distinguish failure types)
- Debugging requires log inspection
- Cannot implement conditional retry logic

### Option 3: HTTP-Style Codes

| Code | Meaning |
|------|---------|
| 0 | Success (200-299 equivalent) |
| 4 | Client error (400-499 equivalent) |
| 5 | Server error (500-599 equivalent) |

**Pros**:

- Familiar to web developers

**Cons**:

- Awkward mapping (exit codes are not HTTP codes)
- Loses granularity (many error types map to 4 or 5)
- Not conventional for CLI tools

### Option 4: No Standard (Status Quo)

**Pros**:

- No migration effort

**Cons**:

- Continued inconsistency
- Cross-language bugs persist
- Test reliability issues continue
- Debugging remains difficult

---

## Decision Outcome

**Chosen option: Option 1 - POSIX-Style Standard**

### Exit Code Reference

| Code | Category | Semantic Meaning | When to Use |
|------|----------|------------------|-------------|
| 0 | Success | Operation completed successfully | All success paths, including idempotent no-ops |
| 1 | Logic Error | General failure, validation failed | Business logic failures, assertion violations |
| 2 | Config Error | Usage, configuration, or environment error | Missing params, invalid args, missing dependencies |
| 3 | External Error | External service or API error | GitHub API failures, network errors, timeouts, rate limits, remote object not found |
| 4 | Auth Error | Authentication or authorization failure | Token expired, permission denied |
| 5-99 | Reserved | Future standard use | Do not use in a new script. The codes in [Existing codes in the reserved range](#existing-codes-in-the-reserved-range) stay |
| 100+ | Script-Specific | Custom error codes | Document in script header comment |

### Existing codes in the reserved range

These scripts exit with a reserved code. Some have callers that branch on it, such as `scripts/ci/taste_count_ratchet.py` on 10 and `ship/scripts/_ship_pipeline.py` on 7. They keep their codes. No other script may add one. A new script that needs a "found something" signal uses exit 1, or a documented code of 100 or more.

| Code | Meaning | Scripts (under `src/claude/skills/` unless the path starts with `evals/`, 2026-12-31) |
|------|---------|---------|
| 7 | `--wait` reached its time limit, or the check list was incomplete | `github/scripts/pr/get_pr_checks.py` |
| 10 | The scan ran and found violations, or a required section is missing | `review/scripts/taste_lints.py`, `review/scripts/scan_principles.py`, `test/scripts/check_style.py`, `test/scripts/doc_accuracy.py`, `security-scan/scripts/scan_vulnerabilities.py`, `cva-analysis/scripts/validate-cva-matrix.py`, `chaos-experiment/scripts/validate_experiment.py`, `pre-mortem/scripts/pre-mortem.py`, `threat-modeling/scripts/validate_threat_model.py`, `code-qualities-assessment/scripts/assess.py` |
| 11 | A file is below an absolute quality threshold | `code-qualities-assessment/scripts/assess.py` |
| 64 | Bad call (the sysexits usage code) | `evals/workflow_value/wv_relay_launcher.py`, `evals/workflow_value/wv_isolation_probe_script.py`, `evals/workflow_value/forge/supervise.py` |
| 70 | The wrapper cannot start its service, so it runs nothing | `evals/workflow_value/wv_relay_launcher.py`, `evals/workflow_value/forge/supervise.py` |

`wv_relay_launcher.py` and `forge/supervise.py` wrap another command and pass its exit code through, so their own codes stay outside 0 to 4. `wv_isolation_probe_script.py` wraps nothing. It exits 0 when it ran, or 64 for a bad call.

### When to Use Script-Specific Codes (100+)

**Use standard codes (0-4) when:**

- The error maps cleanly to an existing category
- CI/CD pipelines need to implement conditional logic (retry on 3, fail fast on 2)
- The script is called by multiple consumers who need consistent semantics
- The failure mode is common across many scripts (validation, auth, API errors)

**Use script-specific codes (100+) when:**

- The script has domain-specific states that consumers need to distinguish
- Multiple distinct success or failure modes exist that callers act on differently
- The standard categories (0-4) lose important diagnostic information
- The script serves as a specialized tool where callers need granular control flow

**Examples of script-specific codes:**

```text
# test_pr_merged.py - the merge state is data, so a successful query exits 0
0   - Query succeeded; read the JSON "merged" field
2   - Invalid arguments
3   - GitHub API error, or no such PR
4   - Auth error
100 - PR is merged, only with --exit-100-on-merged
```

The 100 code is opt-in because a caller that treats every non-zero exit as a failure read "merged" as an error (issue #2308). Report a state as data on stdout first. Add a 100+ code only when a shell caller must branch on it.

**Decision Framework:**

| Question | If Yes | If No |
|----------|--------|-------|
| Does the caller need to distinguish multiple non-error states? | Report the state as data at exit 0; add 100+ only if a shell caller must branch | Use 0 |
| Does the caller retry based on the exit code? | Use standard (0-4) | Consider 100+ |
| Is this a reusable utility called by many scripts? | Prefer standard (0-4) | 100+ acceptable |
| Would 0 vs 1 lose important caller context? | Use 100+ | Use standard |

### Documentation Requirement

All scripts MUST include exit code documentation in the script header:

```python
"""Brief description.

Exit codes follow ADR-035:
    0 - Success
    1 - Validation failed (name the condition)
    2 - Usage or configuration error
    3 - External service error
    4 - Authentication or authorization error
"""
```

### Deviation from Original Proposal (Issue #536)

Issue #536 proposed a simpler 0-5 exit code range. This ADR adopts a POSIX-aligned approach instead:

| Issue #536 Proposal | This ADR | Rationale for Change |
|---------------------|----------|----------------------|
| 1 (invalid params) | 2 (config error) | Align with shell and `argparse` convention (exit 2 = usage error) |
| 2 (auth failure) | 4 (auth error) | Reserve 2 for config; give auth its own code. The value 4 is local to this repository and matches no sysexits value |
| 3 (API error) | 3 (external error) | No change (aligned) |
| 4 (not found) | 3 (external error) | Consolidate into external service category |
| 5 (permission denied) | 4 (auth error) | Consolidate into authentication/authorization category |
| N/A | 1 (logic error) | Add general error category for validation failures |
| N/A | 5-99 (reserved) | Future-proof the standard |
| N/A | 100+ (script-specific) | Allow documented custom codes |

**Rationale for alignment**: Only 0 (success) and 2 (usage error) follow an outside convention. Codes 3 and 4 are repository choices. Consistent use across scripts reduces operator cognitive load and enables intelligent retry logic in CI workflows. The reserved range (5-99) future-proofs the standard without risking collision with script-specific codes.

### Rationale

1. **Convention**: Exit 0 means success and exit 2 means a usage error in shells and in Python `argparse`
2. **Diagnostic Value**: Operators can triage without logs (2=fix config, 3=check GitHub, 4=renew token)
3. **Retry Logic**: CI can implement intelligent retry (retry on 3, fail fast on 2)
4. **Test Clarity**: Tests assert specific codes, improving test documentation

### Enforcement

1. **This ADR**: Canonical reference
2. **Code Review**: Verify exit code documentation and compliance
3. **Validation**: `scripts/validation/check_skill_contract_tests.py` requires at least one test to name each skill whose `SKILL.md` documents an exit code, except the skills in its baseline file
4. **pytest**: `tests/test_skill_exit_code_audit.py` checks the literal exit codes that skill scripts pass to their error helpers

No gate checks every `sys.exit` call for a reserved code. Reviewers own that check.

---

## Migration Plan

Implementation will be tracked via GitHub epic with 3 sub-tasks (see PR comment for issue creation request).

### Phase 1: Document Current State (Low Risk)

**GitHub Issue**: TBD (epic sub-task 1)

1. Add exit code documentation to existing scripts without changing behavior
2. Update scripts that already comply to reference this ADR

**Scope**: All scripts in `.claude/skills/`, `.github/scripts/`, `scripts/`

### Phase 2: Fix Inconsistencies (Medium Risk)

**GitHub Issue**: TBD (epic sub-task 2)

Priority fixes for semantic confusion:

| Script | Current | Issue | Fix |
|--------|---------|-------|-----|
| `Test-PRMerged.ps1` | exit 1 = merged | Success case exits with error code | Change to exit 0 with output property |
| Scripts using exit 1 for API errors | exit 1 | Should be exit 3 | Update to exit 3 |

**Testing**: Pester tests MUST be updated before changing exit codes to verify no regressions.

### Phase 3: Update Callers (Medium Risk)

**GitHub Issue**: TBD (epic sub-task 3)

Update bash/workflow callers to handle new exit codes appropriately.

**Scope**: GitHub Actions workflows in `.github/workflows/` that invoke PowerShell scripts.

---

## Current State Analysis

### Exit Code Usage Before Standardization

| Exit Code | Count | Current Usage |
|-----------|-------|---------------|
| 0 | 30+ | Success (consistent) |
| 1 | 15+ | Mixed: validation, API error, generic failure |
| 2 | 12+ | Config/dependency error (mostly consistent) |
| 3 | 8+ | API error (consistent in newer scripts) |
| 7 | 1 | Timeout (Get-PRChecks.ps1) |

### Notable Inconsistencies

1. **`Test-PRMerged.ps1`**: Uses `exit 1` for "PR is merged" which is a successful state determination
2. **`collect-metrics.ps1`**: Uses `exit 1` for both path-not-found and not-a-git-repo (should be exit 2)
3. **Timeout handling**: Only one script uses exit 7; others use exit 1 or exit 3

---

## Consequences

### Positive

1. **Predictable Cross-Language Behavior**: Bash callers can reliably interpret exit codes
2. **Improved Debugging**: Exit code alone provides diagnostic category
3. **Better Test Coverage**: Pester tests can assert semantic correctness
4. **Consistent Documentation**: All scripts document their exit codes
5. **Retry Intelligence**: CI can implement category-based retry logic

### Negative

1. **Migration Effort**: Existing scripts need updates (30+ files)
   - **Mitigation**: Phase over multiple PRs; prioritize high-impact scripts
2. **Breaking Changes**: Callers expecting specific codes may break
   - **Mitigation**: Phase 3 updates callers; document in PR

### Neutral

1. **Learning Curve**: Developers must learn standard
   - This ADR serves as reference

---

## Implementation Notes

The PowerShell helper and Pester samples that stood here are gone with the PowerShell scripts (ADR-042). `tests/AGENTS.md` owns the current test conventions.

---

## Claude Code Hook Exit Codes

Claude Code hooks have predefined exit code semantics defined by Claude Code itself. Hook scripts under `.claude/hooks/**/*.py` (Python per ADR-042) are exempt from this ADR's POSIX exit-code table because Claude interprets these codes specially. They are NOT exempt from the blocking discipline below. A hook that blocks the wrong thing is worse than a script that returns the wrong number: it can wedge the agent loop (issue #3247).

### Hook Exit Code Reference

Source: [Claude Code hooks reference](https://code.claude.com/docs/en/hooks), read 2026-12-31. Exit code semantics vary by hook event.

**Exit 2 blocks on:** PreToolUse, UserPromptSubmit, UserPromptExpansion, PreSkillShellCommand, Stop, SubagentStop, TeammateIdle, TaskCreated, TaskCompleted, ConfigChange (except `policy_settings`), PostToolBatch, PreCompact, PreModelSwitch, Elicitation, ElicitationResult. WorktreeCreate fails on any non-zero exit. WorktreeRemove fails on any non-zero exit if the directory still exists.

**Exit 2 does not block on:** PermissionRequest, PostToolUse, PostToolUseFailure, PermissionDenied, Notification, SubagentStart, SessionStart, SessionEnd, Setup, InstructionsLoaded, CwdChanged, DirectoryAdded, FileChanged, PostCompact, PostModelSwitch, StopFailure, Interrupt, MessageDisplay. To deny a PermissionRequest, print its JSON `decision` object.

These are the outcomes on an event such as PreToolUse. "Any" excludes WorktreeCreate, WorktreeRemove, and the events with their own rules below. WorktreeCreate also fails at exit 0 if the hook returns no path. Every code except 0 and 2 acts like 1.

| Exit code | Event | Stdout is one schema-valid JSON object | Stdout is plain text or empty |
|-----------|-------|----------------------------------------|-------------------------------|
| 0 | Any | Success. The JSON fields decide | Success. The action proceeds |
| 2 | Can block | Blocks. JSON is still read: a blocking decision's reason replaces stderr, and `permissionDecision: "allow"` does not unblock. On Stop and SubagentStop, `continue: false` wins and ends the turn | Blocks. Stderr is the reason |
| 2 | Cannot block | No block. Stderr goes to Claude on PostToolUse and PostToolUseFailure, to the user only on some others, and nowhere on the rest | Same |
| 1 | Any | Success. Claude ignores the code and the JSON fields decide, unless `onFailure: "block"` is set | Non-blocking error. The action proceeds, unless `onFailure: "block"` is set |

These rules sit beside the table:

- **Where exit-0 stdout goes.** Plain stdout becomes context for Claude on SessionStart, UserPromptSubmit, UserPromptExpansion, and PostModelSwitch only. On PreCompact it becomes instructions for the compaction summary. On other events Claude does not see it.
- **Where exit-0 stderr goes.** Claude never sees stderr from a hook that exits 0. You read it through debug logging. To warn Claude from PostToolUse or PostToolUseFailure, exit 2. To warn the user, print a JSON `systemMessage`. Some events discard `systemMessage`, including PreCompact and SessionEnd.
- **Print only the JSON object.** At exit 0, JSON that fails to parse or validate is a non-blocking error, so a broken deny lets the action proceed unless `onFailure: "block"` applies. A stray line around the object can turn the whole output into plain text. Plain text is not a failure, so `onFailure` does not catch it. Exit 2 has neither gap.
- **`onFailure: "block"`.** This handler field (Claude Code v2.1.295 or later; v2.1.328 or later for `mcp_tool`) blocks the action when a `command`, `http`, or `mcp_tool` hook fails or times out. It covers a hook that cannot start. Without it, a crash that exits 1, a missing Node script (exit 1), or a timeout lets the action proceed on most events. It has no effect on Stop, SubagentStop, TaskCompleted, or TeammateIdle hooks, or on hooks that set `async` or `asyncRewake`. A gate there cannot fail closed on a crash or a timeout, so back it with pre-push or CI. Claude Code also ends the turn after eight Stop blocks in a row by default, with no tool call between them.
- **Events with their own rules.** Elicitation and ElicitationResult apply `hookSpecificOutput` only at exit 0. An event that discards hook output, such as StopFailure, ignores the JSON at every code, apart from side-effect fields such as `terminalSequence`. A blocked ConfigChange shows its reason to nobody: Claude Code writes one line to the debug log.
- **Missing scripts.** Python and dash exit 2 when they cannot open the script, so on PreToolUse a missing Python script blocks the call. Node exits 1 and bash exits 127, which do not block. On Stop, SubagentStop, TaskCompleted, TeammateIdle, and a plugin's UserPromptSubmit, Claude Code reads blank stdout plus `No such file` or `can't open` on stderr as a missing script and does not block. The match is on text, so a running gate that exits 2 with either phrase in its reason does not block there. The match ignores letter case and covers all stderr from the hook process, including a child process or another hook in the same dispatch group. So a gate on these events uses one of two forms that the hooks page documents. The default is exit 2 with both phrases kept out of stderr: print the exception type without its message, capture child stderr, and do not echo input text. A gate that cannot keep stderr clean prints only `decision: "block"` JSON with a `reason` and exits 0, both to deny and on its own error. A Stop or SubagentStop gate that Copilot CLI also runs must use the JSON form: there, Copilot CLI documents the same JSON as the block and exit 2 as a warning. On UserPromptSubmit neither form blocks on Copilot CLI, so choose the form for Claude and back the gate with pre-push or CI. In a non-advisory `claude_hook_dispatch.py` group the JSON form works on Stop and SubagentStop only. A UserPromptSubmit gate that needs it registers as its own hook. So does every TaskCompleted or TeammateIdle gate, because the dispatcher has no mode for those events. On Stop and SubagentStop, `continue: false` takes precedence over exit 2. On TeammateIdle, and on TaskCompleted at the end of a teammate's turn, it overrides a block in either form, even from another hook. A `TaskUpdate` call ignores it. A project UserPromptSubmit or PreCompact hook has no such exception, so a missing script there blocks the prompt or the compaction.
- **Windows without Git Bash.** A shell-form PreToolUse, PermissionRequest, or PreSkillShellCommand hook that fails with `onFailure` unset can block.

The table is Claude's mechanical reading of the exit code. Two things layer on top:

- Policy (ADR-071 binding; ADR-066 accepted) requires a hook to report its own error rather than exit with a silent success. On an event that can block, a gate that must fail closed uses exit 2 and stderr, or the block JSON that Missing scripts allows, not exit 1.
- Copilot diverges. Its preToolUse denies on any non-zero exit (see Cross-Harness). Exit 1 as a proceed-anyway lane is a Claude-only mechanic, not a portable one.

### PreToolUse deny: nested shape at exit 0, or exit 2

A PreToolUse hook has two ways to deny. Pick one per hook.

**Exit 0 with a nested JSON decision (Claude only):**

```python
import json, sys

print(
    json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": "Blocked: no session log for this branch. Run session-init first.",
            }
        }
    )
)
sys.exit(0)  # the nested permissionDecision carries the block at exit 0
```

Use only the nested form. Top-level `decision` is deprecated for PreToolUse: the reference maps `"block"` to a deny and names no `"deny"` value. Do not rely on `{"decision": "deny"}`. This is not theoretical: issue #2521 shipped a security gate that emitted top-level `{"decision":"deny"}` at exit 0, the harness ignored it, and the gate never blocked until it was rewritten to exit 2 (commit 3e5d8495).

**Exit 2 (portable, both harnesses):**

Exit 2 blocks on Claude and forces deny on Copilot. Put the reason on stderr. Claude still reads schema-valid JSON at exit 2: the reason of a blocking decision replaces stderr, and an `allow` does not lift the block. Do not print both. One reason on stderr reads the same on both harnesses, and JSON beside it adds a second source for the same text.

Because the exit-0 JSON shape for PreToolUse is harness-specific (see Cross-Harness) and neither harness accepts the other's, exit 2 is the tested, portable block there. Use exit 2 for any PreToolUse gate that must block on both harnesses. Use the nested exit-0 form only for a Claude-only gate that wants the richer reason surfaced to the model.

### Hook Blocking Discipline (STRICT)

Binding on every hook under `.claude/hooks/`. These rules override any convenience default.

**Do not wedge the loop.** A hook MUST NOT block, by exit 2 or by a JSON deny, a core agentic-loop tool for an advisory concern (token efficiency, a preferred alternative, style). One false positive on a core tool halts the whole loop. Issue #3247 illustrates the class: a preToolUse deny landed on the Task tool and stalled the agent (that deny came from a harness-global default, not a repo hook, but the failure mode is the one this rule guards against). The LSP runtime-enforcement family (Read, Grep, Glob, Task guards) was retired for the same availability cost (#3232, ADR-062). The rule is strongest for the read-only navigation tools, where a block leaves the agent unable to even look; for mutation tools a narrow, certain, hard-to-reverse action may still block per the bar below.

**Core tools and "broad Bash."** Core agentic-loop tools are Read, Grep, Glob, Task, Agent, Write, Edit, and broad Bash. "Broad Bash" means matching the Bash tool as a whole. Matching a specific dangerous command inside Bash (a push to `main`, a commit on a protected branch) is narrow, and a narrow match on a certain, hard-to-reverse action may block. A blocking Bash gate MUST detect that specific command in its own body and allow everything else.

**Block bar.** A hook may block only when ALL hold:

1. The event is a blocking event (exit 2 blocks it).
2. The gated action is not a core navigation tool, OR the specific action is both certain and irreversible-or-high-cost-to-reverse.
3. The prevented harm is concrete and named: a secret commit, a force-push to `main`, a push to a protected branch, a destructive irreversible operation, or another action that is hard to undo once it lands.

If you cannot name the harm and show it is hard to reverse, the hook does not qualify to block. Make it advisory: exit 0, with the note on a channel its reader sees (see the reference above).

| Is the harm hard to reverse AND detection certain? | Path |
|----------------------------------------------------|------|
| Yes | May block. Use `exit 2` with the reason on stderr (portable on PreToolUse). A Stop or SubagentStop gate that Copilot CLI also runs uses block JSON (see Missing scripts). |
| No | Advisory only. Exit 0 with the note in context stdout, `additionalContext`, or `systemMessage`, as the event allows. Never a deny. |

**Fail-mode by hook class (ADR-071 binding; ADR-066 D4).** [ADR-071](./ADR-071-plugin-hook-runtime-contract-verification.md) (Accepted) binds the rule: hooks fail closed and loud, never silent success. [ADR-066](./ADR-066-hook-fail-open-reconciliation.md) (Accepted) D4 classifies hooks into three failure modes; apply the one that fits what the hook does, not a blanket runtime default.

- **Class 1, invariant / policy gate** (denies a specific dangerous action). On its OWN internal error it MUST fail closed and loud: exit 2 with actionable stderr naming the hook, the unproven invariant, and the recovery path. On the events with the missing-script exception, block JSON at exit 0 with the same content in `reason` also meets this rule (see Missing scripts). Either form needs a running script, so a new Claude gate MUST also set `onFailure: "block"` on every event where that field has an effect; without it, a timeout or a failure that exits 1 skips the gate. A gate with `onFailure: "block"` MUST follow the recovery rule in ADR-066 D8. Copilot's preToolUse already denies on crash or non-zero exit. Do not swallow the error into a silent exit 0.
- **Class 2, integration point** (a user-facing call where a reduced response is meaningful to the caller). Graceful degradation is allowed, scoped to the caller. Rare among governance hooks.
- **Class 3, advisory / steering / precondition** (injects context, nudges a preference, checks a soft precondition; does NOT block a specific dangerous action). It MUST fail open: catch its runtime errors, exit 0, and write the error to stderr. On Claude that stderr reaches only the debug log, so where the event accepts `systemMessage`, a new or changed hook SHOULD also print one so the user sees the failure. A false block from a class-3 hook wedges the loop with no safety benefit (the #3247 and #3232 lesson). A silent `exit 0` or `except: pass` is still forbidden (ADR-066 D1); the exit 0 MUST carry the D6 class-3 marker and a stderr note. Wrapping `main()` covers runtime errors only: a launch-level failure (bad shebang, import error, syntax error) exits non-zero before any handler runs. On Copilot that denies. On Claude a missing Python script exits 2, which blocks on the events listed above. ADR-066's prevention layer (`validate_hook_anchoring.py`, runtime-contract tests, pre-push and CI) is the control for that class, not the exit code.

Do not cite ADR-066 as a blanket warrant for fail-open: fail-open is correct only for class-3 hooks, and only with the D6 marker. For class-1 gates the mandate is the opposite.

**Events that cannot block still report failure.** On SessionStart, SessionEnd, SubagentStart, PostToolUse, PostToolUseFailure, and the other events in the "does not block" list, no exit code denies an action. Choose the exit by hook class, not by the event. A class-3 advisory hook (most of them: context injectors, nudges) fails open on its own error: exit 0 with the D6 marker and a stderr note. A hook that asserts an invariant (class 1) exits non-zero on a bootstrap or config failure. The host reports the non-zero exit and continues, so per ADR-066 D2 the repository treats the hook as failed and relies on pre-push, CI, and runtime-contract tests to catch the broken artifact. PostToolUse and PostToolUseFailure are the exception to "exit 0 for advice": exit 2 there blocks nothing and shows stderr to Claude, which is the documented way to warn it.

**PreCompact can block.** Exit 2 on PreCompact stops compaction. An advisory PreCompact hook exits 0 on every path.

**Do not collide with the script table.** Inside a blocking-event hook, exit 2 means BLOCK. Do not reuse a generic `exit 2 = config error` helper there: on Claude it silently blocks the tool, and on Copilot it denies. Route a blocking hook's internal-config errors through the fail-mode rule above, not through the script table.

**Declare intent.** Every hook SHOULD carry a header docstring naming its event, its blocking mechanism, and the named harm that justifies any block. `scripts/validation/hook_contracts.py` checks that a hook registered on a blocking event names its exit code or its block in the first 30 lines. No test checks the block bar itself; reviewers do. A hook that blocks with no named hard-to-reverse harm is non-conformant; downgrade it to advisory.

### Exit-2 gate criteria

Exit 2 (immediate block) is permitted only when the block bar above holds: a blocking event; an action that is not a core navigation tool (or a specific action that is certain and hard-to-reverse); and a named harm that is hard to undo after it lands. No first-party tool-call gate exists today: ADR-097 retired the last ones, and `.claude/hooks/PreToolUse/` holds only `_bootstrap.py` (2026-12-31). A new one must first meet the re-evaluation triggers in ADR-097, then these criteria. Issue #2521 is the record of why exit 2, not an exit-0 top-level `decision`, is the reliable block for these gates.

### Hook header docstring template (Python, ADR-042)

```python
"""Claude Code PreToolUse hook: session-log gate.

Event:        PreToolUse (blocking)
Blocks tool:  Bash (git commit) only; core tools pass through untouched
Mechanism:    exit 2 with reason on stderr (portable block). Print no JSON
              beside it: Claude would use its reason instead of stderr.
Fail-mode:    blocking gate; own error fails closed and loud (exit 2 +
              actionable stderr), per ADR-066. Not fail-open. Register
              with onFailure: "block" so a crash also blocks.
Blocks to prevent: an irreversible loss of change provenance (a commit with
              no session log)

Exit codes (Claude hook semantics, exempt from the script table above):
    0  Allow, OR a nested JSON permissionDecision
    2  Immediate block (must meet the block bar)
"""
```

### Cross-Harness Hook Idiosyncrasies (Claude Code vs Copilot CLI)

Hooks in this repo run on both Claude Code and GitHub Copilot CLI. The contracts differ enough that a hook correct on one can silently fail on the other.

| Axis | Claude Code | Copilot CLI |
|------|-------------|-------------|
| PreToolUse deny JSON | Nested: `hookSpecificOutput.permissionDecision:"deny"` | Top-level: `permissionDecision:"deny"` |
| Accepts the other's shape? | No (top-level `permissionDecision` is not a Claude field) | No (rejects nested wrapper for preToolUse) |
| Exit 2 on PreToolUse | Blocks | Forces deny even if stdout JSON says allow |
| PreToolUse fail mode on hook error | Fails open by default (tool proceeds); `onFailure: "block"` fails closed | Fails closed on crash/non-zero/malformed JSON (denies); open only on timeout |
| Matcher | Always honored | Honored on 1.0.62+ (this repo pins 1.0.63, honored); older pins ignore it |
| Event set | Aligned lifecycle events (PreToolUse, PostToolUse, UserPromptSubmit, SessionStart, Stop, SubagentStop, PreCompact, PermissionRequest, plus postToolUseFailure and notification) | Same aligned set |
| Cloud reach | N/A | Copilot only: default-branch `.github/hooks/*.json` also runs in Copilot's cloud agent (ADR-071) |

Consequences for authoring:

1. **On PreToolUse, exit 2 is the only cross-harness-portable block.** The deny JSON there is harness-specific and neither harness accepts the other's shape. Block via exit 2 with the reason on stderr. On Stop and SubagentStop it is the reverse: Copilot CLI treats exit 2 as a warning, and both harnesses block on `decision: "block"` JSON with a `reason` at exit 0.
2. **Self-gate; do not rely on the matcher for containment.** A Claude `matcher` matches the tool name, not the command, and `matcher` honoring is version-dependent in Copilot. A blocking hook MUST detect its target tool or command in its own body and allow otherwise, independent of matcher support.
3. **Fail by hook class** (see the fail-mode rule). A crashing allow-hook wedges Copilot preToolUse; a blocking gate that crashes denies on Copilot. On Claude the action proceeds unless the gate exits 2 or `onFailure: "block"` applies.

### Cross-Reference

- [ADR-033: Routing-Level Enforcement Gates](./ADR-033-routing-level-enforcement-gates.md) - uses Claude hooks for enforcement
- [ADR-062: Conditional LSP-First Navigation Enforcement](./ADR-062-conditional-lsp-first-enforcement.md) - the LSP runtime guard family retired by its amendment (#3214), deleted in #3232
- [ADR-071: Plugin Hook Runtime-Contract Verification](./ADR-071-plugin-hook-runtime-contract-verification.md) - Accepted; the binding fail-closed-and-loud rule (Decision item 5)
- [ADR-066: Hook Fail-Open Reconciliation](./ADR-066-hook-fail-open-reconciliation.md) - Accepted; the D4 three-class failure-mode model and the exit-code table
- [ADR-084: Vendored-Hook ROI Bar](./ADR-084-vendored-hook-roi-bar.md) - the value-vs-cost bar a hook must clear to exist
- [ADR-068: Consolidated Hook Dispatcher](./ADR-068-consolidated-hook-dispatcher.md) - the in-process matcher dispatch for grouped hooks
- [Issue #3247](https://github.com/rjmurillo/ai-agents/issues/3247) - core-tool deny wedges the harness
- [Issue #2521](https://github.com/rjmurillo/ai-agents/issues/2521) - harness ignored top-level `decision:deny` at exit 0 for a safety gate
- [Claude Code Hooks Documentation](https://code.claude.com/docs/en/hooks) - official reference
- [GitHub Copilot CLI Hooks Reference](https://docs.github.com/en/copilot/reference/hooks-reference) - official reference

---

## Related Decisions

- [ADR-005: PowerShell-Only Scripting](./ADR-005-powershell-only-scripting.md) - Language standardization
- [ADR-006: Thin Workflows, Testable Modules](./ADR-006-thin-workflows-testable-modules.md) - Module patterns
- **Memory**: `bash-integration-exit-codes` - Cross-language contract documentation

---

## References

- [POSIX Exit Codes](https://pubs.opengroup.org/onlinepubs/9699919799/utilities/V3_chap02.html#tag_18_08_02)
- [sysexits.h](https://man.freebsd.org/cgi/man.cgi?query=sysexits) - BSD exit code conventions
- [Issue #536](https://github.com/rjmurillo/ai-agents/issues/536) - Original request

---

## Amendment 2026-12-31

An audit checked every exit-code claim in this record against the [Claude Code hooks reference](https://code.claude.com/docs/en/hooks) and against the repository at `95f70af2f` (2026-12-31). The text above now states the corrected facts. This section records what changed. The per-claim evidence is in the [claims ledger](../critique/ADR-035-amendment-2026-12-31-claims-ledger.md).

Corrected against the hooks reference:

| Earlier claim | Fact |
|---------------|------|
| Exit 2 blocks PermissionRequest | It does not. Deny through the JSON `decision` object |
| PreCompact cannot block | Exit 2 blocks compaction |
| Five events can block | The reference lists 17 that can, including the two worktree events |
| Exit-0 stdout becomes context on every event | Only on four events. PreCompact stdout steers the compaction summary |
| JSON is read only at exit 0 | It is read at exit 2 and at other codes too |
| Exit 1 always lets the action proceed | Valid JSON can still decide, and `onFailure: "block"` makes the failure block |
| A stderr note at exit 0 is loud | Claude never sees it. You read it through debug logging |
| Top-level `decision` is ignored on PreToolUse | It is deprecated. `"block"` maps to a deny; the reference names no `"deny"` value |
| Exit 2 is the portable block on every event | Only on PreToolUse. On Stop and SubagentStop the [Copilot CLI reference](https://docs.github.com/en/copilot/reference/hooks-reference), read 2027-01-01, makes exit 2 a warning and block JSON the block |

Corrected against the repository:

| Earlier claim | Fact |
|---------------|------|
| Examples cite `Test-PRMerged.ps1` and `Get-PRChecks.ps1` | No `.ps1` file is tracked. The Python scripts use other codes |
| Codes 5-99 are reserved, with no exception named | Codes 7, 10, 11, 64, and 70 are in use |
| A rate limit exits 4 | The GitHub scripts exit 3, because a retry can succeed |
| Auth code 4 aligns with sysexits `EX_NOUSER` | `EX_NOUSER` (67) means an unknown addressee. No sysexits value maps to 4 |
| More than a dozen exit-2 gates exist | None is registered on PreToolUse (2026-12-31). PR #3246 removed the routing gates and ADR-097 retired the last tool-call hooks |
| A test checks the docstring and the block bar | `hook_contracts.py` checks the docstring only |
| One dispatcher runs all hooks | Some project hooks register directly in `.claude/settings.json` |

- **New decision, failed hooks.** A new class 1 gate on Claude MUST set `onFailure: "block"` where the field has an effect. No registered hook sets it on 2026-12-31, and no registered hook is a tool-call gate, so nothing needs a change today. Rejected alternative: leave the field optional. An uncaught crash that exits 1, a failed start that does not exit 2, or a timeout would then let the gated action through on most events. The script must still catch its own errors and exit 2, but it cannot cover every failed start or timeout. Before v2.1.295 (v2.1.328 for `mcp_tool`) the field is not available, so back the gate with a deny rule, pre-push, or CI.
- **New decision, missing-script phrases.** On the events that read a phrase as a missing script, a class 1 gate exits 2 and keeps both phrases out of stderr, or it prints block JSON and exits 0. A Stop or SubagentStop gate that Copilot CLI also runs MUST use the block JSON, because Copilot CLI only warns on exit 2 there. This widens the class 1 rule for these events only. The hooks page supports both forms: it says to use exit 2 to enforce a policy, and it names block JSON at exit 0 for a hook whose stderr holds a phrase. Rejected: exit 2 as the only form, because a gate cannot always control the stderr of a child process or of another hook in its group. Rejected: block JSON plus exit 2. The hooks page says to choose one approach per hook, and the `gate_all` dispatcher moves the JSON of an exit-2 hook to stderr.
- **Unchanged.** The meanings of codes 0 to 4 except the rate-limit move, the reserved range for new scripts, the block bar, the three hook classes, and exit 2 as the portable block on PreToolUse.

---

**Supersedes**: None (new decision)
**Amended by**: Amendment 2026-12-31 (this record)
