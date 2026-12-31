# Factory model and effort evidence

The snapshot contains **5,379 T3 runs across 325 threads** in the ai-agents
project on this environment. **3,648/5,379** runs match live hub usage
(**142,889 requests**). **1/5,379** runs have attributable terminal PR evidence
(1 merged, 0 closed unmerged). **0/5,379** have a dollar cost in the hub schema.
The routes are provisional. The available cases cannot establish a
quality or cost ranking.

## Population and attribution

- **T3.** The snapshot selects nondeleted project runs requested from
  2026-06-01 00:00 UTC up to 2026-12-19 08:28:20 UTC. The first stored run
  falls on 2026-11-10. The T3 run projection supplies actual IDs and ordinals.
  The model and effort come from each run's selection. Role markers and
  scheduled task names supply the class. `other` includes unclassified tasks.
  The public export hashes the thread and run IDs for 25 imported runs whose
  T3 identifiers embed provider session IDs. The remaining IDs are app IDs.
  A thread may contribute many continuations. These rows are repeated
  observations of the same task and may include delivery notifications.
- **GitHub.** The forge returned head SHAs and check rollups for **201/201**
  explicit links to distinct PRs (**184** merged, **10** closed unmerged,
  **7** open). A PR contributes to the run-level outcome when an agent or
  created link falls inside the run window, the thread branch matches the PR
  head branch, T3 records the PR merged before the cutoff, no
  competing run ran on that thread between the run start and PR close, and
  the attribution is unique. The run must also have a structured immediate
  merge response tied to the exact GitHub head. The exporter includes timings
  from earlier-requested runs when deciding competition at the window boundary.
  GitHub supplies the terminal state, head SHA and checks. The result measures
  delivery at that head and gives no breakdown of credit across contributors.
  `thread_pr_numbers` retains thread links as context. `pr` carries the exact-head
  evidence for attributed links.
- **Hub.** A request contributes when its native session ID and proxy provider
  match a single nonoverlapping T3 attempt window, with a start inclusive and
  an end exclusive. The query uses live requests with a nonempty account marker.
  It discards windows with duplicate log file IDs. Spend is the observed
  traffic in those windows. Calls with no session ID, calls outside the
  window, calls on another proxy, and nested calls whose native sessions are
  separate may be missing. **516/3,648** matched runs observed at least one hub
  model label different from the selected model or multiple model labels.
  The tables group by the selected route and retain the hub labels in the data.
- **Failures.** `failed` and `cancelled` come from T3. A terminal error with an
  explicit credit-balance failure is a provider failure even when T3 reports a
  cancellation or interruption. **1,068/1,078** failed rows have provider
  billing, usage-limit, transport, or provider error evidence. All failed and
  cancelled rows stay out of the PR outcome denominator. Completed or
  interrupted runs with no attributable outcome retain a null outcome. There
  are **0/5,379** independently evidenced stalled runs.
- **June cross-check.** The supplied dispatcher tally was **7 merged worker
  attempts** and **21 credit-wave stalls**. The T3 June query returned **0
  run rows**. June hub rows were imports with **0 live requests**, so the tally
  remains aggregate context. The 21 wave stalls are provider failures for this
  cross-check and contribute zero model-quality observations. Seven **December**
  worker-thread PRs were merged, with **0** assignable to a specific run. This
  is a different cohort from the June tally.

## Tokens per merged PR

