# work-operating-model

Interviews you in five layers to find out how a team really works: rhythms, decisions, dependencies, institutional knowledge, and friction. You get a structured operating model as JSON that other agents can read. It also runs the 20-minute world-model diagnostic, which maps a team to a world-model paradigm and finds where automated judgment should stay with people.

## When to use it

- You need a baseline of team practice before an ADR, a retrospective, or a scope decision.
- You want to tailor an agent or skill to a team's real cadences and decision rights.
- Planning keeps stalling because nobody has the context on how the team operates.
- You are choosing knowledge infrastructure (vector DB, ontology, telemetry pipeline) and want to check paradigm fit before you invest.
- Your organization is adopting agent-driven workflows and needs to know where automated judgment is safe.
- Leadership thinned a management layer and wants to know where editorial judgment lives now.
- You say `elicit operating model`, `interview team operating model`, `how does this team actually work`, `resume operating model interview`, or `validate operating model`.
- You say `run the world model diagnostic`, `audit our world model`, `which world model architecture fits us`, `audit where we automate judgment`, or `what should we build first for a world model`.

## When not to use it

- Questions about code, not people and process: use the [`analyst`](../agents/analyst.md) agent instead.
- A strategic narrative for an outside audience: use the [`technical-writing`](technical-writing.md) skill instead.
- A look back at a bounded past period: use the [`retrospective`](../agents/retrospective.md) agent instead.
- A per-PR code or design review: use the [`analyst`](../agents/analyst.md) or [`architect`](../agents/architect.md) agent.
- Product strategy or roadmap priorities: use the [`roadmap`](../agents/roadmap.md) agent.

## Quick start

This skill has no short slash command, so the agent usually loads it for you. In Claude Code you can still type `/project-toolkit:work-operating-model`. The agent loads it when your request matches. To ask for it by name, say:

```text
Use the work-operating-model skill to interview me about how the platform team works, and write the result to operating-model.json.
```

The skill confirms scope (team name, what the team owns, size), then asks one layer at a time. After each layer it summarizes back and asks you to confirm. At the end it writes the JSON and validates it.

## What you get

The JSON file is `<workspace>/operating-model.json`. You choose the workspace. The JSON is canonical. The skill can also write `USER.md`, `SOUL.md`, and `HEARTBEAT.md` as readable views derived from it.

| # | Layer | Question | Output section |
| --- | --- | --- | --- |
| 1 | Rhythms | When does work happen, and on what cadence? | `rhythms` |
| 2 | Decisions | Who decides what, and how is it recorded? | `decisions` |
| 3 | Dependencies | Who do you wait on, and who waits on you? | `dependencies` |
| 4 | Institutional knowledge | What lives in someone's head and not in a doc? | `institutional_knowledge` |
| 5 | Friction | What is broken or slow that the team has accepted? | `friction` |

Every item is tagged `documented` (with a link) or `tacit` (with the source person). A disagreement between sources is recorded as a finding, not an error.

## Advanced use

### Minimum valid document

- `schema_version`: `"1.0.0"`
- `team`: an object with `name`
- `rhythms`, `decisions`, `dependencies`, `institutional_knowledge`, `friction`: each an object (may be empty if the layer was skipped)
- `metadata`: an object with `interview_date` (`YYYY-MM-DD`), `interview_status` (`in_progress` or `complete`), and `completed_layers` (a list)

Skip a layer only when the team cannot answer it, and record the gap in `metadata.skipped_layers` with a reason.

### Validate

Run the validator from the root of a checkout of this repository:

```bash
uv run python .claude/skills/work-operating-model/scripts/validate_operating_model.py operating-model.json
```

It takes a path (use `-` to read stdin). The flag `--skip-path-validation` skips the path containment check and is for tests only.

| Exit code | Meaning |
| --- | --- |
| `0` | The document conforms to the schema |
| `1` | The document breaks the schema or is not valid JSON |
| `2` | Bad arguments or unreadable input |

### Resume an interview

Say `resume operating model interview`. The skill reads the existing JSON and builds the set of resolved layers from `metadata.completed_layers` plus the `layer` property of each entry in `metadata.skipped_layers`. It continues from the first layer, in table order, that is not in that set. It never re-asks a skipped layer. If every layer is resolved, it sets `metadata.interview_status` to `complete`.

The skill does not silently rewrite an earlier layer. To change an answer, it opens the discussion, updates the section, and appends to `metadata.revisions`.

Operating models drift. Re-validate quarterly and update `metadata.interview_date`.

Downstream agents that read the output include [`architect`](../agents/architect.md), [`roadmap`](../agents/roadmap.md), and [`orchestrator`](../agents/orchestrator.md). The [`spec`](spec.md) lifecycle skill uses it in Step 1 for a Tier 5 PRD.

