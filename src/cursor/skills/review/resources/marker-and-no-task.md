# Review marker format and the no-subagent path

`/review` loads this file before the final verdict, when it writes the PASS marker, or when its host has no subagent tool. The reader is `.claude/skills/review/scripts/validate_review_marker.py` (`MARKER_TRAILER_KEY = "Reviewed-By"`, `ARTIFACT_TRAILER_KEY = "Review-Artifact"`).

## Why the marker carries a report

A bare trailer is a sentence anyone can type. A subagent that never ran the axes could write `git commit --allow-empty --trailer "Reviewed-By: ..."` and pass every gate. The report is the reviewer's artifact, and the `Review-Artifact` digest binds the marker to that exact text. The digest shows the report was not edited after the trailer was written and that a report exists to read. It does not prove who wrote the report. Reviewers of the branch can read the report in the marker commit body.

## Marker format

```text
--- review report ---
Reviewed-SHA: <reviewed-tip-sha>
<axis>: <VERDICT>
--- end review report ---

Reviewed-By: /review@<comma-separated-axis-list> on <reviewed-tip-sha>
Review-Artifact: sha256:<digest of the report lines>
```

The report has one `<axis>: <VERDICT>` row per axis in the axis list. The verdict is that axis's extracted token from SKILL.md Process step 6 (`extract_verdict`, or step 1c's `adapt_local_axis_verdict` for the local axes `code-qualities-assessment`, `doc-accuracy`, `golden-principles`, and `taste-lints`). The validator accepts `PASS`, `COMPLIANT`, `PARTIAL`, and `WARN`; write `WARN` only when it was acknowledged. The `security` row is stricter: only `PASS` or `COMPLIANT` backs a marker, because a `WARN` or `PARTIAL` there is an open security finding that the CRITICAL-path push gate also rejects. This holds after the step 4a scope downgrade too: a security finding that sits wholly outside the diff becomes `WARN`, and a `WARN` security row still blocks the marker, so fix it or re-run the axis once it is resolved. The validator rejects a report with a missing, extra, or failing row, a report that names another SHA, and a digest that does not match.

## Verification before the marker

- [ ] `citation_preflight.py` exited `0` on the reviewed tip, before any axis ran. Only an install whose `SKILL.md` has no citation preflight step, such as Hermes, runs no citation check. There, this item passes when the report says so, because pre-push can still find a stale citation after the marker. Where the step exists, a missing script is an exit `2` and never passes this item
- [ ] The `spec-compliance` Stage-1 axis file exists under `references/spec-compliance.md` and runs before Stage 2 (Process step 2)
- [ ] Every non-spec `references/*.md` file is either selected by change risk or reported as SKIPPED with a reason, and deep review still runs the full set (11 with the current set: analyst, architect, qa, security, devops, roadmap, reliability, observability, agent-safety, decision-rigor, code-quality)
- [ ] Stage-2 selection came from `select_axes.py` over the verified three-dot diff; local axes stayed out of `canonical_selected`; an unclassifiable path, a blank-only path list, or an unknown `--effect` gave `fail_closed: true`
- [ ] Each axis emits a parseable verdict line per the `extract_verdict` regex
- [ ] The verdict library resolves under one of the two documented candidate paths
- [ ] `merge_verdicts` produces a single final verdict consistent with the rules in Process step 7
- [ ] The selected local axes ran before any model axis (Process step 1c); on a counted local `FAIL`, every model axis is marked `SKIPPED` and the final verdict is `CRITICAL_FAIL`
- [ ] On a Stage-1 `CRITICAL_FAIL`, Stage 2 axes are marked `SKIPPED` and the final verdict is the Stage-1 `CRITICAL_FAIL`; on a Stage-1 `UNKNOWN` (INCONCLUSIVE), Stage 2 STILL runs and the UNKNOWN is carried into the merge (it never suppresses a real Stage-2 finding such as a security `CRITICAL_FAIL`)
- [ ] When Stage 2 runs, the output table contains the spec-compliance row plus one row per candidate axis with selection status and reason, and deep review still yields 16 rows with the current set, plus the final verdict line
- [ ] Step 4c ran, its verdict joined the step 7 merge, and the table has a `correctness` row

## Write steps

Write the marker only after a review on path 1 or 2 below. An in-session review (path 3) never writes one, whatever its verdict.

A re-run after PASS writes another marker, which is safe.

A commit cannot name its own SHA in a trailer (the SHA hashes the trailer, so writing the SHA changes the SHA, with no fixed point). Record the reviewed tip, then write an empty marker commit on top of it.

After the marker lands, you may merge `origin/main` into the branch without a new review. The validator and the security-review gate step over a merge commit when its second parent is on `origin/main` (change it with `--base-ref`) and its tree equals what `git merge-tree --write-tree` computes for its two parents. A merge that needed conflict edits, carries an extra edit, or pulls in another branch is new code: run `/review` again. Rebasing or amending rewrites the reviewed tip and always needs a new review.

