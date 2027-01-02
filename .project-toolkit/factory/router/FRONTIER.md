# Factory model cost and quality frontier

**Do not change `router.yaml` on this evidence.** Only one pair has a large sample, and only small
samples cost less.

<!-- verdict:start -->

- **Large samples.** Opus 5.6 / high (76 of 76 decided PRs merged, 63.52 USD each; provisional: only small samples dominate it).
- **Frontier, current window.** GPT-6.2-sol / medium (1 of 1 decided PRs merged, 18.09 USD each; provisional: small sample).
- **Frontier, earlier window.** GPT-6.2-sol / medium (2 of 2 decided PRs merged, 2.13 USD each; provisional: small sample).
- **Dominated current routes.**
  - `worker`, Opus 5.6 / high, current window, by GPT-6.2-sol / medium and Opus 5.6 / medium (provisional: only small samples dominate it).
  - `worker_harder`, Opus 5.6 / high, current window, by GPT-6.2-sol / medium and Opus 5.6 / medium (provisional: only small samples dominate it).
  - `worker_fallback`, GPT-6.2-sol / high, earlier window, by GPT-6.2-sol / medium (provisional: small sample).
- **Routes not measured.** `judge`; `loop`; `orchestrator`; `verify`; `other`.
- **Worker routes that may switch from high to medium.** None.

<!-- verdict:end -->

What this means:

- **The verdict is about a pair, not about a kind of task.** Few of the merged PRs come from tasks
  of the class that a route handles. The routes table shows how many. The 17 worker PRs of
  Opus 5.6 / high came from 2 deliveries and cost 37.32 USD each. That is less than the 41.23 USD of
  Opus 5.6 / medium over all its tasks, so the position of `worker` can change within its class.
- **The current window ranks cost only.** Every decided PR in it merged, so it cannot rank quality.
- **Nobody assigned the work at random.** Opus 5.6 / medium did 1 of its 3 PRs in a
  private repository, and Opus 5.6 / high did 73 of its 76 PRs in this one. PRs of both thinking
  levels cost less in the private repositories, but those samples are small, so that too is
  provisional.
