# Claims Ledger: ADR-072, one dated fact in decision 4 (edit of 2026-12-15)

Scope: line 373 and the frontmatter `date` (line 7) of `.project-toolkit/architecture/ADR-072-jtbd-plugin-architecture.md`. Checked on 2026-12-15 in the working tree of branch `feat/w4-packaging-evaluation`, on top of `39d8ee925e` (2026-12-15). A date beside a commit is the date of that commit.

Why the edit: before this branch, lines 372 to 374 said that ADR-064 "does not mention ADR-072 anywhere" and gave a `grep` of the working tree that "exits 1". The ADR-064 amendment of 2026-12-15 on this branch names ADR-072, so that `grep` now exits 0 and the statement was false in the tree of this branch. The edit binds the statement to the commit where it is true.

| # | Claim | Kind | Command | Result |
|---|---|---|---|---|
| 1 | ADR-064 does not mention ADR-072 at `2638cc2d8e` (2026-12-15) | absence | `git show 2638cc2d8e:.project-toolkit/architecture/ADR-064-commands-to-skills-migration.md \| grep -n '072'`. The claim is about one file at one commit, so the search covers that file | VERIFIED: no output, exit 1 on 2026-12-15 |
| 2 | `2638cc2d8e` is a commit of 2026-12-15 | behavior | `git show -s --format=%cI 2638cc2d8e` | VERIFIED: `2026-12-15T19:06:07Z` |
| 3 | The ADR-064 amendment of 2026-12-15 names ADR-072 | path | `grep -n '072' .project-toolkit/architecture/ADR-064-commands-to-skills-migration.md` in the working tree, then the nearest `## ` heading above each hit | VERIFIED on 2026-12-15: 2 lines. Line 363 sits under line 322, `## Amendment 2026-12-15: the full plugin stays the default install`. Line 482 sits under line 475, `## Related Decisions`, and its text names "Amendment 2026-12-15" |
| 4 | The record keeps its length | count | `wc -l` on the record in the working tree and on `git show HEAD:` of the record | VERIFIED on 2026-12-15: 628 lines before the edit and 628 lines after it |
| 5 | The edit changes 2 lines and no other text | behavior | `git diff -U0` on the record | VERIFIED on 2026-12-15: 2 hunks, line 7 (`date: 2026-06-09` to `date: 2026-12-15`) and line 373 |
| 6 | The frontmatter `date` agrees with the new dated line | behavior | `adr_problem` of `scripts/validation/doc_date_adr.py` on the working tree with commit date 2026-12-15 | VERIFIED on 2026-12-15: with the old `date` it returned `AdrProblem(date_line=7, other_line=373, suggested=datetime.date(2026, 12, 15))`; with `date: 2026-12-15` it returned `None` |
| 7 | The record stays inside the lifecycle baseline | behavior | `uv run python scripts/validation/check_adr_lifecycle.py` | VERIFIED on 2026-12-15: `[PASS] 143 violation(s) across 131 ADR record(s), none outside the baseline.` |
| 8 | No link of the record broke | behavior | `uv run python scripts/validation/check_adr_links.py` | VERIFIED on 2026-12-15: `check_adr_links: 0 violation(s) across 6353 tracked markdown file(s)` |

## Residual note

Not a row, because the edit does not touch it. Lines 371 to 372 of the record say that a `grep` for the sentence that line 370 quotes "returns only this record". On 2026-12-15, `git grep -c` for that sentence over the tracked `*.md` files returns 2 files: the record (2 lines) and `.project-toolkit/critique/ADR-072-jtbd-plugin-architecture-debate-log.md` (2 lines, 182 and 183). The debate log quotes the sentence as part of the same correction. The brief for this edit limited it to the statement about ADR-064, so the clause stays as it was.

A second item that the edit does not touch: the prose section `## Date` (lines 115 to 117) holds `2026-06-09`. The frontmatter `date` is the "last updated" field (`.project-toolkit/architecture/ADR-073-adr-lifecycle-frontmatter.md:49`), so the two fields now differ by design of the edit. `check_adr_lifecycle.py` reports `prose-frontmatter-agree 0 / 0` on 2026-12-15.

## Gate results

- Gate 1, claims ledger: this file. 8 rows on 2026-12-15, 8 VERIFIED by the commands in the table.
- Gate 2, documentation accuracy: VERIFIED on 2026-12-15 on the final text (a `sonnet` agent ran the cited command and read both trees of ADR-064). A first run on an earlier form of line 373 gave one wording note ("before its amendment" gave no order, because both commits carry the date 2026-12-15); the final form states a fact about the tree of the commit. It gave no P0 and no P1 in either run.
- Gate 3, self-consistency: VERIFIED. The edit changes no Decision item and no Consequences text, so no pair of items changed.
- Gate 4, refuting seat: VERIFIED on 2026-12-15, 0 factual findings (`analyst` on `haiku`, 40 seconds, 42,247 subagent tokens). The seat is read-only and cannot run git or a script, so it checked row 3, the working-tree half of row 4, and both residual notes by file reads, and it returned "UNAVAILABLE to this seat" for rows 1, 2, 5, 6, 7, and 8.
- Gate 5, hand-off: `.project-toolkit/critique/ADR-072-debate-log-2.md`, reduced panel, 2 of 2 seats ACCEPT on 2026-12-15.
