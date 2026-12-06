# ADR-078 debate log 3: resolve the remaining duty assignments

## Summary

- Rounds: 2
- Prior debate log: `ADR-078-debate-log-2.md`
- Claims ledger: `ADR-078-amendment-2026-12-04-claims-ledger.md`
- Outcome: Consensus
- ADR status: accepted

The spec-compliance review of PR #8015 found that the grouped duty-table row listed duties without assigning or dropping them. This debate covers the prose-only clarification. The retirement and the effective date stay as decided in the prior debate.

## Round 1

| Seat | Vote | Finding |
|---|---|---|
| Architect | BLOCK | The Failure Path handles failed completion checks, session-log correction and revalidation, and drift. The draft covered only specialist failures. |
| Critic | BLOCK | The draft misplaced the Failure Path, scoped the wave rule to the Autoplan route, and left safe retries and partial synthesis unclear. |

## Round 2

The revision assigns failed completion checks and handoff reporting to the main session and points drift to the continuity row. It assigns safe transient retries and documented fallback to Reliability Principles. It applies the wave rule to specialist calls from any entry point and requires a partial synthesis to identify missing results. Autoplan's initial routing applies to requests that name no skill.

| Seat | Vote | Finding |
|---|---|---|
| Architect | ACCEPT | The main session owns the retained duties, and the separate removal merge remains the effective date. |
| Critic | ACCEPT | The eight rows match the source sections and Autoplan's named-skill precedence. |

Both seats noted the distinction between validating staged or supplied session logs and correcting a failing staged log. The final text follows `templates/agents/orchestrator.shared.md:267` and `:272-274`.

## Follow-up from the repo review

The analyst found two claims that exceeded their source. The session-start row now limits the inherited gate to sessions that load the repository's `AGENTS.md`. The skill-trigger note now distinguishes the driver prompt-surface trigger from the independent receipt-tree and moved-lines triggers in `scripts/validation/check_skill_rewrite_evidence.py:127`.

The architect found that Autoplan Phase 3 alone cannot document a guard for named-skill calls, which bypass Autoplan. The recheck found that repository rule loading does not cover shipped plugin calls. The removal plan now puts the rule in `core.md` for repository sessions and inline in affected shipped skill entry points under ADR-130. It records the limit for plugin calls that load no skill.

Correctness review found that the former agent's resume, drift, and hook-denial duties needed explicit owners. The main session takes those duties. DevOps identified the binding Implementation Notes citations to files scheduled for removal. Decision review identified retained prompts that require the Handoff Contract. The removal change now accounts for both dependencies.
