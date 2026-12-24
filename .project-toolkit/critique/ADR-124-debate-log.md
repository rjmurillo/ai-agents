# ADR-124 Debate Log

## Summary

- **Rounds**: 3 of 10.
- **Prior debate log**: None. Round 1 ran on the draft numbered ADR-123.
- **Outcome**: Consensus in round 3 to reject. Rounds 1 and 2 blocked.
- **Final Status**: rejected.
- **Date**: 2026-12-24.
- **Claims ledger**: [ADR-124-claims-ledger.md](ADR-124-claims-ledger.md).

## Renumbering

Main merged a different ADR-123 while this draft was open.
The uniqueness helper returned 124 after the merge.
The draft, this log, and the ledger moved to ADR-124.
Round 1 text below is preserved from the ADR-123 draft log.

## Phase 0

GitHub related-work search found PR 7423, the external SDK marker change.
That search did not establish acceptance of the bundle design.

## Round 1 Votes

| Seat | Vote | P0 | P1 |
| --- | --- | ---: | ---: |
| Architect | Block | 2 | 3 |
| Critic | Block | 2 | 3 |
| Independent thinker | Block | 2 | 3 |
| Security | Block | 2 | 2 |
| Analyst | Block | 2 | 3 |
| High-level advisor | Block | 2 | 3 |

Three Codex seats first stalled and were interrupted under owner decision D23 A.
Native retries then stopped with exhausted model usage.
The votes above come from fresh reviews that completed.

## Consolidated P0 Findings

1. Resolver payoff is unmeasured. All six seats ask for a replay after genuine document repairs.
   The analyst found Python import repairs cleared 11 raw `UTC` findings in a sample.
   The same C# sample kept all 12 findings and added three `System` findings.
2. Replacing legacy shortcuts widens scope beyond D20 A for local receivers.
   Disabling the C-family receiver shortcut adds 87 raw findings (31 canonical).
   Disabling Python stdlib shortcuts adds 136 raw findings (42 canonical).
   Owner approval is required before this change.
3. Occurrence coverage and failure contracts are undefined. The critic reproduced false passes in the current scanner.
   Mixed fences, a shadowed alias, and an unrelated repository name each cleared an unproven occurrence.
   The independent thinker and analyst showed real imports can hide an invented export.
4. A gate must not trust a pin from the checkout under review. A forged bundle could act as an allowlist.
   Adapter argv, environment, and file access must stay inside verified inputs.

## Consolidated P1 Findings

- A new blocking pre-PR check is a policy change. It needs a separate owner decision.
- Bundle owner, hosting, platform matrix, size budget, refresh cadence, and rollback are undefined.
- The custom Python stub reader lacks evidence. The probe measured mypy only.
- Scans need limits on input, time, memory, and output. Unknown completeness must fail.

## Consolidated P2 Findings

- `decision-makers` is empty.
- Record one end-to-end time and memory budget on the same corpus.
- Attach the original Roslyn timing output. The ADR and milestone disagree.
- Record the manifest digest and adapter identity in the gate summary.

## Strategic Checklist

Every seat marked Chesterton, Path Dependence, Core vs Context, and Second-System as Fail.

## Owner Decisions After Round 1

- D24 A: repair documents first with the unchanged proof rules, replay, then narrow the ADR.
- D25 A: keep the legacy local and stdlib shortcuts. A follow-up ADR owns removal.
- D26 A: keep Phase 3 blocking in `/build` and `/test` only. Pre-PR stays advisory.
- D27 A: fix the reproduced false passes in the current scanner on this branch, test-first.
- D28 A: narrowly amend D25 to allow occurrence binding and positive member checks.
- D29 A: ship the branch with this residual tracked in issue #7501.

## Revision After Owner Decisions

The author revised the draft to the residual scope on 2026-11-20.

| Round 1 finding | Revision |
| --- | --- |
| P0 1, payoff unmeasured | Context records the `6a8c7e8c8` replay after D24 repairs. |
| P0 2, shortcut removal | Shortcuts stay. Proof applies on top of them. |
| P0 3, occurrence coverage | D27 fixed the reproduced false passes. Verification binds per occurrence. |
| P0 4, trusted pin | The pin ships in the scanner release. The checkout under review supplies no pin. |
| P1, pre-PR blocker | Removed. Pre-PR stays advisory under D26. |
| P1, scan limits | Each adapter is bounded by time, memory, and output size. |
| P1, package SDKs | Package SDKs leave the bundle. Their names stay findings. |
| P2, decision-makers | Set to `rjmurillo`. |

Open for round 2: bundle owner, hosting, refresh cadence, and rollback.
Open for round 2: the Python stub reader versus mypy.

## Round 2 Votes

