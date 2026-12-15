# ADR-115 Debate Log 12

- **ADR**: `.project-toolkit/architecture/ADR-115-native-plugin-support-per-host.md`, the Status note on the proposed job layout, Decision 6 (the `security-scan` bullet, the "Cross-pack reads become name references" bullet, and the Exclusions bullet), Deferred Items, Consequences, and Reversibility.
- **Scope**: the branch `feat/w6-hermes-review-ship` restores `security-scan`, `review`, and `ship` to the Hermes `delivery` pack under the Decision 6 rewording rule. It changes the `delivery` row and the `excluded` list of `templates/platforms/hermes.yaml`. It moves no skill between packs and puts no other part of the proposed job layout in force.
- **Prior debate log**: `.project-toolkit/critique/ADR-115-debate-log-11.md` (closed by consensus; one row of it was corrected on the branch `feat/w6-host-claim-ci`, which this branch follows).
- **Claims ledger**: `.project-toolkit/critique/ADR-115-claims-ledger.md`, section "Delivery restoration amendment (2026-12-15)", rows C38 to C69.
- **Panel**: full (architect, critic, independent-thinker, security, analyst, high-level-advisor). The amendment changes the pack table that the build reads.

## Triggers

- Issue #7591 tracks the Hermes delivery pack. The pinned guard rated `security-scan` `dangerous`, which kept `review` and `ship` out of every pack.
- Decision 6 says: "A later change can restore a skill by rewording the flagged prose at its template."
- The restoration fills the delivery budget (399 of 399 files on 2026-12-15), which Deferred Items names as the trigger for the next split or move.

## Exit gates before the debate (adr-generator, 2026-12-15)

| Gate | Result |
|---|---|
| Claims ledger | VERIFIED. Rows C38 to C62 written from working-tree reads and command runs before round 1. Rows C63 to C69 added for the round 1 resolutions. |
| Documentation accuracy | NOT RUN as a scanner pass. `doc_accuracy.py` selects files through `--diff-base`, which reads committed changes only. The refuting seat and the six seats checked the amended sentences against the code. |
| Self-consistency | VERIFIED after the round 1 fixes. The amended sentences agree with the Decision 6 rewording rule, the name-reference rule, and the Deferred Items trigger. The amendment edits no sentence of the proposed layout. |
| Refuting seat (analyst) | Two passes. Pass 1: 10 findings (2 wrong line numbers, 2 wrong or too-wide statements, 5 statements with no ledger row, 1 note). All were corrected in the text or given a row (C57 to C61). Pass 2: 2 statements with no ledger row and no contradiction in the tree; rows C55 (extended) and C62 now hold the evidence. No third pass ran. |

## Round 1

Votes: architect Disagree-and-Commit, critic Disagree-and-Commit, independent-thinker Disagree-and-Commit, analyst Disagree-and-Commit, security Accept, high-level-advisor Accept. No P0. No Block.

