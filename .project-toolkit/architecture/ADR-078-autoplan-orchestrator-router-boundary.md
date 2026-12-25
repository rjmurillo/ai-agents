---
id: ADR-078
status: accepted
date: 2026-12-04
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: true
---

# ADR-078: Autoplan and Orchestrator Router Boundary

## Status

Accepted 2026-11-25 by owner direction (issue #7636).

**Amended 2026-12-04: the orchestrator agent is retired. See the last Amendment section; the Decision below describes the layering until the removal change merges.**

**Clarified 2026-08-20 (issue #5130): the agent tier vocabulary this record used
was deleted repository-wide.** Seven phrases across six hunks moved off
`metadata.tier: manager` and the "manager-tier" rank onto the shipped
`metadata.role: coordinator`, and the skill-versus-agent axis is now named
"layer" throughout rather than "tier". The Decision, Alternatives, and
Consequences are unchanged in substance; the one argument that did change is
option C's rejection clause, called out in
`.project-toolkit/critique/ADR-078-debate-log.md`. Two independent `adr-review` debates
reviewed this record on 2026-08-20; see Review provenance below for both, and
for why their disagreement is kept rather than reconciled.

## Date

2026-12-04 (last updated; originally decided 2026-07-04)

## Context

The repo ships two request-routing surfaces with no documented precedence.
Contributors and agents cannot tell which one owns an incoming request. Issue
#2867 reports the overlap.

Ground truth in the current tree:

- `.claude/skills/autoplan/SKILL.md` is a skill (`metadata.type: router`,
  version 0.1.0). Its own description is "Route any request to the right skill,
  command, or agent chain with defaults." It fires on `/autoplan`, `do it`,
  `handle it`, `figure this out`, and implicitly on any concrete request that
  names no skill.
- `.claude/agents/orchestrator.md` (mirrored in `src/claude/orchestrator.md`)
  is a coordinator-role agent (`model: opus`, `metadata.role: coordinator`). It triages
  each request by complexity tier (Cynefin: clear/complicated/complex/chaotic),
  scope, urgency, and reversibility, then routes to specialist agents, manages
  handoffs, and synthesizes findings. Its own description scopes it to
  "multi-step tasks requiring coordination... end-to-end resolution."

Both classify a request and pick a downstream target. That is the overlap. The
force driving a decision: an agent reading the catalog cannot derive whether a
vague request like "figure this out" should enter through autoplan or
orchestrator, so routing is ambiguous and the two surfaces can invoke each
other or neither. Left unresolved, every workflow entry point is a coin flip,
and the duplicated classification logic drifts as each surface is edited
independently (autoplan was last changed in #2866, orchestrator on a different
cadence).

## Decision

Adopt an explicit two-layer boundary and document it in both routing surfaces:
the autoplan skill and the orchestrator shared source.

- `autoplan` is the outer front-door router at the skill layer. It classifies
  any request that names no skill and routes it to the single best
  destination: a skill, a lifecycle command, or an agent chain. It is
  lightweight and stops only for decisions that are genuinely the user's.
- `orchestrator` is one of the destinations autoplan can route to. It owns
  multi-agent, multi-domain execution: complexity classification across
  specialists, handoff management, and result synthesis. It carries the
  blocking session-start checklist and the opus reasoning tier that a skill
  must not own.

Rule: autoplan routes; orchestrator coordinates specialists. When autoplan
classifies a request as multi-domain or multi-agent execution, it hands off to
orchestrator. Orchestrator never invokes autoplan. This removes the ambiguity
without deleting either surface.

## Prior Art Investigation (Required when changing existing systems)

### What Currently Exists

- **Structure/pattern being changed**: two routers (autoplan skill,
  orchestrator agent) with independent, overlapping classification logic and no
  stated precedence.
- **When introduced**: orchestrator predates autoplan and is the established
  multi-agent coordinator of the agent system, per ADR-009 ("Orchestrator
  role evolves from dispatcher to coordinator"). autoplan is newer
  (version 0.1.0), inspired by gstack `/autoplan`, and was refined in #2866
  ("recon target stack before routing in autoplan").
- **Original author and context**: orchestrator is the canonical multi-agent
  coordinator of the agent system. autoplan was added as a lazy single entry
  point so no one hand-picks from the full skill catalog.

### Historical Rationale

- **Why was it built this way?** orchestrator solved multi-agent coordination
  (route to analyst, architect, implementer, qa, synthesize). autoplan solved a
  different problem: catalog-wide entry when the request names no skill.
- **What alternatives were considered?** None recorded; autoplan shipped
  without an ADR reconciling it against orchestrator, which is why #2867 exists.
- **What constraints drove the design?** orchestrator needs the blocking
  session-start gate and agent-layer handoff/synthesis. autoplan needs to be
  cheap and fire implicitly on vague openers.

### Why Change Now

- **Has the original problem changed?** No. Both problems remain valid. What is
  missing is the boundary between them.
- **Is there a better solution now?** Yes: state the layering explicitly so the
  two surfaces compose instead of compete.
- **What are the risks of change?** Low. The change is documentation plus one
  explicit handoff clause. No routing code is deleted. Blast radius is the
  autoplan skill and the orchestrator shared source (plus its regenerated
  platform files).

## Rationale

The two surfaces already operate at different layers. autoplan is a skill that
can route to anything, including orchestrator. orchestrator is an agent that
routes among specialist agents and escalates per ADR-009. The layering is this
record's contract, not a property read off any metadata field: `role` is
descriptive and confers no invocation authority (see `.agents/AGENT-SYSTEM.md`
section 2.5). Containment comes from the platform, where a subagent has no Task
tool. Naming this layering matches the built reality and needs the least
change. It also preserves autoplan's cheap
implicit firing and orchestrator's heavy session gate, which do not belong in
the same surface.

### Alternatives Considered

| Alternative | Pros | Cons | Why Not Chosen |
|-------------|------|------|----------------|
| A. Explicit layering: autoplan = front-door router, orchestrator = routed-to multi-agent coordinator (chosen) | Matches actual design; smallest change; keeps both entry ergonomics; removes ambiguity with one handoff clause | Two surfaces still exist, so contributors must learn the boundary; relies on docs being read | Chosen: lowest risk, no capability loss, honest to how the code already behaves |
| B. Fold autoplan into orchestrator (single router) | One router, zero overlap | orchestrator's blocking session-start gate and opus tier are too heavy for trivial routing; loses implicit cheap entry; large blast radius across the shared agent source and every agent handoff | Rejected: makes the common lightweight path pay the multi-agent tax |
| C. Fold orchestrator into autoplan | One entry point at the skill layer | A skill would own agent-layer handoff and synthesis, so orchestrator's blocking session-start checklist would sit in a surface that fires implicitly on `do it`; loses opus reasoning tier for complex work | Rejected: pushes agent-layer responsibility into a skill |
| D. Keep both, document nothing | No work | The #2867 ambiguity persists; duplicated classification logic keeps drifting | Rejected: does not solve the reported problem |

### Trade-offs

The chosen option trades a small ongoing learning cost (contributors must know
the two-layer boundary) for zero capability loss and minimal blast radius.
Options B and C each remove one surface but force one layer to absorb
responsibilities that do not fit it.

## Consequences

### Positive

- Routing ambiguity in #2867 is resolved: autoplan owns the front door,
  orchestrator owns multi-agent execution.
- No routing capability is deleted; both entry ergonomics survive.
- The explicit handoff clause gives a single, testable contract for where a
  vague multi-domain request ends up.

### Negative

- Two routing surfaces still coexist, so a contributor must learn the boundary.
- The layering is enforced by documentation and review, not yet by a
  mechanical gate, so drift is still possible until such a gate exists.

### Neutral

- autoplan keeps firing implicitly on vague openers; orchestrator keeps its
  blocking session-start checklist.

## Impact on Dependent Components

| Component | Dependency Type | Required Update | Risk |
|-----------|----------------|-----------------|------|
| `.claude/skills/autoplan/SKILL.md` | Direct | Add a clause: route multi-domain/multi-agent execution to orchestrator; never claim to coordinate specialists itself. Hand-authored skill, not generated | Low |
| `templates/agents/orchestrator.shared.md` | Direct | Add a clause: orchestrator is a routed-to destination; it does not invoke autoplan. This shared source regenerates the platform agent files | Low |
| `src/copilot-cli/agents/orchestrator.agent.md`, `src/vs-code-agents/orchestrator.agent.md` | Indirect (generated) | Regenerate from the shared source with `python3 build/generate_agents.py`; do not hand-edit | Low |
| `.claude/agents/orchestrator.md`, `src/claude/orchestrator.md`, `.github/agents/orchestrator.agent.md` | Direct (hand-maintained) | Hand-apply the same boundary clause; no generator writes these (REQ-003-010 forbids generators under `.claude/`; Claude sources are not template-generated). Install parity requires `.claude/agents` and `.github/agents` copies move together | Low |
| `docs/agent-catalog.md` | Indirect (generated) | Regenerate with `uv run python build/generate_agent_catalog.py` whenever a template's frontmatter or description changes; `build/generate_agents.py` does not write this file | Low |
| `docs/orchestrator-routing-algorithm.md` | Direct | Keep its delegation model and escalation target consistent with this boundary and with ADR-009. PR #5177 replaced its Phase 2.5 wholesale, which is what showed this row was missing | Medium |

## Implementation Notes

1. Edit the two source docs: the autoplan skill
   (`.claude/skills/autoplan/SKILL.md`, hand-authored) and the orchestrator
   shared source (`templates/agents/orchestrator.shared.md`). State the boundary
   and the one-way handoff in each.
2. Regenerate the generated platform files and commit the output in the same
   change (generated artifacts ship with the source change). Two generators, not
   one: `uv run python build/generate_agents.py` writes `src/copilot-cli` and
   `src/vs-code-agents`; `uv run python build/generate_agent_catalog.py` writes
   `docs/agent-catalog.md`. An earlier revision of this ADR named
   `generate_agents.py` for the catalog, which does not write it.
   Hand-apply the same boundary clause to the copies no generator wrote then (REQ-003-010).
   ADR-119 now links `.claude/agents/orchestrator.md` and `.github/agents/orchestrator.agent.md`
   to generated output, so edit the orchestrator agent template instead. Verify with
   `validate_install_parity.py` and `detect_agent_drift.py`.
3. Consider a follow-up mechanical check that flags a routing surface claiming
   the other's responsibility, so the boundary does not drift. Track separately.

## Related Decisions

- ADR-009 (parallel-safe multi-agent design). Canonical source for the
  coordinator role, the three aggregation strategies, and the escalation target.
  This record's layering sits on top of it and does not restate it.
- ADR-030 (skills pattern superiority). Scope carve-out: ADR-030 governs
  tool-access surfaces, where a skill beats a subagent. It does not reach
  orchestrator's blocking session gate or multi-agent synthesis, which is why
  option C below is rejected rather than following ADR-030's general preference.
- Issue #5130 and `.project-toolkit/critique/ADR-078-debate-log.md` (the 2026-08-20
  vocabulary clarification and its six-agent review).
- Issue #2867 (this ADR resolves it)
- Issue #2859 (eval orchestrator and autoplan on end-to-end delivery); gate any
  future decision to delete a surface on that end-to-end evidence, not on
  routing-only benchmarks.

## References

- `.claude/skills/autoplan/SKILL.md`
- `templates/agents/orchestrator.shared.md` (shared source for the generated
  orchestrator agent files)
- `src/copilot-cli/agents/orchestrator.agent.md`,
  `src/vs-code-agents/orchestrator.agent.md` (generated from the shared source)
- `.claude/agents/orchestrator.md`, `.github/agents/orchestrator.agent.md`
  (hand-maintained install copies; no generator writes them, REQ-003-010)
- `src/claude/orchestrator.md` (hand-maintained vendored Claude source; Claude
  agents carry unique content and are not template-generated)
- `docs/agent-catalog.md` (generated agent catalog)

---

## Agent-Specific Fields (Required for Agent ADRs)

### Agent Name

autoplan (skill-layer router) and orchestrator (coordinator-role agent)

### Overlap Analysis

| Existing Agent | Capability Overlap | Overlap % | Differentiation |
|----------------|-------------------|-----------|-----------------|
| orchestrator vs autoplan | Both classify a request and select a downstream target | ~40% (classification and routing) | autoplan routes across the whole catalog at the skill layer and fires implicitly; orchestrator coordinates specialist agents end-to-end at the agent layer with a blocking session gate and synthesis |

### Entry Criteria

| Scenario | Priority | Confidence |
|----------|----------|------------|
| Vague request naming no skill ("do it", "figure this out") | P1 | High: enters through autoplan |
| Multi-domain or multi-agent execution needing handoffs and synthesis | P1 | High: autoplan routes to orchestrator |
| User names a specific skill or lifecycle command | P0 | High: neither router; invoke directly |

### Explicit Limitations

1. autoplan MUST NOT coordinate specialist agents or manage multi-agent
   handoffs; it routes and defers to orchestrator for that.
2. orchestrator MUST NOT invoke autoplan; it is a routed-to destination, not a
   front door.
3. This ADR documents the boundary; it does not add a mechanical gate to
   enforce it. Enforcement is a tracked follow-up.

### Success Metrics

| Metric | Target | Measurement |
|--------|--------|-------------|
| Routing ambiguity reports (issues like #2867) | 0 new after adoption | Issue tracker search over 90 days |
| Duplicated classification drift | No divergence between the two surfaces' documented boundary | Review at each edit of either surface |
| End-to-end delivery quality | No regression vs current | #2859 end-to-end eval fixtures |

## Correction, 2026-08-20: tier vocabulary retired (issue #5130)

Issue #5130 deleted the four-tier Expert/Manager/Builder/Integration agent
hierarchy and replaced the `tier:` frontmatter key with a descriptive `role:`
key. This ADR described orchestrator in that retired vocabulary, so the text
was corrected here in the same change. **The decision is untouched.** autoplan
remains the front-door router and orchestrator remains the routed-to
multi-agent coordinator; nothing in Decision or Explicit Limitations changed.

What changed, and it is not all one kind of edit:

1. **Ground-truth correction.** The prose said orchestrator carries
   `metadata.tier: manager`. Its shipped frontmatter is `metadata.role:
   coordinator` (`.claude/agents/orchestrator.md`, `src/claude/orchestrator.md`).
   The old text named a field that no longer exists.
2. **A rationale clause re-grounded, not renamed.** Option C was rejected on
   three grounds, one of which was "breaking the manager-tier boundary". A
   straight rename to "coordinator-role boundary" was **rejected** as a fix,
   because `.agents/AGENT-SYSTEM.md` section 2.5 now states that `role`
   "grants and withholds nothing at runtime", and a boundary that grants
   nothing cannot be broken; the rename would have produced a clause that is
   false by the new section's own definition.

   The clause went through two replacements, and only the second survives.
   The first read "breaking the skill/agent boundary", which is true but still
   argues from a boundary rather than a cost. The second, which is what row C
   now carries, names the concrete consequence instead: a skill would own
   agent-layer handoff and synthesis, so orchestrator's blocking session-start
   checklist would sit in a surface that fires implicitly on `do it`. That is
   checkable against the two surfaces rather than resting on a boundary the
   reader has to take on faith. **Option C is still rejected and the vote is
   unchanged.**
3. **Two ordinary-word uses of "tier" are left alone**: the Cynefin complexity
   tier and the opus model tier. Those are externally anchored vocabularies this
   repository does not own, and renaming them would be scope creep dressed as
   consistency.

   The skill-versus-agent axis is a third case and is **not** left alone. An
   earlier revision of this note said it was. Four lenses in the second
   `adr-review` run found the result incoherent: the first pass had converted
   that axis to "layer" at lines 110 and 212 while leaving "tier" at 56, 94,
   123, 130, and 206, so line 212 read "at skill tier ... at the agent layer"
   inside one sentence. It is now "layer" throughout, and
   `.claude/skills/autoplan/SKILL.md` moved with it so the record and the
   surface it governs do not desync.

Lines corrected: 36, 79, 110, 111, 123, 206, 212, **seven phrases in all**.

The count took three passes to get right, which is worth recording because the
miscount kept surviving the prose that reported it. PR #5177's original
disclosure listed 36, 79, 111, 123, and 206 and **missed 212**; the `adr-review`
analyst pass found 212. Lines 110 and 111 were corrected later, in `d5453ca8a`.
An earlier revision of this note then said "six phrases in all" and omitted 111
from its own list, while the debate log's table listed all seven rows under a
sentence that also said six. Copilot caught the table-versus-count mismatch.
Both now say seven and both enumerate the same seven lines.

**Review provenance. Two `adr-review` debates ran on 2026-08-20, in separate
sessions, concurrently and unaware of each other.** They used different rosters
and reached different verdicts, and both records are kept:

- `.project-toolkit/critique/5130-tier-hierarchy-removal-debate-log.md`: 4 ACCEPT,
  1 DISAGREE-AND-COMMIT, 2 BLOCK. Found two P0s, including a `security: 2` vote
  weight attributed to ADR-009 that the ADR does not contain
  (`grep -c -i security` on ADR-009 returns 0). Its architect `BLOCK` on the
  absence of an ADR recording the tier removal is **discharged**:
  `.project-toolkit/architecture/ADR-098-agent-role-metadata-replaces-tier-hierarchy.md`
  is that record, and it went through two further review rounds of its own.
- `.project-toolkit/critique/ADR-078-debate-log.md`: six agents, 3 ACCEPT,
  3 DISAGREE-AND-COMMIT, 0 BLOCK. Found the half-converted vocabulary above, a
  Rationale that cited `role:` as evidence for a routing constraint this same
  change declares non-enforcing, and Implementation Notes naming a generator
  that does not write the file it claims to regenerate.

Neither run is a ratification of the other. The second missed both P0s the
first caught; the first missed all three findings the second caught. That the
two disagree is the useful part of having both, and it is the strongest
available evidence that a single green debate proves less than it appears to.

This note exists because the first debate's architect pass required the
withdrawal in item 2 to be auditable rather than silent: a rewritten rationale
with no record of what was retired is the failure mode the ADR log exists to
prevent.

## Amendment 2026-12-04: the orchestrator agent is retired

Decision-maker: rjmurillo. Owner decision D4 (before 2026-12-04): remove unused agents, and the orchestrator is one. Owner decision D3 (2026-12-04): the retrospective agent removal folds into the same change.

### Context

The Decision above names two layers: `autoplan` routes, `orchestrator` coordinates specialists. The owner usage survey of 2026-12-01 (a local analysis, not in the repository, so owner-reported) found 4 orchestrator invocations in 2 sessions through 2026-11-20, and that the owner calls `critic` and `independent-thinker` more often than the orchestrator. The orchestrator is one of 19 rendered agent files in `src/claude/agents/` on `origin/main` 49eef33d6 (2026-12-04). Each agent costs listing bytes in every session, and 14 other rendered agent files name the orchestrator in their body, so it also adds drift surface. Thirteen of those 14 survive the retirement, since the retrospective agent leaves with it. The survey covers the owner's own sessions only. It says nothing about consumers of the shipped plugin, and the owner accepts that scope: the decision is an owner decision, not a measured consumer result. The retrospective agent has no usage figure of its own, so its retirement rests on owner preference (D3) and on the skill already owning the rubrics.

### Decision

1. **The orchestrator agent is retired.** `templates/agents/orchestrator.shared.md`, its partial, and the rendered and platform copies leave the tree. The record "autoplan routes; orchestrator coordinates specialists" is replaced by: **autoplan routes; the session invokes specialists directly.** The sentence "Orchestrator never invokes autoplan" no longer applies, because no orchestrator exists.
2. **autoplan and direct specialist invocation replace the orchestrator.** `autoplan` keeps the lifecycle chain (spec, plan, build, test, review, ship) and its single-destination routing. A request that the orchestrator would have taken (multi-domain, cross-cutting) routes to the lifecycle chain by size tier. The main session calls the named specialist agents itself and synthesizes their results.
3. **Each retained orchestrator duty has a named owner after retirement. Dropped duties are listed.**

| Orchestrator duty (section of `orchestrator.shared.md`) | Owner after retirement |
|---|---|
| Session Start (Blocking) checklist: Serena active, read `.agents/AGENT-INSTRUCTIONS.md` | The session-start gates apply in sessions that load the repository's `AGENTS.md` (Gates, S column). `AGENTS.md` states that `.mcp.json --project` activates Serena at start. The orchestrator's explicit read of `.agents/AGENT-INSTRUCTIONS.md` is dropped. |
| Target Recon (Before Triage) | `autoplan` Phase 0 (Recon the target), which already exists. |
| Complexity classification, Routing Algorithm, Agent Capability Matrix | `autoplan` Phase 1 and Phase 2 and its route table, plus `skills/autoplan/references/cynefin-classifier.md`. |
| Model, Effort, and Cost Routing | `AGENTS.md` Cost and Effort lines. `autoplan` stops pointing at the orchestrator section for model tier. |
| Handoff Contract and Analyst evidence handoff | The caller briefs a specialist directly. `references/orchestrator-analyst-handoff.md` moves into the analyst surface or is deleted by the removal change. |
| Synthesis Protocol | The main session. |
| Resume Check, Context Maintenance, Anti-Drift | The main session maintains the durable handoff under `universal.md` (Session continuity). Before resuming a state change, it compares recorded repository identity and artifacts with live state and stops on unresolved disagreement. It owns drift recovery and records the new plan and evidence before resuming. The orchestrator-specific reference is retired. |
| Completion Gate (Blocking), Pre-Close Sequence | The Task Completion Contract in `core.md`, the `review` and `ship` skills, and `pre_pr.py`. |
| Reference Loading, Reasoning Protocol, Core Behavior | Dropped with the agent. `autoplan` Phase 1 and Phase 2 own classification, and the main session owns synthesis. |
| Orchestration Budget | The delegation cap and wave sizes are dropped. The main session owns the wave rule against repository-wide Git operations and concurrent writers to the same file. The removal change records the rule in `core.md` for sessions that load repository rules and carries it inline at affected shipped skill entry points, including `autoplan` Phase 3, using the inline channel that ADR-130 (`proposed`, not implemented) measured. ADR-130 lists `autoplan` as a deferred skill, so the removal change must show that the Phase 3 addition passes the skill size ceiling and the ADR-127 gate. A plugin call that loads no skill receives no shared rule. The main session follows the `core.md` Task Completion Contract where it loads. |
| Reliability Principles | The main session passes the context each specialist needs and records routing decisions and reasons in the handoff. It checks for duplicate work and verifies that repeating a delegation is safe before retrying a transient failure under `core.md` Failures. It uses a documented fallback when the primary route is ruled out and reports any evidence gap. |
| Output Bounds | The orchestrator's phase-specific line, sentence, and word limits are dropped. |
| Context Budget Management | The main session reviews each specialist's result as it arrives, tracks unfinished work, and records the next step in the per-issue handoff when work must resume in another session. If it delivers a partial synthesis, it names the missing results and why they were omitted. The orchestrator-specific checkpoint schedule is dropped. |
| Failure Path | The main session follows the `core.md` Task Completion Contract when a completion item fails, and records the reason in the transcript and handoff. It validates any staged or supplied session log and corrects and revalidates a failing staged log. The Resume Check row covers drift recovery. |
| Constraints | The restrictions on the orchestrator implementing, designing, or reviewing work and on it calling `autoplan` are dropped with the agent. `autoplan` owns initial routing for requests that name no skill. |
| Tools | The orchestrator's tool list is dropped. The main session selects specialists with the tools the work requires and records an evidence gap when a capability is unavailable. |
| When to Produce vs When to Route | `autoplan` owns size-tier routing. The main session decides which tasks to delegate and whether independent work can run in parallel. |
| Hook Feedback | The main session reports the tool and denial reason, makes at most one adjustment that respects the hook, and escalates an unexpected denial of specialist delegation. The hook result grants no authorization. The orchestrator-specific reference is retired. |
| Anti-Patterns and routing evidence | The orchestrator's standalone anti-pattern and routing-evidence references are retired. The main session owns verification and synthesis, and records evidence for routing decisions in the handoff under Reliability Principles. |

4. **The retrospective agent is retired with it.** The `retrospective` skill stays and owns the phases (data gathering, insights, diagnosis, decision, learning extraction, persist). The skill already states that it owns the long-form rubrics the agent loads (`templates/skills/retrospective.SKILL.md.tmpl:40-42`). The removal change edits the template lines that name the agent (`:42`, `:265`). The retrospective agent has no case tree, so deleting it is not gated.
5. **ADR-065 is closed as moot.** ADR-065 (`status: proposed`, 2026-05-29) governs the orchestrator as a deterministic router and retry policy. It was never accepted and its subject is retired by this decision. This amendment sets ADR-065 to `status: rejected` with a pointer here. It is not superseded, because nothing replaces its retry-policy design. Any future retry policy needs a new ADR. Its Prior Art and debate material stay in the file as history.
6. **Rejected alternatives in the original record stay as written.** Option B (fold autoplan into orchestrator) and option C (fold orchestrator into autoplan) are not revived. This amendment is a fifth option: keep autoplan, drop the orchestrator.

7. **Effective date.** The retirement takes effect when the removal change merges. Until then the orchestrator stays shipped, the Decision above describes the layering, and `implemented` stays `true` for that layering. The removal change also retargets or retires the gates and rules that cite ADR-065 as authority: `scripts/validation/check_orchestrator_vocabulary.py`, `scripts/validation/check_agent_delegation.py:64` (`DELEGATORS`), `scripts/validation/check_agent_success_criterion.py`, the "Agent Success Criterion (src/claude/agents)" gate in `scripts/validation/pre_pr_sequence.py`, and `templates/rules/claude-agents.md:133`. Non-binding citations in `scripts/validation/success_criterion.py` and `docs/agents/orchestrator.md:86` move or go with it. It deletes the `.claude/agents/orchestrator.md` and `.claude/agents/retrospective.md` symlinks with their targets.

### Alternatives considered for the amendment

| Alternative | Pros | Cons | Why not chosen |
|---|---|---|---|
| E. Retire the orchestrator, keep autoplan (chosen) | Removes one router, and removes the stale cross-references in each surviving agent body the removal change edits (up to 13; the seven gated bodies need receipts, see below); matches how the owner works | The blocking session-start and completion gates lose an agent-level carrier | Gate duties already live in `AGENTS.md`, `core.md`, and `pre_pr.py` |
| F. Keep the orchestrator, shrink its prompt | No gate-eligible edits to other agents | Keeps a surface the owner reports using 4 times in 2 sessions; keeps the two-router ambiguity of #2867 | Owner decision D4 |
| H. Deprecate first, then remove | Consumers of the shipped agent get a warning window | Adds a release cycle for an agent the owner reports using 4 times in 2 sessions; the agent files stay in git history, so removal is reversible | Owner decision D4 chose removal; reversal needs only a revert of the removal change |
| G. Move orchestrator into the autoplan skill as a reference | One coordinator surface | Option C's objection stands: a skill that fires on `do it` would own blocking handoff and synthesis | Rejected in the original record, and no new evidence reopens it |

### Consequences

Positive: one fewer router; each surviving agent body that the removal change edits loses a dangling handoff target (up to 13; the seven gated bodies depend on receipts); listing bytes drop by 236 B for the orchestrator (survey figure, 2026-12-01) before the retrospective agent is counted.

Negative: the orchestrator's blocking session-start and completion gates no longer exist as agent text, so a session that skips `AGENTS.md` loses them. Multi-agent runs lose a documented synthesis owner other than the main session. The retirement is reversible: the templates and rendered files stay in git history. The cost of the paid receipts for seven agents is not estimated here; the owner chooses between carrying them and leaving the dangling words.

**ADR-127 and ADR-057 consequence (measured at `origin/main` 49eef33d6, 2026-12-04, probe in a throwaway checkout):**

- Deleting `src/claude/agents/orchestrator.md`, `src/claude/agents/retrospective.md`, and `evals/agents/orchestrator/` does not fire the ADR-127 agent-rewrite gate. `check_skill_rewrite_evidence.py` returned 0 findings, 0 gated, because a deleted agent has nothing to evaluate. The retrospective agent has no `evals/agents/` tree.
- Removing the orchestrator references from analyst, architect, code-simplifier, critic, implementer, qa, and security rendered bodies changes a rendered agent file that has an `evals/agents/<agent>/` case tree. That is gated: seven agents need paid eval receipts and an owner read. A probe edit of `qa.md` failed with "no pass directory added by this change holds a receipt.json and aggregate-result.json".
- Deleting `evals/agents/orchestrator/` changes the hash bound in `evals/agents/owner-read.json`, so the owner must re-read before any paid pass.
- No exemption, retirement receipt, or ADR-057 amendment item for retiring an agent exists. This amendment does not create one. The removal change carries the receipts for any edited gated bodies. If it leaves any of the seven bodies unedited, the Handoff Contract must remain reachable to every retained prompt that requires it before the orchestrator source is deleted. Old names can stay until the gated edits land.
- The `autoplan` and `retrospective` skill templates declare no `driver` shape (ledger row 17), so their edits fall outside the driver prompt-surface trigger. Check the removal change for the separate receipt-tree and moved-lines triggers.
- Agents that have no case tree (comment-analyzer, devops, high-level-advisor, independent-thinker, merge-resolver, roadmap) are not gated when edited.

### Implementation

This amendment lands as a documentation change. The removal of templates, rendered files, platform copies, docs, tests, the `autoplan` orchestrator rows, the matrix and fixture entries, and the `AGENTS.md` lines that route to the orchestrator is a separate change, gated as above. `AGENTS.md` names the orchestrator on four lines (`Skills` `multi -> orchestrator`, `Delegate` `non-trivial->orchestrator`, `Cost` `(see orchestrator)`, `Tiers` `delegation contract -> orchestrator`, checked at `origin/main` 49eef33d6, 2026-12-04). The removal change retargets them to `autoplan` and the specialist agents, so no always-loaded line routes to a retired agent. The duty table names `AGENTS.md` as the owner of the session-start gates and of Cost and Effort, so the `Cost` line must stop pointing back at the orchestrator before the removal merges. This amendment does not edit `AGENTS.md`. The matrix check (`build/scripts/validate_agent_matrix_refs.py`) must pass on that change in every scanned tree. In the same change, move the original Implementation Notes' citations to deleted files into the historical record or retarget them to surviving paths to satisfy the ADR lifecycle check.
