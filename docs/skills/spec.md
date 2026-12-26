# spec

Turns a problem into testable requirements with acceptance criteria, then into linked REQ, DESIGN, and TASK spec files. Two gates run first: a first-principles gate that asks whether the work should exist, and a memory-first gate that searches prior art. A bundled validator checks the frontmatter of every spec file.

## When to use it

- You have a problem statement or issue and need requirements that can be judged pass or fail.
- You say `spec this out`, `what should we build`, `define the requirements`, or `turn this into acceptance criteria`.
- You have a feature description or a finished PRD and want REQ, DESIGN, and TASK files. Say `generate spec`, `formalize requirements`, or `create requirements/design/tasks`.
- You are about to run [`plan`](plan.md).

## When not to use it

- You want requirements sequenced into milestones: use [`plan`](plan.md).
- You want code: use [`build`](build.md).
- You want a PRD or explainer written for people to read, not testable requirements: use the [`technical-writing`](technical-writing.md) skill.

## Quick start

In Claude Code, after a plugin install, run:

```text
/project-toolkit:spec Add rate limiting to the API
```

In a Claude Code session inside a checkout of this repository, drop the prefix: `/spec`. In GitHub Copilot CLI, name the skill with a slash in your prompt, such as `Use the /spec skill to ...`. The argument can be a problem statement or an issue number. With no argument, the skill asks what problem to solve and does not proceed without one.

First it asks six forcing questions. Answer them with specifics, because later steps read your answers verbatim.

To start from a finished PRD, run the command below. The skill still runs Step 0 and Step 0.5 before it writes the spec files:

```text
/project-toolkit:spec generate spec for the password reset feature in docs/prd-password-reset.md
```

The skill reads the bundled schema, writes the files, and runs the validator on each one.

## What you get

A structured requirements document that mirrors the PRD schema. Sections include:

- Problem statement, user stories, ontology, and data model
- Integrations, failure modes, security, and observability
- Acceptance criteria: numbered, in EARS syntax, each independently pass or fail
- Out of scope, deferred items, and open questions
- CVA summary (what is common, what varies)
- Buy-vs-build decision, or `N/A (bug fix / doc / refactor)`
- Complexity classification: engineering tier 1 to 5, plus problem domain (Clear, Complicated, Complex, Chaotic)
- Operating Model Context (Tier 5 only) and ADR cross-reference (Tier 4 and 5 only)

Step 6 writes the durable spec files. The final report has:

1. An artifact table (type, id, title, location).
2. A traceability summary (REQ to DESIGN to TASK).
3. The validator result for every file.
4. An effort estimate (complexity counts and total hours).
5. A recommended next step: `critic` to review, `architect` to validate the design, or `implementer` to start `TASK-001`.

| Tier | Format | Location |
| --- | --- | --- |
| Requirements | EARS | `.project-toolkit/specs/requirements/REQ-NNN-{kebab-case-title}.md` |
| Design | Technical spec | `.project-toolkit/specs/design/DESIGN-NNN-{kebab-case-title}.md` |
| Tasks | Atomic work items | `.project-toolkit/specs/tasks/TASK-NNN-{kebab-case-title}.md` |

Hand-off (ADR-123): Writes `requirements-spec`, `design-spec`, and `task-spec` in Step 6. Next: [`plan`](plan.md). `metadata.inputs` and `metadata.outputs` in the skill's frontmatter declare the same data.

## Advanced use

**Step 0: first-principles gate.** This step is blocking and runs before any clarification. You answer six questions in order and the answers are written to a `## Step 0 First Principles` block with `### Q1` to `### Q6` subheads:

| Label | Question |
| --- | --- |
| Q1 Demand Reality | Who has explicitly requested this? |
| Q2 Status Quo | What is the exact workaround today, step by step? |
| Q3 Desperate Specificity | Who or what is most blocked right now, and on what? |
| Q4 Narrowest Wedge | What is the smallest deliverable that unblocks Q3? |
| Q5 Observation | What production signal proves the gap exists? |
| Q6 Future-fit | If the system grows 10x, is this still worth having? |

While the architecture is still open, a reframing check runs with Q2. End the Q2 answer with one of: `Reframing: skipped (<reason>)`, `Reframing: automation only`, or `Reframing: capability invention, check: <falsifiable signal>`. The pass criteria and kill criteria live in [`spec-step0-gates.md`](../../src/claude/skills/spec/references/spec-step0-gates.md).

**Step 0.5: memory-first gate.** Searches prior art before new spec work. It halts when the blast-radius count meets the mode threshold (2 or more in human mode, 3 or more in auto mode), or when a risky change type (such as removing an ADR constraint) has no prior record or citation. The full trigger list is the halt criteria table in [`spec-prior-art-schema.md`](../../src/claude/skills/spec/references/spec-prior-art-schema.md). Check 9e can also halt a Tier 5 spec that contradicts the elicited operating model. Finding that prior work already answers the question does not halt it. Read [`references/step-0-5-memory-gate.md`](../../src/claude/skills/spec/references/step-0-5-memory-gate.md) before running it, because the halt conditions are the point.

