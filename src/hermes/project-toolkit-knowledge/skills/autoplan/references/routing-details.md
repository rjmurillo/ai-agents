# Routing details

Read the section the SKILL.md pointer names.

## Recon signals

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

## Model tier and Router boundary

**Model tier.** Task shape picks the model tier; the orchestrator agent's
Model, Effort, and Cost Routing section owns those rules and the measured
exceptions. Fixture results only nominate a cheaper tier for a bounded leaf
whose output a real downstream verifier checks. A passing eval fixture is not
that verifier. Judgment and end-to-end work keep task-shape routing. Escalate
on a failed acceptance check.

**Router boundary (ADR-078).** Autoplan is the outer front-door router at the
skill layer. It classifies any request that names no skill and routes it to one
destination: a skill, a lifecycle command, or an agent chain. When a request is
multi-domain or multi-agent execution, autoplan hands off to `orchestrator`
(last row above). Orchestrator is one of the destinations autoplan routes to,
not a peer: it owns multi-agent coordination, handoff management, and synthesis,
and it never routes back to autoplan. Rule: autoplan routes; orchestrator
coordinates specialists.

## Resolver fallback and Example specialists

Example specialists this step reaches that carry no table row above:
`business-strategy` (a founder problem, a business model, or a competitive
strategy question), `world-model-diagnostic` (why an agent's assumptions or
model are failing), and `dx-review` (audit a CLI, API, or onboarding workflow
for developer friction).

### Phase 2c: Resolver ambiguity from a home-repo run

When you cannot invoke a subprocess (a constrained sandbox, no `python3`),
fall back to reading each candidate skill's `description` frontmatter field
directly and picking the closest match. Report which path you took
(resolver output vs. description fallback) in the Phase 4 final gate.
