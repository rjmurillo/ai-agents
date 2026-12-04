# ADR Debate Log: ADR-093 hook sentence matched to the Semgrep allow path

## Summary

- **ADR**: ADR-093 (`.project-toolkit/architecture/ADR-093-verify-red-checks-with-the-same-checker.md`)
- **Rounds**: 2 of 10
- **Prior debate log**: `.project-toolkit/critique/ADR-093-debate-log.md`, closed. This log reopens none of its findings.
- **Outcome**: Consensus, 2 of 2 Accept in round 2
- **Final Status**: unchanged (`accepted`). The edit changes no decision. It moves the frontmatter `date` only; `status`, `implemented`, and every other field stay.
- **Panel**: reduced panel, architect and critic. The edit rewrites prose in one paragraph of the Decision section. It changes no enforcement code, no rule file, and no text that another gate reads. Both seats checked this and agreed (round 1 architect, round 2 architect).

## Trigger

Issue #7808 asked for ADR-093 to match the hook after the #7591 fix. PR #7869 (`d3ad7f9cdb`, 2026-11-28) added an allow path to the `security-suppressions-staged` hook. The ADR sentence said the hook "forbids the obvious escape".

## Change

The sentence in the Decision section now says what the hook does with a suppression comment. It records that the hook blocked every net-new suppression comment in the files it scans when the record was written, and that since PR #7869 (2026-11-28) it allows one form. It names `ALLOWED_SEMGREP_SUPPRESSIONS` and `is_blocked_suppression_line` as the code that holds the allow path. It does not spell the suppression directive, and it states no count of paths or rule ids.

The frontmatter `date` moves from 2026-08-07 to 2026-12-04, the last-updated date, per Amend step G3 of the `adr-generator` skill. The doc-date-drift advisory flagged the old date against the new text. The generated ADR index row follows the date. Status, `implemented`, and every other frontmatter field stay as they were.

## Claims ledger

Commands ran in the working tree on branch `fix/semgrep-core-crash-and-dead-helper`, based on `origin/main` `8ccc4a30f8` (2026-12-03).

| Claim | Kind | Command or read | Result |
|---|---|---|---|
| The staged hook reaches `is_blocked_suppression_line` | behavior | `lefthook.yml` job `security-suppressions-staged`, then `check_staged_suppressions`, `_textual_suppression_violations`, `_suppression_violations_in_diff` in `scripts/validation/git_hook_policy.py` | Read in full. The diff scan calls the predicate for each added and removed line. |
| Allow needs a whole-line match, one rule id, an optional line-length waiver | behavior | Read `_ALLOWED_SEMGREP_LINE_RE` and `is_blocked_suppression_line` | `fullmatch` on the pattern. Any other text on the line blocks. |
| Allow needs the exact path and rule id in `ALLOWED_SEMGREP_SUPPRESSIONS` | behavior | Read `is_blocked_suppression_line` | The key is the pair of normalized path and rule id. |
| PR #7869 landed on 2026-11-28 | quote | `git log -1 --format='%h %ad %s' --date=short d3ad7f9cdb` | `d3ad7f9cdb 2026-11-28 fix(validation): allow exact Semgrep entries for ptk_run.py _launch (#7869)` |
| #7869 is the only commit that added the allow list | absence | `git log -S"ALLOWED_SEMGREP_SUPPRESSIONS" -- scripts/validation/git_hook_policy.py` | One hit, `d3ad7f9cdb`. |
| No allow path existed when the record was written (2026-08-07) | absence | `git show d516d7bbbc:scripts/validation/git_hook_policy.py`, the last commit to the file on or before 2026-08-07 | 0 matches for `is_blocked_suppression_line`, 0 for `ALLOWED_SEMGREP_SUPPRESSIONS`. The scan was a bare `SECURITY_SUPPRESSION_RE` match. |
| The hook judges net-new additions in scanned suffixes only | behavior | Read `_suppression_violations_in_diff` and `SECURITY_SUPPRESSION_SUFFIXES` | Only `+` lines count, and an equal removal of the same identity earns credit. The suffix set holds the Semgrep, Bandit, and Ruff suffixes. |
| The edit has no em dash, no en dash, no count | quote | Search of the file for U+2013 and U+2014 | 0 matches. |

Exit gates from `adr-generator`: claims ledger VERIFIED (this table). Documentation accuracy skill: NOT RUN, because the edit adds no path or line citation and the two seats checked each clause against code. Self-consistency: VERIFIED by the seats, no other ADR-093 text contradicts the new sentence. Refuting seat: the round 1 critic.

## Round 1 Summary

### Key Issues Addressed

- Critic P1: "every other suppression comment still blocks" overclaimed. The hook checks net-new additions in scanned suffixes. Moved suppressions earn credit, and a file with another suffix is out of scope.
- Critic P2: the first text hid the optional line-length waiver, and "blocks the obvious escape" read against the allow clause.
- Architect P2: same omission of the waiver.
- Architect P1, flag only: `.agents/governance/GOTCHAS.md` near line 1194 still says the hook rejects any suppression comment. The same file documents the allow path elsewhere.

### Major Changes Made

- The sentence now says "net-new", "in the files it scans", and "optional line-length waiver". It frames the escape as "a suppression comment" and drops "blocks the obvious escape".

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accept. One P1 flag outside the ADR sentence. |
| critic | Disagree-and-Commit on the P1 overclaim. |

## Round 2 Summary

### Key Issues Addressed

- All round 1 items in the ADR sentence resolved. Neither seat re-raised one.
- Architect P2 nit: "every other net-new suppression comment" needs the word "security", because `SECURITY_SUPPRESSION_RE` excludes typing suppressions and a non-security noqa.
- Critic P2: a byte-identical generated mirror of a reviewed file passes (`_drop_verbatim_mirror_violations`), so the word "net-new" is slightly broad for a mirror copy.

### Major Changes Made

- One word added after round 2: "security" in the last clause. It narrows the claim to what `SECURITY_SUPPRESSION_RE` matches, and it adds no new claim.
- The mirror exemption is deferred as P2. A mirror copy of a reviewed suppression is not new to the repository, and the sentence does not claim otherwise. The ADR stays at the level the owner's issue asked for.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accept. |
| critic | Accept. |

## Flags outside this edit

- `.agents/governance/GOTCHAS.md` lines 1194-1195 say the hook "rejects any suppression comment in staged changes". Issue #7808 does not name it. No change here.
