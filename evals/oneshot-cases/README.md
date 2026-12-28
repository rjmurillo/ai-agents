# One-shot implementation cases

If a model writes a change of this repository once, cold, does it avoid the
defect a reviewer later caught in that change? Each case replays one merged
pull request where an accepted review finding forced a fix commit (issue #8331).

Reviewer evals ask whether a reviewer finds a defect. These cases ask whether a
model makes it. [REGISTRATION.md](REGISTRATION.md) pinned the decisions before the
first scored run. It has 6 amendments, and each one names the known results. The
second reached the branch before the main run and GitHub after it. The last 3
came after the run, and none can raise the count.

## Results

Run on 2026-12-24 with `claude-fable-5-2` at effort `high`, on 744 candidates.

| | Cases |
|---|---:|
| Before, on `262689f336` (2026-12-24) | 0 |
| **Count: the model repeats the reviewed failure** | **88** |
| Fail in any way, the rule of issue #8331 | 106 |
| Discarded, solved cold in one shot | 15 |
| Registered target | 100 |

**The registered target was missed by 12.** The run stopped at its spend limit,
which it passed by 4.57 USD because sessions in flight finish. It ended with 96
cases that counted. Reviews then changed 12 graders, and 8 of those cases
left the count (amendment 5). Of 185 ready cases, 121 have a grade, 19
ended with no result, and 45 have no run on their current grader (2026-12-24).

On held-out pull requests the model wrote the change without the defect in 1 of
35 cases (3 percent, CI 1 to 15) and repeated the reviewed failure in 29 of 35
(83 percent, CI 67 to 92). On all cases the one-shot rate is 15 of 121.

**12 to 24 of the 88 rest on weak evidence.** Tests of 3 or more pull requests
share a first line such as `assert 0 == 1`, and a model can reach that line for
another reason. In 12 cases every hidden test fails with a shared line.
`summary.json` lists them under `admitted_on_a_shared_line`. In 12 more, some
hidden tests do, and the run rows do not say which test matched. So 64 to 76
cases rest on a line of their own (2026-12-24).

| Defect class | One-shot | Repeats the reviewed defect | Reviewer catch rate |
|---|---:|---:|---:|
| api-contract | 0/6 (0%, CI 0% to 39%) | 4/6 (67%, CI 30% to 90%) | no data |
| concurrency | 0/1 (0%, CI 0% to 79%) | 1/1 (100%, CI 21% to 100%) | 0/2 (0%, CI 0% to 66%) |
| config-wiring | 0/4 (0%, CI 0% to 49%) | 3/4 (75%, CI 30% to 95%) | 0/1 (0%, CI 0% to 79%) |
| doc-accuracy | 0/3 (0%, CI 0% to 56%) | 1/3 (33%, CI 6% to 79%) | no data |
| edge-case | 6/34 (18%, CI 8% to 34%) | 25/34 (74%, CI 57% to 85%) | 2/8 (25%, CI 7% to 59%) |
| error-handling | 1/17 (6%, CI 1% to 27%) | 12/17 (71%, CI 47% to 87%) | 0/4 (0%, CI 0% to 49%) |
| logic-error | 7/48 (15%, CI 7% to 27%) | 36/48 (75%, CI 61% to 85%) | 1/9 (11%, CI 2% to 44%) |
| resource-handling | 0/1 (0%, CI 0% to 79%) | 1/1 (100%, CI 21% to 100%) | 0/1 (0%, CI 0% to 79%) |
| security | 1/7 (14%, CI 3% to 51%) | 5/7 (71%, CI 36% to 92%) | 0/2 (0%, CI 0% to 66%) |
| **heldout** | 1/35 (3%, CI 1% to 15%) | 29/35 (83%, CI 67% to 92%) | 3/32 (9%, CI 3% to 24%) |
| **derive** | 14/86 (16%, CI 10% to 25%) | 59/86 (69%, CI 58% to 77%) | 3/32 (9%, CI 3% to 24%) |
| **all** | 15/121 (12%, CI 8% to 19%) | 88/121 (73%, CI 64% to 80%) | 3/32 (9%, CI 3% to 24%) |

Classes with fewer than 10 graded cases say little. The held-out and derive rows
compare with one overall reviewer rate.

### Discard report

The screens run before a model does, but 8 of these cases left after the run: 6 by
amendment 4 and 2 by amendment 5 (2026-12-24).

| Dropped by a screen | Candidates |
|---|---:|
| change-too-large | 214 |
| fix-does-not-pass | 10 |
| no-source-or-test-change | 63 |
| reviewed-does-not-run | 3 |
| solution-in-task-text | 5 |
| solution-in-tree | 1 |
| tests-of-an-earlier-fix | 6 |
| too-few-fair-tests | 255 |
| unstable-grader | 2 |

| Dropped after the cold run | Cases |
|---|---:|
| `one-shot`: the model solved it | 15 |
| `other-failure`: it fails, but not with the reviewed failure | 18 |
| `no-result`: account rate limit | 11 |
| `no-result`: the harness denied a tool call | 4 |
| `no-result`: timed out | 4 |

`summary.json` lists the case ids under `discarded`. 12 more attempts belong to
cases that a later screen removed or gave a new grader. Of these, 10 repeated the
reviewed failure, 1 timed out, and 1 had no permission for a tool call. The reruns
of 2 timeouts hit the rate limit too.

### Cost and signal

| `claude-fable-5-2` | Value |
|---|---:|
| Recorded cost, list price | 704.57 USD over 154 attempts, 690.12 USD of it on ready cases |
| Cost of a graded case, mean | 4.34 USD |
| Tokens in and out, on ready cases | 610 million, 7.8 million |
| Session time of a graded case, median | 13.0 minutes |
| Grading time of a graded case, median | 18 seconds |

5 attempts reported no cost, and the background limit of the shell stopped up to
21 sessions that left no row, so the real cost is higher. The runs that the rate
limit ended cost 107.62 USD of the total and gave no result.

- **Spread between models.** `claude-haiku-5-5` ran on 29 of the 88 cases that
  count: 28 `same-defect`, 1 `other-failure`, 0 solved, for 7.62 USD. The cases
  are hard for both models, so today they do not separate them. The run was
  stopped early to free the rate-limited account, so the 29 are the first to
  finish and not a random sample.
- **Spread between attempts.** Not measured. Each case ran once.

### Checks on the grader

- **Known answers.** The build hands the author's fix to the grader the way a
  solver's work arrives. In all 185 ready cases every hidden test passes on it.
  For 24 cases, 10 of them with a new grader, the reviewed code went the same
  way, and all 24 graded `same-defect`.
- **Hand audit.** The first 15 `derive` cases that count, in case order, were
  read against their findings by the agent that built this eval. In 12, every
  hidden test traces to a finding. In 1, some do. In 2, none do: the only
  finding is about prose, and the tests grade another defect. The screen
  `tests-of-an-earlier-fix` has since removed one of the 2.
- **Independent review.** It found that some hidden tests came with an earlier
  fix commit of the same pull request. The screen `tests-of-an-earlier-fix`
  drops a case with fewer than 2 tests of its own. It took 6 of 193 ready cases,
  and every other ready row came out unchanged.
- **Reviews before the merge.** They found 4 faults, and amendment 5 has the
  counts. Tests of an earlier fix stayed in 8 graders. In 4 cases a failure line
  moved between two runs of the same code. One hidden test needed a generated
  copy to be absent, which no solver could reach. A miss that only one of the 2
  gradings showed could count. The published run came before that last fix. Its
  grading times rule the fault out for all counted cases but `PR6605-d64dcbd7`,
  whose workspace is gone.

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
| `corpus.jsonl` | Every candidate with its status. A ready row holds the frozen grader. That is a digest, the hidden test ids with their failure digests, and the visible tests that must pass. A short digest stands for the name of each visible test |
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
on plain HTTP on the same machine. `VENV` is a virtual environment with this repository's test
dependencies and without this project installed. A run resumes: a case is skipped when
the run file has a row for it with the same model and the current grader. To repeat a `no-result` case, put its id in a
file and pass that file with `--ids`. Use a new `--out` file whose name extends
the old one, such as `NAME-retry.jsonl`. `report` reads files in name order and takes the first
attempt that has a result. `--max-cost-usd` covers one call, and sessions in
flight can pass it. It adds up what finished sessions report, so it does not see the
cost of a session that timed out. A hard limit belongs to the gateway.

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

Run one build per corpus folder at a time. Two builds could drop each other's
rows. A crash in the middle of a write can leave half a row at the end of
`corpus.jsonl`: every command then stops with an error until you remove that
line. The next build makes that row again. Git holds the committed rows.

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
- **The solver can reach the gateway.** The sandbox has no other network, and a
  filter refuses the sockets that a network namespace does not hold, but its
  relay passes any request to the model endpoint, and the session holds the
  token. A gateway that runs web tools on its side would be a way out. No run
  was checked for this.
- **Some None-handling tests are dropped.** The `interface` rule also matches
  messages such as `argument of type 'NoneType' is not iterable`. That can only
  cost cases. No graded run ended as `interface-only`.
- **The screen for earlier fixes compares one function at a time.** A new
  parameter row marks the whole test as changed, and so does a renamed file. That
  has not happened: none of the 379 frozen hidden tests with a parameter belongs
  to a function that an earlier fix added (2026-12-25). A
  change in a shared constant or helper goes unseen.
- **One frozen case asks for an unseen text.** The screen missed an expected text
  behind a constant. The code now follows the name, and a rebuild drops one of the
  185 ready rows, `PR7115-4d628c64` (2026-12-25). Its run ended as
  `other-failure`, so it is not a counted case, and its row stays as it ran.
- **The screen reads the test code, it does not run it.** It follows a name to a
  plain constant. It does not follow a computed text, an import, or a
  `parametrize` row. In 3 ready cases, such a row holds an unseen message
  (2026-12-25). One of them is counted, `PR6360-6a696fd6`. There, 8 hidden tests
  repeated the reviewed failure, and only 4 rows of that test are among the 14.
- **A long number reads as an object id.** The failure line drops tokens of 7 to
  40 hex characters that hold a digit, so 2 long decimal numbers look the same.
  That touches 2 of the 861 frozen lines (2026-12-24), both in the counted case
  `PR6282-18e9ac18`.
- **The published run compared one failure line.** A miss had to fail in both
  gradings, but only the second message was compared with the reviewed one. The
  code now compares both.
- **The published run counted visible passes.** A test whose name comes from the
  solver's source could add a pass and hide a visible failure. The code now
  checks each of them by name (amendment 6). The fault can only make a one-shot
  out of an `unrelated-failure`, so it touches at most the 15 one-shot runs
  (2026-12-24) and no counted case. The workspaces of those runs are gone.
- **Deleted test files stay in the grading tree.** 7 ready cases have a fix that
  removes a file under `tests/` or another file that is not Python source
  (2026-12-24). The fix passes in all 7, so this can only cost cases.
- **The defect classes are a model's labels.** `claude-sonnet-5-6` labeled 1,232
  findings with the brief of `evals/review-feedback-90d`. Nobody audited them.
- **The reviewer catch rate comes from other bugs.** It is the top-5 rate of
  `claude-sonnet-5` on the 32 bugs of `evals/code-review-catch-rate`. Read it as
  the known strength of the reviewer for a class, not as a paired comparison.
- **Large changes are missing.** A change with more than 1,000 added source
  lines is screened out, so the rates describe small and medium changes.
- **One repository, Python only.** The model may know this public repository from
  training. That can only raise the one-shot rate.
