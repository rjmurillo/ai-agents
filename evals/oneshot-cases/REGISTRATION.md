# One-shot implementation cases: registration

Issue #8331. Committed on 2026-12-24, before the first scored run. A change to
a pinned row below needs a new registration and a new run file.

## Question

If the current best model writes a change of this repository once, cold, how
often does it avoid the defect a reviewer later caught in that change?

## Pinned decisions

| Decision | Pin |
|---|---|
| Source of cases | Accepted review findings on Python source of merged pull requests, admitted by the rule in `evals/review-feedback-90d` |
| Unit | One fix commit that a finding forced. Several findings fixed by one commit make one case |
| Start state | The reviewed commit, with every Python source file of the change taken back to the merge base. Generated copies go back too |
| Task text | The change's commit messages up to the reviewed commit, the source paths, and the visible test paths. All predate the fix |
| Hidden grader | Tests of the fix commit that pass on the fix and fail on the reviewed code, run by the same function that grades a solver |
| Fair test | See "Fairness rules". A case needs 2 or more fair tests |
| Admitting model | `claude-fable-5-2`, the most capable widely released model in Anthropic's model table (cached 2026-12-10), at effort `high` |
| Rules version | 1. The grader digest of each case covers its test files, its hidden tests, their failures on the reviewed code, its regression tests, and this version. A run on another digest is ignored |
| Cold | No project settings, hooks, `CLAUDE.md`, skills, MCP servers, or memory. One session, one attempt |
| Isolation | No network. Fresh one-commit history. No other checkout or home directory mounted |
| A case counts | The first attempt repeats the reviewed defect: at least 1 hidden test fails with the same first line as it does on the reviewed code, in 2 grading runs. See "Verdicts" |
| Split | `heldout` is pull request #7381 and later, the cut of `evals/review-feedback-90d`. The headline is the held-out rate |
| Case order | SHA-256 of the case id. Iteration 1 takes the first case of each pull request |
| Interval | 95 percent Wilson |
| Spend | No limit since amendment 9 (2026-12-28). It was 830 USD at list price for the admitting model, over all iterations. See "Amendments" |

## Fairness rules

A hidden test is dropped when one of these holds:

- `interface`: it fails on the reviewed code with an import, attribute, name,
  signature, or fixture error.
- `changed-expectation`: the visible tree has a test of the same name, so the
  fix changed what the author expected.
- `hidden-import`: its file uses such a name when Python imports it.
- `hidden-name`: it uses a name that the change or the fix defines and that the
  solver never sees.
- `hidden-text`: it asserts message text that only the change or the fix holds.
- `not-run-on-reviewed`: its file does not import on the reviewed code.
- `unstable`: a second run of the fix or of the reviewed code sorts it
  differently.

A case is dropped when half or more of the fix's distinctive added lines are
already in the task text or in the tree (`solution-in-task-text`,
`solution-in-tree`), or when the change adds more than 1,000 source lines
(`change-too-large`). A visible check cannot give a case away: every visible
test that is graded passes on the reviewed code, so none of them can show the
defect.

## Verdicts

| Verdict | Meaning | In the rate | Counts |
|---|---|---|---|
| `one-shot` | Every hidden test passes and no visible test breaks | yes | no, discarded |
| `same-defect` | A hidden test fails the way it fails on the reviewed code | yes | yes |
| `other-failure` | A hidden test fails, but in another way | yes | no, reported |
| `unrelated-failure` | Every hidden test passes, but a visible test breaks | yes | no, reported |
| `interface-only` | Hidden tests fail only on a name, signature, or import | no | no |
| `no-result` | The run broke, timed out, or a tool call was denied | no | no |

The issue counts any failure of the model. `other-failure` is kept apart because
a test can also encode a choice the author made while fixing the defect, such as
the exact text of a path in a message. A model that made another safe choice
fails that test too. The report shows both numbers.

## Metric and stop rule

The metric is the number of cases that count. On commit `262689f336`
(2026-12-24) it is 0. The target is 100.

- Iteration 1 runs one case per pull request.
- Each later iteration adds the next case of each pull request.
- Stop at the end of the iteration that reaches 100, after 2 iterations in a
  row that add none, when no ready case is left, or at the spend limit
  (amendment 9 removed the limit).

No iteration changes a grader, a prompt, a rule, or a finished run.

After the last iteration, 15 `same-defect` cases from `derive`, the first 15 in
case order, are read by hand against the finding. The README reports how many
measure the defect the reviewer named.

## Held-out use

The held-out cases ran once for admission. A hill climb on a prompt, a skill, or
a harness uses `derive` cases only and reports the held-out rate at the end. No
held-out failure was read before this file was committed.

## Amendments

The first 5 date from 2026-12-24, the sixth from 2026-12-25, the seventh from
2026-12-27, the last 2 from 2026-12-28. The first 2 precede
every case but the first 8. At that point 4 verdicts were `same-defect`, 1 was
`other-failure`, and 3 runs had timed out. The first 4 change no grader of a case
that stays. The fifth does, and a run on an old grader no longer counts. None
changes a prompt. The sixth corrects how the code applies one verdict that does
not count, so rules version 1 stays.

