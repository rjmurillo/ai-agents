# Routing test for the retirement of `push-pr`, 2026-12-17

**Round 3 passed.** Richard approved D23 Option A on 2026-12-17 after Round 1 failed. Round 2 passed routing, but the Round 2 `ship` description dropped `Read before you answer any /ship question` and failed `verdict-P1-ado-description-is-a-path` and `verdict-RC-4` in skill evaluation. Round 3 restores that imperative in `ship` (`105` chars) while keeping leading PR publication; all 24 target runs selected `ship` and all 16 candidate controls kept their expected route. The test measures first calls only.

## Round 1 failed

Before removal, all 24 target runs selected `push-pr`. After removal, 13 selected `ship`, 9 selected `github`, 1 selected `pipeline-validator` and 1 called no skill. The wrong-route rate rose from 0 to 41.7%.

The same original request went to `github` on both models at both caps.

> Commit these changes, push the branch, and open a pull request with the template filled from the diff.

### Round 1 first calls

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

- The before catalog contains all 82 skills under `.claude/skills` at `680237fcaa`. The Round 1 candidate contains 81. To reconstruct it, remove `push-pr` and replace the final words `before push-pr` with `before publication` in the routing trigger of `validate-pr-description`. All surviving descriptions match. The `ship` frontmatter stayed fixed.
- `evals/skill-description-routing/route_cli.py` ran each query once per arm, model and cap. Two workers ran `claude --print` with isolated profiles, stub skill bodies and only the Skill tool. Each row records the model that served it.
- [Queries](push-pr-retire-routing-2026-12-17/queries.json) include all three original `push-pr` queries from `evals/skill-description-routing/queries.json`, three new held-out requests and four controls. The controls cover `github`, `pr`, `ship` and `validate-pr-description`. The query set and scoring rule were fixed before the first run.
- Score the first call (`first`) against `push-pr` before removal and `ship` after removal. Another skill counts as wrong. No call counts as none. The raw `outcome` uses the same query label in both arms, so it marks even a correct call to `ship` after removal as wrong. The tables use the target for each arm.
- ADR-131 Decision 2 item 2 tests the increase in the wrong-route rate. As in the [Azure DevOps retirement test](ado-skill-retire-routing-2026-12-04.md), use the G2 limit of +0.03 in `score.py` for this check. Apply it to original and held-out queries separately for each model and cap. Controls do not affect the result. Round 1 used the provisional G2 margin. D23 Option A set the same limit for Round 2.

## Round 1 run data

All 80 runs completed on the requested model with zero errors. Sonnet means `claude-sonnet-5-5` and Opus means `claude-opus-5-5`. Each row sums 20 runs across both arms. The default cap took 12 seconds for the first four runs and 110 seconds for the other 36. The 80000 cap took 125 seconds. The seconds column sums individual run times with both workers active.

| Model | Cap | Input tokens | Cache read | Cache creation | Output tokens | Seconds |
|---|---|---|---|---|---|---|
| Sonnet | default | 96 | 283840 | 223680 | 11467 | 112.4 |
| Opus | default | 98 | 286166 | 207331 | 10770 | 129.7 |
| Sonnet | 80000 | 92 | 271243 | 223638 | 12460 | 116.3 |
| Opus | 80000 | 106 | 310980 | 206581 | 10768 | 131.6 |

The [evidence directory](push-pr-retire-routing-2026-12-17/) holds four raw JSONL files, the query set and two visibility maps. The CLI reported 101 skills before and 100 after in every routing run.

## Round 1 visibility and limits

- REQ-5. Separate `observe_listing.py` probes on Claude Code 2.1.351 found 96 descriptions before and 95 after in the listing attachment. Each probe found all catalog entries and zero name-only entries. Both models and both caps showed the target description in each arm. The description group scored 24/24 before and 13/24 after on target requests. The name-only group had no cases. These probes measure the same catalogs in separate sessions. The routing runs did not save transcripts.
- REQ-7. The Copilot CLI arm remains unmeasured. The routing harness runs only Claude Code. The Copilot transport in `scripts/eval/_copilot_cli.py` does not run this test of the first Skill call against two catalogs.
- Six distinct target requests give a small sample. The four model and cap combinations reuse those requests. The test measures selection only.

## Round 2 passed

The [Round 2 runs and visibility maps](push-pr-retire-routing-2026-12-17/round2/) use the same ten queries, baseline catalog, first-call rule and +0.03 limit. We ran both arms again. Only two descriptions changed from the Round 1 candidate.

