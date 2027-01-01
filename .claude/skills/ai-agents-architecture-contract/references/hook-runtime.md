# Hook Runtime: Split Rationale and Dispatcher Origin

The WHY behind the Phase 3 hook-runtime tables. SKILL.md keeps the two operative tables (registration split, failure policy per family) so you can act; this reference carries the rationale and the dispatcher's version history, which you consult when you need to justify or change the policy. Harness-level exit and timeout details are owned by `agent-harness-reference`.

<!-- vendor-portability: contributor-facing knowledge pack for the rjmurillo/ai-agents repo itself; intentionally references upstream paths (.agents/, .claude/, scripts/, build/) because its audience is repo contributors, not plugin consumers (issue #2050) -->

## Why failure policy is per family, not global

Guards that assert an invariant on shipped artifacts must fail loud. A silent exit 0 disabled a hook for 33 days in #2205. Observer and lifecycle behavior follows the host event contract instead of a repository-wide exit policy. ADR-066 D4 sets the fail mode by hook class, and ADR-035 gives the exit codes for each class. ADR-008 and ADR-035 no longer carry blanket fail-open language. Where ADR-033 still offers fail-open, ADR-066 wins until issue #2271 closes. ADR-071 owns the released-artifact direction. SessionStart hooks cannot block regardless.

## Why one dispatcher per event (ADR-068)

The dispatcher originated in Copilot CLI 1.0.57-era matcher and timeout behavior. Copilot CLI 1.0.72-1 honors supported matchers and fails open on timeout, but one dispatcher per event remains the compatibility fallback and single-producer boundary for PermissionRequest translation. Harness details are owned by `agent-harness-reference`. Issue #3218 closed after verifying the expansion seam and matcher union remain on the live generation path, while parity tests cover the generated surfaces. Removing them now requires a new architecture decision, not technical-debt cleanup.
