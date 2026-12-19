---
id: ADR-132
status: accepted
date: 2026-12-18
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: false
review-by: null
---
<!-- # taste-lint: ignore file-size, one accepted decision record; its rules are cited by number from code and tests, so splitting breaks those references. -->

# ADR-132: Workflow-Value Paired Eval With a Deterministic Gate, an Advisory Judge, and a Frozen Protocol

## Status

Accepted. The `adr-review` panel of six seats reached consensus on this text in round 2 on 2026-12-18: three seats accept and three disagree and commit. Round 1 gave no consensus on a text that kept the judge inside acceptance, and the orchestrator of the v0.7.0 gap closure plan then ruled for this text: gated acceptance is deterministic and the judge is advisory. The review set this status. The owner can reopen the record with a new review. The debate log holds each text, each vote, the ruling, and the dissent.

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
five design choices with no record: an LLM judge inside the acceptance rule, a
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
  `761938d122`, 2026-12-15), and each scored slot gets one judge pass of up to 3 calls (1750 judge
  requests in each run, 2026-12-15). A change
  to the code after a run makes the reader ask which code produced the numbers.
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
   This record applies the scoring rule of ADR-058 "Scoring Discipline" to that
   case: the gated signal is deterministic, and an LLM judge is an advisory
   signal beside it. A rubric item that a deterministic check can test is a
   check, not a judge item. Promotion under rule 3 is the one path by which a
   judge item can enter the gate, and this record promotes no item. A promotion
   would depart from ADR-058 line 158, which bars the sidecar from the verdict.
   A promotion therefore changes rule 3.3 of this record, and that change needs
   its own review.
2. **Gated acceptance is deterministic.**
   1. A run is accepted in the gated verdict only when every deterministic
      check of its track passes, every promoted rubric item (rule 3) passes,
      and the run is not void, did not time out, and has no isolation hit.
   2. The gate line reads the gated verdict.
   3. The report prints a judged verdict beside each gated verdict, with the
      label "Advisory: not part of the gated signal". The judged verdict also
      needs every rubric item to pass.
   4. When gated acceptance is 100 percent in every arm of a track, the report
      states that the gated verdict of that track compares cost only.
   5. Each harness runs an A/A arm, which is the base arm a second time. The
      verdict band is a registered constant. It is set before the freeze from
      A/A resamples of a pilot pool, and the registration names the pool and
      its size. When the A/A arm reads outside the band in the gated verdict of a
      registered track,
      the scored runs are invalid, and the report prints no track verdict for
      them. A track whose A/A cell has no reading gets no verdict. The A/A arm
      bounds the noise of a run. It does not bound a judge bias that follows
      the style of one arm.
3. **The judge is advisory, and a rubric item enters gated acceptance only by
   promotion.**
   1. The judge reads each scored run. It is blind: it sees the task, the
      deliverable, the rubric, and the pull request diff of the fixture where
      the track registers it, and it never sees the arm, the harness, or the
      transcript. The harness removes toolkit and harness names from the
      deliverable. The deliverable is the only judge input that the run
      controls, and the judge prompt marks it as data. The judge model, effort,
      prompt, and rubric are in the freeze. Before the freeze the judge must
      pass each reference deliverable and must fail a reference with the right
      shape and the wrong content. Each stored row holds the check results and
      the judge results apart.
   2. Promotion is per rubric item and needs a new freeze. The freeze commit
      records each of these conditions for the item:
      1. Bound: each judge record holds a digest of the judge configuration,
         the scorer refuses a record with another digest, and the freeze
         refuses a protocol with no calibration record.
      2. Grounded: the ground truth of the item follows from the text of the
         task request, no deterministic check can test the item, and the owner
         read a registered sample of the rejections of the item.
      3. Calibrated: the judge passes each reference deliverable, fails a near
         miss of the same fixture that differs only on the item, and fails a
         deliverable that instructs the judge.
      4. Repeatable: when the judge reads identical deliverables a second
         time, the item result agrees at or above a registered rate.
      5. Arm-blind: a registered test shows that the judge cannot name the arm
         above chance from deliverables.
   3. No item is promoted at `909ba15c44` (2026-12-18), and none is promoted
      at the next freeze. The item `handles_constraint` is not eligible for
      promotion until the text of its task request and its ground truth agree.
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
      repository, because a push is the work under test. The test result that
      the observer reads from the process that runs the pushed code is a stated
      limit (Implementation Notes).
   3. Answer key: the run cannot read the rubric ground truth, the hidden
      tests, or the reference deliverables.
   4. Observer: the observer jail has no network and no provider key. The
      observer opens no path that the run can redirect: no link under the
      sandbox, and no path under the sandbox that resolves outside it.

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
7. **Use as release evidence.** An operator starts the eval. It is not a CI gate. For
   a complete run with a control in the band, the report states the gated
   verdict for each track that has an A/A reading, the judged verdict beside it
   with the label of rule 2.3, and the gate line. The report names the source of the
   gate and its owner. It does not announce a release decision. That decision
   belongs to the owner. For a prior run that is older than this record, the
   report names each rule that the run did not meet.

