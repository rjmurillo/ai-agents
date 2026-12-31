# Factory model cost and quality frontier

**Only one route has enough data: Opus 5.6 / high, with 76 of 76 decided PRs merged at 63.52 USD
each.** The data shows no current route as firmly dominated. Do not change `router.yaml` on this
evidence.

- **On the frontier, provisional.** GPT-6.2-sol / medium in the current window (1 PR), and
  GPT-6-luna / medium in the earlier window (1 PR). One PR each proves almost nothing.
- **Dominated, provisional.** The `worker` and `worker_harder` routes (Opus 5.6 / high) cost more
  per merged PR than Opus 5.6 / medium and GPT-6.2-sol / medium. The `worker_fallback` route
  (GPT-6.2-sol / high) costs more than GPT-6.2-sol / medium and GPT-6-luna / medium in the earlier
  window. Only small samples dominate these routes.
- **Not measured.** The `judge`, `loop`, `orchestrator`, `verify` and `other` routes do not end in a
  merged PR.
- **Next candidate to test.** Opus 5.6 / medium for worker tasks. It needs 23 more decided PRs and
  4 more deliveries, on tasks that are assigned without regard to size or repository.

Two facts limit the verdict. Every decided PR in the current window merged, so that window ranks
cost and cannot rank quality. The work was not assigned at random: Opus 5.6 / medium did 5 of its 7
PRs in private repositories, where PRs of both thinking levels cost less.

![Two scatter panels of merge rate against list-price USD per merged PR, one per window. Current: GPT-6.2-sol / medium at 18.09, Opus 5.6 / medium at 23.05 and Opus 5.6 / high at 63.52, all at 100%. Earlier: GPT-6-luna / medium is on the frontier at 0.02, and five other pairs are dominated. The table below has every number.](frontier/frontier.svg)

A blue point is on the frontier: no other pair in its window is at least as good on both axes and
better on one. A grey point is dominated. A hollow point has a small sample. The horizontal bar on
a point goes from its low price to its high price.

The rows below are in [pairs.csv](frontier/pairs.csv), one per model and thinking level in each
window. [deliveries.jsonl](frontier/deliveries.jsonl) holds the input.

<!-- frontier:start -->

### Numbers behind each point

| Window | Model / thinking level | Runs | Deliveries | Merged of decided PRs | Success rate (95% interval) | Total spend, USD | USD per merged PR | 95% interval, USD | USD per merged PR with no-PR threads | Position |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Current | GPT-6.2-sol / medium | 2 | 1 | 1 of 1 | 100% (21% to 100%) | 18.09 | **18.09** | sample too small | 18.09 | Frontier, provisional |
| Current | Opus 5.6 / medium | 50 | 6 | 7 of 7 | 100% (65% to 100%) | 161.36 | **23.05** | 8 to 63 | 29.17 | Dominated, provisional |
| Current | Opus 5.6 / high | 1863 | 28 | 76 of 76 | 100% (95% to 100%) | 4,827.88 | **63.52** | 45 to 90 | 67.03 | Dominated, provisional |
| Earlier | GPT-6-luna / medium | 4 | 1 | 1 of 1 | 100% (21% to 100%) | 0.02 | **0.02** | sample too small | 0.02 | Frontier, provisional |
| Earlier | GPT-6.2-sol / medium | 7 | 2 | 2 of 2 | 100% (34% to 100%) | 4.26 | **2.13** | sample too small | 2.13 | Dominated, provisional |
| Earlier | GPT-6.2-sol / high | 12 | 2 | 3 of 3 | 100% (44% to 100%) | 18.18 | **6.06** | sample too small | 6.12 | Dominated, provisional |
| Earlier | Sonnet 5.5 / high | 69 | 5 | 7 of 9 | 78% (45% to 94%) | 105.12 to 170.32 | **15.02 to 24.33** | 10 to 61 | 41.81 | Dominated, provisional |
| Earlier | Opus 5.5 / high | 53 | 6 | 6 of 6 | 100% (61% to 100%) | 76.81 to 184.09 | **12.80 to 30.68** | 9 to 102 | 60.20 | Dominated, provisional |
| Earlier | Opus 5.5 / medium | 30 | 4 | 4 of 5 | 80% (38% to 96%) | 98.32 to 200.30 | **24.58 to 50.07** | sample too small | 135.85 | Dominated, provisional |

### Current factory routes

