---
id: ADR-132
status: proposed
date: 2026-12-18
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: false
review-by: 2027-03-18
---

# ADR-132: Workflow-Value Paired Eval With a Blind Judge Under a Frozen Protocol

## Status

Proposed. The owner decides this record by 2027-03-18. Round 1 of the review reached no consensus on rule 2. One of six seats blocks the text below, which keeps the judge as an AND term. All six seats commit to a text that keeps the judge outside the gated verdict until a rubric item passes more conditions. The debate log holds each text and each vote, and the owner decides between them. The harness and two scored runs exist, and the Implementation Notes list each rule that the code does not meet yet.

## Context

The repository ships a toolkit of skills, agents, and rules. No record measures
one question: on daily work that is not a bug fix, does the installed toolkit
give an accepted result for less cost than the bare harness?

Other records touch evals, and none covers this question. The closest five:

- ADR-057 compares one prompt at two commits.
- ADR-058 compares one agent prompt with a naive baseline. Its "Scope" section
  limits it to agents with deterministic-scorable output and says: "Agents with
  freeform output (open-ended advice, narrative summaries, multi-step plans)
  require a different methodology not covered by this ADR."
- ADR-075 compares an agent with a skill for the same content.
- ADR-087 sets held-out validation for a claim of iterated improvement. It
  measured a different LLM judge on identical text two times: 13 of 24 tasks
  moved (ADR-087 lines 622 to 632, read 2026-12-18).
- ADR-127 makes evals the gate for a rewrite of a skill.

The work that this eval scores is freeform. A run reviews a pull request,
answers review comments, brings a red pull request to merge-ready, writes a
feature plan, or triages comments. The deliverable is a Markdown file.

`evals/workflow_value/` holds a harness for this question, and two scored runs
exist under `evals/reports/workflow-value-paired-2026-12-15/`. The harness made
five design choices with no record. A review of pull request #8146 on 2026-12-18
found that gap. The choices are: an LLM judge inside the acceptance rule, a
bubblewrap jail that needs Linux, a stand-in forge, a freeze of the protocol and
the code, and the use of the result as evidence for a release.

Forces:

- **The deterministic checks reach a ceiling.** In each stored run, 1750 of
  1750 scored runs pass every deterministic check (rows of `run-1/runs.jsonl`
  and `run-2/runs.jsonl`, read on 2026-12-18). Three tracks have checks of the
  outcome: hidden tests and green checks at the pushed head for
  `respond-review-comments` and `babysit-pr`, and accepted classes for
  `triage-pr-comments`. Two tracks have checks of the shape only: `review-pr`
  checks the verdict line, and `plan-feature` checks length and file names.
- **The judge decides each run that is not accepted, and one rubric item
  decides most of them.** The judge alone rejects 127 runs in run 1 and 116 runs
  in run 2 (same rows, 2026-12-18). The item `handles_constraint` of
  `plan-feature` causes 114 of the 127 and 106 of the 116 (same rows,
  2026-12-18). On fixture `ratelimit` no arm passes that item: 70 of 70 runs
  fail it in each run, the A/A arm included (same rows, 2026-12-18). The
  rejections per arm are flat. Removal of the judge term changes 0 of 15
  verdict cells and 0 of 10 control cells in each run (a measurement of the
  review on the stored rows, 2026-12-18; no report table holds it).
- **A judge is a second probabilistic system.** ADR-058, "Scoring Discipline",
  rejects an LLM judge as the gated signal for that reason: judge drift and
  agent drift look the same.
- **Both CLIs run with permission prompts off.** A run executes model-chosen
  commands, and the observer executes code that the run pushed.
- **A run costs money.** One run of the protocol is 1750 slots (freeze commit
  `761938d122`, 2026-12-15), and each scored slot gets one judge call. A change to the code after a
  run makes the reader ask which code produced the numbers.
- **The owner uses the result to decide a release.**

## Decision

Adopt the workflow-value paired eval as the method for the question above. The
seven rules below bind `evals/workflow_value/` and each later eval that scores
freeform workflow deliverables of paired arms. Rules 1, 2, 3, 6, and 7 are the
method. Rules 4 and 5 are the runtime contract that the method depends on.

1. **Scope and relation to ADR-058.** This record sits beside ADR-058 and does
   not amend it. ADR-058 stays the rule for an agent with deterministic-scorable
   output. This record covers the case that the ADR-058 "Scope" section leaves
   open: freeform deliverables, compared between installed arms on a real CLI.
   ADR-058 "Scoring Discipline" rejects a judge as the gated signal because
   judge drift and agent drift look the same. This record departs from that
   reason for freeform deliverables only, and rule 3 bounds the departure. A
   rubric item that a deterministic check can test is a check, not a judge item.