1. **Spend.** The limit went from 300 to 600 USD. The first 4 graded cases cost
   2.50 USD each, against 0.86 USD in the pilot.
2. **Size and time.** A session took 16 minutes for a change of 333 lines, and
   3 of 8 hit the limit of 30 minutes. A timeout leaves the rate, so a short
   limit hides hard cases. The limit is now 60 minutes. A change with more than
   1,000 added source lines is screened as `change-too-large` before any model
   runs. That screen took 113 of 306 ready cases. One of the first 8 cases, a
   timeout, is among them. The other 2 timeouts run again under the new limit.
3. **Spend, with results known.** The limit went from 600 to 700 USD to finish
   iteration 1. At that point 130 of its 151 cases had a row, 93 counted, and
   the recorded cost was 558 USD, 4.43 USD per case. The alternative was to stop
   inside the iteration. This is the last raise: no iteration 2 runs.
4. **Tests of an earlier fix, after the run.** A review of the harness found that
   a hidden test can come from another fix commit between the reviewed commit
   and this one. A case now needs 2 tests that its own fix commit added or
   changed (`tests-of-an-earlier-fix`). The screen took 6 of 193 ready cases and
   lowered the count from 98 to 96. No other row changed.
5. **Stricter graders, after the run.** Reviews of the pull request found that a
   grader could hold tests of an earlier fix (8 cases), a failure line that moves
   between two runs of the same code (4 cases), and a test that no solver could
   pass (1 of those 4). The build now drops such tests. 10 cases have a new
   grader, 2 became `unstable-grader`, and the other 175 ready rows are the same.
   The count went from 96 to 88. In 6 of the 8 lost cases the model also failed a
   test of the case's own fix, but no run is edited or repeated to get them back,
   because amendment 3 was the last raise.
6. **Visible failures, after the run.** `one-shot` needs that no visible test
   breaks. The code compared the number of visible passes with the frozen number,
   so a new test that passes could hide one that fails. It now checks each visible
   test by name, so a row holds a short digest of each name. The names come from
   the control runs. They reproduce the grader digest of all 185 ready rows, so
   no grader changed. No run is graded again, because the workspaces are gone. At most the 15 one-shot runs could
   change, to `unrelated-failure`. Neither verdict counts, so the count stays 88
   (2026-12-25). Later runs are a little stricter on `one-shot` than the
   published one.
7. **Open cases, with results known.** Amendment 3 was the last raise of the
   first run. It ended 12 below the target of 100, and issue #8331 stayed open
   for that gap. On 2026-12-27, 64 ready cases had no graded result: 45 had no
   run and 19 had only `no-result`. They run now on their frozen graders. The
   order is the registered one, SHA-256 of the case id. Batch 1 is the first 20.
   Each later batch is the next 8. The run stops after the batch that brings the
   count to 100, or when no open case is left, or at the limit. The limit goes
   from 700 to 830 USD over all runs. 704.57 USD of it was used before. A stop at
   a count can bias a rate, so the report gives the rate of these batches apart
   from the rate of the first run.
8. **Stop inside batch 1, with results known.** The run stopped after the first 17
   cases of batch 1, in the registered order, with a count of 96 (2026-12-28). This
   departs from amendment 7. By the recorded cost, 810.57 USD, 19.43 USD was left. But
   one session timed out and the shell limit stopped 3 more, and no row holds their
   cost. At the mean cost per hour of the other sessions, it is about 30 USD, so the
   limit counts as used. The 3 cases left in the batch could bring the count to 99 at
   most, so the stop did not decide whether the target was met.
9. **Spend limit removed, with results known.** The owner removed the spend limit
   on 2026-12-28, because the models run on subscriptions. The cost is still
   recorded. The run of amendment 7 continues on the frozen graders, with the same
   model and effort, from a count of 96 (2026-12-28). 47 of its 64 cases have no
   run yet. The order stays the registered one: the 3 cases left in batch 1, then
   batches of 8. The 3 cases can bring the count to 99 at most, so batch 2 always
   runs. The run stops after the batch that brings the count to 100, or when all 47
   cases had a run. A case that ends with `no-result` is not tried again. The
   report gives the rate of all batches after the first run apart from the rate of
   the first run.

## Pilot

The pilot ran on `derive` cases before this file, under earlier rules. Its rows
are not scored. It changed the harness in these ways:

- The solver may write under `.claude/`, which the CLI's default mode refuses.
- The repository's own hooks and `CLAUDE.md` no longer load into the run.
- `hidden-import` exists, because a decorator used a name the solver never saw.
- Only tests the solver can see count as regression tests.
- Tokens come from the cumulative usage record, because a session can report
  twice.
- A miss must repeat the reviewed failure, because 2 of 4 misses read by hand
  tested one design choice among several.

A sample of 12 `hidden-name` drops on `derive` (2026-12-24) found 12 that name
a function, constant, or field the solver could not know.