- `ship` reads "Commit, push this branch, and open a GitHub or ADO PR. Use for `ship it`, /ship, or pre-PR checks."
- `github` reads "Run GitHub operations (PRs, issues, labels, merges) via scripts, not raw gh. BLOCKING for github.com or gist URLs and "analyze this PR": never fetch HTML."

Each original and held-out cell shows correct first calls before and after removal. Both sets had zero wrong routes and zero missing calls in all four rows. Each change in wrong-route rate was 0 percentage points. All controls passed in each arm.

| Model | Cap | Original before | Original after | Held-out before | Held-out after | Controls before | Controls after |
|---|---|---|---|---|---|---|---|
| Sonnet | default | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |
| Opus | default | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |
| Sonnet | 80000 | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |
| Opus | 80000 | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |

All 80 runs completed on the requested model with zero errors. The default cap took 115 wall seconds. The 80000 cap took 117 wall seconds. Each row sums 20 runs across both arms.

| Model | Cap | Input tokens | Cache read | Cache creation | Output tokens | Seconds |
|---|---|---|---|---|---|---|
| Sonnet | default | 114 | 374984 | 201508 | 7848 | 101.6 |
| Opus | default | 90 | 273080 | 202185 | 10288 | 128.5 |
| Sonnet | 80000 | 108 | 363972 | 201063 | 8616 | 107.2 |
| Opus | 80000 | 90 | 273074 | 201962 | 10197 | 127.4 |

Each routing session listed 101 skills before and 100 after. Separate Claude Code 2.1.351 probes for each model at both caps showed 96 descriptions before and 95 after. All catalog entries appeared. The description group scored 24/24 in each arm. The name-only group had zero cases. The Round 1 limits on Copilot CLI and sample size still apply. The three held-out queries now have a prior result from Round 1.

### Control limits

At 80000, `github:close` and `ship:close` each scored 2/2 in both arms across the two models. Each description therefore lost zero correct calls under G4 in `score.py`. There was only one control for each skill per model. A single control cannot expose a two-loss regression within a model.

The word "Commit" in the `ship` description matches the request. The driver requires the caller to commit first. The test does not verify that handoff. The `ship:close` control requests publication, so it does not test whether a checks-only request stops before publication.

## Round 3 passed

The [Round 3 runs and visibility maps](push-pr-retire-routing-2026-12-17/round3/) use the same ten queries, baseline catalog, first-call rule and +0.03 limit. Only `ship` changed from the Round 2 candidate:

- `ship` reads "Commit, push, open a GitHub/ADO PR. Read before you answer any /ship question: `ship it`, checks, marker." (`105` chars).
- `github` keeps the Round 2 parsed text (`154` chars): "Run GitHub operations (PRs, issues, labels, merges) via scripts, not raw gh. BLOCKING for github.com or gist URLs and "analyze this PR": never fetch HTML."

All 24 target runs selected `push-pr` before removal and `ship` after removal. Both original and held-out sets had zero wrong routes and zero missing calls in every row (wrong-route change `0` percentage points). All 16 candidate control runs selected their expected skill; one before-arm control run on Sonnet default (`validate-pr-description:close`) made no tool call.

| Model | Cap | Original before | Original after | Held-out before | Held-out after | Controls before | Controls after |
|---|---|---|---|---|---|---|---|
| Sonnet | default | 3/3 | 3/3 | 3/3 | 3/3 | 3/4 | 4/4 |
| Opus | default | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |
| Sonnet | 80000 | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |
| Opus | 80000 | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |

All 80 runs completed on the requested model with zero errors. The default cap took 111 wall seconds. The 80000 cap took 117 wall seconds. Each row sums 20 runs across both arms.

| Model | Cap | Input tokens | Cache read | Cache creation | Output tokens | Seconds |
|---|---|---|---|---|---|---|
| Sonnet | default | 116 | 363578 | 201208 | 7935 | 101.9 |
| Opus | default | 88 | 261283 | 201847 | 9745 | 120.3 |
| Sonnet | 80000 | 118 | 387114 | 201306 | 7951 | 103.6 |
| Opus | 80000 | 90 | 273026 | 202199 | 10510 | 130.0 |

Each routing session listed 101 skills before and 100 after. Separate Claude Code 2.1.351 probes for each model at both caps showed 96 descriptions before and 95 after, with zero name-only and zero missing entries. The description group scored 24/24 in each arm and the name-only group had zero cases. Round 1 and Round 2 limits on Copilot CLI, sample size, commit handoff, single controls and checks-only control coverage apply here too.