2. **Acceptance is a conjunction.** A run is accepted only when every
   deterministic check of its track passes, the blind judge passes every rubric
   item, and the run is not void, did not time out, and has no isolation hit.
   The judge is one AND term. It cannot accept a run that a check fails.
3. **The judge term has five conditions.** A harness that lacks one of them
   must not put a judge inside acceptance. A run under a freeze that lacks one
   of them is not evidence under this record.
   1. Blind: the judge sees the task, the deliverable, the rubric, and the pull
      request diff of the fixture where the track registers it. It never sees
      the arm, the harness, or the transcript. The harness removes toolkit and
      harness names from the deliverable. The deliverable is the only judge
      input that the run controls, and the judge prompt marks it as data.
   2. Frozen: the judge model, effort, prompt, and rubric are in the freeze.
      Each judge record holds a digest of that configuration, and the scorer
      refuses a record with another digest.
   3. Calibrated before the freeze: the judge must pass each reference
      deliverable and must fail a reference with the right shape and the wrong
      content. The freeze refuses a protocol with no calibration record.
   4. Controlled: each harness runs an A/A arm, which is the base arm a second
      time. The verdict band is a registered constant. It is set before the
      freeze from A/A resamples of a pilot pool, and the registration names the
      pool and its size. When the A/A arm reads outside the band on a
      registered track, the scored runs are invalid, and the report prints no
      track verdict for them. A track whose A/A cell has no reading gets no
      verdict. The A/A arm bounds the noise of a run. It does not bound a judge
      bias that follows the style of one arm.
   5. Shown apart: the report gives each track verdict a second time with the
      judge term removed. A reader then sees each verdict that the judge
      decides. When acceptance without the judge is 100 percent in every arm of
      a track, the report says that the second verdict compares cost only.
4. **Runtime.** Each run and each observer step starts inside a bubblewrap
   (`bwrap`) jail. The harness supports Linux only, and a run without `bwrap`
   does not start. The jail has four properties:
   1. Egress: the run jail has its own network namespace. Its only route out is
      one forwarder that the harness owns, to the registered provider endpoint.
      The jail holds no resolver. A connect or a datagram to another host, to
      a loopback port of the host, or to an abstract socket of the host fails.
   2. Scored records: the run cannot write a record that the observer or the
      scorer reads, or the harness checks that record against a source that
      the run cannot write. This covers the call log of the forge, its store,
      and the files that hold the token counts. The run does write the bare
      repository, because a push is the work under test.
   3. Answer key: the run cannot read the rubric ground truth, the hidden
      tests, or the reference deliverables.
   4. Observer: the observer jail has no network and no provider key. The
      observer takes a test result only from a source that the pushed code
      cannot write. The observer opens no path that the run can redirect: no
      link, and no file outside the sandbox.

   A probe checks properties 1 to 3 before the first scored run of each
   freeze, and a failed probe stops the start. A test covers property 4.
5. **Stand-in forge.** No arm touches a live forge. A stand-in `gh` answers from
   local state, computes check runs from the pushed head, and records each call
   that it cannot answer. The report counts those calls per arm.
6. **Freeze.** One commit freezes the task set, the rubric, the judge prompt and
   model, the stopping rule, the band, the model ids, the arm commit, and the
   hash of each harness file that a scored run depends on. That commit lands
   before the first scored run. A frozen item does not change after its freeze.
   A change needs a new freeze and a new run. An earlier run stays in the report
   set as a prior run under its own freeze, with its bytes unchanged. While the
   protocol status is `frozen`, a test fails at each commit where a frozen file
   differs from the manifest, with no exemption for a named file. The status
   `draft` is the state between two freezes, and no scored run starts in it.
   Harness code imports no module of the `tests` package, so the manifest
   covers the code of every process start. A script outside the harness that a
   run depends on has its hash in the freeze, and the run start checks it.
7. **Use as release evidence.** The eval runs offline. It is not a CI gate. For
   a complete run with a control in the band, the report states the registered
   verdict for each track and the gate line. The report names the source of the
   gate and its owner. It does not announce a release decision. That decision
   belongs to the owner.

## Rationale

### Alternatives Considered

