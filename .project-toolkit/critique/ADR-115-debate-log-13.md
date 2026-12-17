# ADR-115 Debate Log 13

- **ADR**: `.project-toolkit/architecture/ADR-115-native-plugin-support-per-host.md`, Decision 6, the `security-scan` bullet (line 135), last sentence.
- **Scope**: facts only. After debate 12 closed, the branch `feat/w6-hermes-review-ship` refactored four scripts under `src/claude/skills/security-scan/scripts/` to lower lint counts (commits `666cfcc803`, `b34da9aae9`, `0a5fe16e68`, and `c4f4e31954`, 2026-12-15). The sentence "Neither line runs, and no scanner code or pattern changed." then was false at the branch tip. It now says that the rewording changed no scanner code or pattern, and that the same pull request refactored four scripts with behavior kept and left `scan_patterns.py` alone. No decision, pack table, or status changes.
- **Prior debate log**: `.project-toolkit/critique/ADR-115-debate-log-12.md` (closed by consensus). One cell of its header changed: "rows C38 to C69" now reads "rows C38 to C70", because its own post-consensus section added row C70.
- **Claims ledger**: `.project-toolkit/critique/ADR-115-claims-ledger.md`, rows C39, C41, C51, C52, and C65.
- **Panel**: reduced (architect, critic). The edit is prose only: it changes no executable enforcement and no rule that a gate reads.

## Triggers

- `/review` round 2 on the branch at `e2ff61c465` (2026-12-15). The decision-rigor axis and the correctness pass each counted the sentence and ledger row C41 as false at the tip, and the security axis noted the same. The architect axis found the byte count of row C65 out of date.
- Issue #7591 tracks the Hermes work this branch belongs to.

## Exit gates before the debate (2026-12-15)

| Gate | Result |
|---|---|
| Claims ledger | VERIFIED. Row C41 is rewritten from two `git diff --stat` runs. Rows C39, C51, C52, and C65 carry a second measure at `f3e053bc13`. |
| Documentation accuracy | NOT RUN on the new sentence as a scanner pass: `doc_accuracy.py` reads committed changes only. On the committed branch at `f3e053bc13` it returned PASS. The two seats ran the commands that the sentence rests on. |
| Self-consistency | VERIFIED by both seats. No other sentence of the amendment (lines 135 and 136, the Status note, Deferred Items, Consequences, Reversibility) speaks of scanner scripts. |
| Refuting seat (analyst) | NOT RUN as a separate seat. Three review axes refuted the old sentence on their own, and that is the trigger for this edit. |

## Round 1

Votes: architect Accept, critic Accept. No P0.

| ID | Seat | Finding | Disposition |
|---|---|---|---|
| R1-P1-1 | critic | Row C65 gave 5136228 bytes for the delivery pack. The cleanup commits made the pack larger. | Resolved. Row C65 gives 5152626 bytes at `f3e053bc13` (2026-12-15). The cap is 10485760 bytes. |
| R1-P2-1 | architect, critic | The guard ratings of rows C39 and C51, and the smoke result of row C52, were measured before the scripts changed. The guard reads the scripts. | Resolved. Each row carries a second measure at `f3e053bc13` (2026-12-15) with the pinned Hermes commit `63d0b94120`: the same verdicts and `13 passed`. |
| R1-P2-2 | critic | "Pattern" could also mean the reworded row of `vulnerability-patterns.md`. | Resolved. Row C41 says "pattern file", and the sentence names `scan_patterns.py`. |
| R1-P2-3 | architect | Row C20 cites lines 62 to 65 of `scan_bash_heredoc.py`. | No change needed. The comment is at the same lines at `f3e053bc13`. |

Both seats ran `git diff --stat 9855c58d7d 9423a87d6c -- src/claude/skills/security-scan/scripts` (no output) and the same diff to `HEAD` (four files; no line for `scan_patterns.py`). Both seats took "with behavior kept" from the test evidence and the code review, and did not check a script diff themselves.

## Outcome

Consensus in round 1: two of two Accept. The frontmatter `status` does not change. The ADR stays at 270 lines, and each other line keeps its text.

Open for the owner, not decided here:

- The three points of debate log 12 stand.
- The anti-slop count ratchet is red on 20 rules for the pull request that carries this amendment (2026-12-15, `f3e053bc13`). The options are in `.project-toolkit/analysis/hermes-restore-anti-slop-shares-2026-12-15.md`, section "Open for the owner".