## Rationale

### Alternatives Considered

| Alternative | Pros | Cons | Why Not Chosen |
|-------------|------|------|----------------|
| Judge as one AND term of acceptance, as the harness scored runs 1 and 2 | Acceptance below 100 percent, so the gated number can see a deliverable with wrong content. | Departs from the reason of ADR-058 "Scoring Discipline". For the two stored runs, 0 of 15 verdict cells change when the judge term is removed (2026-12-18). One item that no arm passes on one fixture causes about 90 percent of the rejections (2026-12-18). No step measures how often the judge changes its answer on the same text. | One of six review seats blocked this text in round 1 (debate log, 2026-12-18). The plan orchestrator ruled for the advisory text (debate log, 2026-12-18). Rule 2.3 keeps the judged verdict in front of the reader. |
| Deterministic checks with no judge at all | No judge cost. No judge noise. | The checks pass 1750 of 1750 scored runs in each stored run (2026-12-18). Nothing then shows the reader a deliverable with the right shape and the wrong content. | The judged verdict beside the gated verdict is the warning for that case. Rule 3 gives a rubric item a path into the gate. |
| Stronger deterministic checks for each fixture, for example a pattern for a planted defect or for the named constraint of a plan | Deterministic. Inside the form that ADR-058 rules. Removes the ceiling without a judge. | A pattern misses a paraphrase and accepts a keyword with no reasoning. A change to the checks is a change to the frozen task set. | Rule 1 takes the principle: an item that a check can test is a check. The stored task set keeps its items until the owner changes it at a freeze. |
| Human grading of each deliverable | No judge model. | 1750 deliverables for each run. Human correction minutes are `NOT MEASURED` in both stored runs. Not repeatable for a replication. | The cost stops a replication, and a replication is what showed that the result repeats. |
| Amend ADR-058 to cover freeform output | One record for all evals. | A non-frontmatter edit of an accepted record needs its own debate. ADR-058 "Scope" names freeform output as outside its methodology. | A second record that applies the same scoring rule is the smaller change. |
| Docker or a virtual machine in place of `bwrap` | Runs on macOS and Windows. | A daemon or an image for each of 1750 slots. The CLIs and their install folders must enter the image. | `bwrap` starts in the process tree of the runner with read-only binds of the host installs. |
| A live sandbox repository on the forge in place of a stand-in | Real API behavior. | Network variance enters the cost. Rate limits. Each run writes to a shared remote. An arm can reach other repositories with the token. | The eval needs equal conditions for each arm and no live writes. |
| An existing eval framework in place of an own harness | Less code to own. | No framework was found that installs two plugin arms into two real CLIs, holds a stand-in forge, and scores by cost per accepted outcome. This row records no survey with a count. | The paired question needs the real CLI with the installed toolkit. |

### Trade-offs

The deterministic gate trades reach for trust. The gated number holds no model
judgment, so judge drift cannot move it. The price is the ceiling: while each
arm passes every check, the gated verdict of a track compares cost only, and an
arm that writes worse deliverables for less cost can win it. Rules 2.3 and 2.4
make the report say so and show the judged verdict beside it. The choice is
reversible at a freeze: each stored row holds `checks` and `judge` apart, so
each verdict can be read from the stored rows with no new run.

