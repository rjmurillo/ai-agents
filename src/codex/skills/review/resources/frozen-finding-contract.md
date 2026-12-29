# Frozen finding contract (rounds after the first)

Round caps bound cost. They do not bound what a later round may count, so an open-ended re-scan raises new scope each round and the loop ends at the cap, not at clean (issue #6745). Round 1 scans the whole diff. The caller supplies `ROUND: N` context. After round 1 only two things count:

1. A defect the diff introduced. That covers lines the PR added or changed, the caller's own fix commits since round 1, and a regression the diff causes in code it did not touch.
2. An acceptance criterion the PR claims (PR body or linked issue) that is still unmet.

Everything else is a **flagged note**: a pre-existing defect the diff neither changed nor broke, a nice-to-have, or new scope no acceptance criterion asks for. A flagged note is listed, never counted. It does not block, does not enter `merge_verdicts`, and does not trigger another round. Only a counted finding can. The loop ends when a round counts nothing and has no `UNKNOWN` axis (`PASS`), or at the cap as the Caps section below states for each loop. A round that counts nothing but has an `UNKNOWN` axis is not `PASS`: rerun that axis, and escalate only when its evidence cannot be recovered.

## Running a later round

- Put `ROUND: N` on the line after `CONTEXT_MODE:` in every axis input, followed by the two counting rules above. Each axis returns counted findings under its verdict and flagged notes under a `Flagged notes` heading.
- Append `--frozen` to the Process step 4a arguments, keeping the rest. A verdict whose every cited location is outside the PR diff becomes `PASS`, and its findings become flagged notes. When the locations are mixed, the script keeps the verdict. Re-derive that axis verdict from the counted findings only: drop every finding whose location is marked `[pre-existing - not in this PR diff]`. Check each remaining finding against the two counting rules, because the script marks files, not lines, so a pre-existing defect on an untouched line of a changed file is unmarked. Keep what passes, tagged findings included, and flag the rest.
- A finding can count although its file is outside the diff. Tag the location line `[diff-caused]` for a regression the diff causes in a file it did not touch, and `[unmet-criterion]` for an unmet acceptance criterion that points at such a file. The script keeps the verdict of any output that carries a tag and never marks a tagged line pre-existing. Because the script judges by file, re-derive the verdict from the counted findings, as above. Axis inputs in a later round say so.
- A finding inside a changed file still needs rule 1. A defect on a line the PR did not touch, and did not break, is a flagged note.
- The local axes (Process step 1c) follow the same two counting rules. Before you short-circuit, set a `FAIL` or `WARN` again from the counted findings alone: one that fails the axis by itself keeps `FAIL` and short-circuits the review, only warnings make it `WARN`, and none makes it `PASS`. List the flagged notes in every case. `WARN` and `PASS` go on. `UNKNOWN` stays `UNKNOWN`.
- Stage 1 already counts only unmet acceptance criteria, so it runs unchanged.
- Report flagged notes in the Output section. The operator or owner decides what to do with them. The loop neither files issues nor fixes them.

## Caps

The caps stay as the backstop: 5 rounds for this skill, and the default 5 for `check_pr_round_cap.py`. For `/review`, round 5 follows the loop bound in SKILL.md: `PASS` ships. Any other verdict means: fix the open counted findings in the brief, then claim and start one fresh invocation per brief (`resources/round-cap.md`), which resets the round count but not the freeze: pass `--frozen`, and a note flagged by round 5 stays a flagged note. Escalate with every open counted finding, and the flagged notes as their own list, only when a fix needs a step outside the brief, any round has no counted finding and only an unrecoverable `UNKNOWN` axis, or the claim does not exit 0: exit 1 means that fresh invocation was already used, and exit 2 or 3 means no record proves it was not. A human checkpoint also resets the count and may `reset` the claim.

`check_pr_round_cap.py` keeps its own rule: when a cap is exceeded it returns ESCALATE (exit `1`), and the loop that calls it escalates.

PR-comment loops (`pr`, with its several-PR procedure) apply the same frozen-finding rules, under the `check_pr_round_cap.py` cap, through the review-conversation protocol's "Bounded loops and handoff" section.