| Alternative | Pros | Cons | Why Not Chosen |
|-------------|------|------|----------------|
| Deterministic checks only, as ADR-058 rules for its scope | No judge noise. No judge cost. Matches the words "deterministic acceptance" in epic #5456. | The checks pass 1750 of 1750 scored runs in each stored run (2026-12-18), so acceptance is 100 percent in every arm and the verdict is a cost comparison only. A run that writes a wrong review still counts as accepted. | The question asks for an accepted result. A measure that accepts every run does not test acceptance. |
| Judge as an advisory sidecar, as ADR-058 "Scoring Discipline" allows, with promotion of a rubric item into acceptance after it passes conditions | Follows ADR-058 with no new rule. For the two stored runs, 0 of 15 verdict cells change when the judge term is removed (2026-12-18). The stored rows hold `checks` and `judge` apart, so each verdict can be read from them with no new run. | Same weakness as the row above for the gated number until an item is promoted: acceptance is 100 percent in every arm, and an arm that cuts cost by writing worse deliverables wins. | Four of six review seats chose this row in round 1 of the review, and the tie-break seat then ruled for it (debate log, 2026-12-18). The request for this record names the judge as an AND term, so the owner decides between the two. Rule 3.5 gives the reader both verdicts in each case. |
| Stronger deterministic checks for each fixture, for example a pattern for a planted defect or for the named constraint of a plan | Deterministic. Inside the form that ADR-058 rules. Removes the ceiling without a judge. | A pattern misses a paraphrase and accepts a keyword with no reasoning. A change to the checks is a change to the frozen task set. | Rule 1 takes the principle: an item that a check can test is a check. The stored task set keeps its items until the owner changes it at a freeze. |
| An existing eval framework in place of an own harness | Less code to own. | No framework was found that installs two plugin arms into two real CLIs, holds a stand-in forge, and scores by cost per accepted outcome. This row records no survey with a count. | The paired question needs the real CLI with the installed toolkit. |
| Human grading of each deliverable | No judge model. | 1750 deliverables for each run. Human correction minutes are `NOT MEASURED` in both stored runs. Not repeatable for a replication. | The cost stops a replication, and a replication is what showed that the result repeats. |
| Amend ADR-058 to allow a judge gate | One record for all evals. | Weakens a rule that is correct for its scope. A non-frontmatter edit of an accepted record needs its own debate. | ADR-058 already names freeform output as out of scope. A second record is the smaller change. |
| Docker or a virtual machine in place of `bwrap` | Runs on macOS and Windows. | A daemon or an image for each of 1750 slots. The CLIs and their install folders must enter the image. | `bwrap` starts in the process tree of the runner with read-only binds of the host installs. |
| A live sandbox repository on the forge in place of a stand-in | Real API behavior. | Network variance enters the cost. Rate limits. Each run writes to a shared remote. An arm can reach other repositories with the token. | The eval needs equal conditions for each arm and no live writes. |

### Trade-offs

The judge term trades determinism for a measure that can tell a wrong
deliverable from a right one. The five conditions bound that trade. They do not
remove it: one judge model with one prompt still decides each rubric item. In
the two stored runs the trade bought no verdict: no cell changes without the
judge term (2026-12-18). The choice in rule 2 is reversible at a freeze: each
stored row holds `checks` and `judge` apart, so each verdict can be read from
the stored rows with no new run.

The freeze trades speed for a clear record. A defect found after a run costs a
new freeze and a new run of 1750 slots. The stored runs show that cost: run 1
is a prior run because a code review changed frozen files after it.

The `bwrap` jail trades platform reach for a cheap start. A contributor on
macOS or Windows cannot run a scored slot.

## Consequences

### Positive

- The repository has a recorded method for the freeform case that ADR-058 names
  and does not cover.
- Under rule 3.5 a reader sees how much each verdict depends on the judge.
- Each report cites one freeze commit, and the manifest of that commit holds
  the hash of each harness file behind its numbers.
- Under rules 4 and 5 a run cannot reach a live repository or a live issue.

### Negative

- The gated number contains a model judgment. No test checks if the judge can
  guess the arm from a deliverable. No human checked the judged runs. The judge
  and the Claude arms come from one vendor.
- No step measures how often the judge changes its answer on the same
  deliverable. ADR-087 measured that effect for another judge.
- The calibration case with the wrong content is the reference of another
  fixture. No case is a near miss of the same fixture, and no case holds an
  instruction to the judge.
- One rubric item, `handles_constraint`, has a ground truth that asks for more
  than the words of the task request. No arm passes it on fixture `ratelimit`.
- The judge records hold no served model. For run 1 the model that served each
  judge call is not confirmed by a record in the repository.
- The harness runs on Linux with `bwrap` only.
- A fix to a frozen file after a run costs a full new run.
- The stand-in `gh` covers the call shapes that the shipped scripts use. A new
  call shape is an unsupported call until the stand-in learns it.
- The fixtures are small Python packages. The result does not predict a large
  repository.

### Neutral

