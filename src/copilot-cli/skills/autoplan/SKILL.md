---
name: autoplan
version: 0.1.0
description: "Route any request to the right skill, command, or agent chain. Use for `/autoplan`, `do it`, `handle it`, or a request that names no skill. Do NOT use when the user names a skill."
license: Apache-2.0
metadata:
  capability:
    kind: orchestrator
    status: active
  inspiration: gstack /autoplan (garrytan/gstack autoplan/SKILL.md.tmpl)
  routing:
    role: front-door
    invoker: harness
    trigger: the harness selects autoplan for a concrete request that names no skill
    user-facing: true
---

# Autoplan

One lazy entry point for the whole catalog. Classify the request, route it,
apply defaults, and only stop for decisions that are genuinely the user's.

**Boil the Lake.** A brief ends shipped (the full change, merged at the reviewed head when asked) or killed (false premise or already done: record why, close the item). In the brief, act without asking: pick a safe option, fix findings and red checks, commit, push, open the PR. A round cap or warning marker stops only where this skill says so; else fix, review afresh, go on. Ask only for a destructive or irreversible step, work outside the brief, a credential, a required approval, a fact only the user has, or a decision the user or this skill reserves.

## Identity

This router's stable identity is `project-toolkit:autoplan`. `/autoplan`
stays the local alias inside this repository; nothing is renamed
(REQ-039 criterion 10, DESIGN-037).

| Context | Name the model sees | Contract selected |
|---|---|---|
| This repository, `.claude/skills` | `autoplan` | this router |
| Packaged plugin | `project-toolkit:autoplan` | this router |
| Mixed catalog with gstack | `project-toolkit:autoplan` and `gstack:autoplan` | router by qualified name; gstack's own review pipeline only by its qualified name |

gstack ships an unrelated skill also named `autoplan` (a four-phase
CEO/design/engineering/DX review pipeline). Never invoke a bare `autoplan` in
a mixed catalog expecting this router; use the qualified name. This router
never selects the gstack pipeline by an unqualified request, because that
skill carries no `intents` for this router's long-tail resolver to match.

## Triggers

| Trigger Phrase | Operation |
|----------------|-----------|
| `/autoplan` followed by the request text | Classify and route the request |
| `do it` | Classify and route the current request |
| `handle it` | Classify and route the current request |
| `figure this out` | Classify, then report the route before running |
| `your call` | Classify, then report the route before running |

The router also fires implicitly. Any concrete request that names no skill
routes through the table below instead of defaulting to a bare answer, for
example "why is CI failing", "investigate the flaky test", or "redo the login
fix properly".

The phrases come from this repo's session history: continue, proceed,
investigate, fix the X, do it, handle it. Continue and proceed are not hard
triggers: they resume the in-flight work, so they route to whatever is already
running instead of re-classifying.

## Precedence

Apply in this order (REQ-039):

1. An explicitly named, installed skill wins, with no rerouting.
2. A high-traffic table row wins next.
3. A single-domain miss goes to the long-tail resolver.
4. A feature, bug, or shipping request with no specialist uses the lifecycle
   chain.
5. Only multi-domain, cross-cutting, or multi-agent work goes to the
   orchestrator.
6. The router never routes to itself. The orchestrator never invokes the
   router.

## Process

**Delegation on each host.** "Delegate to the `X` agent" means the host's subagent tool: Claude Code `Task` with `subagent_type="X"`; Copilot CLI `task` with `agent_type="project-toolkit:X"`; Codex `spawn_agent` with `agent_type="X"`, plus `fork_turns="none"` when the agent reviews or judges work (the default hands it your whole history); Muse Code `subagent_spawn` with `role="X"` and an `objective`, plus `worktree_isolation: true` for an agent that writes files. If the host has no subagent tool, or no `X` agent is installed, run the step yourself in this session.

### Phase 0: Recon the target

Before Phase 1, read `references/decision-procedure.md` for the six-step walk.
During recon, define closure and abort conditions and establish the baseline
for an authorized improvement. Do not start implementation or candidate
testing before the selected route starts. For `your call` or
`figure this out`, report the selected route before running it.