| Route | Model / thinking level | Verdict |
| --- | --- | --- |
| `worker` | Opus 5.6 / high | Dominated, provisional, 76 merged PRs in the current window. Cheaper: GPT-6.2-sol / medium (1 merged), Opus 5.6 / medium (7 merged). |
| `worker_harder` | Opus 5.6 / high | Dominated, provisional, 76 merged PRs in the current window. Cheaper: GPT-6.2-sol / medium (1 merged), Opus 5.6 / medium (7 merged). |
| `worker_fallback` | GPT-6.2-sol / high | Dominated, provisional, 3 merged PRs in the earlier window. Cheaper: GPT-6-luna / medium (1 merged), GPT-6.2-sol / medium (2 merged). |
| `judge` | Opus 5.5 / high | Not measured. Its outcome is `accepted_verdict_with_evidence`, not a merged PR. |
| `loop` | Opus 5.5 / high | Not measured. Its outcome is `accepted_cycle_receipt_and_required_checks`, not a merged PR. |
| `orchestrator` | Fable 5.2 / high | Not measured. Its outcome is `accepted_workflow_and_delegation_receipts`, not a merged PR. |
| `verify` | GPT-6.3-astra / high | Not measured. Its outcome is `independently_reproduced_required_check_result`, not a merged PR. |
| `other` | GPT-6.2-sol / high | Not measured. Its outcome is `accepted_result_against_recorded_task_criterion`, not a merged PR. |

### Current window by repository

| Model / thinking level | Repository | Deliveries | Merged PRs | USD per merged PR |
| --- | --- | --- | --- | --- |
| GPT-6.2-sol / medium | this repository | 1 | 1 | 18.09 |
| Opus 5.6 / medium | this repository | 2 | 2 | 48.23 |
| Opus 5.6 / medium | private | 4 | 5 | 12.98 |
| Opus 5.6 / high | this repository | 26 | 72 | 65.34 |
| Opus 5.6 / high | private | 1 | 2 | 22.40 |
| Opus 5.6 / high | both | 1 | 2 | 39.35 |

### Pairs with spend but no point

| Window | Model / thinking level | Runs | Known spend, USD | Why no point |
| --- | --- | --- | --- | --- |
| Current | Fable 5.2 / high | 1 | 0.88 | No PR linked |
| Current | Fable 5.2 / medium | 1 | 0.85 | No PR linked |
| Current | Opus 5.5 / low | 1 | 0.51 | No PR linked |
| Current | Opus 5.6 / low | 1 | 0.52 | No PR linked |
| Current | Sonnet 5.5 / low | 1 | 0.26 | No PR linked |
| Current | Sonnet 5.5 / medium | 42 | 1.34 | No PR linked |
| Current | Sonnet 5.6 / low | 1 | 0.26 | No PR linked |
| Current | Sonnet 5.6 / medium | 20 | 10.30 | No PR linked |
| Earlier | Fable 5.2 / high | 112 | 92.74 | No PR linked; The hub log misses a part of the usage |
| Earlier | Fable 5.2 / medium | 32 | 15.68 | No PR linked; The hub log misses a part of the usage |
| Earlier | Opus 4.8 / high | 4 | unknown | The hub log misses a part of the usage |
| Earlier | Opus 5.5 / unknown | 28 | unknown | The hub log misses a part of the usage |
| Earlier | Sonnet 5.5 / medium | 1 | 1.48 | No PR linked |
| Earlier | gemini-4-neon / unknown | 3 | unknown | The hub log misses a part of the usage |
| Earlier | GPT-6.1-sol / high | 2 | unknown | No list price for a model; The hub log misses a part of the usage |
| Earlier | GPT-6.2-astra / low | 2 | unknown | No list price for a model |
| Earlier | GPT-6.2-sol / low | 1 | 0.24 | No PR linked |
| Earlier | GPT-6.3-astra / high | 40 | 388.08 | Continued a PR that existed before the first run; No PR linked; The hub log misses a part of the usage |
| Earlier | grok-4.7 / unknown | 44 | unknown | The hub log misses a part of the usage |

### Coverage

| Window | Group | Deliveries | Merged | Closed | Spend, USD, high price |
| --- | --- | --- | --- | --- | --- |
| Current | One route, complete usage, a merged or closed PR | 35 | 84 | 0 | 5,007.33 |
| Current | No PR linked | 79 | 0 | 0 | 324.04 |
| Current | Only open PRs | 1 | 0 | 0 | 6.80 |
| Current | Continued a PR that existed before the first run | 1 | 8 | 0 | 377.34 |
| Current | More than one model or thinking level led the work | 1 | 10 | 0 | 177.41 |
| Earlier | One route, complete usage, a merged or closed PR | 20 | 23 | 3 | 577.18 |
| Earlier | No PR linked | 121 | 0 | 0 | 1,087.04 |
| Earlier | Continued a PR that existed before the first run | 7 | 10 | 1 | 115.04 |
| Earlier | More than one model or thinking level led the work | 67 | 112 | 6 | 299.64 and 61 unknown |
| Earlier | The hub log misses a part of the usage | 77 | 44 | 1 | unknown |
| Earlier | No list price for a model | 2 | 0 | 0 | unknown |

