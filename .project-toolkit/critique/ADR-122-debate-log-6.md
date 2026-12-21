# ADR Debate Log: ADR-122 review-by outcome and null date

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: [ADR-122-debate-log-5.md](ADR-122-debate-log-5.md)
- **Claims ledger**: [ADR-122-claims-ledger.md](ADR-122-claims-ledger.md)
- **Outcome**: Consensus of the seats that ran (2 Accept, one with concerns)
- **Final status**: accepted
- **Review kind**: in-session two-seat review by the authoring agent under full-send authority. No human reviewed this amendment.

## Scope

ADR-122 carried `review-by: 2026-12-20`. On 2026-12-21 the `review-by-past-due` rule in `scripts/validation/check_adr_lifecycle.py` fails on it.
The amendment records the outcome of that review. PR #7523 merged issue #7493 on 2026-11-23, so the re-review condition in item 10 did not occur.
The amendment sets `review-by` to null, sets `date` to 2026-12-21, leaves `status: accepted`, and rewrites the item 10 text that promised a follow-up would remove the field.
It removes no record and changes no enforcement. The eight item 10 records stay in `.qualityrc.json`, `assess.py`, and `verdict.py`.
The ledger path is `.project-toolkit/critique/ADR-122-claims-ledger.md`, section "Item 10 review-by outcome (2026-12-21, issue #7493)".

## Seat selection

`AGENTS.md` sets the panel by change type: the full panel for executable enforcement or rules that gates read, else architect and critic.
This edit changes prose and one frontmatter field. It changes no enforcement, so two seats apply.
The authoring agent could not start more subagents beyond the refuting seat, so it ran both seats itself, one after the other.
That is weaker than two independent agents. The authoring agent wrote the text it reviewed.

## Refuting seat

An `analyst` agent on the haiku model ran with the prompt "Refute only the claims ledger against the repository tree. Return factual findings and evidence."
It returned two findings, both fixed before this log.

1. The absence row said "whole tree" but excluded two directories, and its hit list omitted `src/muse` and `src/claude/lib`. The row now states its scope and lists both.
2. The ADR and the ledger cited this debate log before it existed. This file closes that finding.

It confirmed rows for the `.qualityrc.json` count (8 records, key at line 7), `assess.py:145`, `verdict.py:332`, and the `review-by-past-due` rule text.
It could not run git or scripts, so the issue state, the commit date, and the `Closes #7493` line rest on the authoring agent's own runs, recorded in the ledger.

## Round 1: architect seat

- The ADR already records amendments as dated lines in `## Status` and as dated text inside item 10. The amendment follows that form. It adds no `## Amendment` heading, so the ADR keeps one shape.
- The first sentence of `## Status` is unchanged, so the generated index still renders the blocker cell correctly (`.claude/rules/adr-records.md`, MUST 1).
- `review-by: null` is the state the lifecycle rule names for an accepted record. A new date would be a deadline the owner did not choose. It would fail every branch again when it passed.
- Status, item 10, and the Reversibility section agree. The records stay until a separate pull request removes them. The text no longer says that pull request removes `review-by`.
- Position: Accept.

## Round 1: critic seat

- C1: A null date drops the forcing function that would surface the stale records. Response: the lifecycle check was never the removal mechanism. Item 10 itself says the records go inactive once their files merge, because the base then holds the head scores. That is the ADR's claim, and this review did not re-test it. The amendment states the removal as open work with no date.
- C2: The ledger does not re-measure the 2026-11-24 close time. Response: the amendment relies on the merge commit date (2026-11-23), which the ledger measures. The close time is not used.
- C3: Nothing owns the removal. Response: a follow-up work item is flagged in the pull request body. An agent may flag but not file an issue without authorization.
- C4: The review ran in the authoring session with no human. Response: recorded above and in the pull request body. A human can reopen it.
- Position: Accept with concerns. C3 is open until someone files the removal work.

| Agent | Position |
| --- | --- |
| Architect | Accept |
| Critic | Accept with concerns (C3 open) |
| Analyst (refuting seat, haiku) | Two factual findings, both fixed |

The security, independent thinker, and high-level advisor panel seats did not run.
