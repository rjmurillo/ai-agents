# ADR-115 Debate Log 11

- **ADR**: `.project-toolkit/architecture/ADR-115-native-plugin-support-per-host.md`, Status, Decision 6 ("Smoke `--force`"), Deferred Items, and Consequences.
- **Scope**: facts only. The branch `feat/w6-host-claim-ci` adds the `smoke-hermes` job to `.github/workflows/plugin-cli-smoke.yml`, so three sentences that said no CI job runs the Hermes smoke became false. No decision, pack table, or status changes. The proposed job layout (not in force) is not edited.
- **Prior debate log**: `.project-toolkit/critique/ADR-115-debate-log-10.md` (closed by consensus; not edited).
- **Claims ledger**: `.project-toolkit/critique/ADR-115-claims-ledger.md`, section "Hermes CI leg amendment (2026-12-14)", rows C28 to C37.
- **Panel**: reduced (architect, critic). The edit is prose only: it changes no executable enforcement and no rule that a gate reads.

## Triggers

- `/review` round 1 on the branch, architect axis: the ADR said "no workflow runs it, so the Hermes CI leg Decision 10 names is still missing" and listed the leg under Deferred Items, and both statements become false when the branch merges.
- Issue #7591 tracks the Hermes work this branch belongs to.

## Exit gates before the debate (adr-generator, 2026-12-14)

| Gate | Result |
|---|---|
| Claims ledger | VERIFIED. Rows C28 to C35 written from working-tree reads. |
| Documentation accuracy | NOT RUN as a scanner pass. `doc_accuracy.py` selects files through `--diff-base`, which reads committed changes only. The two seats and the refuting seat checked each amended sentence against the code. |
| Self-consistency | VERIFIED after the round 1 fixes. The amended sentences agree with Decision 10 (a Hermes CI leg) and with the "Smoke `--force`" rule that a moved reviewed line fails the smoke. |
| Refuting seat (analyst) | 2 factual findings, both resolved before round 1. It found a third stale sentence, in Consequences: "nothing in CI runs the Hermes smoke yet". The amendment now edits it, and C32 records it. It also noted that this log did not exist yet; this file is that log. |

## Round 1

Votes: architect Accept, critic Disagree-and-Commit. No P0.

| ID | Seat | Finding | Disposition |
|---|---|---|---|
| R1-P1-1 | critic | Decision 6 kept "10 reviewed `high` findings" and "1 reviewed `high` finding" beside the new numbers 11 and 2. | Resolved. The text now says the older numbers are the 2026-11-19 measurement and gives the 2026-12-14 numbers after them. |
| R1-P1-2 | critic, architect (P2) | The new sentences implied every pull request runs the job. The job also needs the trusted-context gate, and a fork pull request does not run it. | Resolved. Decision 6 and Consequences now say "a pull request from a branch of this repository". Decision 6 adds that the `CLI Smoke Result` job fails on a fork pull request until a maintainer reruns it from a same-repository branch. C36 records the evidence. |
| R1-P2-1 | critic | "fails a pull request" claimed more than the code shows. | Resolved. The text now names the `smoke-hermes` job and the `CLI Smoke Result` job. |
| R1-P2-2 | critic | The amendment recorded no cost of the new leg. | Resolved. Consequences now states the upkeep: the workflow repeats the `hermesCommit` pin, expects exactly 13 smoke tests, and names the seven that must pass, and a failed clone or install of `hermes-agent` fails the job. C37 records the evidence. |
| R1-P2-3 | critic, architect | Two sentences inside the proposed job layout may be stale: four `high` findings "not yet in `FORCE_ALLOWED_FINDINGS`" (anchored to `71ab5b15b3`, 2026-11-25) and a local run as the only runtime check. | Deferred. The proposed layout is not in force and is out of scope. Both sentences carry their own date or anchor. The review of that proposal owns them. |

## Round 2

Votes: architect Accept, critic Accept. No P0 or P1 open.

Outcome: consensus in round 2, two Accept.

Noted as P2 and not changed: the trusted-context gate also admits a `workflow_dispatch` from the default branch, and the amended sentences name the pull request case only. The architect did not read the `CLI Smoke Result` job body; the critic read `scripts/validation/smoke_result.py` and confirmed the fork message.

Status stays `accepted`. The frontmatter `date` is 2026-12-14.

## Post-consensus correction (2026-12-14)

The Status note first stood as its own paragraph. That paragraph moved every later line down by two, and `citation_reverse_pass.py` blocked: ADR-131 cites ADR-115 line 128 by number. The note now ends the last Status paragraph, with the same content, so no line number changes. The Decision 6, Deferred Items, and Consequences text that the seats accepted is not changed.

## Post-consensus correction (2026-12-15, fork pull request)

A review thread on pull request 8150 found that the Decision 6 amendment said the `CLI Smoke Result` job fails on a fork pull request "until a maintainer reruns it from a same-repository branch". A rerun of a fork pull request keeps its source branch, so the trusted-context gate rejects it again. The sentence now says that a rerun fails the same way, and that a maintainer must push the commits to a branch of this repository and open a pull request from that branch. The edit stays on line 124, and the ADR keeps its line count. The message in `scripts/validation/smoke_result.py:69` is not changed here. No decision changes, and the seats did not vote again.