Round 2 ran on 2026-12-19 against the draft at `d4510de0169eb496f40f359bca6a7f136324e303`.
All six seats voted Block. The record is the
[disposition comment on #7501](https://github.com/rjmurillo/ai-agents/issues/7501).
Three gaps carried forward: provisioning for a clean plugin install, the verdict for
incomplete proof, and which exemptions the proof could retire.

## Round 3

Round 3 ran on 2026-12-24. It reviewed the rejection and the trial in `evals/adr-124-dotnet-proof/`.

| Seat | Vote | P0 | P1 |
| --- | --- | ---: | ---: |
| Architect | Disagree-and-Commit | 0 | 3 |
| Critic | Disagree-and-Commit | 0 | 6 |
| Independent thinker | Disagree-and-Commit | 0 | 4 |
| Security | Disagree-and-Commit | 0 | 2 |
| Analyst | Disagree-and-Commit | 0 | 2 |
| High-level advisor | Disagree-and-Commit | 0 | 7 |

Consensus: all six seats agreed to reject. Each asked for its P1 fixes first.
The P1 column counts per seat. Several seats raised the same points, so the table below merges them.
It leaves out two points. The independent thinker asked the record to cite a later replay on #7501 with 167
findings, none of them C#. The record does not cite it, because it changes no choice here. The analyst asked for
a current status and vote record in this log, which this section and the Summary now give.

| P1 finding | Resolution |
| --- | --- |
| Issue #8244 does not itself delegate the choice. | Status names the task brief, the recorder, and the owner who did not vote. |
| Python and TypeScript were never tested. | Decision item 2 says "not adopt" and gives the reason. |
| The table hid the option being kept. | A column shows the scanner as shipped. |
| Unjudged names were stated for one set only. | Both counts appear. |
| "No invented name" was too broad. | The record cites `LogInfo` and `DoesNotThrow` and says the bundle would have missed both. |
| A timeout could switch the proof off (CWE-636). | Incomplete proof with a valid bundle exits 1. |
| The stated gap covered marked documents only. | Consequences also name the shortcuts. |
| The declared rule stops at "Do not ship a release bundle". | Evidence quotes it and calls the rejection a further step. |
| Two alternatives were missing. | The table adds an advisory report and staying Proposed. |
| The old draft read as live text. | A permalink replaces it. |
| A frozen trial cannot find a new invention. | Decision item 5 says so. A refreshed corpus is a reopening fact. |

Security also asked for harness fixes. The scan folder now refuses outside paths (CWE-22),
blob IDs use a full match, and the report records tool digests.

Dissent: the independent thinker marked Path Dependence as Fail until the scope and reopening
facts changed. Both changed as asked. The seats did not vote again on the final text.
Every other seat passed all four strategic checks.

### Changes after round 3

A review on 2026-12-24 compared the record with issue #8244 and asked for more detail. The trial ran again.
Every score, finding count, and target result stayed the same, so the decision did not change.
No seat voted again on these additions:

- Occurrence counts now sit beside finding counts, because the issue asked for occurrences.
- The kept markers are split by cause, and the four marked documents without C# are named.
- The harness now measures the scanner's cost: 3.03 s and 303,688 KiB. The reviewed text quoted a one-off
  run on a busy host at 9.3 s and 297,488 KiB. That run showed 0.76 s and 118,968 KiB for the proof.
- The Hosts row says that no host is supported today.

A code review the same day led to a second set of changes. Again no score, finding, or target result moved,
and no seat voted on them:

- Two adapter bugs could hide an invented name: a chained `?.`, and names in named arguments, attribute
  properties, and property patterns. Both are fixed. Unjudged names are now 124 of 1,622 and 111 of 571.
- The record now says that 3 documents held only nested examples, that preservation is weak evidence, and that
  the proof drops 96 bare names across both sets. The 4.6% bound is gone, because fences share documents.
- Status says the owner has not ratified the rejection and that #7501 stays open.
- The table adds a narrower marker as an alternative, and the rollout row says what ends the report stage.
- The rerun measured 3.36 s and 303,832 KiB for the scanner, and 0.97 s and 118,408 KiB for the proof.

A second code review round the same day changed wording and harness details. No score, finding, or target result
moved, and no seat voted on it:

- The Context lines on D26 now separate what the owner decided from what `/review` does today.
- "The only two real inventions" became "known", because some names stay unjudged.
- The record now names the one indented Aspire example outside the corpus, says that every document comes from
  this repository, and leaves the new exit for the markers to #7501.
- The adapter no longer reports a real method inside `nameof` as missing. The harness refuses to score a scanner
  that did not run, and it lists every unlabeled name in one run.
- The committed report comes from a rerun: 5.46 s and 298,956 KiB for the scanner, 0.88 s and 118,160 KiB for
  the proof. Five runs on this busy host took 3.0 to 7.1 s and 0.8 to 1.4 s.

Review round 4 the same day changed one ADR row, and no seat voted on it. The rollout row let the report stage
end only when every target was met. That includes the payoff target, which a clean corpus can never meet. The
stage now ends on the accuracy and cost targets. The claims ledger no longer says that timings repeat.
