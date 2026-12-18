# Missing prerequisite

A stage uses this procedure when a finding cannot proceed without something that does
not exist yet. The state lives in a GitHub blocked-by dependency. It never lives in a
comment, a marker, or issue body text. Only users with triage or write access can set a
dependency, so only a dependency is trusted.

1. Reuse an open blocker. Run
   `python3 .claude/lib/ptk_run.py skills/github/scripts/issue/get_issue_relationships.py --issue <finding>`.
   If the finding already has an open blocked-by issue, reuse it. File nothing and
   create no link. Go to step 5. A closed blocked-by issue is not a blocker: do not reuse
   it. No other source selects a prerequisite. Do not search issue bodies or titles.
2. Check ownership. Pass the claim check in `prompts/claim-check.md` before you file
   anything, and again right before the link command in step 4. When the first check
   fails, stop without filing, and end the run with no record: the successor owns the
   cycle. When the second check fails, do not link. Close the prerequisite you just
   filed as not planned, with a one-line comment that names the lost claim, so no
   unlinked prerequisite stays open. Then end the run with no record.
3. File the prerequisite as its own friction issue in judge schema v1. Put the plain-text
   line `Prerequisite for #<finding>.` in its body as context for a human reader. Nothing
   reads that line as state.
4. Link it with
   `python3 .claude/lib/ptk_run.py skills/github/scripts/issue/set_issue_relationship.py --issue <finding> --relation blocked-by --target <prerequisite>`.
   If the command exits non-zero, read the finding's relationships with the step 1
   command. A link can land even when the command reports failure: when the finding is
   now blocked by this prerequisite, the link succeeded, so go to step 5. Otherwise pass
   the claim check again, then run the link command once more with the same target, and
   read the relationships again the same way. When the finding is now blocked by this
   prerequisite, the retry succeeded, so go to step 5. When a relationship read itself
   fails, the link state is unknown: do not close the prerequisite. Go to record with
   outcome `error` and name the prerequisite number in your final cycle report. If the
   read shows the finding still not blocked by this prerequisite, do not list the finding in `blocked` and stop work on it. Close the
   prerequisite you just filed as not planned, with a one-line comment that names the
   failed link. A reused prerequisite from step 1 needs no link and is never closed here.
   Then go to record with outcome `error`. That cycle counts toward the abort streak. If
   the close also fails, still record `error`. Name the open prerequisite number in your
   final cycle report so a person can close it. The record has no note field.
5. Stop work on the finding. List it in the record's `blocked` list only when a fresh read
   at record time shows an open blocked-by on it (the `ledger --append` call checks this
   and refuses the record otherwise). A finding without an open blocker returns to normal
   handling. Do not list it in `worked`. Never mark the finding attempted. A cycle that
   only blocked findings is not a worked `no-pr`. The abort-streak skip is decided once,
   when the append verifies an open blocker on each listed finding.