Reference files: [`world-model-diagnostic.md`](../../src/claude/skills/work-operating-model/references/world-model-diagnostic.md) holds the diagnostic procedure. [`layer-questions.md`](../../src/claude/skills/work-operating-model/references/layer-questions.md) lists the prompts per layer. [`entry-contract.md`](../../src/claude/skills/work-operating-model/references/entry-contract.md) holds the full JSON schema.

## World-model diagnostic

When you ask to run the world model diagnostic, the skill reads `references/world-model-diagnostic.md` in full and follows that procedure. Ask for an operating model interview to start the five-layer interview above.

### What you get from the diagnostic

The final assessment covers, in order:

1. Company case.
2. Paradigm fit.
3. Five-principle readout.
4. Boundary-layer status.
5. Top simulated-judgment exposures.
6. Starting sequence.
7. Confidence markers.
8. Shift since the last run, if a prior diagnostic is in memory.

Every conclusion carries one label: `Firm finding` (directly supported by your answer or a confirmed record), `Inference` (synthesis from evidence), or `Open question` (missing evidence that affects the recommendation).

The output uses these sections: `Firm Findings`, `Inferences`, `Open Questions`, `Paradigm Fit` (paradigm, plus boundary status of `explicit`, `implicit`, or `missing`), and `Recommended Build Order` (first, second, third). A JSON variant with the field names `firm_findings`, `inferences`, `open_questions`, `paradigm`, `boundary_status`, and `build_order` is acceptable when a tool consumes it.

### Diagnostic procedure

#### Phases

1. Orientation: the diagnostic checks memory for earlier diagnostics, states what it will do, and states where it will save results.
2. Intake: company size, industry, error cost, the top three to five data sources ranked by fidelity, where decisions and editorial judgment live, removed management layers, how outcomes are recorded, and how long durable systems have run.
3. Classification: a provisional paradigm until the boundary audit finishes.
4. Boundary audit: five to ten flows (top five if time is short). For each flow it records source, consumer, current human editor, a classification of `act on this` or `interpret this first`, the reason, what breaks if the editor disappears, and an exposure level of `high`, `medium`, or `low`.
5. Final assessment.

#### Paradigm mapping

| Company type | Paradigm |
| --- | --- |
| Under 100 people, strong senior team | `vector database` |
| Enterprise, regulated, or operationally complex | `structured ontology` |
| Platform business with high-fidelity signal such as transactions or telemetry | `signal-fidelity` |
| Knowledge-work company (conversations, docs, soft context) | `vector database`, paired with boundary-layer work first |

When cues conflict, the skill weighs highest-fidelity signal first, then the cost of a bad interpretive decision, then the amount of senior human judgment available to absorb errors.

#### Five-principle evaluation

| Principle | Classifications |
| --- | --- |
| Signal fidelity | `clear`, `mixed`, `low` |
| Earned structure | `earned`, `partially earned`, `imposed` |
| Outcome encoding | `present`, `partial`, `missing` |
| Organizational resistance | `byproduct`, `mixed`, `manual` |
| Time in system | `running`, `starting`, `not started` |

#### Rules the diagnostic follows

- No numeric readiness score.
- The boundary layer stays central. Database choice comes after boundary clarity.
- It audits actual flows, not aspirational diagrams, and asks you to rank signal sources.
- It does not pretend judgment is automated when interpretation still lives in people.

#### Persistence

Unless you decline, the diagnostic saves three entries to repository memory, keyed by company slug: `diagnostic-{company-slug}-intake`, `diagnostic-{company-slug}-boundary`, and `diagnostic-{company-slug}-assessment`. If you prefer files, it writes date-prefixed notes under the project's `analysis/diagnostics/{company-slug}/` folder.

> [!NOTE]
> Serena memory writes go to the checkout where the Serena server started. From a linked worktree, the skill does not write memory. It returns the content to the parent session instead.

The diagnostic has no scripts. Companion skills named in the source: the five-layer interview above after the diagnostic, [`panning-for-gold`](panning-for-gold.md) when it surfaces unstructured brain dumps, and the [`technical-writing`](technical-writing.md) skill's codebase documenter procedure for an engineering-organization follow-up.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [`panning-for-gold`](panning-for-gold.md): extracts threads from unstructured brain dumps.
- [`technical-writing`](technical-writing.md): its codebase documenter procedure runs the documentation pass for engineering organizations.
- [`analyst`](../agents/analyst.md): code and repo investigation.
- [`retrospective`](../agents/retrospective.md): bounded past periods.
- [`spec`](spec.md): calls this skill for Tier 5 PRD context.
- Source: [`SKILL.md`](../../src/claude/skills/work-operating-model/SKILL.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
