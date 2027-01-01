---
id: ADR-008
status: accepted
date: 2026-12-31
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: true
---

# ADR-008: Protocol Automation via Lifecycle Hooks

## Date

2025-12-20

## Context

The ai-agents system relies on SESSION-PROTOCOL.md for consistency, but compliance depends on agent discipline:

1. **Manual enforcement**: Agents must remember to create session logs, read HANDOFF.md, etc.
2. **Protocol drift**: Under time pressure, agents skip steps
3. **Inconsistent artifacts**: Some sessions have complete logs, others have none
4. **No verification**: No automated check that protocol was followed

Research into [ruvnet/claude-flow](https://github.com/ruvnet/claude-flow) revealed comprehensive lifecycle hooks:

- Pre/post task hooks for validation and cleanup
- Session start/end hooks for context management
- File modification hooks for format enforcement
- Auto-save middleware with 30-second intervals

These hooks achieve 10-20x faster batch agent spawning by automating setup that would otherwise be manual.

## Decision

**Lifecycle hooks MUST automate SESSION-PROTOCOL enforcement.**

Specifically:

1. **Pre-session hook**: Auto-create session log, verify HANDOFF.md exists
2. **Post-session hook**: Run markdown lint, update HANDOFF.md, commit artifacts
3. **Pre-commit hook**: Validate session log format, check for uncommitted memories
4. **File modification hooks**: Enforce consistent formatting on save

## Rationale

### Alternatives Considered

| Alternative | Pros | Cons | Why Not Chosen |
|-------------|------|------|----------------|
| Manual discipline | No tooling required | Unreliable, drift | Current pain point |
| CI-only validation | Catches issues eventually | Too late, no prevention | Feedback loop too slow |
| Lifecycle hooks | Prevents issues, automates | Implementation effort | **Chosen** |

### Trade-offs

- **Complexity**: Hook system adds moving parts
- **Flexibility reduction**: Hooks enforce patterns even when deviation might be appropriate
- **Debugging difficulty**: Automated actions harder to trace than manual ones

## Consequences

### Positive

- Protocol compliance becomes automatic, not aspirational
- Consistent artifact structure across all sessions
- Reduced cognitive load - agents focus on task, not bookkeeping
- Session checkpointing enables pause/resume (Issue #174)

### Negative

- Hook failures can block work
- Over-automation may mask understanding gaps
- Configuration complexity for hook customization

### Neutral

- Shifts protocol enforcement from runtime to configuration

## Implementation Notes

### Hook Types (from claude-flow research)

| Hook | Trigger | Action |
|------|---------|--------|
| `session.start` | Session begins | Create log, retrieve context |
| `session.end` | Session closes | Update HANDOFF, lint, commit |
| `task.pre` | Before task execution | Validate prerequisites |
| `task.post` | After task completion | Store learnings |
| `file.modify` | File saved | Format validation |
| `commit.pre` | Before git commit | Lint, artifact check |

### Phase 5A Implementation Order

1. Session start/end hooks (highest value)
2. Commit hooks (prevent broken artifacts)
3. Task hooks (advanced automation)

## Related Decisions

- ADR-007: Memory-First Architecture (hooks enforce retrieval)
- ADR-004: Pre-Commit Hook Architecture (existing foundation)
- SESSION-PROTOCOL.md (defines what hooks enforce)

## Failure Semantics

All hooks follow ADR-042 (Python-first). Failure semantics are scoped:

- **Amended 2026-06-11 per ADR-071 item 5 and ADR-066.** This ADR previously stated that runtime and I/O errors during hook execution are fail-open (the hook logs and returns success so agent work proceeds). That position is replaced: ADR-071 (Accepted) Decision item 5 records the binding rule that hooks MUST fail closed and loud, never silently degrade, and ADR-066 (hook fail-open reconciliation) is the detailed D1/D2 reconciliation of prior guidance to that rule. The default for hooks is prevention-first, fail-closed-and-loud: runtime errors that escape prevention exit non-zero with actionable stderr, and silent exit 0 as a recovery path violates ADR-071 item 5 and ADR-066 D1. See `.project-toolkit/architecture/ADR-071-plugin-hook-runtime-contract-verification.md` (binding, Accepted) and `.project-toolkit/architecture/ADR-066-hook-fail-open-reconciliation.md` (failure-mode policy detail, exit-code table, and the #2205 incident rationale).
- **`invoke_false_completion_gate` was a policy gate (retired by #3184).** When an agent claimed completion without test evidence, the gate exited non-zero (exit code 2) by design to block the false claim. Under ADR-066 that was not an exception; it was an instance of the default. The hook itself is gone (see the Implementation Status table), so the bullet records the reasoning, not a live gate.
- **A blocking hook's bootstrap failure terminates non-zero.** The import boilerplate for a blocking hook exits with code 2 when the plugin lib directory is missing (ADR-047 boilerplate; `CONTRIBUTING.md` sets the blocking and non-blocking split). No live hook takes that path on 2026-12-31. A non-blocking hook exits 0, and `invoke_dispatch_claude.py` exits 0 with a stderr warning when it cannot load `lib` (issue #4672). A blocking hook that runs through the dispatcher therefore does not fail closed on a missing lib. On Claude Code, exit 2 from a Stop hook stops Claude from finishing and continues the conversation. Any other non-zero code without valid JSON on stdout, and exit 2 from a missing Stop script, does not block. With valid JSON, the fields decide (ADR-035). Per ADR-066 D2 the repository treats a Stop hook that fails either way as failed, and relies on pre-push, CI, and runtime-contract tests to catch the broken artifact before release. **Amended 2026-12-31:** this bullet said that every hook exits 2 on a missing lib, and that the Stop host ignores every non-zero exit. The code and the [hooks reference](https://code.claude.com/docs/en/hooks) say otherwise.

## References

- Epic #183: Claude-Flow Inspired Enhancements
- Issue #170: Lifecycle Hooks
- Issue #174: Session Checkpointing
- [claude-flow hooks architecture](https://github.com/ruvnet/claude-flow)
- `.project-toolkit/analysis/claude-flow-architecture-analysis.md`

## Implementation Status

This is the one status table in this ADR. It previously appeared twice, once
above the References section and once here, with different columns and no
statement of which was current. A reader could not tell which to trust and an
editor could not tell which to update, which is part of why three retirements
went unrecorded here. The upper section now holds only the failure-semantics
amendment, which is the material that was unique to it.

Implemented via Issue #1703. Status reflects the tree, not the 2026 decision:
this ADR records what was decided, so a hook that has since been retired keeps
its row and gains a retirement note rather than disappearing.

| Hook | File | Type | Status |
|------|------|------|--------|
| **SessionStart: Context Loader** | `SessionStart/invoke_context_loader.py` | SessionStart | Implemented, narrowed by #5170 and the first 2026-11-20 amendment; prints a lookup guide since the second |
| **PreCompact: Compact Checkpoint** | `PreCompact/invoke_compact_checkpoint.py` | PreCompact | Implemented, trimmed by #3273 |
| **PreToolUse: False Completion Gate** | `PreToolUse/invoke_false_completion_gate.py` | PreToolUse | Retired by #3184 |
| **PostToolUse: Plan State Sync** | `PostToolUse/invoke_plan_state_sync.py` | PostToolUse | Retired by #3184 |
| **Stop: Auto-Retrospective** | `Stop/invoke_auto_retrospective.py` | Stop | Retired by #3349 |

### Amendment 2026-07-26 (Issue #3373)

Three of the five hooks this ADR introduced have been retired, across two
purges. Until this amendment all five were still marked implemented, so the
document answered "what is the lifecycle-hook surface" with files that are not
on disk.

| Hook | Retired by | Reason of record |
|------|-----------|------------------|
| `invoke_false_completion_gate.py` | #3184 | Retired for hook ROI reduction; the claim it gated is covered by CI test evidence |
| `invoke_plan_state_sync.py` | #3184 | Retired under the same program; the state it checkpointed had no reader |
| `invoke_auto_retrospective.py` | #3349 | Retired under the same program; retrospectives are authored, not generated |

A fourth hook, `invoke_test_auto_approval.py`, was retired by #3295. It is
named in the prose below but was never one of the five this ADR introduced, so
it is not counted above.

The two survivors are recorded in `AUTHORIZED_HOOKS` in
`tests/hooks/test_dispatch_groups_parity.py`, which is the live ledger of what
runs. This table is the historical record of what was decided; that ledger is
the record of what executes. Consult the ledger when the question is "what runs
today".

`tests/hooks/test_adr_hook_claims.py` now fails when any ADR marks a hook
implemented whose file is absent. Two prior purges left this section stale in
silence; a third correction with no gate buys one clean read and nothing else.

### Amendment 2026-08-19 (Issue #5168, PR #5170)

The Context Loader hook narrowed: it no longer auto-injects `.agents/HANDOFF.md`
into session context. That file had carried a "read-only, as of 2025-12-22"
banner unchanged for eight months, listing pull requests long since resolved;
ADR-014 already superseded it with per-issue handoffs and Serena memory, and
the mandatory session-log protocol this hook originally served was itself
retired as negative-ROI in PR #5135. Injecting the stale file cost roughly
1,000 tokens per session for no compensating value. The hook still auto-injects
the latest retrospective and the pending-retro-skeleton reminder; the
criterion this ADR records ("SessionStart loads context") remains met, on a
narrower path.

### Amendment 2026-11-20 (Issues #7471, #7472)

The Context Loader hook narrowed again: it no longer injects the latest
retrospective. It injected the first 4,000 characters of the newest dated
retrospective into every session, whatever the task. At `main` `b12beeae6`
(2026-11-20), all three retrospectives in its 30-day window ran 11,965 to
16,858 characters, so every injection was truncated. Only the newest file
is injected. For that file, `2026-11-11-issue-sweep-2026-11-10.md`, the cut
fell 96 characters before its Phase 1 insights heading, so sessions received
the Phase 0 data-gathering trace and none of the findings. The same held for
2 of the 3 files in the window. No eval measured whether the injection
changed a session: the influence instruments in #7471's verdict cover rules
and skills, not hook output. Issues #7471 and #7472 supply the rule applied
here: machinery that cannot show a measured benefit is retired.

Two alternatives were rejected. Shrinking the injection to the insights
section would need a parser for retrospectives that use different headings,
and it would still carry no measured benefit. Gating by task relevance is not
possible at SessionStart, because its payload carries no prompt; it would
need a new UserPromptSubmit stage, which is new machinery with no measured
need. Dropping saves about 4,000 characters, roughly 1,000 tokens, in every
session. The change is reversible with one revert and loses no data.

The hook now prints only the pending-retro-skeleton reminder, and nothing at
all when no skeleton is pending. That reminder has no live producer: the
Stop hook that wrote skeletons was retired by #3349, and the newest skeleton
on disk is dated 2026-07-03, outside the 7-day window. In this repository
the hook is therefore inert unless someone adds a skeleton by hand. Whether
to retire the hook outright is a separate decision; it touches the hook
registration and the `AUTHORIZED_HOOKS` ledger. Retrospectives stay
reachable on demand through the `retrospective` skill and the retrospective
`INDEX.md`. The criterion "SessionStart loads context" is now met only by
that reminder, when a skeleton exists. Partly superseded by the second entry
below, which adds a static lookup guide.

### Amendment 2026-11-20, second entry (retrospective lookup guide)

The Context Loader hook now prints a static lookup guide. It replaces the
dropped injection with a pointer. The repository owner directed this shape.
The model is an external memory plugin the owner runs, which is not part of
this repository: tell the model where the record lives and which tool reads
it, and let the model fetch what the task needs.

The guide is the `RETRO_LOOKUP_GUIDE` constant in
`SessionStart/invoke_context_loader.py`. At `122d56c74` (2026-11-20) it runs 770 bytes. It
names the retrospective directory, a `grep` over it, the caveat that
`INDEX.md` is a curated subset, and, for promoted learnings, the
`memory-search` skill to search and Serena `read_memory` to open a hit. It
prints only when `.project-toolkit/retrospective/` is a real directory with no
symlinked component. The guide is a constant, so no filename, title, or body
text from that directory reaches it, and branch-controlled retrospective prose
cannot enter session context through it. A pending-skeleton reminder, when one
exists, prints first; it shows only dates the hook re-renders from skeleton
filenames, as before. The audit log records `pending-retros:N` when a skeleton
is pending and `retro-guide` when the guide prints, or `(none)` when the
directory is missing or untrusted and nothing prints. Three statements in the
previous entry no longer hold: that the hook prints only the reminder and
nothing when no skeleton is pending, that the "SessionStart loads context"
criterion is met only by that reminder, and that the hook is inert in this
repository.

Two alternatives were measured or weighed and rejected:

- **Per-prompt recall by title relevance.** It would reuse the
  `UserPromptSubmit` memory-recall scorer on the retrospective directory.
  At `15c13340a` (2026-11-20) the directory held 244 Markdown files,
  `INDEX.md` included.
  Real issue titles served as prompts, each naming one retrospective by its
  filename number. At `15c13340a` (2026-11-20), at the 0.5 floor: 3 of 25 prompts recalled
  the named file. The sample drew 30 numbered files; 1 title failed to fetch
  and 4 files carried an ADR or session number, not an issue or PR number.
  At `15c13340a` (2026-11-20), 1 of 40 recent issue titles whose number names no
  retrospective still injected one.
  Each search took a median 0.68 seconds, measured once on one machine.
  Title relevance rarely finds the right retrospective, so the earlier
  objection to a per-prompt stage still holds.
- **Per-prompt recall by issue or PR number.** A prompt that names `#N`
  would get the paths of retrospectives whose filename carries `N`. It is a
  filename pattern that reads no file. Its cost was not measured. At
  `15c13340a` (2026-11-20), by the matcher in the claims ledger, 117 filenames carry a
  number, and 21 of those name an ADR or a session, so a bare `#N` could
  match the wrong kind of record. It covers only
  numbered files, and only prompts that cite a number. The owner chose the
  guide alone.

At `122d56c74` (2026-11-20) the guide costs 770 bytes per `SessionStart` event in Claude Code
in this repository, an estimated 190 tokens at four characters per token.
`SessionStart` can repeat within a session (for example, at startup and after
compaction), so a session can pay that cost more than once. The first entry set
that per-event cost to zero; this entry raises it from zero to 770 bytes per
event, under a fifth of the 4,000-character injection the first entry removed.
The hook ships to no Copilot or plugin consumer. No eval has measured whether it
changes a session. #7471 names the signal that would: a counterfactual delta,
the same scenario run with and without the guide.
`tests/hooks/test_context_loader_no_injection.py` pins that the output is
exactly the constant, four required strings in it, an 800-character
ceiling, the symlink refusal and its `(none)` audit line, and the absence of
directory text. The guide stores no data, so reverting the hook change loses
nothing.

This is an owner-directed, bounded exception to the rule the first entry
applied, that machinery which cannot show a measured benefit is retired. It
does not follow that rule. The owner accepts an unmeasured cost because it is
small and capped: the test holds the guide to 800 characters, a fifth of what
the first entry removed. Review trigger: when the counterfactual delta #7471
names is run for this guide, retire the guide if it shows no change in
sessions. The first entry left open whether to retire the hook outright
because it was inert. The guide makes the hook active again, so that question
is closed.

### Acceptance Criteria Mapping

As accepted 2025-12-20. Rows for retired hooks are kept because they record
what the decision claimed at the time; the criterion is no longer met by a
hook.

| Criteria | Hook | Evidence | Still met by a hook |
|----------|------|----------|---------------------|
| SessionStart loads context | Context Loader | Auto-injects HANDOFF.md + latest retro | Partially, HANDOFF.md dropped by #5168/#5170, latest retro dropped by the first 2026-11-20 amendment; the hook prints a static lookup guide and the pending-skeleton reminder |
| Hook execution logged | All hooks | Audit trail in `.project-toolkit/.hook-state/` | Yes, for the survivors |
| Zero context reading failures | Context Loader | Eliminates manual context loading requirement | No, the hook injects no retrospective content since the first 2026-11-20 amendment; the guide it prints since the second tells the model how to load one on demand |
| PreToolUse blocks false completion | False Completion Gate | Blocks commit/PR without test evidence | No, retired by #3184 |
| Stop generates retros | Auto-Retrospective | Creates `.project-toolkit/retrospective/{date}-auto-retro.md` | No, retired by #3349 |

### Design Principles

- **Fail mode follows hook class (amended 2026-06-11 per ADR-066, clarified 2026-12-31)**: a policy gate fails closed with exit 2 and actionable stderr (ADR-066 D2 names one exception). An advisory hook exits 0 and writes the error to stderr (ADR-066 D4). Neither may fail silently.
- **Typed memory lanes**: Each hook writes to its own state (per hilyfux feedback on #1703)
- **Idempotent**: Stop retro skips if one already exists for today. Retired with the Stop hook in #3349; kept here as part of the accepted decision.
- **Bypass-friendly**: Environment variables for all gates. The two named at acceptance, `SKIP_COMPLETION_GATE` and `SKIP_AUTO_RETRO`, went with their hooks in #3184 and #3349 and are no longer read anywhere.

---

*Template Version: 1.0*
*Origin: Epic #183 closing comment (2025-12-20)*