1. `REVIEWED_TIP=$(git rev-parse HEAD)` (the code that was reviewed).
2. Build the axis list from the axes that ran (comma-separated stems, e.g. `analyst,architect,qa,security,...`).
3. Write `report.txt` with the lines from `--- review report ---` through `--- end review report ---`, delimiters included and no trailers (blank lines and trailing spaces inside the block are dropped before hashing): `Reviewed-SHA: $REVIEWED_TIP` and one row per axis from its extracted verdict. Never write a row for an axis that did not run.
4. `DIGEST=$(python3 <validate_review_marker.py> --digest report.txt)`
5. Write `marker-message.txt`: the subject `review: /review PASS marker`, a blank line, the contents of `report.txt`, a blank line, then the `Reviewed-By` and `Review-Artifact: $DIGEST` trailers.
6. `git commit --allow-empty -F marker-message.txt`

## Running without a subagent tool

The reviewer for each axis needs the axis prompt and the diff, and nothing from the authoring session. A session that wrote the diff MUST NOT review it in its own context and then write the marker. Pick the first path the host supports.

1. **The host's subagent tool.** This is SKILL.md Process as written: one child per axis. Claude Code: `Task` with `subagent_type`. Copilot CLI: `task` with `agent_type="project-toolkit:<role>"`. Codex: `spawn_agent` with `agent_type` and `fork_turns` set to `none`, because the default forks the parent's turns into the child. Muse Code: `subagent_spawn` with `role`. No agent for the role: use the host's general-purpose agent with the axis prompt.
2. **A fresh `claude -p` process per axis**, when `claude` is on `PATH`:

   ```bash
   # <axis-prompt> is the resolved references/{role}.md, or resources/technical-review.md for the step 4c correctness pass; context.txt starts with the CONTEXT_MODE line, then the diff.
   claude -p --safe-mode --setting-sources "" --settings '{"disableAllHooks":true}' --strict-mcp-config --disable-slash-commands --tools "Read,Grep,Glob" --allowedTools "Read,Grep,Glob" --system-prompt-file "<axis-prompt>" --output-format stream-json --verbose --include-hook-events < context.txt > "axis-{role}.jsonl"
   python3 <validate_review_marker.py> --isolation "axis-{role}.jsonl" --out "axis-{role}.out"
   ```

   A plain `claude -p` loads the user's settings, plugins, MCP servers, hooks, and auto-memory. A memory hook can then put a verdict from an earlier review into this review's context, so the reviewer is not independent. The flags close those channels: `--safe-mode` turns off plugins, CLAUDE.md, and auto-memory; `--setting-sources ""` and `disableAllHooks` stop settings files and hooks; `--strict-mcp-config` stops MCP servers; `--disable-slash-commands` stops skills; `--tools` leaves only Read, Grep, and Glob. Do not remove a flag. `--include-hook-events` puts any hook that still runs into the stream, so the check can see it.

   `validate_review_marker.py --isolation` writes the reviewer's answer to `axis-{role}.out` and reports each open channel (hooks, MCP servers, extra tools, auto-memory, skills). Exit `0`: the reviewer had no outside context. Exit `1`: a channel was open. Exit `2`: the stream has no `init` or `result` event, or its `init` event lacks the tool, MCP, or skill list, so the axis is `UNKNOWN` and `axis-{role}.out` is left empty. A CLI that rejects a flag gives exit `2` too.

   Follow SKILL.md Process with these substitutions. Step 3, the complexity classifier, runs as its own `claude -p` process with the analyst prompt. Run the step 1c local axes first, in this session. When none returns a counted `FAIL` (`resources/frozen-finding-contract.md` for a later round), run the Stage-1 `spec-compliance` axis, then the step 1b selection as step 4 does, then step 4c, one process each.
3. **Each axis in this session, in turn.** No subagent tool and no `claude`: the case on a Codex or Muse Code host without a spawn tool. Run the axes in SKILL.md Process order. For each one, read only its axis prompt and `context.txt`, write the axis output to `axis-{role}.out`, and finish it before the next starts. It is not independent of this session, so it NEVER writes the PASS marker: report the merged verdict with the label `in-session review, no marker`, and leave the marker to a later run on path 1 or 2.

On paths 2 and 3, run `validate_findings_scope.py` on each `axis-{role}.out` as in step 4a before extracting its verdict, so an out-of-scope finding downgrades as it does on path 1. The step 1c local axes run their scripts as written, before any `axis-{role}.out` exists. Extract each verdict as in SKILL.md Process step 6, and keep every `axis-{role}.out` file as the evidence behind the report. An axis that crashes or emits no verdict is `UNKNOWN`.
On path 2, the marker is allowed only when `validate_review_marker.py --isolation` exited `0` for every axis. Exit `1` on any axis: report the merged verdict with the label `path 2 not isolated, no marker`. Exit `2`: that axis is `UNKNOWN`.
Path 3 always ends without a marker.