| ID | Seat | Finding | Disposition |
|---|---|---|---|
| R1-P1-1 | architect | The text called the code-built path at `scripts/codeql_prestep.py:60` an accepted risk. The rule in force makes review the control for such a lookup, and allows a sibling-pack lookup only through `_packs.py`. | Resolved. The bullet now says this review caught the lookup and records a named exception: one path, its effect, and two end conditions. The script looks in its own pack only (C69), so it reads no sibling pack. On Hermes the guarded local scan reports `SKIPPED` also when the quality pack is installed, and `review` never reports that as clean (C66). `_packs.py` ships in the authoring pack, and a copy in delivery needs a free file that delivery does not have. |
| R1-P1-2 | architect, independent-thinker | The delivery projections in the proposed layout (372 files) and in Alternatives Considered (384 files) are stale, and the amendment did not say so. | Resolved. Deferred Items now says both projections predate the restoration, names seven layout skills that are not in the tree, and says the owner needs a new count (C68). The proposed text is not edited. |
| R1-P1-3 | critic, analyst, independent-thinker | The text named no way to unblock the next delivery file and left out the step from 399 to 400. | Resolved. Deferred Items and Consequences now name the three owner options (raise `packMaxFiles` to 400, split, move) and the interim fact that a pull request that adds a delivery file passes the build only when it also removes one (C63, C64). |
| R1-P1-4 | analyst | "adds a file to any delivery skill" was narrower than the check, which counts every file of the pack. | Resolved. Both sentences now say "the delivery pack" and name a shared `lib/` file and a new skill (C63). |
| R1-P1-5 | critic | The text did not say how a `SKIPPED` CodeQL scan shows to the user. | Resolved. The bullet says `review` prints the status line and never reports it as clean (C66). |
| R1-P1-6 | critic | Nothing was named that scans the three skills again when the Hermes pin moves. | Resolved. Consequences says the platform file is a smoke path, so a pin change runs `smoke-hermes`, which scans every pack with the new guard (C67). |
| R1-P1-7 | independent-thinker | Name two split candidates so the owner holds a decision brief. | Deferred. The ADR records the facts and the trigger. The choice of a split is the owner's: issue #7591 says "No worker decides it." The pull request body gives the delivery file count per skill. |
| R1-P1-8 | high-level-advisor | Before merge, check that no open pull request adds a delivery file. | Deferred to the merge step. The pull request body states the merge-order risk, and the pull request waits for the owner under the issue #7591 rule that Hermes pack pull requests never auto-merge. |
| R1-P2-1 | security, architect | Joining a path from parts is not a general way to pass the reference check. | Resolved. The bullet says it is acceptable only for a path that the code matches and never reads. |
| R1-P2-2 | security | The skip of a reading list is silent. | Resolved. The bullet says a skipped reading list leaves no line in the review output. |
| R1-P2-3 | analyst | The delivery byte size after the restoration was not recorded. | Resolved in the ledger: 5136228 bytes against a cap of 10485760 (C65). |
| R1-P2-4 | architect, independent-thinker | The Status note puts an "in force" sentence inside a paragraph about a layout that is not in force. | Noted, no change. The sentence names the Decision 6 rule and says no other part of the layout is in force (C62). |
| R1-P2-5 | architect | This log did not exist when the Status note cited it. | This file is that log. It is committed with the amendment. |
| R1-P2-6 | critic | After an undo, the reworded lines and the skip instruction stay in the prompts. | Noted, no change. Reversibility says undoing them is a separate edit. |
| R1-P2-7 | security | The two reworded `security-scan` lines keep the guidance and are honest prose. | Noted, no change. The seat compared the old and new text: the here-document rule and the `cat <<'EOF' \| sh` example stay, and the table row keeps its pattern, its HIGH rating, and a description of the attack. |

## Round 2

Votes: architect Accept, critic Accept, independent-thinker Accept, security Accept, analyst Accept, high-level-advisor Accept. No P0 or P1 open.

Each seat checked the dispositions of its own round 1 findings against the ADR text and the ledger. No seat ran a measurement again in round 2.

Reservation on record (architect): the restoration leaves delivery with no free file under `packMaxFiles`, and the next split or move is not decided. The seat accepts because Deferred Items names the owner's options, the interim fact, and issue #7591, and because the pull request waits for the owner.

## Outcome

Consensus in round 2: six of six Accept. The frontmatter `status` does not change. The amendment is recorded with `date: 2026-12-15`.

Open for the owner, not decided here:

- The next step for the delivery budget: raise `packMaxFiles` to 400, split, or move (issue #7591).
- The end of the `scripts/codeql_prestep.py:60` exception: `codeql-scan` in the pack that holds `review`, or a sibling-pack helper that delivery can hold.
- The merge of the pull request that carries this amendment.

## Post-consensus correction (2026-12-15)

`pre_pr.py` failed three gates on the amended text and on `templates/platforms/hermes.yaml`. None of the fixes changes what the amendment states.

- ADR lifecycle check `cited-paths-exist`: lines 135 and 136 named four files by a path relative to the skill (`references/vulnerability-patterns.md`, `resources/codeql-prestep.md`, `scripts/codeql_prestep.py`, `scripts/codeql_scanner_guard.py`). Each now has its full path under `src/claude/skills`. Ledger row C70 records the read.
- Citation freshness, added lines: the older sentence on line 135 cited line 180 of the `security-scan` skill file. The reader list is at line 194 on 2026-12-15, so the sentence now gives line 180 with its date, 2026-11-25. The amended sentences give line numbers in words.
- Citation freshness, reverse pass: the first form of the `hermes.yaml` edit added four lines above the pack table, and two records cite that file by line (ADR-131 line 177 and `SPEC-ship-driver.md` line 267). The three skill names now sit on one existing row of the delivery list, and the dated note sits in the `excluded` block in place of the three rows that left it. Every other line of the file keeps the number it has on `main`. Ledger rows C48, C59, and C60 cite the new numbers (21, 60 to 61 and 67 to 68, and 81).

The six seats did not vote again. The text keeps the same content on the same physical lines of the ADR, which stays at 270 lines.
