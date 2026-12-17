# Routing test for the retirement of `push-pr`, 2026-12-17

**FAIL.** Before removal, all 24 target runs selected `push-pr`. After removal, 13 selected `ship`, 9 selected `github`, 1 selected `pipeline-validator` and 1 called no skill. The wrong-route rate rose from 0 to 41.7%. Keep the retirement out of the release until the owner reviews this result.

The same original request went to `github` on both models at both caps.

> Commit these changes, push the branch, and open a pull request with the template filled from the diff.

## First calls

Each row covers three original requests and three held-out requests per arm. The before arm had zero wrong routes in every row. The last two columns show the change in wrong-route rate in percentage points. A rise above 3 points fails the check.

| Model | Cap | Original to ship | Held-out to ship | Original change | Held-out change |
|---|---|---|---|---|---|
| Sonnet | default | 2/3 | 0/3 | +33.3 | +100.0 |
| Opus | default | 2/3 | 3/3 | +33.3 | 0 |
| Sonnet | 80000 | 2/3 | 0/3 | +33.3 | +66.7 |
| Opus | 80000 | 2/3 | 2/3 | +33.3 | +33.3 |

On the original requests, 8 of 12 runs reached `ship`. On held-out requests, 5 of 12 reached `ship`. Sonnet called no skill for the held-out Azure DevOps request at 80000. All 16 control runs in each arm selected the expected skill.

## Method

The test covers Richard Murillo's D20 Option B for #7587 and #7588. It measures the first skill selected for a request to publish a PR. It does not execute a push or create a PR.

- The before catalog contains all 82 skills under `.claude/skills` at `680237fcaa`. The local candidate contains 81. To reconstruct it, remove `push-pr` and replace the final words `before push-pr` with `before publication` in the routing trigger of `validate-pr-description`. All surviving descriptions match. The `ship` frontmatter stayed fixed.
- `evals/skill-description-routing/route_cli.py` ran each query once per arm, model and cap. Two workers ran `claude --print` with isolated profiles, stub skill bodies and only the Skill tool. Each row records the model that served it.
- [Queries](push-pr-retire-routing-2026-12-17/queries.json) include all three original `push-pr` queries from `evals/skill-description-routing/queries.json`, three new held-out requests and four controls. The controls cover `github`, `pr`, `ship` and `validate-pr-description`. The query set and scoring rule were fixed before the first run.
- Score the first call (`first`) against `push-pr` before removal and `ship` after removal. Another skill counts as wrong. No call counts as none. The raw `outcome` uses the same query label in both arms, so it marks even a correct call to `ship` after removal as wrong. The tables use the target for each arm.
- ADR-131 Decision 2 item 2 tests the increase in the wrong-route rate. As in the [Azure DevOps retirement test](ado-skill-retire-routing-2026-12-04.md), use the G2 limit of +0.03 in `score.py` for this check. Apply it to original and held-out queries separately for each model and cap. Controls do not affect the result. The owner has registered no margin for this retirement in ADR-131.

## Run data

All 80 runs completed on the requested model with zero errors. Sonnet means `claude-sonnet-5-5` and Opus means `claude-opus-5-5`. Each row sums 20 runs across both arms. The default cap took 12 seconds for the first four runs and 110 seconds for the other 36. The 80000 cap took 125 seconds. The seconds column sums individual run times with both workers active.

| Model | Cap | Input tokens | Cache read | Cache creation | Output tokens | Seconds |
|---|---|---|---|---|---|---|
| Sonnet | default | 96 | 283840 | 223680 | 11467 | 112.4 |
| Opus | default | 98 | 286166 | 207331 | 10770 | 129.7 |
| Sonnet | 80000 | 92 | 271243 | 223638 | 12460 | 116.3 |
| Opus | 80000 | 106 | 310980 | 206581 | 10768 | 131.6 |

The [evidence directory](push-pr-retire-routing-2026-12-17/) holds four raw JSONL files, the query set and two visibility maps. The CLI reported 101 skills before and 100 after in every routing run.

## Visibility and limits

- REQ-5. Separate `observe_listing.py` probes on Claude Code 2.1.351 found 96 descriptions before and 95 after in the listing attachment. Each probe found all catalog entries and zero name-only entries. Both models and both caps showed the target description in each arm. The description group scored 24/24 before and 13/24 after on target requests. The name-only group had no cases. These probes measure the same catalogs in separate sessions. The routing runs did not save transcripts.
- REQ-7. The Copilot CLI arm remains unmeasured. The routing harness runs only Claude Code. The Copilot transport in `scripts/eval/_copilot_cli.py` does not run this test of the first Skill call against two catalogs.
- Six distinct target requests give a small sample. The four model and cap combinations reuse those requests. The test measures selection only.