**API contract check.** This check runs after Step 0.5. It applies when the work changes the public API of a .NET library that others reference, or an HTTP contract with outside callers. The skill reads the matching reference in [`software-engineering-library`](software-engineering-library.md) before it writes a requirement. The contract, one house style, and the compatibility effect then become requirements.

**Evaluation axes.** Problem clarity, requirement testability, completeness, traceability (REQ to DESIGN to TASK), and feasibility.

**Step 6: spec files.** Step 6 follows [`spec-generator.md`](../../src/claude/skills/spec/references/spec-generator.md), a reference the skill reads in full before it writes any spec file. It carries the EARS rules and the schema gate. The validator command sits in Step 6 of `SKILL.md`, because Claude Code expands the plugin-root token there and not in a reference. Each requirement uses one behavior in this shape:

```text
WHEN [trigger]
THE SYSTEM SHALL [behavior]
SO THAT [rationale]
```

Acceptance criteria are pass/fail checkboxes. Vague words such as "appropriate" and "reasonable" fail the check.

Allowed frontmatter values:

| Field | Applies to | Allowed values |
| --- | --- | --- |
| `type` | all | `requirement`, `design`, `task` |
| `status` | requirement, design | `draft`, `review`, `approved`, `implemented`, `rejected` |
| `status` | task | `todo`, `in-progress`, `blocked`, `done`, `cancelled` |
| `priority` | all | `P0`, `P1`, `P2` |
| `category` | requirement | `functional`, `non-functional`, `constraint` |
| `complexity` | task | `XS`, `S`, `M`, `L`, `XL` |

IDs use `REQ-NNN`, `DESIGN-NNN`, and `TASK-NNN` with three digits. Design files must set both `status` and `priority`. Task sizes: `XS` is 1 to 2 hours, `S` 2 to 4, `M` 4 to 8, `L` 8 to 16, and `XL` is 16 or more (split it before starting).

When Step 1 passes an OntologyFragment, the skill uses its canonical names for entities and adds an `## Ontology` section to every requirement. It does not invent entity names. For standard features (password reset, CRUD) it writes directly and flags assumptions. For a vague request such as "make it faster", it pushes back and asks for measurable targets first. For external-facing features it asks about auth, scope, rate limits, and schema versioning. It runs the [`technical-writing`](technical-writing.md) skill's prose self-check procedure before emitting prose. Reference file: [`spec-schemas.md`](../../src/claude/skills/spec/references/spec-schemas.md).

**Scripts.** Three helpers ship inside the skill. Run them from the root of a checkout:

```bash
uv run python .claude/skills/spec/scripts/redact_secrets.py --help
uv run python .claude/skills/spec/scripts/metrics_writer.py --help
uv run python .claude/skills/spec/scripts/validate_spec_frontmatter.py specs/REQ-001.md specs/DESIGN-001.md
```

| Script | Purpose | Exit codes |
| --- | --- | --- |
| `redact_secrets.py` | Redacts secrets from Step 0 and Step 0.5 tally text before any durable write. Takes an optional `file` argument, or reads stdin. | `0` success, `2` usage or read error |
| `metrics_writer.py` | Appends one tally line. Takes `--path PATH` plus `--line LINE` or `--stdin`. Refuses a symlinked target or a path outside the working directory. | `0` appended, `1` refused, `2` usage error |
| `validate_spec_frontmatter.py` | Takes one or more spec files, is read-only, and prints one `[PASS]` or `[FAIL]` line per file. | `0` all valid, `1` one or more validation failures, `2` no input or an unreadable file |

The redaction step is blocking: if it fails, do not write. The validator is blocking too: Step 6 does not report completion until it exits 0.

**Chaining.** The skill calls the requirements interview mode of [`plan`](plan.md), [`threat-modeling`](threat-modeling.md), [`slo-designer`](slo-designer.md), the Cynefin classification in [`autoplan`](autoplan.md), and [`pre-mortem`](pre-mortem.md) at named steps. It calls [`adr-generator`](adr-generator.md) at Tier 4 and 5, and [`work-operating-model`](work-operating-model.md) at Tier 5. Run [`plan`](plan.md) next.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [`plan`](plan.md): the next lifecycle step.
- [`technical-writing`](technical-writing.md): its prose self-check procedure audits prose before Step 6 writes it.
- [`critic`](../agents/critic.md): reviews the specs.
- Source: [`SKILL.md`](../../src/claude/skills/spec/SKILL.md)
- Reference: [`spec-generator.md`](../../src/claude/skills/spec/references/spec-generator.md)
- Reference: [`step-0-5-memory-gate.md`](../../src/claude/skills/spec/references/step-0-5-memory-gate.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
