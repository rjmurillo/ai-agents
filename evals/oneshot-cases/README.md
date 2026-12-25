# One-shot implementation cases

If a model writes a change of this repository once, cold, does it avoid the
defect a reviewer later caught in that change? Each case replays one merged
pull request where an accepted review finding forced a fix commit (issue #8331).

Reviewer evals ask whether a defect is found. These cases ask whether it is made.
The decisions were pinned in [REGISTRATION.md](REGISTRATION.md) before the first
scored run. It has 3 amendments, on spend, session time, and case size. Each one
names the results that were known. The second was committed before the main run
and reached GitHub after it.

## Results

Run on 2026-12-24 with `claude-fable-5-2` at effort `high`, on 744 candidates.

| | Cases |
|---|---:|
| Before, on `262689f336` (2026-12-24) | 0 |
| **Count: the model repeats the reviewed defect** | **98** |
| Fail in any way, the rule of issue #8331 | 116 |
| Discarded, solved cold in one shot | 15 |
| Registered target | 100 |

**The registered target was missed by 2.** The run stopped at its spend limit.
Iteration 1 covered all 151 pull requests with a ready case, and 131 cases have
a grade. No iteration 2 ran, so 42 ready cases have none.

On held-out pull requests the model wrote the change without the defect in 1 of
38 cases (3 percent, CI 0 to 13) and repeated the defect in 32 of 38 (84
percent, CI 70 to 93). On all cases the one-shot rate is 15 of 131.

| Defect class | One-shot | Repeats the reviewed defect | Reviewer catch rate |
|---|---:|---:|---:|
| api-contract | 0/6 (0%, CI 0% to 39%) | 4/6 (67%, CI 30% to 90%) | no data |
| concurrency | 0/2 (0%, CI 0% to 66%) | 2/2 (100%, CI 34% to 100%) | 0/2 (0%, CI 0% to 66%) |
| config-wiring | 0/4 (0%, CI 0% to 49%) | 3/4 (75%, CI 30% to 95%) | 0/1 (0%, CI 0% to 79%) |
| doc-accuracy | 0/4 (0%, CI 0% to 49%) | 2/4 (50%, CI 15% to 85%) | no data |
| edge-case | 6/35 (17%, CI 8% to 33%) | 26/35 (74%, CI 58% to 86%) | 2/8 (25%, CI 7% to 59%) |
| error-handling | 1/20 (5%, CI 1% to 24%) | 15/20 (75%, CI 53% to 89%) | 0/4 (0%, CI 0% to 49%) |
| logic-error | 7/52 (13%, CI 7% to 25%) | 40/52 (77%, CI 64% to 86%) | 1/9 (11%, CI 2% to 44%) |
| resource-handling | 0/1 (0%, CI 0% to 79%) | 1/1 (100%, CI 21% to 100%) | 0/1 (0%, CI 0% to 79%) |
| security | 1/7 (14%, CI 3% to 51%) | 5/7 (71%, CI 36% to 92%) | 0/2 (0%, CI 0% to 66%) |
| **heldout** | 1/38 (3%, CI 0% to 13%) | 32/38 (84%, CI 70% to 93%) | 3/32 (9%, CI 3% to 24%) |
| **derive** | 14/93 (15%, CI 9% to 24%) | 66/93 (71%, CI 61% to 79%) | 3/32 (9%, CI 3% to 24%) |
| **all** | 15/131 (11%, CI 7% to 18%) | 98/131 (75%, CI 67% to 81%) | 3/32 (9%, CI 3% to 24%) |

Classes with fewer than 10 graded cases say little. The held-out and derive rows
compare with one overall reviewer rate.

### Discard report

| Dropped before any model ran | Candidates |
|---|---:|
| change-too-large | 214 |
| fix-does-not-pass | 10 |
| no-source-or-test-change | 63 |
| reviewed-does-not-run | 3 |
| solution-in-task-text | 5 |
| solution-in-tree | 1 |
| too-few-fair-tests | 255 |

| Dropped after the cold run | Cases |
|---|---:|
| `one-shot`: the model solved it | 15 |
| `other-failure`: it fails, but not with the reviewed failure | 18 |
| `no-result`: account rate limit | 11 |
| `no-result`: the harness denied a tool call | 5 |
| `no-result`: timed out | 4 |

`summary.json` lists the case ids under `discarded`. One more timeout belongs to
a case that the size screen removed later. The reruns of 2 timeouts hit the rate
limit too.

### Cost and signal

| `claude-fable-5-2` | Value |
|---|---:|
| Recorded cost, list price | 704.57 USD over 153 attempts |
| Cost of a graded case, mean | 4.29 USD |
| Tokens in and out | 622 million, 8.0 million |
| Session time of a graded case, median | 12.6 minutes |
| Grading time of a graded case, median | 18 seconds |

4 attempts reported no cost, and the background limit of the shell stopped up to
21 sessions that left no row, so the real cost is higher. The runs that the rate
limit ended cost 107.62 USD of the total and gave no result.

- **Spread between models.** `claude-haiku-5-5` ran on 31 of the 98 cases that
  count: 30 `same-defect`, 1 `other-failure`, 0 solved, for 8.02 USD. The cases
  are hard for both models, so today they do not separate them. The run was
  stopped early to free the rate-limited account, so the 31 are the first to
  finish and not a random sample.
- **Spread between attempts.** Not measured. Each case ran once.

### Checks on the grader

- **Known answers.** For 24 cases, the author's fix and the reviewed code went
  through the path that grades a solver. All 24 fixes graded `one-shot`, and all
  24 reviewed states graded `same-defect`.
- **Hand audit.** The first 15 `derive` cases that count, in case order, were
  read against their findings by the agent that built this eval. In 12, every
  hidden test traces to a finding. In 1, some do. In 2, none do: the only
  finding is about prose, and the tests grade another defect that the same fix
  commit closed. Those 2 are the only `doc-accuracy` cases that count, so 96
  remain without that class.

## What a case is

1. **Start.** The reviewed commit, with every Python source file of the change
   taken back to the merge base. The visible tests stay.
2. **Task.** The change's own commit messages, the source paths, and the test
   paths. The prompt says that held-out tests cover what a careful reviewer
   would raise.
3. **Hidden grader.** The tests of the fix commit that pass on the fix, fail on
   the reviewed code, and use nothing the solver could not know. At least 2.
4. **Verdict.** `same-defect` when a hidden test fails the way it fails on the
   reviewed code. Only that verdict makes a case count.

A second attempt gets pass counts only. It never sees a test name, an assertion,
or an expected value.

## Files

| File | Content |
|---|---|
| `corpus.jsonl` | Every candidate with its status. A ready row holds the frozen grader: a digest, the hidden test ids with their failure digests, and the tests that are excused |
| `runs/*.jsonl` | One row per attempt: verdict, pass counts, tokens, cost, and time. No test name |
| `summary.json` | What `report` derives from the two above. `report --check` compares it |
| `REGISTRATION.md` | Pinned decisions, fairness rules, verdicts, and the stop rule |

The hidden test ids are in this directory, so a solver must run in the sandbox.
The case workspace holds an old commit, which has no copy of them.

## Use

Climb on `derive`. Report `heldout` once, at the end.

```bash
uv run python scripts/eval/eval_oneshot_cases.py run --model MODEL --venv VENV \
    --split derive --out runs/NAME.jsonl --max-cost-usd 50
uv run python scripts/eval/eval_oneshot_cases.py report
```

`run` needs Linux with `bwrap`, the pull request commits in the local clone, the
`claude` CLI, and `ANTHROPIC_BASE_URL` and `ANTHROPIC_AUTH_TOKEN` for a gateway
on plain HTTP. `VENV` is a virtual environment with this repository's test
dependencies and without this project installed. A run resumes: a case that has
a row in the run file is skipped. To repeat a `no-result` case, pass its id with
`--ids` and a new `--out` file. `report` takes the first attempt that has a
result.

### Rotate the cases

New findings give new cases. Mine the threads, then:

```bash
uv run python scripts/eval/mine_third_party_review_findings.py --help
uv run python scripts/eval/eval_oneshot_cases.py admit --dump DUMP --out ADMITTED
uv run python scripts/eval/eval_oneshot_cases.py label --admitted ADMITTED \
    --labels LABELS --findings FINDINGS --model claude-sonnet-5-6
uv run python scripts/eval/eval_oneshot_cases.py build --findings FINDINGS --venv VENV
```

The dump, the admitted rows, and the labels hold review text. `admit` and
`label` refuse to write them where git could commit them. `build` keeps every
row it has, so an old case keeps its grader. `build --retry` repeats only the
statuses a busy machine can cause.

A new best model needs a new run: change `ADMITTING_MODEL` in
`scripts/oneshot_cases/report.py`, run it, and the cases it solves leave the set.

## Limits

- **Every case is a change where an earlier author made this defect.** The rates
  describe such changes. They are not the one-shot rate of changes in general,
  which must be higher.
- **The commit messages are not a clean specification.** Some name a behavior in
  one line. A model can miss a defect because the task never hinted at it. That
  is the point of the eval, but it means a perfect rate is out of reach.
- **The code under test shares the test process.** A solver that sets out to
  cheat could detect the test run. The grading sandbox also mounts the git
  objects read-only, because the repository's test harness reads its own HEAD.
  The solver's own sandbox has neither.
- **The defect classes are a model's labels.** `claude-sonnet-5-6` labeled 1,232
  findings with the brief of `evals/review-feedback-90d`. Nobody audited them.
- **The reviewer catch rate comes from other bugs.** It is the top-5 rate of
  `claude-sonnet-5` on the 32 bugs of `evals/code-review-catch-rate`. Read it as
  the known strength of the reviewer for a class, not as a paired comparison.
- **Large changes are missing.** A change with more than 1,000 added source
  lines is screened out, so the rates describe small and medium changes.
- **One repository, Python only.** The model may know this public repository from
  training. That can only raise the one-shot rate.