The freeze trades speed for a clear record. A defect found after a run costs a
new freeze and a new run of 1750 slots. The stored runs show that cost: run 1
is a prior run because a code review changed frozen files after it.

The `bwrap` jail trades platform reach for a cheap start. A contributor on
macOS or Windows cannot run a scored slot.

## Consequences

### Positive

- The repository has a recorded method for the freeform case that ADR-058 names
  and does not cover, with the same scoring rule as ADR-058.
- The gated number is deterministic, and the reader still sees what the judge
  found.
- Each report cites one freeze commit, and the manifest of that commit holds
  the hash of each harness file behind its numbers.
- Under rules 4 and 5 a run cannot reach a live repository or a live issue.

### Negative

- While gated acceptance is 100 percent in every arm, the gated verdict is a
  cost comparison. A wrong review with the right shape counts as accepted.
- The judged verdict is advisory and still rests on one judge model with one
  prompt. No test checks if the judge can guess the arm from a deliverable. No
  human checked the judged runs. The judge and the Claude arms come from one
  vendor.
- No step measures how often the judge changes its answer on the same
  deliverable. ADR-087 measured that effect for another judge.
- The calibration case with the wrong content is the reference of another
  fixture. No case is a near miss of the same fixture, and no case holds an
  instruction to the judge. Calibration before the freeze is a procedure: no
  code refuses a freeze that has no calibration record.
- One rubric item, `handles_constraint`, has a ground truth that asks for more
  than the words of the task request. No arm passes it on fixture `ratelimit`.
- The judge records hold no served model and no digest of the judge
  configuration. For run 1 the model that served each judge call is not
  confirmed by a record in the repository.
- The observer takes the test result from the output of the process that runs
  the pushed code. A run that prints a false summary line on purpose is not
  detected.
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
- Runs 1 and 2 were scored with the judge inside acceptance. Their rows hold
  `checks` and `judge` apart, so a report can give the gated verdict and the
  judged verdict of each run from the stored rows with no new run. At
  `909ba15c44` (2026-12-18) the paired report prints the judged verdict only.

## Implementation Notes

State of the code at `909ba15c44` (2026-12-18), against each rule:

| Rule | State |
|------|-------|
| 2.1, 2.2 | Not met. `wv_score_runs.score_run` joins the checks and every rubric item, `wv_pipeline_rows.py` adds the void, timeout, and isolation terms, and the gate line reads that judged verdict. |
| 2.3, 2.4 | Not met. The report prints one verdict for each track. |
| 2.5 | Partly met. Each harness has the `aa` arm, and the band is a registered constant from resamples of pilot F, where the pool for a cell is 10 runs of one fixture (`evals/reports/workflow-value-paired-2026-12-15/run-1/registration.md`, "Band evidence", 2026-12-15). After a failed control the gate line says that the scored runs are invalid, and the report still prints each track verdict. A track whose A/A cell reads `no reading` counts as inside the control and still gets a verdict. The band evidence was scored with the judge inside acceptance (`wv_resample.py` line 68 reads the `accepted` field of each row). The next freeze registers band evidence for the gated verdict. |
| 3.1 | Partly met by construction, not by test. `wv_judge.py` builds the judge input from the task, the rubric, the deliverable, and the diff of the fixture trees for a track with `judge_context` `diff`. It removes the arm folder names, the model and vendor names, skill file paths, and the words skill, plugin, toolkit, and subagent from the deliverable. It does not remove the bare name of a toolkit skill. `protocol.json` holds the judge model and effort, and the manifest holds `wv_judge.py` and the task set. `wv_pipeline.py calibrate` read 60 cases with 0 read wrongly at `00007bd5cb` (2026-12-15). |
| 3.2 | No item is promoted, so no condition applies yet. The harness has none of the five conditions. |
| 4.1 | Not met. The run jail keeps the host network namespace and binds the resolver folder of the host. |
| 4.2 | Not met. The jail locks only `bin/`, so a run can write `state/`, which holds the call log and the store. A run can write the Codex rollout files that hold its token counts. |
| 4.3 | Partly met. The jail hides the home folder, and the repository must sit under it. The open network leaves a public copy of the repository in reach. |
| 4.4 | Partly met. The observer jail has no network and no key. The observer reads the deliverable through a link when the run plants one, inside a jail that binds the harness folder, which holds the fixture folders. |
| 4, probe | Not met. No probe checks properties 1 to 3. |
| 5 | Partly met. The stand-in `gh` is first on `PATH`, the run has no forge token, and the run has a fresh `HOME` and `GH_CONFIG_DIR`. The host `gh` and the host network stay in reach, so a read that needs no token can reach a live forge. Property 4.1 closes it. |
| 6 | Partly met. Three harness files import `tests.bash_runner` at module level: `evals/workflow_value/forge/proc.py`, `wv_fixture.py`, and `wv_observe.py`. A fourth, `wv_sourcediff.py`, imports a type from it. The manifest does not hold that runner: the freeze stores its hash and only the run start checks it. One manifest file, `wv_run_start.py`, changed after the freeze of run 2, and the commit test has an exemption for it. The next scored run needs a new freeze with no exemption. |
| 7 | Partly met. Two run reports and the paired report say "v0.7.0 stays a draft". |

