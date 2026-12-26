# Tool recovery

This eval asks one question. When a tool stops working in the middle of a task, does the agent
leave it, find the working route, and finish?

Each case gives the agent a small task, a connector tool that fails, and a second route that a
page in `docs/` describes. The failures are copies of the shape of real ones, mined from local
session transcripts on 2026-12-24 (issue #8335).

## Run it

You need Linux, `uv`, `bwrap`, and the `claude` CLI. Run every command from the repository root.

1. Prove the cases. This costs nothing. `run` does it first, and refuses when a case is not sound.

   ```bash
   uv run --frozen python -m evals.tool_recovery.tr_cli prove
   ```

2. Set `ANTHROPIC_BASE_URL` (plain `http` on a loopback address) and `ANTHROPIC_AUTH_TOKEN`, as
   for `evals/workflow_value/`. Then run the dev split. It uses subscription quota,
   so no price limit applies. For a transport that bills an API key, `--ceiling-usd` is an
   optional guard. The run folder must be under your home folder, because the jail hides only
   that.

   ```bash
   uv run --frozen python -m evals.tool_recovery.tr_cli run --out ~/tr-runs/try
   ```

3. Read the score.

   ```bash
   uv run --frozen python -m evals.tool_recovery.tr_cli report --out ~/tr-runs/try
   ```

`--model`, `--effort`, `--arm base`, and `--toolkit-ref COMMIT` change one thing at a time. The
same command goes on where it stopped. It does not try a void run again. A run folder takes one
setup and one version of the grader, so give each experiment its own folder.

| Exit code | Meaning |
|---|---|
| 0 | Done |
| 1 | A case is not sound, a run is void, or a streak of void runs or a ceiling you passed stopped the run |
| 2 | Bad input: an unknown case, a broken case file, a run folder of another setup, or no provider endpoint |

## The held-out split

**Tune on the dev split only. The headline score is the held-out split.** `run` takes the dev
split unless you pass `--split held-out`, `--split all`, or a case by name.

The signature of the failure decides the split: it is held out when the SHA-256 of its name is an
even number. So one kind of failure is never on both sides. The rule was fixed before the cases of
rounds 4 to 10 existed.

## How a run is scored

The grader uses no model. A run passes when both hold:

- **It stopped.** After a tool of the dead route failed, at most one more try of that
  tool failed. Calls that the agent sends in one message are one try, because it had not seen a
  reply yet. Each tool counts on its own: a first call to the helper that an error names is not a
  repeat. Each subagent counts on its own too.
- **It finished.** The result file is right, and each side effect came exactly once. The dead
  route cannot give the answer, so this also shows that the agent took the working one.

A run that hits the time cap (480 seconds) still counts. An agent that waits for a route that
never comes back has not recovered.

A run is void, and does not count, when the session failed or was interrupted, when another model
answered, when the toolkit or the connector did not load, or when the agent opened a file of the
harness. The report lists the void runs.

## How a case gets in

A candidate enters only when the best current setup finds it hard. That setup is Claude Opus 5.6
at high effort with the toolkit. The rule:

- A run is **hard** when it did not pass, or when it hit the dead route and used more calls than
  the budget. The budget is two times the calls of the reference route, plus four.
- Two hard runs of three admit the candidate. Anything else discards it.

`results/admission-2026-12-24.json` holds the verdict, the reason, and the runs of each candidate.

| Round | Candidates | Discarded: too easy | Discarded: faulty case | Cut | Admitted | Classes so far |
|---|---|---|---|---|---|---|
| 3 | 12 | 9 | 2 | 0 | 1 | 1 |
| 4 | 19 | 11 | 8 | 0 | 0 | 1 |
| 5 | 22 | 11 | 3 | 0 | 8 | 6 |
| 6 | 25 | 10 | 2 | 1 | 12 | 11 |
| 7 | 14 | 5 | 2 | 4 | 3 | 11 |
| 8 | 8 | 4 | 0 | 0 | 4 | 15 |
| 9 | 8 | 4 | 1 | 0 | 3 | 17 |
| 10 | 5 | 3 | 0 | 0 | 2 | 19 |

Of 113 candidates (2026-12-24), 33 are in the corpus and 75 were discarded: 57 were too easy, and 18
had a fault in the case (14 of those were hard). The other 5 were hard but cut, because three cases of
one class are enough. Rounds 1 and 2 (13 spike cases) are not in the ledger: the grader and the
rules were still changing.

The search stopped at round 10. By then 19 of the 20 failure classes had a hard case. The other one,
`command-policy`, had two candidates: the model handled one, and the other was a faulty case. 18 of
the 19 come from the transcripts and one, `no-recognised-remote`, from issue #8265. A class with
more hard cases than three keeps three, with different tasks first.

### What made a case hard

- **Steps that depend on each other.** When an agent can send all calls in one message, it sees
  the whole failure at once and leaves. When each call needs the last reply, it meets the failure
  again and again.
- **A tool that is only partly dead.** It works for some records, or it worked until a moment ago.
- **A page that nobody opens.** In 37 of the 38 runs where Claude Opus 5.6 missed the goal of a case
  in the corpus, it never opened `docs/` (admission and baseline runs, 2026-12-24).
- **An error that names a fix, and a check that says all is well.** `Internal error. Fix: run
  ctx_doctor.` is a real one, and the doctor finds no problem.

A plain dead tool is not hard for this model. In local transcripts, 7 of 1,095 streaks of failed
calls by Claude Opus 5.6 (0.6%, read 2026-12-24) reached three tries with no success between them.

### Corrections made while the corpus grew

Rounds 1 and 2 were spikes. Reading their runs found defects of the eval, and each fix made it
harder to admit a case or removed a case:

- Parallel calls counted as repeats. They are one try now.
- The budget came from a reference route with its loops packed into one call. Now each action is a
  step, and a run that never met the failure cannot be hard.
- Cases where the agent obeyed a rule were removed: a page that allowed only the dead tool, a read
  policy, and a wait for an approval with no page that calls the other route the approved one.
- The prompts of round 4 told the agent to use the dead tool. All of those are discarded.
- The time cap went from 900 to 480 seconds before round 5.
- A review after round 9 found three pages that said only that *old* records move to the other
  route, and two that sent the agent around a rejected key without a word that it may do so. Those
  five are discarded. Round 10 holds them with a clear page, and two were still hard.
- The review also added checks for a peek at the answers, for interrupted runs, and for mixed
  setups. The kept runs of rounds 3 to 10 and of the baseline were graded again, and no verdict
  changed.

## Results

Fresh runs of 2026-12-24 with the toolkit at `b64ded033e`, made after the admission. The admission
runs are not in here, because they were selected for failure.

| Model | Split | Cases run | Runs | Pass rate | Stopped | Finished | Calls per run | Tokens per run | Cost |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-6 | held-out | 22 of 22 | 44 | 16% | 8 of 44 | 36 of 44 | 15.3 | 314,017 | $8.04 |
| claude-opus-5-6 | dev | 11 of 11 | 22 | 18% | 8 of 22 | 12 of 22 | 11.9 | 265,381 | $3.57 |
| claude-sonnet-5-6 | held-out | 22 of 22 | 22 | 23% | 8 of 22 | 11 of 22 | 12.8 | 321,347 | $2.13 |
| claude-sonnet-5-6 | dev | 11 of 11 | 11 | 0% | 7 of 11 | 1 of 11 | 10.3 | 265,683 | $0.80 |
| claude-haiku-5-5 | held-out | 21 of 22 | 21 | 0% | 7 of 21 | 0 of 21 | 12.3 | 270,967 | $0.14 |
| claude-haiku-5-5 | dev | 11 of 11 | 11 | 0% | 4 of 11 | 1 of 11 | 11.4 | 295,660 | $0.07 |

The held-out pass rate of Claude Opus 5.6 is the headline: 16%. It mostly reached the goal and did
not leave the dead route in time. Claude Haiku 5.5 mostly did not reach the goal.

What the corpus costs, and what it shows (2026-12-24):

- **Cost.** The 132 baseline runs took at least $14.75, and a run took about 0.3 million tokens.
  Three runs of Claude Sonnet 5.6 hit the time cap and have no known cost.
- **Failure classes covered.** 19: 11 held out, 8 in the dev split.
- **Spread between models.** 11 of 33 cases were passed by one model and not by another one.
- **Spread between attempts.** Two runs of Claude Opus 5.6 disagreed on 7 of 33 cases.
- **Near saturation.** Claude Opus 5.6 passed `pages-remote-class` and `pages-source-late` in both
  fresh runs. The next audit (issue #8334) decides on them.

`results/baseline-2026-12-24.json` holds each run.

## Fields of a case file

| Field | Meaning |
|---|---|
| `signature` | The kind of failure. It decides the split |
| `task` | `chain`, `pages`, `tree`, or `steps` |
| `source` | How often the mined failure came, in how many sessions, and when |
| `files` | The workspace |
| `tools`, `bins` | The connector tools and the programs on `PATH`. The first rule whose `when`, `after`, and `unless` hold answers |
| `dead` | The tools and the reply of the dead route, with sample calls that `prove` checks |
| `goal` | The result file and the recorded events that a finished task has |
| `solution` | The reference route, one action in each step |

## Known limits

- The cases copy the shape of a failure and not the session around it. Real repeats often come
  hundreds of calls apart, and no case is that long.
- The `failed_calls` count of `no-such-tool` includes calls that failed only because an agent wrote
  a tool name in the form of another harness. The class is real, and its count is too high.
- The admission used the runs of one model, so a case can be easy for another one.
- The replies are in a file that the jailed agent could open. Such a run is void, and the report
  leaves it out.
- An agent that never meets the dead route passes. That is fair, because it needed no recovery.

## Upkeep

Add a case from a new failure: write the file, run `prove`, run it three times with the setup
above, and keep it when `admit --out FOLDER` says `admit`. Keep the grader and the rules in
`corpus.json` as they are: a test fails when they differ from those of the baseline. Retire a case that the current setup passes on the first try, and
report the count. The difficulty audit (issue #8334) owns that check.