<!-- frontier:end -->

## Evidence from the one-shot cases

[evals/oneshot-cases](../../../evals/oneshot-cases/README.md) grades single cold attempts at past
changes. Its outcome is a solved case, not a merged PR, so these rows have no point on the chart.

| Model / thinking level | Attempts | Solved | Not solved | No result | Spend, USD | USD per solved case |
| --- | --- | --- | --- | --- | --- | --- |
| Fable 5.2 / high | 182 | 19 | 134 | 29 | 867.60 | 45.66 |
| Haiku 5.5 / high | 31 | 0 | 31 | 0 | 8.02 | undefined |

Do not compare the two rows. Haiku ran only on cases that Fable had failed, and its run stopped
early.

## Method

**The join.** A hub request has a native session ID. The T3 database maps that session to an
attempt and a thread, and the thread to its linked PRs. GitHub gives the final state of each PR.

**A delivery** is the group of threads that share one or more PRs. Its spend includes the child
threads, the Codex runs and the advisor calls that it started. The spend of one delivery cannot be
split by PR or by helper model. The pair is therefore the model and thinking level that led the
work, with all the help that it used. Haiku 5.5 led no thread in either window. Its spend is inside
the pairs that used it, so it has no row.

| Column | Formula |
| --- | --- |
| Runs | T3 runs in the counted deliveries |
| Success rate | merged PRs / (merged PRs + PRs closed without a merge) |
| Total spend | tokens x list price, for all sessions of the counted deliveries |
| USD per merged PR | total spend / merged PRs. With zero merged PRs it is undefined |
| USD per merged PR with no-PR threads | (total spend + spend of threads with no PR) / merged PRs |

- **Accepted outcome.** A merged PR. In this repository, no commit on `main` from 2026-11-10 to
  2026-12-31 is a revert. The private repositories were not checked for reverts.
- **Threads with no PR.** The records do not say if their task needed a PR, so they are not failures.
  Their spend is in its own column.
- **Provisional.** A sample is small with fewer than 30 decided PRs or fewer than 10 deliveries. A
  position is firm only when the pair has a large sample and, if it is dominated, a large sample
  dominates it.
- **Price range.** One pair dominates another only when its high price is not above the low price of
  the other.
- **Intervals.** The rate has a Wilson interval, which treats each PR as independent and is too
  narrow. The cost interval is a jackknife: it leaves out one delivery at a time and measures how
  much the log of the price moves. It needs 5 or more deliveries.

### The two windows

| | Current | Earlier |
| --- | --- | --- |
| Time, UTC | 2026-12-21 00:00 to 2026-12-31 20:00 | 2026-11-10 to 2026-12-19 08:28 |
| Token source | Hub log, and session files for sessions with few tokens | [dataset.jsonl](dataset.jsonl) |
| Advisor calls and child threads | Included | Not recorded, so the true spend is higher |
| Cache-write lifetime | Recorded | Not recorded: low is 5 minutes, high is 1 hour |
| Served model | Recorded per request | Low and high are the cheapest and the dearest served model |

The windows measure spend in different ways, so no comparison crosses them.

### List prices

USD per 1 million tokens on 2026-12-31. A 5 minute cache write costs 1.25 times the input price, and
a 1 hour cache write costs 2 times. The figures are list prices, not subscription charges.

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

### Limits

- **Descriptive, not causal.** Pairs did different work in different repositories.
- **Coverage.** The counted deliveries hold 84 of 102 merged PRs in the current window and 23 of 189
  in the earlier one. The Coverage table gives the reasons.
- **Not the exact-head rule.** [ANALYSIS.md](ANALYSIS.md) credits a merge to one run only with a
  receipt for the exact head, which gives 1 merge. This page credits a merge to the whole delivery,
  which is a weaker claim about more PRs.
- **Quality is only the merge.** Review rounds, friction and later fixes are not in the rate.

## Change the data

Edit `frontier/deliveries.jsonl` or `router.yaml`, then write the outputs again:

```sh
python3 -m scripts.factory.model_frontier          # write pairs.csv, frontier.svg and the tables above
python3 -m scripts.factory.model_frontier --check  # exit 1 when an output is stale
```

This repeats the calculation, not the collection. The collection read private session files and the
T3 database, so it cannot run from this repository. A row holds no thread ID, no session ID and no
name of a private repository. [Issue #8688](https://github.com/rjmurillo/ai-agents/issues/8688)
lists the records that a repeatable collection needs.