Before editing an existing skill's behavior, confirm that an independent
paired evaluator and its acceptance rule are available. Freeze independent
cases and score the incumbent baseline before authoring a candidate. Use `skillopt` for
optimization (a gain and no regression); other behavioral edits use the
applicable no-regression evaluator. On Hermes, `skillopt` requires the
`project-toolkit-authoring` pack or an approved equivalent evaluator.
If the required evaluator is unavailable, stop before editing and report
the prerequisite.

Before you classify, establish the target repository's stack. Do not assume the
stack of the repo this skill ships from (Python-first). The target may be C#,
TypeScript, Go, Rust, or anything else.

Read the target's own signals: `CONTRIBUTING*`, `AGENTS.md`/`CLAUDE.md`,
`README*`, build manifests (`*.csproj`/`*.sln`, `pyproject.toml`,
`package.json`, `go.mod`, `Cargo.toml`, `pom.xml`, `build.gradle`,
`build.gradle.kts`, `settings.gradle`, `settings.gradle.kts`), and the
`src/`, `lib/`, `test/`/`tests/` layout. Derive language, build command, test
command, and conventions; carry them into every route. A plan, path, or test
command that does not match the detected stack is a recon failure. For large
governed repos (SDK, runtime, framework), detect contribution gates (API
review, ref-assembly updates, changelog, breaking-change policy) and route
public-API work through those gates: land an API proposal and maintainer
review before writing the implementation.

**Issue already has an in-flight blocking PR.** Run `check_existing_pr_for_issue.py --owner <O> --repo <R> --issue <N>`
(github skill; args from URL; `gh_unusable`: MCP PR search)
before routing an `autoplan <issue-url>` request into new work;
exit `1`: an open PR claims it; `2`-`4`: stop, report; only `0` clears. If an open PR
claims the issue but bundles unrelated scope that has not cleared review,
avoiding duplicate work and resolving the issue diverge. A size label alone
does not establish separability. Read its actual assignment rule and the PR
diff and reviews. Extract a minimal PR only when those show the requested
scope in reviewed, extractable commits. Do not create a duplicate or file a
follow-up and claim closure while the parent issue has no merged artifact.
If independent extractions race, inspect what the first merge shipped before
discarding the other findings. In ai-agents, `needs-split` counts commits,
not actual scope.

### Phase 1: Classify

Answer two questions before you route. The Phase 0 recon reads come first;
this step selects the pipeline, it does not forbid those reads.

**Intent family.** Match the request against the routing table below. When two
families match, prefer the more specific row (a failing CI check on a PR is
`Session-protocol CI failure`, not `PR ops`).

**Size.** Pick the smallest honest tier:

| Tier | Signal | Pipeline depth |
|------|--------|----------------|
| Trivial | One known file, no new capability, no contract change | Fix, test, commit |
| Standard | Bounded change, existing capability surface | /build then /test then /review then /ship |
| Feature | New capability, new module, or ambiguous requirements | /spec then /plan then the Standard chain |

When unsure between tiers, start one tier down and escalate on contact with
evidence (failing tests, widening diff), not on speculation.

### Phase 2: Route

| Intent | Route |
|--------|-------|
| Build a feature, "add X" | Lifecycle chain per size tier above |
| Execute, review, or resume a plan file the planner workflow wrote | Skill: planner (milestone decomposition stays with /plan) |
| New capability (Context, module, scanner, validator, pipeline component) | Skill: programming-advisor prior-art discovery BEFORE /spec; add buy-vs-build-framework only for a strategic build, buy, partner, or defer decision, then the Feature chain |
| Bug, error, "why is this broken" | Skill: analyze, then /build for the fix |
| PR, issue, label, milestone ops | Skill: github |
| Respond to PR review threads | Skill: pr-comment-responder |
| Unsure how to approach a problem (analyze, experiment, or act), `classify this problem`, `cynefin analysis`, `is this complex or complicated` | Procedure: `references/cynefin-classifier.md` (see Cynefin classification below) |
| Merge conflicts | Agent: merge-resolver |
| Push, ship, "open a PR" | /ship (or /push-pr for push-only) |
| "what do we know about X", "recall prior context" | Skill: memory-search when installed, otherwise the `memory` skill's recall procedure |
| "remember this", "retain a decision" | Skill: memory |
| Research an unfamiliar topic | Skill: context-gather, then Skill: research (its claim gate composes ai-agents-external-claims before any durable write) |
| Ask about Claude Code or Copilot CLI hook contracts | Skill: agent-harness-reference |
| Port, implement, or change cross-harness hooks | Skill: agent-harness-reference, then /build (in the ai-agents repository: ai-agents-portability-campaign) |
| Software design depth, architecture boundaries, domain modeling, refactoring, legacy code, low coverage, old files, external APIs, queues, retries, transactions, event ordering, schema evolution, resilience | Skill: software-engineering-library, then the routed reference |
| Code quality, health check | Skill: quality-grades (repo-wide) or review (pre-merge) |
| "Did I touch security-critical files?" | Skill: review (security-detection procedure) |
| Review a diff or snippet for vulnerabilities | Skill: security-review; injection scan via security-scan |
| Correction received, lesson learned | Skill: reflect |
| Document a decision, or a plan needs an ADR | Skill: adr-generator |
| New skill wanted | Skill: skillforge |
| Multi-domain, cross-cutting, or requires multiple agents | Agent: orchestrator |

