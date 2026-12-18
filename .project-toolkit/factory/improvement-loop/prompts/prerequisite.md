# Missing prerequisite

A stage uses this procedure when a finding cannot proceed without something that does
not exist yet. The state lives in a GitHub blocked-by dependency. It never lives in a
comment or a marker.

1. Reuse a linked prerequisite. Run
   `python3 .claude/lib/ptk_run.py skills/github/scripts/issue/get_issue_relationships.py --issue <finding>`.
   If the finding already has an open blocked-by issue, reuse it. File nothing and
   create no link. Go to step 5.
2. Reuse a filed prerequisite. Search open and closed issues with the github skill for
   the plain-text line `Prerequisite for #<finding>.`. If an issue has that line, use
   it as `<prerequisite>` and go to step 4.
3. File the prerequisite as its own friction issue in judge schema v1. Put the plain-text
   line `Prerequisite for #<finding>.` in its body. The line is provenance for a reader
   and decides nothing.
4. Link it with
   `python3 .claude/lib/ptk_run.py skills/github/scripts/issue/set_issue_relationship.py --issue <finding> --relation blocked-by --target <prerequisite>`.
   If the command exits non-zero, do not list the finding in `blocked`. Stop work on it
   and go to record with outcome `error`. That cycle counts toward the abort streak.
5. Stop work on the finding. List it in the record's `blocked` list only after the link
   exists (exit 0 in step 4, or an open blocked-by found in step 1). Do not list it in
   `worked`. Never mark the finding attempted. A cycle that only blocked findings is
   not a worked `no-pr`.
