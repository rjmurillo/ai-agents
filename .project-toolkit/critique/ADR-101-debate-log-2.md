# ADR-101 debate: full primary Python suite

- Date: 2026-12-02.
- Prior debate: `ADR-101-debate-log.md`.
- Related debate: `ADR-101-ADR-104-6239-selector-retirement-debate-log.md`.
- Evidence: `ADR-101-claims-ledger.md`, owner amendment section.
- Scope: policy clarification; no executable enforcement changes.
- Outcome: consensus, existing accepted status unchanged.

## Round 1

| Seat | Vote | Findings |
|---|---|---|
| Architect | D&C | P2: name merge-group events and define the primary suite. |
| Critic | Block | P1: distinguish supplementary Windows selection; include coverage pins in the proof. P2: narrow the local hook claim and retain merge-group events. |

## Resolution

The amendment covers every primary partition and dedicated coverage pin.
It preserves the existing conditions for supplementary platform and security checks.
It includes merge-group events, without introducing a merge queue.
The ledger now records the dedicated pins and narrows its local hook claim.

## Round 2

The critic returned Accept after checking the amended text against the workflow.
The architect's round 1 D&C findings are addressed.
No executable enforcement changes. CI execution was not run in the debate.

## Consequences

Full primary suite execution preserves coverage for changes to any file type.
Documentation-only changes still pay the CI cost.
ADR-104 retains the light local pre-push policy.