The user naming a skill or command bypasses this table entirely. User
Sovereignty wins over any row.

**Model tier.** Task shape picks the model tier; the orchestrator agent's
Model, Effort, and Cost Routing section owns those rules and the measured
exceptions. Fixture results only nominate a cheaper tier for a bounded leaf
whose output a real downstream verifier checks. A passing eval fixture is not
that verifier. Judgment and end-to-end work keep task-shape routing. Escalate
on a failed acceptance check.

**Router boundary (ADR-078).** Autoplan routes a request that names no skill
to one destination. `orchestrator` (last row) is one destination, not a peer:
it coordinates multi-agent work and never routes back to autoplan.

### Phase 2b: Single-domain miss -> long-tail resolver

When the request names no skill or command, matches no row above, and is not
multi-domain (Precedence step 3), run the resolver before falling back to the
orchestrator. The command finds the script in the plugin root, so it works
from an installed plugin and from the root of a repository checkout:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/autoplan/scripts/resolve_route.py --request "<the user's request text>"; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

Read `kind` from the JSON result and act:

| `kind` | Action |
|--------|--------|
| `explicit` | Invoke `route` directly; the request already named it. |
| `orchestrator` | Delegate to the `orchestrator` agent; a multi-domain marker fired. |
| `specialist` | Invoke `route`, the one eligible skill whose intents matched. |
| `ambiguous` | Ask the user to pick from `candidates` (Sovereignty; do not guess). |
| `none` | No specialist matched. Fall through to the lifecycle chain by size tier, or delegate to the `orchestrator` agent when nothing else fits. |

A missing PyYAML module or a missing skills root exits 2 with a named
reason on stderr; when that happens, read skill descriptions directly
instead of retrying the resolver. The resolver never returns this router
itself (Precedence step 6): a request naming `/autoplan` drops that
self-reference and resolves the rest of the request instead.

Specialists this step reaches with no table row: `business-strategy` (a
business model or competitive strategy), `world-model-diagnostic` (an agent's
failing assumptions), and `dx-review` (developer friction in a CLI, API, or
onboarding flow).

### Phase 2c: Resolver ambiguity from a home-repo run

With no subprocess (a constrained sandbox, no `python3`), read each candidate
skill's `description` and pick the closest match. Name the path you took
(resolver or descriptions) at the Phase 4 final gate.

### Phase 3: Execute with defaults

Apply these without asking. Log each application for the final gate.

1. **Completeness.** Fix every case the bug applies to, not only the reported
   one. Tests cover positive, negative, and edge in the same change.
2. **Run the checks.** Tests, lint, and type checks always run before a commit
   claims completion. Never ask "should I run the tests?".
3. **DRY at the knowledge level.** Reuse the existing helper, skill, or script
   before writing a sibling.
4. **Bias to action.** Internal and reversible: act. Flag what you assumed in
   the final gate instead of pausing mid-run.
5. **Mirrors and gates.** Honor repo obligations without prompting: sync
   generated mirrors, update the per-issue handoff when needed, and keep commits
   atomic. Session log creation is discontinued.
6. **Continuous Evolution.** For an authorized improvement, apply the
   decision procedure through the selected route. Before committing a
   behavior-changing skill edit, pass its independent paired evaluation.

Classify every decision the run surfaces; never promote silently.

