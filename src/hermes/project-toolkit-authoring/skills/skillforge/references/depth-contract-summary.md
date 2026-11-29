# Depth contract

## Depth Contract

Define the accepted outcome before choosing steps: one sentence naming what must
be true, the check that proves it, and who accepts it. Then pick the lightest
tier whose analysis covers the unresolved risk. Three inputs choose the tier:
uncertainty (open requirements, unknown triggers), consequence (who ships it,
what breaks if wrong, whether it is reversible), and missing evidence (no
verifier, no prior art checked).

| Tier | Typical case | Path |
|------|--------------|------|
| Bounded | Structural edit to an existing skill, known scope, a deterministic verifier | Phase 0 triage, `--improve` or `--quick`, Phase 3 edit, validators. No Phase 1 discovery, no long-horizon scoring. |
| Standard | Scoped change with a few open questions | Bounded path plus only the Phase 1 lenses and regression questions that address a named open risk |
| Full | New ambiguous capability, or two or more high inputs | Phases 0 to 4, all 11 lenses, panel review |

Consequential changes override the tier. A change to a safety control, a
permission or authority boundary, a shipped default, or anything irreversible
keeps the human decision and an independent review, whatever the step count.
Get explicit human acceptance before Phase 3 writes any such change.

Choose each step's executor on purpose. Existing scripts do computable work
(`triage_skill_request.py`, `discover_skills.py`, the validators). Models
interpret and synthesize. The accountable human keeps tradeoffs and authority
decisions. Follow Design Selection (map, GPS, or hybrid) in the script
integration framework for the split.

Reuse context only with its scope and freshness: record the skill or repo it
covers and the SHA or date it was read. Revalidate when scope widens, the
touched paths changed since that SHA, or a verifier fails. Stale context is
re-read, never reused.

Report a depth reduction as an improvement only when accepted outcomes hold and
trust does not regress. Report accepted outcomes, human effort, cost, and
latency, and mark any figure not measured as `unknown`.

See [references/depth-contract.md](depth-contract.md) for the tier
rules, escalation triggers, and the before/after cases.