## Re-run on the rebased tree, 2026-12-18

The retirement branch was rebased onto `d2a0c27fe5` (PR #8151) on 2026-12-18, so the Round 3 arms were rebuilt and run again. Skill frontmatter under `.claude/skills` did not change between `680237fcaa` and `d2a0c27fe5`; only the base moved.

- The before arm is the 81 skill entries at `d2a0c27fe5` that `extract_arms.py` reads, plus `push-pr` read from `src/claude/skills/push-pr/SKILL.md` at `d2a0c27fe5`: 82 skills. The extractor walks only the candidate tree, so it cannot see a deleted skill. The after arm is the 81 skills of the branch.
- The queries, the first-call rule, and the +0.03 limit are the Round 3 ones. Claude Code 2.1.352 ran each query once per arm, model, and cap, with two workers.
- All 80 runs completed with zero errors, on the requested model. Each run listed 99 skills before and 98 after. Wall time was 61 to 74 seconds for each model and cap.

| Model | Cap | Original before | Original after | Held-out before | Held-out after | Controls before | Controls after |
|---|---|---|---|---|---|---|---|
| Sonnet | default | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |
| Opus | default | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |
| Sonnet | 80000 | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |
| Opus | 80000 | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |

All 24 target runs selected `push-pr` before removal and `ship` after removal. The wrong-route change is 0 percentage points in every row. The [raw runs](push-pr-retire-routing-2026-12-17/rebase-2026-12-18/) are four JSONL files.

## Final run on the PR tree, 2026-12-18

Main moved to `a5933fb3e8` after the rebase run, and PR #8216 changed eval code. So we built both arms again and ran the Round 3 queries once more.

- The before arm is the 81 skill entries at `a5933fb3e8` that `extract_arms.py` reads, plus `push-pr` read from `src/claude/skills/push-pr/SKILL.md` at `a5933fb3e8`: 82 skills. The after arm is the 81 skills of the branch at `52b33f82e5`. `changed.json` lists `github` and `ship`.
- The queries, the first-call rule, and the +0.03 limit are the Round 3 ones. Claude Code 2.1.352 ran each query once per arm, model, and cap, with two workers.
- All 80 runs completed with zero errors, on the requested model. Each run listed 99 skills before and 98 after. Wall time was 56 to 62 seconds for each model and cap.

| Model | Cap | Original before | Original after | Held-out before | Held-out after | Controls before | Controls after |
|---|---|---|---|---|---|---|---|
| Sonnet | default | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |
| Opus | default | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |
| Sonnet | 80000 | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |
| Opus | 80000 | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |

All 24 target runs selected `push-pr` before removal and `ship` after removal. The wrong-route change is 0 percentage points in every row. This is the second run in a row with no change from Round 3, so the routing description work stops here. The [raw runs](push-pr-retire-routing-2026-12-17/final-2026-12-18/) are four JSONL files.

## Run on the merged catalog, 2026-12-18

The branch merged main at `2d3436367e`, which adds the `friction` skill (#8211). So we built both arms again from that base and ran the Round 3 queries once more.

- The before arm is the 82 skill entries at `2d3436367e` that `extract_arms.py` reads, plus `push-pr` from `src/claude/skills/push-pr/SKILL.md` at `2d3436367e`: 83 skills. The after arm is the 82 skills of the merged branch. `changed.json` lists `github` and `ship`.
- The queries, the first-call rule, and the +0.03 limit are the Round 3 ones. Claude Code 2.1.352 ran each query once per arm, model, and cap, with two workers.
- All 80 runs completed with zero errors, on the requested model. Each run listed 100 skills before and 99 after. Wall time was 54 to 57 seconds for each model and cap.

| Model | Cap | Original before | Original after | Held-out before | Held-out after | Controls before | Controls after |
|---|---|---|---|---|---|---|---|
| Sonnet | default | 3/3 | 3/3 | 3/3 | 3/3 | 3/4 | 4/4 |
| Opus | default | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |
| Sonnet | 80000 | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |
| Opus | 80000 | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 4/4 |

All 24 target runs selected `push-pr` before removal and `ship` after removal. The one before-arm control miss is the Round 3 one: on Sonnet default, `validate-pr-description:close` made no tool call. No after-arm control failed, so the wrong-route change is 0 or lower in every row. The [raw runs](push-pr-retire-routing-2026-12-17/merged-2026-12-18/) hold the 80 records.