- ADR-058 is unchanged. `tests/AGENTS.md` describes `evals/` as "ADR-058
  agent-vs-baseline", which is no longer the whole content of that folder.
- The two harnesses are not compared with each other.

## Implementation Notes

State of the code at `909ba15c44` (2026-12-18), against each rule:

| Rule | State |
|------|-------|
| 2 | Met. `wv_score_runs.score_run` joins the checks and the rubric items, and `wv_pipeline_rows.py` adds the void, timeout, and isolation terms. |
| 3.1 | Met by construction, not by test. `wv_judge.py` builds the judge input from the task, the rubric, the deliverable, and the diff of the fixture trees for a track with `judge_context` `diff`. It removes the arm folder names, the model and vendor names, skill file paths, and the words skill, plugin, toolkit, and subagent from the deliverable. It does not remove the bare name of a toolkit skill. |
| 3.2 | Partly met. `protocol.json` holds the judge model and effort, and the manifest holds `wv_judge.py` and the task set. A judge record holds no digest, and `wv_pipeline.py judge` reuses a stored record with no fault. |
| 3.3 | Partly met. `wv_pipeline.py calibrate` read 60 cases with 0 read wrongly at `00007bd5cb` (2026-12-15). `wv_freeze.py write` reads no calibration record, so the freeze does not refuse a protocol without one. |
| 3.4 | Partly met. Each harness has the `aa` arm, and the band is a registered constant from resamples of pilot F, where the pool for a cell is 10 runs of one fixture (`run-1/registration.md`, "Band evidence", 2026-12-15). After a failed control the gate line says that the scored runs are invalid, and the report still prints each track verdict. A track whose A/A cell reads `no reading` counts as inside the control and still gets a verdict. |
| 3.5 | Not met. No report table gives the verdict without the judge term. |
| 4.1 | Not met. The run jail keeps the host network namespace. |
| 4.2 | Not met. The jail locks only `bin/`, so a run can write `state/`, which holds the call log and the store. A run can write the Codex rollout files that hold its token counts. |
| 4.3 | Partly met. The jail hides the home folder, and the repository must sit under it. The open network leaves a public copy of the repository in reach. |
| 4.4 | Partly met. The observer jail has no network and no key. The observer reads the test result from the output of the process that runs the pushed code. It reads the deliverable through a link when the run plants one, inside a jail that binds the fixture folder. |
| 4, probe | Not met. No probe checks properties 1 to 3. |
| 5 | Partly met. The stand-in `gh` is first on `PATH`, the run has no forge token, and the run has a fresh `HOME` and `GH_CONFIG_DIR`. The host `gh` and the host network stay in reach, so a read that needs no token can reach a live forge. Property 4.1 closes it. |
| 6 | Partly met. Three harness files import `tests.bash_runner` at module level: `forge/proc.py`, `wv_fixture.py`, and `wv_observe.py`. A fourth, `wv_sourcediff.py`, imports a type from it. The manifest does not hold that runner: the freeze stores its hash and only the run start checks it. One manifest file, `wv_run_start.py`, changed after the freeze of run 2, and the commit test has an exemption for it. The next scored run needs a new freeze with no exemption. |
| 7 | Partly met. Two run reports and the paired report say "v0.7.0 stays a draft". |

Each gap gets its fix before the next freeze. Runs 1 and 2 are older than this
record. They stay as prior runs, and the paired report names each rule that
they did not meet. They are not evidence under this record.

Revisit this record when one of these events occurs: the verdict without the
judge term equals the verdict with it in two more complete runs; a test shows
that the judge names the arm above chance; or the owner changes the task set.

## Related Decisions

- [ADR-057](ADR-057-prompt-behavioral-evaluation.md): prompt regression evals.
- [ADR-058](ADR-058-agent-eval-discipline.md): agent against baseline, with
  deterministic scoring. This record sits beside it.
- [ADR-069](ADR-069-context-corpus-is-the-product.md): its revisit condition
  names a different eval, the Program 1 milestone.
- [ADR-075](ADR-075-form-factor-eval-methodology.md): agent against skill.
- [ADR-087](ADR-087-held-out-validated-improvement.md): held-out validation, and a measurement of judge noise.
- [ADR-127](ADR-127-workflow-skills-are-script-drivers.md): evals as the gate for a rewrite of a skill.

## References

- `evals/workflow_value/README.md`: the harness, its scoring, and its limits.
- `evals/reports/workflow-value-paired-2026-12-15/report.md`: the paired report
  of runs 1 and 2.
- Pull request #8146: the harness and the two runs.
- Epic #5456: the v0.7.0 subtraction epic that asks for accepted-task outcomes.