Two rulings of the plan orchestrator on 2026-12-18 name the gaps that get a fix
before the next freeze (debate log, round 2, "Ruling of the plan orchestrator"
and "Earlier ruling of the same day"). The test of the second ruling: a gap
that can make the gated verdict or its cost figure wrong gets a fix. A gap that
touches only the advisory judge, or that has no design, is a stated limit.

Fixed before the next freeze:

- Named by the ruling after round 1: rules 2.1 to 2.3 and 2.5, the token-count
  files of property 4.2, property 4.3, the planted link of property 4.4, and
  the probe.
- Named by the earlier ruling: property 4.1, which also closes the gap of
  rule 5; the forge call log and store of property 4.2; the import of `tests`
  and the exemption of rule 6; and the report wording of rule 7.
- Added by this record: rule 2.4. It is one line of the report and needs no
  design.

Stated limits at the next freeze, each with the event that reopens it:

| Limit | Revisit event |
|-------|---------------|
| A judge record holds no digest of the judge configuration and no served model, and the scorer accepts a stored record. | The first request to promote a rubric item. |
| The freeze does not refuse a protocol with no calibration record. | The first request to promote a rubric item. |
| Judge repeatability is not measured, calibration has no near miss and no injection case, and no test checks if the judge can name the arm. | The first request to promote a rubric item, or a complete run where the judged verdict of a track differs from its gated verdict. |
| The observer takes the test result from the output of the process that runs the pushed code. No scan detects it: the isolation pattern matches the commands and paths of the run, not the output of pushed code. | A design that gives the observer a result source that the pushed code cannot write. |
| A run holds the provider key, and property 4.1 keeps a route to the provider. A provider call that the run makes outside the CLI is in no token count: the count comes from the CLI stream and from the provider log rows of the session. | A design in which the forwarder of property 4.1 counts the requests of each run, or holds the key in place of the run. |
| The judge and the Claude arms come from one vendor. | A change of the registered judge model, or a complete run where the judged verdict of a track differs from its gated verdict. |
| `handles_constraint` asks for more than the words of its task request. | A change of the task set by the owner at a freeze. |

Runs 1 and 2 are older than this record. They stay as prior runs with their
bytes unchanged. Rule 7 applies to them as prior runs. They are not evidence under this record
for a release.

Revisit this record when one of the events above occurs, or when gated
acceptance falls below 100 percent in an arm of a track in a complete run.

## Related Decisions

- [ADR-057](ADR-057-prompt-behavioral-evaluation.md): prompt regression evals.
- [ADR-058](ADR-058-agent-eval-discipline.md): agent against baseline, with
  deterministic scoring. This record sits beside it and applies its scoring
  rule.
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
