# ADR-115 Debate Log 15

- This reduced panel (architect and critic) covers the 2027-01-02 amendment: delivery goes to 400 files and ships the measured-effect protocol.
- The prior debate closed in [ADR-115 Debate Log 14](ADR-115-debate-log-14.md).
- The measurements are in the [ADR-115 Claims Ledger](ADR-115-claims-ledger.md#amendment-2027-01-02).
- Richard made the decision on 2027-01-02. The panel reviewed the record, not the choice.

## Round 1

The architect and the critic each voted Disagree-and-Commit. Neither raised a P0.

| Finding | Disposition |
| --- | --- |
| P1. The draft said the pinned Hermes guard refuses a pack above 400 files. The guard adds one `medium` finding and the verdict can stay `safe`. | Corrected in the amendment, with the older "Skill size" line named. Row C81 has the probe. |
| P1. The rollback named only the stanza, not the contract test and the docs. | The rollback now reverts the whole change and says when installed copies lose the file. |
| P1. Row C48 and the amendment facts lacked ledger evidence. | C48 cites `9055f6868b` (2026-12-12). Rows C77 to C82 cover the amendment. |
| P1. In the 2026-12-19 amendment, "that budget" pointed to the superseded 399. | The line now says "the `packMaxFiles` budget". |
| P1. The Status section cited this log before it existed. | This file is that log. |
| P2. The 2026-12-15 consequence still read as the current budget. | It now says "budget superseded 2027-01-02". |
| P2. The trigger for the next split was buried. | The amendment leads that paragraph with the trigger and says no later raise is possible under the current build rule. |

## Round 2

The architect and the critic each voted Accept. Consensus. The ADR status remains accepted.

| Finding | Disposition |
| --- | --- |
| P2. The Status sentence, Decision 6, and row C48 still called 400 a Hermes limit. | Reworded to the build's or the repository's cap. The correction now covers every earlier line that says so. |
| P2. Line 3 of `templates/platforms/hermes.yaml` and the messages in `hermes_pack_checks.py` and `hermes_pack_config.py` still say that Hermes refuses or caps the count. | Not changed here. The pull request flags them. |

## Round 3

A review of the pull request found that the header of `templates/platforms/hermes.yaml` still held the false claim. This round covers that
fix and the 10 MB half of the claim. The architect voted Accept. The critic voted Disagree-and-Commit. Consensus. The ADR status remains accepted.

| Finding | Disposition |
| --- | --- |
| P1. The `skill-doctor` exclusion reason still called 1 MiB per file a Hermes limit. | It now names the build's cap. The amendment and row C83 cover the per-file check. |
| P2. Row C83 said that nobody scanned a plugin above 10 MB with no `high` finding. | The critic scanned one and the author repeated it: `safe`. C83 now uses that scan. |
| P2. The decision record left out the verdict of its test plugin. | It now cites the plugins that rated `safe`. |
| P2. Row C65 said "Hermes size cap". | It now says the build's cap. The amendment's correction names the ledger too. |
| The round 2 row about line 3 of `templates/platforms/hermes.yaml`. | Superseded: the header is corrected. The messages in the build scripts stay as they are, and the pull request flags them. |

## Evidence

- The architect did not read the guard source or rerun the scans. The critic read the pinned source and did not rerun the scans.
- The author ran the pinned guard on trees of 399, 400, 401, and 402 files on 2027-01-02. Row C81 has the verdicts.
- The local Hermes install smoke did not finish. The first install waits on a toolchain download that stalls on the author's network. The `smoke-hermes` CI job runs the same test at the same pin.
- After round 2, the citation gate read the `hermes-agent` guard path as a file of this repository. The amendment now names the guard file without line numbers, and row C81 keeps them. No claim changed.