- **Switch of a worker route to medium.** It needs more than a large sample. See
  [the rule](#the-rule-for-a-switch-to-medium).
- **Next candidate to test.** Opus 5.6 / medium for worker tasks. It is the smallest change to the
  `worker` route: the same model at a lower thinking level. Its 3 merged PRs come from tasks of
  the class `other`, so the test starts from zero: 30 decided PRs and 10 deliveries of worker tasks,
  assigned without regard to size or repository. That is only the floor for a large sample. It does
  not promise a firm position. The [worker effort test](WORKER-EFFORT-TEST.md) collects this sample.

![Two scatter panels of merge rate against list-price USD per merged PR, one per window. The table below has every number.](frontier/frontier.svg)

A blue point is on the frontier: no other pair in its window is at least as good on both axes and
better on one. A grey point is dominated. A hollow point has a small sample. The horizontal bar on
a point goes from its low price to its high price.

[pairs.csv](frontier/pairs.csv) is the dataset, with one row per model and thinking level in each
window. [deliveries.jsonl](frontier/deliveries.jsonl) holds the input.

<!-- frontier:start -->

### Numbers behind each point

| Window | Model / thinking level | Runs | Deliveries | Merged of decided PRs | Success rate (95% interval) | Total spend, USD | USD per merged PR | 95% interval, high price | With no-PR threads, high price | Position |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Current | GPT-6.2-sol / medium | 2 | 1 | 1 of 1 | 100% (21% to 100%) | 18.09 | **18.09** | sample too small | 18.09 | Frontier, provisional: small sample |
| Current | Opus 5.6 / medium | 47 | 3 | 3 of 3 | 100% (44% to 100%) | 123.70 | **41.23** | sample too small | 41.95 | Dominated, provisional: small sample |
| Current | Opus 5.6 / high | 1863 | 28 | 76 of 76 | 100% (95% to 100%) | 4,827.88 | **63.52** | 45 to 90 | 67.03 | Dominated, provisional: only small samples dominate it |
| Earlier | GPT-6.2-sol / medium | 7 | 2 | 2 of 2 | 100% (34% to 100%) | 4.26 | **2.13** | sample too small | 2.13 | Frontier, provisional: small sample |
| Earlier | GPT-6.2-sol / high | 12 | 2 | 3 of 3 | 100% (44% to 100%) | 18.18 | **6.06** | sample too small | 6.12 | Dominated, provisional: small sample |
| Earlier | Sonnet 5.5 / high | 69 | 5 | 7 of 9 | 78% (45% to 94%) | 105.12 to 170.32 | **15.02 to 24.33** | 10 to 61 | 41.81 | Dominated, provisional: small sample |
| Earlier | Opus 5.5 / high | 53 | 6 | 6 of 6 | 100% (61% to 100%) | 76.81 to 184.09 | **12.80 to 30.68** | 9 to 102 | 60.20 | Dominated, provisional: small sample |
| Earlier | Opus 5.5 / medium | 30 | 4 | 4 of 5 | 80% (38% to 96%) | 98.32 to 200.30 | **24.58 to 50.07** | sample too small | 135.85 | Dominated, provisional: small sample |

### Current factory routes

| Route | Model / thinking level | Position of the pair | Merged of decided PRs | Merged PRs from tasks of its class | USD per merged PR | Proposed cap, USD | Dominated by |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `worker` | Opus 5.6 / high | Dominated, provisional: only small samples dominate it | 76 of 76, current | 17 | 63.52 | 5 | GPT-6.2-sol / medium (1 merged), Opus 5.6 / medium (3 merged) |
| `worker_harder` | Opus 5.6 / high | Dominated, provisional: only small samples dominate it | 76 of 76, current | 17 | 63.52 | 5 | GPT-6.2-sol / medium (1 merged), Opus 5.6 / medium (3 merged) |
| `worker_fallback` | GPT-6.2-sol / high | Dominated, provisional: small sample | 3 of 3, earlier | 0 | 6.06 | 5 | GPT-6.2-sol / medium (2 merged) |
| `judge` | Opus 5.5 / high | Not measured: `accepted_verdict_with_evidence` is not a merged PR |  |  |  | 5 |  |
| `loop` | Opus 5.5 / high | Not measured: `accepted_cycle_receipt_and_required_checks` is not a merged PR |  |  |  | 5 |  |
| `orchestrator` | Fable 5.2 / high | Not measured: `accepted_workflow_and_delegation_receipts` is not a merged PR |  |  |  | 15 |  |
| `verify` | GPT-6.3-astra / high | Not measured: `independently_reproduced_required_check_result` is not a merged PR |  |  |  | 1 |  |
| `other` | GPT-6.2-sol / high | Not measured: `accepted_result_against_recorded_task_criterion` is not a merged PR |  |  |  | 5 |  |

### Switch from high to medium

| Route and model | Worker runs at high and medium | Drop of the accepted rate, points | USD per merged PR at high and medium | Saving, % | Meets the rule |
| --- | --- | --- | --- | --- | --- |
| `worker`, `claude-opus-5-6` | 2 and 0 |  | 37.32 and none |  | No: 2 of 30 runs at high; 0 of 30 runs at medium; no merged PR at medium |
| `worker_harder`, `claude-opus-5-6` |  |  |  |  | No: harder tasks stay at high |
| `worker_fallback`, `gpt-6.2-sol` | 0 and 0 |  | none and none |  | No: 0 of 30 runs at high; 0 of 30 runs at medium; no merged PR at high; no merged PR at medium |

### Current window by repository

| Model / thinking level | Repository | Deliveries | Merged PRs | USD per merged PR | Sample |
| --- | --- | --- | --- | --- | --- |
| GPT-6.2-sol / medium | this repository | 1 | 1 | 18.09 | small |
| Opus 5.6 / medium | this repository | 2 | 2 | 48.23 | small |
| Opus 5.6 / medium | private | 1 | 1 | 27.23 | small |
| Opus 5.6 / high | this repository | 26 | 72 | 65.34 | large |
| Opus 5.6 / high | private | 1 | 2 | 22.40 | small |
| Opus 5.6 / high | both | 1 | 2 | 39.35 | small |

### Pairs without a point

| Window | Model / thinking level | Own runs | Runs in mixed deliveries | Spend of own runs, USD | Why no point |
| --- | --- | --- | --- | --- | --- |
| Current | Fable 5.2 / high | 1 | 0 | 0.88 | No PR linked |
| Current | Fable 5.2 / medium | 1 | 0 | 0.85 | No PR linked |
| Current | Opus 5.5 / low | 1 | 0 | 0.51 | No PR linked |
| Current | Opus 5.6 / low | 1 | 0 | 0.52 | No PR linked |
| Current | Sonnet 5.5 / low | 1 | 0 | 0.26 | No PR linked |
| Current | Sonnet 5.5 / medium | 42 | 0 | 1.34 | No PR linked |
| Current | Sonnet 5.6 / low | 1 | 0 | 0.26 | No PR linked |
| Current | Sonnet 5.6 / medium | 20 | 0 | 10.30 | No PR linked |
| Earlier | Fable 5.2 / high | 112 | 543 | 92.74 and 7 unknown | More than one model or thinking level led the work; No PR linked; The hub log misses a part of the usage |
| Earlier | Fable 5.2 / medium | 32 | 367 | 15.68 and 2 unknown | More than one model or thinking level led the work; No PR linked; The hub log misses a part of the usage |
| Earlier | Fable 5.2 / unknown | 0 | 102 | not separable | More than one model or thinking level led the work |
| Earlier | Opus 4.8 / high | 4 | 0 | unknown | The hub log misses a part of the usage |
| Earlier | Opus 5.5 / unknown | 28 | 182 | unknown | More than one model or thinking level led the work; The hub log misses a part of the usage |
| Earlier | Sonnet 5.5 / medium | 1 | 37 | 1.48 | More than one model or thinking level led the work; No PR linked |
| Earlier | Sonnet 5.5 / unknown | 0 | 35 | not separable | More than one model or thinking level led the work |
| Earlier | gemini-4-argon / unknown | 0 | 9 | not separable | More than one model or thinking level led the work |
| Earlier | gemini-4-neon / unknown | 3 | 9 | unknown | More than one model or thinking level led the work; The hub log misses a part of the usage |
| Earlier | gemini-pro-orchestrator-neon / unknown | 0 | 88 | not separable | More than one model or thinking level led the work |
| Earlier | GPT-6-luna / medium | 4 | 0 | 0.02 | Continued work that existed before the first run |
| Earlier | GPT-6.1-sol / high | 2 | 11 | unknown | More than one model or thinking level led the work; No list price for a model; The hub log misses a part of the usage |
| Earlier | GPT-6.2-astra / low | 2 | 0 | unknown | No list price for a model |
| Earlier | GPT-6.2-sol / low | 1 | 17 | 0.24 | More than one model or thinking level led the work; No PR linked |
| Earlier | GPT-6.2-sol / unknown | 0 | 21 | not separable | More than one model or thinking level led the work |
| Earlier | GPT-6.3-astra / high | 40 | 48 | 388.08 and 3 unknown | Continued work that existed before the first run; More than one model or thinking level led the work; No PR linked; The hub log misses a part of the usage |
| Earlier | GPT-6.3-astra / low | 0 | 3 | not separable | More than one model or thinking level led the work |
| Earlier | GPT-6.3-astra / unknown | 0 | 5 | not separable | More than one model or thinking level led the work |
| Earlier | grok-4.7 / high | 0 | 40 | not separable | More than one model or thinking level led the work |
| Earlier | grok-4.7 / unknown | 44 | 0 | unknown | The hub log misses a part of the usage |
| Earlier | muse-wonder-1.0-contributor / high | 0 | 1 | not separable | More than one model or thinking level led the work |
| Earlier | muse-wonder-1.0-contributor / unknown | 0 | 3 | not separable | More than one model or thinking level led the work |

### Coverage

| Window | Group | Deliveries | Runs | Merged | Closed | Open | Spend, USD, high price |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Current | One route, complete usage, a merged or closed PR | 32 | 1912 | 80 | 0 | 1 | 4,969.67 |
| Current | No PR linked | 76 | 356 | 0 | 0 | 0 | 283.40 |
| Current | Continued work that existed before the first run | 1 | 167 | 8 | 0 | 0 | 377.34 |
| Current | More than one model or thinking level led the work | 1 | 50 | 10 | 0 | 0 | 177.41 |
| Earlier | One route, complete usage, a merged or closed PR | 19 | 171 | 22 | 3 | 0 | 577.15 |
| Earlier | No PR linked | 121 | 169 | 0 | 0 | 0 | 1,087.04 |
| Earlier | Continued work that existed before the first run | 8 | 58 | 11 | 1 | 0 | 115.06 |
| Earlier | More than one model or thinking level led the work | 67 | 3803 | 112 | 6 | 1 | 299.64 and 61 unknown |
| Earlier | The hub log misses a part of the usage | 77 | 1175 | 44 | 1 | 0 | unknown |
| Earlier | No list price for a model | 2 | 3 | 0 | 0 | 0 | unknown |

<!-- frontier:end -->

## Evidence from the one-shot cases

[evals/oneshot-cases](../../../evals/oneshot-cases/README.md) grades single cold attempts at past
changes. Its outcome is a solved case, not a merged PR, so these rows have no point on the chart.

| Model / thinking level | Attempts | Solved | Not solved | No result | Spend, USD | USD per solved case |
| --- | --- | --- | --- | --- | --- | --- |
| Fable 5.2 / high | 182 | 19 | 134 | 29 | at least 867.60 | at least 45.66 |
| Haiku 5.5 / high | 31 | 0 | 31 | 0 | 8.02 | undefined |

Do not compare the two rows. Haiku ran only on cases that Fable had failed, and its run stopped
early. Six Fable attempts recorded no cost.

## Method

**The join.** A hub request has a native session ID. The T3 database maps that session to an
attempt and a thread, and the thread to its linked PRs. GitHub gives the final state of each PR.
Claude Code also writes a `pr-link` record, with the session ID and the PR number, into the session
file. That record adds PRs that T3 did not link, and it is the only link of a session outside T3.
In the current window, 2 of the 80 counted merges depend on it, both for Opus 5.6 / high.

**A delivery** is the group of threads that share one or more PRs. Its spend includes the child
threads, the Codex runs and the advisor calls that it started. The spend of one delivery cannot be
split by PR, and its merged PRs cannot be credited to a helper model. The pair is therefore the
model and thinking level that led the work, with all the help that it used. Haiku 5.5 led no thread
in either window. Its spend is inside the pairs that used it, so it has no row.

| Column | Formula |
| --- | --- |
| Runs | T3 runs in the counted deliveries. A session outside T3 counts as one run |
| Success rate | merged PRs / (merged PRs + PRs closed without a merge) |
| Total spend | tokens x list price, for all sessions of the counted deliveries |
| USD per merged PR | total spend / merged PRs. With zero merged PRs it is undefined |
| With no-PR threads | (total spend + spend of threads with no PR) / merged PRs |

The spend of open PRs in a counted delivery stays in its total spend.

- **Thinking level.** The level that the T3 run selected, else the one level that the hub log
  recorded for the run, else `unknown`. ANALYSIS.md uses only the selected level.
- **Accepted outcome.** A merged PR. In this repository, no commit on `main` from 2026-11-10 to
  2026-12-31 is a revert. The private repositories were not checked for reverts.
- **Threads with no PR.** The records do not say if their task needed a PR, so they are not failures.
  Their spend is in its own column.
- **Provisional.** A sample is small with fewer than 30 decided PRs or fewer than 10 deliveries.
  These floors are a judgment call, not a statistical test. A position is firm only when the pair
  and the pair that it is compared with have large samples. A firm dominated pair also has a cost
  interval fully above the interval of a pair that dominates it. A firm frontier pair has, against
  each other large pair, a cost interval fully below or a rate interval fully above.
- **Price range.** One pair dominates another only when its high price is not above the low price of
  the other.
- **Intervals.** The rate has a Wilson interval, which treats each PR as independent and is too
  narrow. The cost interval is a jackknife: it leaves out one delivery at a time and measures how
  much the log of the price moves. It needs 5 or more deliveries, and with so few it is too narrow.

### The rule for a switch to medium

June, who owns the router policy, set this rule on 2027-01-01. A worker route may switch from high
to medium only when all of these hold on paired data:

1. Each thinking level has 30 or more completed runs.
2. The accepted rate, which is the accepted results per run, drops by 2 percentage points or less.
3. The cost per accepted outcome drops by 25% or more.

Harder tasks stay at high: P0 and P1 issues, repeat attempts, and takeover or modernize pickups.
So `worker_harder` never qualifies. The report names a route. It does not change `router.yaml`.

The factory spec is still a proposal. [Its section 9.5](../../specs/software-factory/spec.md) asks for
more before a route changes: no loss at all, and a canary with assigned tasks. June ruled on
2027-01-02 that the rule above decides alone. June's reason: section 9.5 conflicts with the 2-point
allowance, and it would rarely pass at 30 runs per arm.

This page reads the rule as follows. June confirmed the meaning of a run on 2027-01-02. For the
other points, June has not confirmed the reading yet.

- **Paired data** is both thinking levels of one model in the current window.
- **A run** is a counted delivery of the class `worker`. It has a merged or closed PR. The Coverage
  table gives the reasons why a delivery is not counted. The `Runs` column of the first table
  counts the T3 runs in the counted deliveries of all classes, many per delivery. A T3 run has no
  result to accept.
- **A run is accepted** when at least one of its PRs merged. Threads with no PR are not runs here,
  because the log does not say what their result was. So lost work and its cost can be missing,
  which can help a switch.
- **The cost** is the spend of those runs per merged PR, as in the first table. The saving compares
  the high price at medium with the low price at high.

The rule cannot show three things:

- **A loss of 2 points.** 30 runs per level are too few to measure it. Take a true accepted rate of
  90% at high, and independent runs. When medium is equally good, part 2 still fails 41 times in 100.
  When medium is 10 points worse, part 2 still holds 18 times in 100. Both figures are for one look,
  and more looks give chance more tries.
- **Easier tasks at medium.** Nobody assigned this work at random, so they can cause a pass. The
  class `worker` also includes the harder tasks, and those run at high.
- **Harder tasks in `worker_fallback`.** It takes them too when the Anthropic provider fails. If the
  report names it, keep those tasks at high.

### The two windows

| | Current | Earlier |
| --- | --- | --- |
| Time, UTC | 2026-12-26 14:08 to 2026-12-31 20:00 | 2026-11-10 to 2026-12-19 08:28 |
| Token source | Hub log, and session files for sessions with few tokens | [dataset.jsonl](dataset.jsonl) |
| Advisor calls and child threads | Included | Not recorded, so the true spend is higher |
| Cache-write lifetime | Recorded | Not recorded: low is 5 minutes, high is 1 hour |
| Served model | Recorded per request | Low and high are the cheapest and the dearest served model |

The windows measure spend in different ways, so no comparison crosses them.

The current window starts with the first record of the T3 database. The hub log holds older Claude
requests, but no thread or PR for them, so the time from 2026-12-19 to 2026-12-26 is not measured.
In a part of that time, `worker` ran on GPT-6.2-sol / high. Seven Opus 5.6 / medium sessions outside
T3, from 2026-12-21 to 2026-12-24, do have complete records: 4 merged PRs in private repositories
for 37.66 USD. They are left out, because they are the few that remain from a time with thousands
of sessions. With them, the pair would have 7 of 7 PRs merged at 23.05 USD each, and no position
would change.

### List prices

USD per 1 million tokens on 2026-12-31. A 5 minute cache write costs 1.25 times the input price, and
a 1 hour cache write costs 2 times. The figures are list prices, not subscription charges. The
Claude prices come from the Claude API reference of Anthropic. The GPT prices come from the LiteLLM
rate file that T3 Code caches.

| Model | Input | Output | Cache read |
| --- | --- | --- | --- |
| Opus 5.6, Opus 5.5 | 4 | 20 | 0.20 |
| Sonnet 5.6, Sonnet 5.5 | 2 | 10 | 0.10 |
| Sonnet 5 | 2 | 10 | 0.20 |
| Haiku 5.5 | 0.10 | 0.50 | 0.01 |
| Fable 5.2 | 8 | 40 | 0.20 |
| GPT-6.2-sol | 2 | 10 | 0.10 |
| GPT-6.3-astra | 8 | 40 | 0.40 |
| GPT-6-luna | 0.10 | 0.50 | 0.01 |

A GPT cache write costs 1.25 times the input price. In the current window, a GPT prompt above
272,000 tokens costs 2 times the input and cache prices, and 1.5 times the output price. The earlier
window has no prompt size, so it uses the base prices.

A Haiku 5.5 prompt above 100,000 tokens costs 5 times the prices in the table. Both windows use the
base prices for it. Over all Haiku requests in the hub log, that leaves out about 0.09 USD in the
current window and at most 17 USD in the earlier one.

### Limits

- **Descriptive, not causal.** Pairs did different work in different repositories.
- **Coverage, current window.** `main` got 98 merged PRs in this time. The rows hold 83 of them.
  Of the other 15, Renovate opened 14, and the records link no thread to #8549. The sessions in the
  rows used 76% of the Claude tokens in the hub log. Most of the rest came from scripted SDK
  sessions, which have no thread. If a thread started one, its delivery used more than the rows show.
- **Coverage, earlier window.** Most merged PRs are not in a counted delivery. The Coverage table
  gives the numbers and the reasons.
- **Task class.** The class comes from the role marker or the scheduled task name of a T3 run, and
  `other` includes tasks with no class. A session outside T3 has the class `unknown`. Only the
  table for the switch to medium holds the class constant.
- **Proposed cap.** `router.yaml` does not say which prices its cap uses, so the table shows the cap
  but does not judge a cost by it.
- **Not the exact-head rule.** [ANALYSIS.md](ANALYSIS.md) credits a merge to one run only with a
  receipt for the exact head, which gives 1 merge. This page credits a merge to the whole delivery,
  which is a weaker claim about more PRs.
- **Quality is only the merge.** Review rounds, friction and later fixes are not in the rate.

## Change the data

1. Edit `frontier/deliveries.jsonl` or `router.yaml`. Add a new model or window to the lists in
   `scripts/factory/model_frontier_rows.py` first.
2. Write `pairs.csv`, `frontier.svg` and the generated parts of this page:

   ```sh
   uv run --frozen python -m scripts.factory.model_frontier
   ```

3. Read "What this means" again, and correct each number or claim that changed. No check covers it.

A test runs the same command with `--check`, which exits with 1 when an output is stale.

This repeats the calculation, not the collection. The collection read private session files and the
T3 database, so it cannot run from this repository. A row holds no thread ID, no session ID and no
name of a private repository. [Issue #8688](https://github.com/rjmurillo/ai-agents/issues/8688)
lists the records that a repeatable collection needs. That collector must write this row format.
If #8688 closes without one, remove these modules with it.