The ratio is the token total of the worker threads that delivered a merged PR,
divided by the count of those PRs. `scripts/factory/merge_tokens.py` prints it
from the private capture that the [repeat collection](GAPS.md#repeat-collection)
makes. The report sees only the threads with a run that was requested inside
the window. Start the capture before the first run of the oldest thread that you
measure. A thread whose earlier runs are missing counts as unmeasured, but a
thread with no run in the window leaves no trace in the report.

```sh
python3 -m scripts.factory.merge_tokens calls "$capture" > "$merge_calls"
# Send each line to gateway hub_logs_run_query. Put all returned rows in one JSON array.
python3 -m scripts.factory.merge_tokens report "$capture" "$merge_usage"
# Add --exclude with the PR numbers that the merge train did not verify.
```

- **Merge.** A PR counts when an agent or created link of a captured worker
  thread records its merge inside the window. The merge time comes from the T3
  snapshot of the PR, so check on GitHub that the merged head is the reviewed one
  and that the first parent of the merge is the verified target. Give each PR that
  fails one of the two checks to `report --exclude`. An excluded PR leaves the count. A thread that also
  delivered a verified PR is then unmeasured, because its tokens cannot be split.
  A PR counts once, also when two threads link it.
- **Tokens.** One window for each thread, hub provider and session goes from the
  first attempt start to the last attempt end. It holds the work that the same
  native session did between two runs. The total adds input, output, cache-read and
  cache-write tokens. Reasoning tokens are already in the output tokens.
- **Coverage.** A thread with a missing or ambiguous window is unknown, never
  zero. This includes a session that two threads used, and a PR that a thread
  of another task class also links. Its PRs leave `measured_prs`, and `tokens_per_merged_pr` is then null.
  `tokens_per_measured_pr` covers the measured merges only.
- **Requests with no usage.** Such a request adds zero tokens to the total. From
  2026-12-26 14:00 to 2026-12-29 20:00 UTC, the whole hub held 5 of them in 29,895
  requests, and 3 of the 5 failed. `failed_requests` counts the failed requests.
- **Not in the total.** Worker threads with no merged PR, nested agents with
  their own native session, review threads on another provider, work before the
  first or after the last attempt, and the dispatcher cycles. Report those costs separately.

The launch-base pin and the merge train landed on 2026-12-23 (`9fb0063d7`,
2026-12-23). The two measures below stand on each side of that merge.

| Measure | Merged PRs | Tokens | Tokens per PR | Coverage |
| --- | --- | --- | --- | --- |
| Before: worker rows of `dataset.jsonl` with a thread PR, 2026-12-18 to 2026-12-19 | 7 | 382,043,988 | 54,577,713 | 77 of 81 runs, no work between runs: the true total is higher |
| After: `merge_tokens.py`, 2026-12-26 14:00 UTC up to 2026-12-29 20:00 UTC | 24 | 1,239,006,786 | 51,625,283 | all 24 PRs, each on `main` |

The second measure holds 1 failed request of 7,869. Its T3 database starts on 2026-12-26 at 14:08 UTC, so no
earlier run is missing. In that measure, 1,142,618,777 of the tokens (92%) are cache reads.

**The two measures do not prove a saving.** The difference is 5%. The first
one misses traffic, has only 7 PRs, and comes from other tasks and another
model (`claude-opus-5-5` for 76 of its 81 runs). Use the second one as the
baseline for the next change. To compare two dispatcher definitions, run the
report once for the window of each and label each result with the definition SHA.

## Model and effort

[FRONTIER.md](FRONTIER.md) compares cost and merge rate by delivery, a weaker join than the one here.

**PR success** would divide merges by merges plus closed-unmerged outcomes in
a cohort that records both dispositions. This snapshot's receipt rule verifies
only merges, so every route has zero runs in such a cohort.
**Tokens per merge** reports observed input, output, cache read and cache write
tokens for attributed merges with a hub match for every started attempt. The
figure covers one merge and excludes the spend on unsuccessful or unobserved
attempts. Reasoning tokens are reported separately because providers can include
them in output. Every route has zero priced observations for **USD per merge**.

| Row | T3 provider instance | Selected model | Effort | Runs (n) | Hub-covered runs | PR success | Tokens per merge | USD per merge |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| M01 | antigravity | gemini-4-argon | unknown | 9 | 0/9 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M02 | antigravity | gemini-4-neon | unknown | 12 | 0/12 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M03 | antigravity | gemini-pro-orchestrator-neon | unknown | 88 | 0/88 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M04 | claudeAgent | claude-fable-5-2 | high | 655 | 481/655 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M05 | claudeAgent | claude-fable-5-2 | medium | 393 | 245/393 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M06 | claudeAgent | claude-fable-5-2 | unknown | 6 | 6/6 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M07 | claudeAgent | claude-opus-5-5 | high | 1125 | 931/1125 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M08 | claudeAgent | claude-opus-5-5 | medium | 1707 | 1139/1707 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M09 | claudeAgent | claude-opus-5-5 | unknown | 377 | 251/377 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M10 | claudeAgent | claude-sonnet-5-5 | high | 12 | 12/12 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M11 | claudeAgent | claude-sonnet-5-5 | medium | 38 | 26/38 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M12 | claudeAgent | claude-sonnet-5-5 | unknown | 327 | 296/327 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M13 | claudeAgent_2 | claude-fable-5-2 | unknown | 102 | 0/102 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M14 | claudeAgent_2 | claude-opus-5-5 | unknown | 84 | 0/84 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M15 | claudeAgent_2 | claude-sonnet-5-5 | unknown | 1 | 0/1 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M16 | codex | gpt-6-luna | unknown | 4 | 4/4 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M17 | codex | gpt-6.1-sol | high | 13 | 6/13 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M18 | codex | gpt-6.2-astra | unknown | 2 | 2/2 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M19 | codex | gpt-6.2-sol | high | 95 | 53/95 | N/A (n=0; 1 verified merge) | 222,036,396 (n=1; 1 merged) | N/A (n=0) |
| M20 | codex | gpt-6.2-sol | medium | 102 | 98/102 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M21 | codex | gpt-6.2-sol | unknown | 39 | 18/39 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M22 | codex | gpt-6.3-astra | high | 88 | 77/88 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M23 | codex | gpt-6.3-astra | unknown | 8 | 3/8 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M24 | grok | grok-4.7 | high | 40 | 0/40 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M25 | grok | grok-4.7 | unknown | 44 | 0/44 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M26 | muse | claude-opus-4-8 | high | 4 | 0/4 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M27 | muse | muse-wonder-1.0-contributor | high | 1 | 0/1 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| M28 | muse | muse-wonder-1.0-contributor | unknown | 3 | 0/3 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |

## Fallback evidence

Each row below is scoped to one task class. Observed completion indicates that
the provider returned a run. A judge verdict, verify pass, or accepted
orchestrator output needs its own recorded task outcome.

| Row | Task class | Model row | Runs (n) | Hub-covered runs | PR success | Tokens per merge | USD per merge |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| C01 | judge | M07 | 84 | 67/84 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C02 | loop | M07 | 116 | 110/116 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C03 | loop | M17 | 2 | 1/2 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C04 | loop | M19 | 1 | 1/1 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C05 | orchestrator | M04 | 53 | 40/53 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C06 | orchestrator | M19 | 2 | 0/2 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C07 | orchestrator | M22 | 29 | 21/29 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C08 | other | M01 | 9 | 0/9 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C09 | other | M02 | 12 | 0/12 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C10 | other | M03 | 88 | 0/88 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C11 | other | M04 | 602 | 441/602 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C12 | other | M05 | 393 | 245/393 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C13 | other | M06 | 6 | 6/6 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C14 | other | M07 | 795 | 665/795 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C15 | other | M08 | 1707 | 1139/1707 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C16 | other | M09 | 377 | 251/377 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C17 | other | M10 | 12 | 12/12 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C18 | other | M11 | 38 | 26/38 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C19 | other | M12 | 327 | 296/327 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C20 | other | M13 | 102 | 0/102 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C21 | other | M14 | 84 | 0/84 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C22 | other | M15 | 1 | 0/1 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C23 | other | M16 | 4 | 4/4 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C24 | other | M17 | 11 | 5/11 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C25 | other | M18 | 2 | 2/2 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C26 | other | M19 | 82 | 46/82 | N/A (n=0; 1 verified merge) | 222,036,396 (n=1; 1 merged) | N/A (n=0) |
| C27 | other | M20 | 101 | 97/101 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C28 | other | M21 | 39 | 18/39 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C29 | other | M22 | 51 | 48/51 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C30 | other | M23 | 8 | 3/8 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C31 | other | M24 | 40 | 0/40 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C32 | other | M25 | 44 | 0/44 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C33 | other | M26 | 4 | 0/4 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C34 | other | M27 | 1 | 0/1 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C35 | other | M28 | 3 | 0/3 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C36 | verify | M22 | 8 | 8/8 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C37 | worker | M07 | 130 | 89/130 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C38 | worker | M19 | 10 | 6/10 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |
| C39 | worker | M20 | 1 | 1/1 | N/A (n=0) | N/A (n=0; 0 merged) | N/A (n=0) |

| Task class | Default decision | Evidence |
| --- | --- | --- |
| worker | `claude-opus-5-6` at high effort, set by Richard's 2026-12-25 ruling. The snapshot holds no runs of this model (observed n=0). | None |
| worker_harder | The same route with the `sol-loop` skill, set by the same ruling. The snapshot holds no runs of this model (observed n=0). | None |
| worker_fallback | `gpt-6.2-sol` at high effort after an Anthropic provider failure, set by the same ruling. It was the most recent observed worker route with this effort (PR n=0, observed n=10). Six runs completed, three were running and one had an unknown status at cutoff. | C38, M19 |
| judge | Only observed judge route (PR n=0, observed n=84). | C01, M07 |
| loop | Most observed loop route (PR n=0, observed n=116). | C02, M07 |
| orchestrator | Most observed orchestrator route (PR n=0, observed n=53). | C05, M04 |
| verify | Only observed verify route (PR n=0, observed n=8). | C36, M22 |
| other | Only observed route in this class with a structured merge receipt (PR n=1, observed n=82). | C26, M19 |

From 2026-12-19 to 2026-12-23 the `worker` default was `gpt-6.2-sol` at high
effort, a quota stand-in. From 2026-12-23 to 2026-12-25 it was
`claude-opus-5-6` at high effort. Early on 2026-12-25 it was `gpt-6.2-sol`
again. The
[ruling later that day](../dispatcher/dispatcher.md#worker-model-routing)
supersedes all three. Every OpenAI worker start on 2026-12-25 had failed before
that ruling, after the snapshot cutoff. The ruling sets the pick and is not a
measured quality result.

The only qualifying PR outcome for the nominated `other` route is a merge.
Different task assignments, censoring,
provider failures and missing dollar spend prevent a fleet-wide power or cost
claim. Keep these routes advisory while the missing receipts accumulate.
See [the query and instrumentation gaps](GAPS.md).
