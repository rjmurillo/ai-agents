# One-shot implementation cases

If a model writes a change of this repository once, cold, does it avoid the
defect a reviewer later caught in that change? Each case replays one merged
pull request where an accepted review finding forced a fix commit (issue #8331).

Reviewer evals ask whether a reviewer finds a defect. These cases ask whether a
model makes it. [REGISTRATION.md](REGISTRATION.md) pinned the decisions before the
first scored run. It has 9 amendments, and each one names the known results. The
second reached the branch before the main run and GitHub after it. Amendments 4 to 6
came after that run, and none can raise the count. Amendment 7 registered a second run
on the open cases, and amendment 8 records where it stopped. Amendment 9 removed the
spend limit, and the second run went on until it reached the target.

## Results

Run with `claude-fable-5-2` at effort `high`, on 744 candidates: a first run on
2026-12-24, and a second one on 2026-12-27 and 2026-12-28 for cases that had no grade.

| | First run | Both runs |
|---|---:|---:|
| Before, on `262689f336` (2026-12-24) | 0 | 0 |
| **Count: the model repeats the reviewed failure** | 88 | **104** |
| Fail in any way, the rule of issue #8331 | 106 | 124 |
| Discarded, solved cold in one shot | 15 | 19 |
| Registered target | 100 | 100 |

**The count passes the registered target.** The first run stopped at its spend limit with 96
cases that counted. Reviews then changed 12 graders, and 8 of those cases left the
count (amendment 5). The second run took 28 more cases on their frozen graders, in
the registered order. It paused after 17 cases at the spend limit, with a count of 96
(amendment 8). It went on without a limit (amendment 9) and stopped after the batch
that passed 100. Of 185 ready cases, 143 have a grade, 17 ended with no result, and 25
have no run on their current grader (2026-12-28).

On held-out pull requests the model wrote the change without the defect in 1 of
39 cases (3 percent, CI 0 to 13) and repeated the reviewed failure in 33 of 39
(85 percent, CI 70 to 93). On all cases the one-shot rate is 19 of 143.

**The second run, apart.** Amendment 7 planned it with the first count known, and it
stopped at a count, so its rate stands alone. The model repeated the reviewed failure
in 16 of 22 graded cases (73 percent, CI 52 to 87) and solved 4 of 22 (18 percent, CI
7 to 39). 6 of 28 cases gave no result. The part before the pause and the part after
it each had 8 of 11. All 4 of its graded held-out cases repeated the failure.

**14 to 27 of the 104 rest on weak evidence.** Tests of 3 or more pull requests
share a first line such as `assert 0 == 1`, and a model can reach that line for
another reason. In 14 cases every hidden test fails with a shared line.
`summary.json` lists them under `admitted_on_a_shared_line`. In 13 more, some
hidden tests do, and the matches can all be on those tests, because the run rows do
not say which test matched. So 77 to 90 cases rest on a line of their own
(2026-12-28).

| Defect class | One-shot | Repeats the reviewed defect | Reviewer catch rate |
|---|---:|---:|---:|
| api-contract | 0/6 (0%, CI 0% to 39%) | 4/6 (67%, CI 30% to 90%) | no data |
| concurrency | 0/2 (0%, CI 0% to 66%) | 2/2 (100%, CI 34% to 100%) | 0/2 (0%, CI 0% to 66%) |
| config-wiring | 0/4 (0%, CI 0% to 49%) | 3/4 (75%, CI 30% to 95%) | 0/1 (0%, CI 0% to 79%) |
| doc-accuracy | 0/3 (0%, CI 0% to 56%) | 1/3 (33%, CI 6% to 79%) | no data |
| edge-case | 9/41 (22%, CI 12% to 37%) | 29/41 (71%, CI 56% to 82%) | 2/8 (25%, CI 7% to 59%) |
| error-handling | 1/18 (6%, CI 1% to 26%) | 13/18 (72%, CI 49% to 88%) | 0/4 (0%, CI 0% to 49%) |
| logic-error | 8/58 (14%, CI 7% to 25%) | 44/58 (76%, CI 63% to 85%) | 1/9 (11%, CI 2% to 44%) |
| resource-handling | 0/2 (0%, CI 0% to 66%) | 2/2 (100%, CI 34% to 100%) | 0/1 (0%, CI 0% to 79%) |
| security | 1/9 (11%, CI 2% to 44%) | 6/9 (67%, CI 35% to 88%) | 0/2 (0%, CI 0% to 66%) |
| **heldout** | 1/39 (3%, CI 0% to 13%) | 33/39 (85%, CI 70% to 93%) | 3/32 (9%, CI 3% to 24%) |
| **derive** | 18/104 (17%, CI 11% to 26%) | 71/104 (68%, CI 59% to 76%) | 3/32 (9%, CI 3% to 24%) |
| **all** | 19/143 (13%, CI 9% to 20%) | 104/143 (73%, CI 65% to 79%) | 3/32 (9%, CI 3% to 24%) |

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
| `one-shot`: the model solved it | 19 |
| `other-failure`: it fails, but not with the reviewed failure | 20 |
| `no-result`: account rate limit | 11 |
| `no-result`: the harness denied a tool call | 4 |
| `no-result`: timed out after 3600 s | 1 |
| `no-result`: the grader gave no result | 1 |

A case with more than one attempt stands under its last one. `summary.json` lists
the case ids under `discarded`. 12 more attempts belong to
cases that a later screen removed or gave a new grader. Of these, 10 repeated the
reviewed failure, 1 timed out, and 1 had no permission for a tool call.

In the case where the grader gave no result, `PR7563-d9ecf952`, the fault is the
grading and not the model. Its 2,434 visible tests did not end inside the limit of 150
seconds on a busy machine. The author's own fix got no result there either
(2026-12-28).

### Cost and signal

| `claude-fable-5-2` | Value |
|---|---:|
| Recorded cost, list price | 867.60 USD over 182 attempts, 853.15 USD of it on ready cases |
| Cost of a graded case, mean | 4.53 USD |
| Tokens in and out, on ready cases | 762 million, 9.5 million |
| Session time of a graded case, median | 13.3 minutes |
| Grading time of a graded case, median | 18 seconds |

6 attempts reported no cost, and the background limit of the shell stopped up to
24 sessions that left no row, so the real cost is higher. The second run is 163.03 USD
of the total, for 28 sessions and 12.9 hours of session time. The runs that the rate
limit ended cost 107.62 USD of the total and gave no result.

- **Spread between models.** `claude-haiku-5-5` ran on 29 of the 104 cases that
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
- **Hand audit.** The agent that built this eval read the first 15 `derive` cases
  that counted in the first run, in the registered order (SHA-256 of the case id),
  against their findings. In 12, every hidden test traces to a finding. In 1, some
  do. In 2, none do: the only finding is about prose, and the tests grade another
  defect. One of the 2, `PR6674-30472d37`, is still in the count, because no
  registered rule removes a case for that. Without it the count is 103. The other,
  `PR6682-a5f1552d`, left the count for another reason: it has fewer than 2 tests of
  its own (`tests-of-an-earlier-fix`). The agent did not read the cases of the second
  run, so more such cases can be in the 104.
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
  The published runs came before the socket filter (2026-12-28).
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
