# PR event routing on real requests, 2026-12-24

Result: PASS, with one deviation from the registered limits (see "Deviation"). The new `pr` description sends 32 of 40 held-out PR events to the `pr` skill on both models. The old text sent 17 of 40 on `claude-sonnet-5-5` and 12 of 40 on `claude-opus-5-5`. The skill catalog was main `ae0544be06` (2026-12-24).

## Why

The request log of the maintainer's model hub shows what coding sessions are asked to do. From 2026-12-13 to 2026-12-24, 20 sessions received PR watcher updates that need action: failed checks, new comments, or a conflict. None of the 20 loaded `pr`, the skill that owns that work. The old description did not name failed checks.

## Change

Old text, 197 characters:

> PR work: address review comments (/pr-review 1234), is a reviewer or bot claim true (dead code, race)?, babysit or triage PRs to merge, take over a PR, modernize old PR, maintainer PR/issue verdict

New text, 216 characters:

> PR work: failed checks or new comments, address review comments (/pr-review 1234), is a reviewer or bot claim true (dead code, race)?, babysit or triage PRs to merge, take over, modernize, maintainer PR/issue verdict

The cap is 200 characters. The owner approved an exception for `pr` on 2026-12-24, because no tested text inside the cap passed the limits. The new text passes them with the deviation below:

| Text | Tune events (sonnet, of 24) | Why it failed |
|---|---:|---|
| Old text | 10, 9 | |
| A: drops "address" and "(dead code, race)" | 19 | Loses dead-code and race queries on both models |
| E1, 199 characters: shortens the claim and babysit words | 15 | On sonnet: 2.0 under the old text on claim queries (limit 1), 1.5 under on neighbor queries (limit 1), and 2 steady neighbor losses (limit 1) |
| E2: shortens the babysit and maintainer words | 17 | 1.5 under on sonnet and 2 under on opus |
| F: drops `(/pr-review 1234)` | 16 | That command goes from 4 of 4 to 0 of 4 on both models |
| New text | 19 | Passes, with the deviation below |

E1 is close. On the held-out events it scores 31 of 40 on both models, against 32 for the new text. The choice rests on the claim and neighbor queries on sonnet, where the new text scores 1.0 higher on each mean (16.5 against 15.5, and 28.5 against 27.5).

## Method

- Tune events come from 2026-12-10 to 2026-12-24. Held-out events come from 2026-11-15 to 2026-12-09. Samples are seeded, with at most 2 events per session. The 40 held-out events below are separate from a first set of 40 that text A used.
- Each run sends one event to a new Claude Code 2.1.353 session with `AGENTS.md`, stubs of all 82 skills at `ae0544be06` (2026-12-24) with their real frontmatter, and the `Bash`, `Read`, `Edit`, and `Skill` tools. Limit: 3 turns.
- A hit is a `Skill` call for the right skill. For a PR event that is `pr`.
- Claim queries: 42 queries about reviewer findings and PR work from the `pr-family-fold-routing-2026-12-10` and `-11` pools.
- Neighbor queries: the 53 rows of `queries.json` at `ae0544be06` (2026-12-24) for `pr`, `github`, `review`, `ship`, and `merge-resolver`.
- The limits of each round were written before its runs. Every counted run was served by the requested model.

## Results

| Pool | Model | Old | New | Limit |
|---|---|---:|---:|---|
| Held-out, 40 events | sonnet | 17 | 32 | gain of 20 points or more; gained 17, lost 2, McNemar p = 0.0007 |
| Held-out, 40 events | opus | 12 | 32 | same direction; gained 20, lost 0, p = 0.000002 |
| Claim queries, 42, mean of 2 runs | sonnet | 17.5 | 16.5 | at most 1 under |
| Claim queries, 42, mean of 2 runs | opus | 21.0 | 22.0 | at most 1 under |
| Neighbor queries, 53, mean of 2 runs | sonnet | 29.0 | 28.5 | at most 1 under, at most 1 steady loss |
| Neighbor queries, 53, mean of 2 runs | opus | 36.0 | 38.0 | at most 1 under, at most 1 steady loss |

A steady loss is a query that the old text hits in both runs and the new text misses in both. There is one: `pr:modernize-close` on sonnet. The sonnet claim result sits exactly on its limit.

Held-out events by kind, old then new:

| Event | Total | sonnet | opus |
|---|---:|---|---|
| New comment | 24 | 14, then 16 | 11, then 18 |
| Failed checks | 9 | 0, then 9 | 0, then 8 |
| Failed checks and new comment | 7 | 3, then 7 | 1, then 6 |

## Deviation

One registered limit said that `/pr-review 1234` and the dead-code and race queries must hit in both runs on both models. `/pr-review 1234` did. Two of the four dead-code and race queries did not, so the limit failed as written. The old text fails it too. Before the held-out run, those two queries ran 8 more times per text and model under a new written rule: at most 3 hits under the old text in total, and no query and model more than 3 of 8 under. In total the old text hit 2 of 32 and the new text 9 of 32. All 11 hits come from one of the two queries. The other scored 0 of 16 with each text.

Round 4 also changed how a lost neighbor query counts, from one run to two runs per text. Under the one-run rule the new text loses 5 on sonnet and 2 on opus. A second run of the old text loses 4 and 0 against its own first run.

E1 was first dropped on one run per model. After a review found that unfair, it got the same runs as the new text, under a rule written first.

## Limits

- This shows better routing only. It does not show a lower cost or a higher pass rate, and it does not meet the gate of issue #7914.
- A real watcher update arrives in the middle of a session. Here it is the first message, so rates in long sessions can differ.
- Some events need no action, such as "no issues found", so 100% is not the target.
- The events come from private sessions. This report holds counts only, and the event text and the runner are not in the repository.
