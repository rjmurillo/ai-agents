---
id: ADR-124
status: rejected
date: 2026-12-24
decision-makers:
  - rjmurillo
supersedes: []
superseded-by: null
explainer: null
implemented: false
---

# ADR-124: Verify Documentation SDK Symbols (rejected)

## Status

Rejected. A C# trial on 2026-12-24 showed that the .NET proof works and found no invented name for it to catch.
Issue [#8244](https://github.com/rjmurillo/ai-agents/issues/8244) asked for a disposition after an evidence review.
An agent recorded this one under a task brief that routed open choices to it.
`rjmurillo` is the accountable owner, did not vote, and has not ratified it. They can reopen the record.
Issue [#7501](https://github.com/rjmurillo/ai-agents/issues/7501) holds the original request. It stays open
and tracks the scanner shortcuts and the removal of the markers.
The debate appears in `.project-toolkit/critique/ADR-124-debate-log.md`.

## Context

Doc accuracy Phase 3 checks code examples against the repository symbol index.
That index cannot prove that a framework exports a type or member.
The readiness gate needs positive evidence and complete examples.

The first integrated scan at `8f889d682` exited 10 with 801 high findings.
Round 1 of the panel blocked the first draft with six votes.
The owner then chose to repair documents first (D24).
The owner kept the legacy local and stdlib shortcuts (D25).
The owner then let Phase 3 block only the `/build` and `/test` exit gates, with pre-PR advisory (D26).
Today `/review` runs Phase 3 too and fails on exit 10, which goes past D26.
The branch fixed reproduced false passes in the current scanner (D27).
D28 narrowly amended D25 to allow occurrence binding and positive member checks.
D29 shipped those changes with this residual tracked.

The replay at `6a8c7e8c8` exited 10 with 1,137 high findings.
All of them are `unresolved_symbol`.
The split is 817 C#, 287 TypeScript, and 33 Python.
They span 111 files, many of them generated mirror copies.
Invented local names shrank after the repairs.
Real framework names grew, led by `System` with 153 findings.
Others include `IReadOnlyDictionary`, `ReadOnlySpan`, and TypeScript `map`.

A probe also showed that shortcuts still accept invented framework names.
These passed without a finding:

- Python `from datetime import UTC, MissingTimezone`
- Python `OrderedDict().invented_member()`
- C# `StringBuilder().Invented()`
- TypeScript `inventedReader` imported from `node:fs`
- TypeScript `Date.Ticks`

## Decision

Ship no declaration bundle, adapter, or new gate rule.

1. Reject the .NET bundle. The trial tested it.
2. Do not adopt the Python and TypeScript bundles. Nobody tested them, so they lack evidence either way.
3. Phase 3 keeps its current behavior in `/build`, `/test`, and `/review`. Pre-PR stays advisory.
4. The `external-sdk` markers stay. D-SDK1 planned to remove them when this proof landed. That exit
   no longer exists, so #7501 must define a new one.
5. The trial stays in `evals/adr-124-dotnet-proof/`. No gate runs it, but its unit tests call the scanner,
   so a scanner change can fail them. It reads frozen documents, so a new invented name needs a refreshed
   corpus before a rerun can find it.

### Evidence

Commit [`777e89842b`](https://github.com/rjmurillo/ai-agents/commit/777e89842b9b67e7a84439bb7a190c68d2444f10) (2026-12-24) set the targets and the decision rule before the adapter was committed.
A squash merge keeps that commit in the pull request history only.
The trial ran on 65 C# fences in 24 of 27 canonical documents at `9ab622853b` (2026-12-24).
The other 3 documents hold only nested C# examples, 7 in all, which no arm measured.
One more document holds one indented Aspire example. The corpus leaves it out, because the scanner cannot read it.

| Measure | Scanner as shipped | Scanner, markers off | .NET proof | Target |
| --- | ---: | ---: | ---: | --- |
| Invented names caught, held-out | 0 of 18 | 12 of 18 | 18 of 18 | at least 90% |
| Valid names preserved, held-out | 18 of 18 | 5 of 18 | 18 of 18 | at least 97% |
| Drift and package cases reported, held-out | 0 of 7 | 7 of 7 | 7 of 7 | all |
| Findings left, canonical documents | 0 | 382 | 76 | at most 191 |
| Occurrences of those names, canonical documents | 0 | 597 | 114 | none declared |
| Occurrences of those names, generated copies | 0 | 770 | 120 | none declared |
| Wall time | same scan | 5.46 s | 0.88 s | at most 10 s |
| Peak RSS | same scan | 298,956 KiB | 118,160 KiB | at most 331,036 KiB |
| Invented names the proof found in real documents | not measured | not measured | 0 | at least 1 |

A finding is one name in one fence. An occurrence is one use of that name in the fence.
The scanner time includes 5.04 seconds that index the repository. The proof time leaves out the adapter build.
The preserved row is weak evidence: the held-out cases share documents with the cases that steered the adapter.

The last row failed. It covers the current corpus and the 65 fences from before the D24 repairs, at
`d41431afe6` (2026-11-25). Every leftover name was a package SDK or a name the example made up.
The trial agent wrote those labels, with no second reviewer.
Names behind a receiver that did not bind stay unjudged: 124 of 1,622 current and 111 of 571 older.
The proof also drops 3 current and 93 older bare names, as the scanner does: lowercase names and names that
another fence declares. The sample is small, so zero hits does not give an error rate.
Every document comes from this repository, so the result says nothing about plugin users' documents.

The panel found two invented names among the unjudged older ones: `LogInfo` on a Microsoft.Extensions logger
and `Assert.DoesNotThrow` in xUnit. The D24 repairs removed both. Both belong to package SDKs, which the draft
kept out of the bundle, so the bundle would have caught neither.

The declared rule for this result says "Do not ship a release bundle." Rejecting the ADR goes one step further.
The agent and the panel took that step because no scheduled event would change the evidence.

Proof would clear 10 of the 22 marked C# documents. Of the other 12, 10 keep package names, 1 keeps an
example name, and 1 keeps findings in another language. 9 of those 10 mix framework and package names.
Four more marked documents hold no C# and name package SDKs, so .NET proof cannot clear them. At `9ab622853b` (2026-12-24) this repository tracked no C# source,
so a C# marker hid no drift in repository C# types.

### What would reopen it

Nothing scheduled looks for these facts. A person or an agent who meets one can propose a new ADR:

- An invented standard-library name reached a published document, or a trial on a refreshed corpus found one.
- A plugin user reports false `unresolved_symbol` findings on framework names in their own documents.
- A proposal covers package SDKs, where the only two known inventions appeared.

It must also settle what Round 2 found missing. Who publishes, hosts, and refreshes the bundle stays open:

| Question | Required answer |
| --- | --- |
| Trust root | The scanner release carries the bundle digest. A pin, bundle, or scanner from the checkout under review never counts. |
| Provisioning | An explicit command in the installed plugin fetches the bundle by digest. A scan never downloads. |
| Hosts | No host is supported today. Linux, Windows, and macOS each pass the trial before the bundle ships there. This trial ran on Linux only. |
| Rollout and rollback | It starts as a report beside the scanner and never changes an exit code. A trial on a refreshed corpus that meets every accuracy and cost target ends that stage, even when it finds no invented name. Removing the pin restores the scanner's verdict. |
| Missing bundle | The scan reports `proof_unavailable`, and `/build`, `/test`, and `/review` use the scanner's verdict. |
| Incomplete proof | After the report stage, with a valid bundle, a timeout, crash, or partial output is inconclusive and exits 1 in all three. A pull request must not be able to switch the proof off. |
| Languages | Python and TypeScript each need their own pinned provider and their own trial. |

## Rationale

The [full draft](https://github.com/rjmurillo/ai-agents/blob/d4510de0169eb496f40f359bca6a7f136324e303/.project-toolkit/architecture/ADR-124-verify-documentation-sdk-symbols.md)
stays readable at `d4510de016` (2026-12-19). None of it is in force.

| Alternative | Benefit | Cost | Decision |
| --- | --- | --- | --- |
| Keep the scanner and its markers | Needs no new release artifact. | Marked documents stay exempt for their whole file. | Selected. |
| Ship the pinned bundle as drafted | Makes the framework the authority. | Every platform needs a bundle to publish, refresh, and roll back. | Rejected. No measured payoff. |
| Ship a .NET-only advisory report | Smaller first step. | It needs the same bundle and trust root. | Rejected. It would have reported 0 invented names. |
| Narrow a marker to one fence or one SDK name | Shows drift in the rest of the document without a bundle. | Every marked fence needs its own marker, and the scanner still cannot prove a framework name. | Not decided here. #7501 can take it up. |
| Stay Proposed with a review date | Keeps the option open. | Nothing scheduled would change the evidence. | Rejected. The reopening facts do this job. |
| Index framework member names | Gives fast lookups. | Cannot prove the member on the actual receiver. | Rejected in the draft. |
| Search installed SDKs at run time | Needs less setup. | The same tree can pass on one host and fail on another. | Rejected in the draft. |

## Consequences

- No bundle to build, host, refresh, or roll back.
- An invented framework name still passes in a marked document. It also passes in any document through a
  shortcut listed in Context.
- The 22 marked C# documents stay exempt for their whole file, and future drift in them stays hidden.
- Python and TypeScript findings keep their current behavior.

## Related Decisions

- [ADR-115](ADR-115-native-plugin-support-per-host.md) describes Hermes pack budgets.
- [ADR-121](ADR-121-one-resolver-for-plugin-root-commands.md) describes plugin launch portability.
- [ADR-122](ADR-122-scoped-parser-dependency-admission.md) covers code-quality parser dependencies.
