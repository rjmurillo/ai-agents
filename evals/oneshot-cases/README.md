# One-shot implementation cases

If a model writes a change of this repository once, cold, does it avoid the
defect a reviewer later caught in that change? Each case replays one merged
pull request where an accepted review finding forced a fix commit (issue #8331).

Reviewer evals ask whether a defect is found. These cases ask whether it is made.
The decisions were pinned in [REGISTRATION.md](REGISTRATION.md) before the first
scored run. It has 4 amendments, and each one names the results that were known. The
second was committed before the main run and reached GitHub after it. The fourth
came after the run and can only lower the count.

## Results

Run on 2026-12-24 with `claude-fable-5-2` at effort `high`, on 744 candidates.

| | Cases |
|---|---:|
| Before, on `262689f336` (2026-12-24) | 0 |
| **Count: the model repeats the reviewed failure** | **96** |
| Fail in any way, the rule of issue #8331 | 114 |
| Discarded, solved cold in one shot | 15 |
| Registered target | 100 |

**The registered target was missed by 4.** The run stopped at its spend limit,
which it passed by 4.57 USD because sessions in flight finish. Of 187 ready
cases, 129 have a grade, 20 ended with no result, and 38 never ran.

On held-out pull requests the model wrote the change without the defect in 1 of
37 cases (3 percent, CI 0 to 14) and repeated the reviewed failure in 31 of 37
(84 percent, CI 69 to 92). On all cases the one-shot rate is 15 of 129.

**12 to 26 of the 96 rest on weak evidence.** Tests of 3 or more pull requests
share a first line such as `assert 0 == 1`, and a model can reach that line for
another reason. In 12 cases every hidden test fails with a shared line.
`summary.json` lists them under `admitted_on_a_shared_line`. In 14 more, some
hidden tests do, and the run rows do not say which test matched. So 70 to 84
cases rest on a line of their own (2026-12-24).

| Defect class | One-shot | Repeats the reviewed defect | Reviewer catch rate |
|---|---:|---:|---:|
| api-contract | 0/6 (0%, CI 0% to 39%) | 4/6 (67%, CI 30% to 90%) | no data |
| concurrency | 0/2 (0%, CI 0% to 66%) | 2/2 (100%, CI 34% to 100%) | 0/2 (0%, CI 0% to 66%) |
| config-wiring | 0/4 (0%, CI 0% to 49%) | 3/4 (75%, CI 30% to 95%) | 0/1 (0%, CI 0% to 79%) |
| doc-accuracy | 0/3 (0%, CI 0% to 56%) | 1/3 (33%, CI 6% to 79%) | no data |
| edge-case | 6/35 (17%, CI 8% to 33%) | 26/35 (74%, CI 58% to 86%) | 2/8 (25%, CI 7% to 59%) |
| error-handling | 1/20 (5%, CI 1% to 24%) | 15/20 (75%, CI 53% to 89%) | 0/4 (0%, CI 0% to 49%) |
| logic-error | 7/51 (14%, CI 7% to 26%) | 39/51 (76%, CI 63% to 86%) | 1/9 (11%, CI 2% to 44%) |
| resource-handling | 0/1 (0%, CI 0% to 79%) | 1/1 (100%, CI 21% to 100%) | 0/1 (0%, CI 0% to 79%) |
| security | 1/7 (14%, CI 3% to 51%) | 5/7 (71%, CI 36% to 92%) | 0/2 (0%, CI 0% to 66%) |
| **heldout** | 1/37 (3%, CI 0% to 14%) | 31/37 (84%, CI 69% to 92%) | 3/32 (9%, CI 3% to 24%) |
| **derive** | 14/92 (15%, CI 9% to 24%) | 65/92 (71%, CI 61% to 79%) | 3/32 (9%, CI 3% to 24%) |
| **all** | 15/129 (12%, CI 7% to 18%) | 96/129 (74%, CI 66% to 81%) | 3/32 (9%, CI 3% to 24%) |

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
| tests-of-an-earlier-fix | 6 |
| too-few-fair-tests | 255 |

| Dropped after the cold run | Cases |
|---|---:|
| `one-shot`: the model solved it | 15 |
| `other-failure`: it fails, but not with the reviewed failure | 18 |
| `no-result`: account rate limit | 11 |
| `no-result`: the harness denied a tool call | 5 |
| `no-result`: timed out | 4 |

`summary.json` lists the case ids under `discarded`. One more timeout, and 2 runs
that repeated the reviewed failure, belong to cases that a later screen removed. The reruns of 2 timeouts hit the rate
limit too.

### Cost and signal

| `claude-fable-5-2` | Value |
|---|---:|
| Recorded cost, list price | 704.57 USD over 154 attempts, 695.80 USD of it on ready cases |
| Cost of a graded case, mean | 4.28 USD |
| Tokens in and out, on ready cases | 614 million, 7.8 million |
| Session time of a graded case, median | 12.6 minutes |
| Grading time of a graded case, median | 18 seconds |

5 attempts reported no cost, and the background limit of the shell stopped up to
21 sessions that left no row, so the real cost is higher. The runs that the rate
limit ended cost 107.62 USD of the total and gave no result.

- **Spread between models.** `claude-haiku-5-5` ran on 30 of the 96 cases that
  count: 29 `same-defect`, 1 `other-failure`, 0 solved, for 7.86 USD. The cases
  are hard for both models, so today they do not separate them. The run was
  stopped early to free the rate-limited account, so the 30 are the first to
  finish and not a random sample.
- **Spread between attempts.** Not measured. Each case ran once.

### Checks on the grader

- **Known answers.** For 24 cases, the author's fix and the reviewed code went
  through the path that grades a solver. All 24 fixes graded `one-shot`, and all
  24 reviewed states graded `same-defect`.
- **Hand audit.** The first 15 `derive` cases that count, in case order, were
  read against their findings by the agent that built this eval. In 12, every
  hidden test traces to a finding. In 1, some do. In 2, none do: the only
  finding is about prose, and the tests grade another defect. The screen
  `tests-of-an-earlier-fix` has since removed one of the 2.
- **Independent review.** It found that some hidden tests came with an earlier
  fix commit of the same pull request. The screen `tests-of-an-earlier-fix`
  drops a case with fewer than 2 tests of its own. It took 6 of 193 ready cases,
  and every other ready row came out unchanged.
- **Second review.** It found that the code could count a miss that only one of
  the 2 gradings showed. The code now gives no result for such a miss. The
  published run came before that fix. Its grading times rule this out for all
  counted cases but `PR6605-d64dcbd7`, whose workspace is gone.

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
a row in the run file is skipped. To repeat a `no-result` case, put its id in a
file, pass that file with `--ids`, and use a new `--out` file whose name extends
the old one, such as `NAME-retry.jsonl`. `report` reads files in name order and takes the first
attempt that has a result. `--max-cost-usd` covers one call, and sessions in
flight can pass it.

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
- **The solver can reach the gateway.** The sandbox has no other network, but its
  relay passes any request to the model endpoint, and the session holds the
  token. A gateway that runs web tools on its side would be a way out. No run
  was checked for this.
- **Some None-handling tests are dropped.** The `interface` rule also matches
  messages such as `argument of type 'NoneType' is not iterable`. That can only
  cost cases. No graded run ended as `interface-only`.
- **Tests of an earlier fix stay in some graders.** 7 of the 96 cases also hold
  such a test (2026-12-24). In 6 of them the model fails a test of the case's
  own fix as well. In `PR8223-65b6614c` the run row cannot tell.
- **The screen for earlier fixes compares one function at a time.** A new
  parameter row marks the whole test as changed, and so does a renamed file. A
  change in a shared constant or helper goes unseen.
- **A long number reads as an object id.** The failure line drops tokens of 7 to
  40 hex characters that hold a digit, so 2 long decimal numbers look the same.
  That touches 2 of the 891 frozen lines (2026-12-24), both in the counted case
  `PR6282-18e9ac18`.
- **The second grading decides the failure line.** A miss must fail in both
  gradings, but only the second message is compared with the reviewed one.
- **The defect classes are a model's labels.** `claude-sonnet-5-6` labeled 1,232
  findings with the brief of `evals/review-feedback-90d`. Nobody audited them.
- **The reviewer catch rate comes from other bugs.** It is the top-5 rate of
  `claude-sonnet-5` on the 32 bugs of `evals/code-review-catch-rate`. Read it as
  the known strength of the reviewer for a class, not as a paired comparison.
- **Large changes are missing.** A change with more than 1,000 added source
  lines is screened out, so the rates describe small and medium changes.
- **One repository, Python only.** The model may know this public repository from
  training. That can only raise the one-shot rate.
