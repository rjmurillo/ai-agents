# Measured-effect claims we originate

Read this before you ship a claim that something we built or changed has a
measured effect on cost, speed, or quality. It covers a post, a PR
description, an ADR, a pitch, and a release note. The rest of this skill checks
claims that come from outside. Here we are the source with the stake, so the
claim must survive a re-run by someone who wants it to fail.

A repository fact is not a measured effect. "Adds four tests" needs the diff,
not a benchmark. A stricter bar that already governs the decision, such as the
one for a model pin or a release gate, wins over this one.

## Contents

- [The eight rules](#the-eight-rules)
- [Verdict wording](#verdict-wording)
- [Protocol block](#protocol-block)
- [Ledger entry](#ledger-entry)
- [Worked example: Caveman](#worked-example-caveman)
- [Before the claim ships](#before-the-claim-ships)

## The eight rules

1. **Scope the claim before the run.** Write down the exact model ID, the
   harness and its version, the benchmark and its version, and the date. A
   result on one model or harness says nothing about another.
2. **Never one trial.** Run at least 5 paired trials per arm on the same tasks.
   Report the spread across runs. Never headline the best run. Five is a floor,
   not a proof: rule 6 decides whether the sample was large enough.
3. **Use two task sets when the claim generalizes.** Run our own benchmark and
   one independent benchmark, and report both. Our own tasks can flatter the
   tool without anyone intending it. With one task set, the claim names that
   task set and stops there.
4. **Measure the total bill and the cost per accepted outcome.** Never
   extrapolate from a per-call estimate. Extra turns can erase per-call savings.
5. **A tool's own savings counter is never evidence.** It counts its own cuts.
   It never sees the same job without the tool, so it cannot know the
   difference. Use the provider's bill or metered usage for both arms.
6. **Put quality beside cost.** State the pass rate per arm, the cost per pass,
   and the interval. An interval that crosses zero means the claim is
   `no measured effect`.
7. **Decompose the effect.** Report the cost per call, the number of calls, and
   the tasks where the difference concentrates. An average can hide a few tasks
   that carry the whole result.
8. **Publish the protocol with the claim.** A claim whose protocol a reader
   cannot open does not ship.

## Verdict wording

| Result | What the claim may say |
|---|---|
| The interval excludes zero, in the same direction, on our task set and an independent one | The effect, its interval, the pass rate per arm, and the scope from rule 1 |
| The interval excludes zero, on one task set | The same, plus the name of that task set as the limit |
| The two task sets disagree: the signs differ, or only one interval excludes zero | Both results, side by side. No general claim |
| The interval crosses zero | `no measured effect`, with the interval. Not "a small saving" |
| Fewer than 5 paired trials per arm, or only the tool's own counter | No effect claim. Describe what the change does |
| You want to say "no quality loss" | That needs a margin set before the run, and an interval that stays inside it. `no measured effect` does not prove that the arms are equal |

A weak number does not ship in softer words either. Naming the counter as the
source of a figure still puts that figure in front of the reader.

The interval belongs to the metric in the claim. An interval for cost per pass
does not clear a claim about the total bill. A metric with no interval is
reported as an observed total, not as an effect. Report it only with at least 5
paired trials per arm, and only beside the verdict for a metric that has an
interval.

For a speed or quality claim, put that metric and its interval in the place of
cost. When no model runs, write `n/a` and the reason in each field that does not
apply. That is not an empty field. Transcripts then holds the raw run logs.

## Protocol block

Put this block in the artifact, or link to a page that the reader of the claim
can open.

```text
Claim: <one sentence, with the scope>
Date: <ISO date of the runs>
Command: <the exact command for each arm>
Models: <exact model IDs>
Harness: <name and version>
Benchmarks: <name, version, task count; which one is ours>
Trials: <paired trials per arm, and the spread across runs>
Total bill: <per arm, from the provider>
Pass rate: <per arm>
Cost per pass: <per arm, difference, 95% interval>
Claimed metric: <per arm, difference, 95% interval, if it is not cost per pass>
Decomposition: <cost per call, call count, tasks that carry the difference>
Verification spend: <what the runs cost>
Transcripts: <location>
```

An empty Command, Trials, Pass rate, or Transcripts field blocks the claim. Any
other field you cannot fill limits it: say what is missing in that field, and
narrow the claim to what the other fields support.

## Ledger entry

In adjunct mode, record the claim as category `statistic`. The primary source
is the run artifact, so `source.url` holds its repository path or its link, and
`source.accessed` holds the date you read it. For a time-sensitive claim,
`source.published` holds the date of the runs.

A claim that fails a rule is `narrowed` to the verdict wording, or `removed`.
Never mark it `qualified` and keep the effect. The validator checks the shape
of the entry. It does not check these eight rules. You do.

## Worked example: Caveman

Source: Bartosz Kotrys and Jacek Migdal, "Me bench Caveman. Good say, small
save", Quesma, 2026-12-30,
<https://quesma.com/blog/does-caveman-make-ai-coding-cheaper/>, read
2027-01-01. They tested Caveman 5.1.0 with Harbor 0.28.0. Quesma is the source
for every number below, including the numbers about Caveman's own benchmark.

**The claim.** Caveman promised agentic coding "42.9% cheaper". Behind it was
one run: 32 tasks, one model (Claude Sonnet 5.5), one trial per task with the
tool and one without, $2.61 in total. The estimated saving was 71 cents, mostly
from cache writes.

**The re-run.** Quesma spent about $1,600 on 5 trials per arm, 3 models, and 2
task sets: Caveman's own 32 tasks and the 84 tasks of Terminal-Bench 2.1.

| Model and harness | Total bill, Caveman's tasks | Total bill, Terminal-Bench 2.1 | Cost per pass, Terminal-Bench 2.1 (95% interval) | Pass rate, without and with |
|---|---|---|---|---|
| GPT-6.3 Astra, Codex | +2% | -7% | -6% (-15% to +2%) | 87%, 86% |
| Qwen4 Max, OpenCode | -35% | +7% | +8% (-5% to +22%) | 81%, 81% |
| DeepSeek V4.1 Flash, OpenCode | -39% | +14% | +19% (-1% to +43%) | 86%, 83% |

What each rule catches:

| Rule | Evidence in the re-run |
|---|---|
| 1. Scope | The sign of the total bill on Terminal-Bench changes with the model and harness |
| 2. Trials | On Caveman's tasks, single runs with Qwen4 Max ranged from -21% to -46% |
| 3. Two task sets | DeepSeek V4.1 Flash saved 39% on Caveman's tasks and cost 14% more on Terminal-Bench. More than half of Caveman's tasks tell the agent to read the file directly, without bash or grep |
| 4. Total bill | On Terminal-Bench, the average call got 1% to 2% cheaper on all three models. The two OpenCode models made 9% and 15% more calls, and their bills rose |
| 5. Own counter | `caveman stats` showed 28% fewer input tokens with DeepSeek V4.1 Flash while the OpenRouter bill rose 14%. Quesma reports the same flaw in `rtk gain` |
| 6. Interval | All three intervals for cost per pass cross zero |
| 7. Decompose | In OpenCode, three tasks per model caused over 80% of the net increase |
| 8. Publish | The `--trials 1` in the published command is what let a reader see the problem |

**The verdict under this protocol.** For cost per pass, each of the three
models reads `no measured effect`. That includes the 6% saving with GPT-6.3
Astra. The 7% lower total bill for that model is an observed total on one
benchmark, and the post gives no interval for it. So it ships only as "the
observed total bill was 7% lower on Terminal-Bench 2.1", beside the verdict for
cost per pass, and never as "7% cheaper".

## Before the claim ships

- [ ] The scope was written down before the first run.
- [ ] Each arm has at least 5 paired trials, and the spread is reported.
- [ ] A general claim has an independent task set beside our own.
- [ ] Cost comes from the bill or metered usage, not from the tool's counter.
- [ ] The pass rate, the cost per pass or the claimed metric, and the interval are stated.
- [ ] An interval that crosses zero is reported as `no measured effect`.
- [ ] Calls, cost per call, and the tasks that carry the difference are named.
- [ ] The reader of the claim can open the protocol block.