| Class | Definition | Handling |
|-------|------------|----------|
| Mechanical | One defensible answer (run tests, fix lint, sync a mirror) | Decide silently |
| Taste | Viable trade-offs, low reversal cost (naming, small refactor shape) | Decide, surface at the final gate |
| Sovereignty | Architecture, new ADRs, breaking changes, security posture, anything external or irreversible | Stop and ask. Never auto-decide |

The Sovereignty row is the AGENTS.md Ask First list plus the Autonomy
Guardrail. When a Sovereignty decision blocks the whole run, present 2 to 3
options with trade-offs per the Confusion Protocol and wait. See
`references/writing-style-and-confusion-protocol.md` for the full protocol,
completeness scoring, and writing-style mechanics.
`references/golden-age.md` holds the task-compression table behind Boil the
Lake; read it when sizing a build-vs-skip call.
The five `references/orchestrator-*.md` files serve the `orchestrator` agent, not this
router: analyst handoff, anti-patterns, resume and drift, hook feedback,
and routing evidence.

### Phase 4: Final gate

Every /autoplan run ends with one summary block, not a narration stream:

1. **Route taken** and why (one line).
2. **Auto-decided items**, Mechanical count plus each Taste decision with its
   one-line rationale.
3. **Open Sovereignty questions**, if any, with options.
4. **Evidence**: tests run and their counts, gates passed, artifacts produced.

## Cynefin classification

A request that asks how to approach a problem (analyze, experiment, or act),
or a caller that needs a problem domain (`buy-vs-build-framework`, `spec`
Step 3), reads `references/cynefin-classifier.md` in full and follows it. The
procedure classifies the problem as Clear, Complicated, Complex, Chaotic, or
Confusion and recommends a response. Validate the classification with
`classify.py`:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/autoplan/scripts/classify.py --problem "Description of the problem" --context "Additional context about constraints, environment"; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
echo "exit=$?"   # 0 = classification complete, 1 = invalid arguments, 2 = Confusion domain (valid classification) or a launcher failure
```

Exit `0` classification complete, `1` invalid arguments, `2` Confusion domain
(a valid classification when it printed one and stderr has no `ptk_run:` line).

## Scripts

`resolve_route.py` is the deterministic long-tail resolver Phase 2b runs on
a single-domain table miss (DESIGN-037). It reads local `SKILL.md`
frontmatter and prints one JSON line to stdout; it opens no network
connection and runs no subprocess. Run it with the Phase 2b command, never
as a bare relative invocation.

Exit codes: `0` on any resolution, including `kind: "none"`. `2` for a
missing skills root, a missing PyYAML module (named on stderr), or a bad
argument. See Phase 2b above for the `kind` values and how to act on each.

`classify.py` is the structured Cynefin classifier. It is separate from the
resolver and runs only from the Cynefin classification section above.

## Verification

A routed run is complete when every box checks:

- [ ] The request was classified (intent family and size tier named).
- [ ] The route was one table row, a lifecycle chain, or the orchestrator
      fallback, and it was stated in the final gate.
- [ ] Every Mechanical default that fired is counted in the final gate.
- [ ] Every Taste decision appears in the final gate with a rationale.
- [ ] No Sovereignty decision was auto-decided.
- [ ] Evidence (test counts, gate results) is present in the final gate.

## Anti-Patterns

- **Routing everything to the orchestrator.** The fallback row is for the long
  tail, not a substitute for classification. Two orchestrator fallbacks in a
  row on classifiable requests means the table needs a row, not more fallback.
- **Asking mechanical questions.** "Should I run the tests?" is never a
  question. If one defensible answer exists, act.
- **Silent sovereignty.** Auto-deciding architecture, ADRs, breaking changes,
  or security posture because the run had momentum. Stop and ask.
- **Narration instead of a gate.** Streaming every micro-decision as chat
  defeats the point; batch them into the Phase 4 summary.

## Extension Points

- **New routing row.** When a new skill lands and requests start missing the
  table, add one row (intent, route) here. The AGENTS.md `Routing` line
  sends unnamed requests here and needs no mirror.
- **Tier signals.** Size-tier signals may grow project-specific entries (for
  example, a change that touches the shared agent templates implies Standard or
  above because of mirror obligations).
- **Escape hatches.** Route fails mid-run: fall back to
  the `orchestrator` agent with the failure context rather than
  retrying the same route blind. Two consecutive routing misses on one
  request: stop, ask which route the user wanted, and log the miss with the
  reflect skill.
