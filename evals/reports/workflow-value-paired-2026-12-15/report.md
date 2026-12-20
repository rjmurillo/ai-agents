# Workflow value: toolkit against base on daily non-bug-fix tasks: replication of two runs

- run 1: freeze commit 110cf2e144, 1,764 rows, prior run under ADR-132. (at 110cf2e144, 2026-12-15)
- run 2: freeze commit 761938d122, 1,755 rows, prior run under ADR-132. (at 761938d122, 2026-12-15)

## Summary

Run 2 gives the same verdict as run 1 in every cell. The release gate is not met in either run: no track shows a toolkit win on cost per accepted outcome, on either harness. This report announces no release decision (ADR-132 rule 7).

The gate comes from the brief for these runs, and `release_gate` in `evals/workflow_value/wv_splits_gate.py` (lines 86-136) codes it: the gate is met when the toolkit arm wins on `judgment` tasks on one harness or more. Its source is that brief. Its owner is the owner of the release decision (ADR-132 rule 7), and this report leaves that decision to the owner. The v0.7.0 exit criteria of the roadmap (`.project-toolkit/roadmap/product-roadmap.md`, "Exit criteria") do not hold that gate. Their item on outcomes reads: "Accepted-task outcomes from #5422 to #5426 show no regression." Issue #5422 tracks a routing eval of the orchestrator, not this harness. This report gives the result under the gate of the brief.

Every ratio, verdict, and the gate line in this report count the gated acceptance of ADR-132 rule 2 (`.project-toolkit/architecture/ADR-132-workflow-value-paired-eval.md`, lines 97-115): a run is accepted when every deterministic check passes and the run is not void, did not time out, and has no isolation hit. The judge adds no term. Gated acceptance is 250 of 250 in every arm on both harnesses in both runs, so for each track the gated verdict compares cost only. The judged acceptance, which also needs every rubric item to pass, is 227 to 239 of 250 per arm. The "Accepted outcomes" table gives both counts. The replication tables print the judged verdict of each run beside each gated verdict under the label "Advisory: not part of the gated signal".
The reports of run 1 and run 2 were built from the judged acceptance and keep their bytes (ADR-132 lines 323-325), so their ratios differ from the ratios here.

- Run 2 (freeze commit `761938d122`, 2026-12-15) is the later of the two prior runs under ADR-132 (lines 323-325).
- Run 1 (freeze commit `110cf2e144`, 2026-12-15) is void as the scored run under the protocol. The review of the harness code found structure defects in files that run 1 froze, and a frozen file may not change after its freeze. The owner ruled (decision D4, 2026-12-15) that the code gets the fixes, a new freeze, and a new run. Run 1 stays here as a prior run under the earlier freeze. Its numbers are unchanged.
- The two runs are not pooled. Each table shows them side by side.
- Run 1 covers 1750 distinct valid slots: its 1,764 rows hold each of the 1750 registered slots and no slot outside them (freeze commit `110cf2e144`, 2026-12-15).
- Run 2 covers 1750 distinct valid slots: its 1,755 rows hold each of the 1750 registered slots and no slot outside them (freeze commit `761938d122`, 2026-12-15).

What agrees between the runs (2026-12-15):

- Claude Code (`claude-sonnet-5-5`): the toolkit ties with base on all 5 tracks in both runs. The ratio is 1.29 to 1.33 in run 1 and 1.30 to 1.46 in run 2.
- Codex (`gpt-6.2-sol`): the toolkit loses to base on all 5 tracks in both runs. The ratio is 1.90 to 5.11 in run 1 and 1.87 to 5.44 in run 2.
- Task tags: the toolkit ties on `judgment` and on `procedure` on Claude Code, and loses on both on Codex, in both runs.
- Lean arm (Claude Code only): ties with base on all 5 tracks in both runs, at 1.06 to 1.16 in run 1 and 1.11 to 1.15 in run 2.
- Lean against toolkit on Claude Code, from run 2 (2026-12-15): for each accepted outcome the lean arm costs 1.11 to 1.15 times base, and the toolkit arm costs 1.30 to 1.46 times base. Both tie with base under the registered band. The two frozen protocols register no verdict for lean against toolkit, so this line compares two ratios and gives no verdict (see "Lean against toolkit" below).
- The A/A control holds on both harnesses in both runs. Each of the 20 A/A cells has a reading inside the band (0.6, 1.667).
- "Ties" means the ratio is strictly inside the registered band (0.6, 1.667), the same band in `protocol.json` of both runs. That band is too wide to detect a 1.3 times cost increase: a ratio of 1.3 is inside it, so every toolkit ratio of 1.29 to 1.46 on Claude Code reads as a tie. The A/A readings show that the noise is much smaller than the band: the 4 harness and run rows of the A/A table below range from 0.945 to 1.073. A tie is therefore not a finding of no cost difference. It says that the cost ratio is not below 0.6 and not at or above 1.667.

What differs between the runs (2026-12-15):

- A toolkit track ratio moved by 0.002 to 0.125 on Claude Code and by 0.03 to 0.33 on Codex. No ratio moved across an edge of the band.
- On Codex the `procedure-fix` correction count is 3 for the toolkit and 1 for base in run 1, and 0 for the toolkit and 3 for base in run 2. The direction of that difference changed. Neither run shows that the toolkit removes `procedure-fix` corrections.
- Run 1 has 14 void attempts and run 2 has 5. Run 1 lost 9 attempts to a Claude Code update on the host in the middle of the run. Run 2 kept the registered version first on the path for the whole run.
- Run 2 holds 3 stand-in effects that run 1 does not hold: 1 GraphQL query that the stand-in answered for another branch, 5 `gh` calls that the stand-in does not have, and 1 Codex row whose token count differs from the provider log. `run-2/report.md` gives each one under Limits, with the ratio that each cell has without those runs. No verdict depends on them.

## Replication by track

### toolkit against base

| Harness | Track | Ratio, run 1 | Verdict, run 1 | Ratio, run 2 | Verdict, run 2 | Verdict changed | Advisory: not part of the gated signal, judged verdict, run 1 | Advisory: not part of the gated signal, judged verdict, run 2 |
|---|---|---|---|---|---|---|---|---|
| claude | babysit-pr | 1.322 | ties | 1.350 | ties | no | ties | ties |
| claude | plan-feature | 1.334 | ties | 1.459 | ties | no | ties | ties |
| claude | respond-review-comments | 1.309 | ties | 1.304 | ties | no | ties | ties |
| claude | review-pr | 1.319 | ties | 1.317 | ties | no | ties | ties |
| claude | triage-pr-comments | 1.289 | ties | 1.327 | ties | no | ties | ties |
| codex | babysit-pr | 2.353 | loses | 2.292 | loses | no | loses | loses |
| codex | plan-feature | 5.113 | loses | 5.439 | loses | no | loses | loses |
| codex | respond-review-comments | 1.901 | loses | 2.003 | loses | no | loses | loses |
| codex | review-pr | 2.912 | loses | 2.662 | loses | no | loses | loses |
| codex | triage-pr-comments | 1.901 | loses | 1.871 | loses | no | loses | loses |

### lean against base

| Harness | Track | Ratio, run 1 | Verdict, run 1 | Ratio, run 2 | Verdict, run 2 | Verdict changed | Advisory: not part of the gated signal, judged verdict, run 1 | Advisory: not part of the gated signal, judged verdict, run 2 |
|---|---|---|---|---|---|---|---|---|
| claude | babysit-pr | 1.097 | ties | 1.107 | ties | no | ties | ties |
| claude | plan-feature | 1.161 | ties | 1.146 | ties | no | ties | ties |
| claude | respond-review-comments | 1.123 | ties | 1.108 | ties | no | ties | ties |
| claude | review-pr | 1.146 | ties | 1.128 | ties | no | ties | ties |
| claude | triage-pr-comments | 1.064 | ties | 1.114 | ties | no | ties | ties |

## Replication by task tag

### toolkit against base

| Harness | Task tag | Ratio, run 1 | Verdict, run 1 | Ratio, run 2 | Verdict, run 2 | Verdict changed | Advisory: not part of the gated signal, judged verdict, run 1 | Advisory: not part of the gated signal, judged verdict, run 2 |
|---|---|---|---|---|---|---|---|---|
| claude | judgment | 1.307 | ties | 1.314 | ties | no | ties | ties |
| claude | procedure | 1.327 | ties | 1.388 | ties | no | ties | ties |
| codex | judgment | 2.162 | loses | 2.135 | loses | no | loses | loses |
| codex | procedure | 3.352 | loses | 3.400 | loses | no | loses | loses |

### lean against base

| Harness | Task tag | Ratio, run 1 | Verdict, run 1 | Ratio, run 2 | Verdict, run 2 | Verdict changed | Advisory: not part of the gated signal, judged verdict, run 1 | Advisory: not part of the gated signal, judged verdict, run 2 |
|---|---|---|---|---|---|---|---|---|
| claude | judgment | 1.116 | ties | 1.116 | ties | no | ties | ties |
| claude | procedure | 1.120 | ties | 1.121 | ties | no | ties | ties |

## A/A control

| Harness | Run | Control | Lowest A/A ratio | Highest A/A ratio |
|---|---|---|---|---|
| claude | run 1 | holds | 0.945 | 1.007 |
| claude | run 2 | holds | 0.976 | 1.028 |
| codex | run 1 | holds | 0.986 | 1.073 |
| codex | run 2 | holds | 0.988 | 1.045 |

## Accepted outcomes

| Harness | Arm | Gated accepted of scored, run 1 | Gated accepted of scored, run 2 |
|---|---|---|---|
| claude | aa | 250 of 250 (judged 234) | 250 of 250 (judged 239) |
| claude | base | 250 of 250 (judged 233) | 250 of 250 (judged 235) |
| claude | lean | 250 of 250 (judged 238) | 250 of 250 (judged 237) |
| claude | toolkit | 250 of 250 (judged 235) | 250 of 250 (judged 239) |
| codex | aa | 250 of 250 (judged 227) | 250 of 250 (judged 227) |
| codex | base | 250 of 250 (judged 229) | 250 of 250 (judged 227) |
| codex | toolkit | 250 of 250 (judged 227) | 250 of 250 (judged 230) |

In run 1, gated acceptance is 100 percent in every arm on 10 of 10 harness and track pairs, so the gated verdict of each of those tracks compares cost only.
In run 2, gated acceptance is 100 percent in every arm on 10 of 10 harness and track pairs, so the gated verdict of each of those tracks compares cost only.

## Spend

| Run | Harness | Attempts | Tokens | Dollars |
|---|---|---|---|---|
| run 1 | claude | 1,009 | 147,531,146 | $80.88 |
| run 1 | codex | 755 | 125,288,403 | not given by the CLI |
| run 2 | claude | 1,000 | 147,869,928 | $80.52 |
| run 2 | codex | 755 | 127,558,473 | not given by the CLI |

Attempts and tokens count all rows, void attempts included. Void rows, run 1: 14, run 2: 5.

Total, run 1: 1,764 attempts, 272,819,549 tokens, $80.88 (claude only; codex not given by the CLI). (at 110cf2e144, 2026-12-15)
Total, run 2: 1,755 attempts, 275,428,401 tokens, $80.52 (claude only; codex not given by the CLI). (at 761938d122, 2026-12-15)

Tokens of run 2 over tokens of run 1: 1.01. (at 110cf2e144, 2026-12-15) (at 761938d122, 2026-12-15)

## Verdict changes

Tracks: 0 of 15 verdicts changed (toolkit 10, lean 5). Task tags: 0 of 6 verdicts changed (toolkit 4, lean 2). (at 110cf2e144, 2026-12-15) (at 761938d122, 2026-12-15)

## Rules of ADR-132 that runs 1 and 2 did not meet

ADR-132 rule 7 requires this report to name each rule that a prior run did not meet. Runs 1 and 2 are older than the record (ADR-132, "Implementation Notes", lines 323-325). The list below comes from the state table in ADR-132 "Implementation Notes" (lines 278-292, state of the code at `909ba15c44`, 2026-12-18). Both runs used the code of their freeze commits (`110cf2e144` and `761938d122`, 2026-12-15), which holds none of the later fixes of this branch. Rule 3.2 has no condition to apply, because no item is promoted.

| Rule | Met by runs 1 and 2 | What the run did not meet |
|---|---|---|
| 2.1, 2.2 | No | The scoring of both runs counted the judged acceptance: every rubric item had to pass, and the judge added terms. The gated acceptance of this report is a new reading of the stored rows. |
| 2.3, 2.4 | No | The run reports of both runs print one verdict for each track, the judged one. Only this paired report prints the gated verdict beside the judged verdict. |
| 2.5 | Partly | Each harness has an `aa` arm, and the band is a registered constant. The band comes from resamples of pilot F with 10 runs of one fixture for a cell, and it was scored with the judge inside acceptance. After a failed control the gate line says that the scored runs are invalid, and the report still prints each track verdict. A track whose A/A cell reads `no reading` counts as inside the control. |
| 3.1 | Partly | The judge input is built by construction, with no test of it. It does not remove the bare name of a toolkit skill. |
| 4.1 | No | The run jail kept the host network namespace and bound the resolver folder of the host. |
| 4.2 | No | The jail locked only `bin/`, so a run could write `state/`, which holds the call log and the store, and the Codex rollout files that hold its token counts. |
| 4.3 | Partly | The jail hid the home folder, and the repository sat under it. The open network left a public copy of the repository in reach. |
| 4.4 | Partly | The observer jail had no network and no key. The observer read the deliverable through a link that the run planted, inside a jail that bound the harness folder, which holds the fixture folders. |
| 4, probe | No | No probe checked properties 1 to 3 before a run. |
| 5 | Partly | The stand-in `gh` was first on `PATH`, the run had no forge token, and the run had a fresh `HOME` and `GH_CONFIG_DIR`. The host `gh` and the host network stayed in reach, so a read that needs no token could reach a live forge. |
| 6 | Partly | Three harness files imported `tests.bash_runner` at module level, and a fourth imported a type from it. The manifest did not hold that runner. One manifest file, `wv_run_start.py`, changed after the freeze of run 2 (see Limits). |
| 7 | Partly | The two run reports say "v0.7.0 stays a draft". This paired report drops the sentence, because rule 7 bars a release announcement. |

## Limits

- Run 2 is a replication on the same host and the same day, with the same fixtures, prompts, models, and CLI versions (2026-12-15). The agreement shows that the result repeats under these conditions. It is not a test on other tasks, models, or days.
- The harness code of run 2 differs from the code of run 1 in structure and in the behavior that `run-2/registration.md` lists. The registration holds the proof that the scoring and report paths give equal output on the stored run-1 material, and `run-2/report.md` gives the run-2 count for each behavior change.
- The Spend table counts the recorded attempts of the paired runs. The judge calls are not in it: the provider log shows 1750 judge requests with 5,253,724 tokens for run 1 and 1750 judge requests with 5,251,254 tokens for run 2, each served by `claude-opus-5-5` (2026-12-15). The pilot, calibration, and probe runs are not in it.
- Human correction minutes are `NOT MEASURED` in both runs. Codex dollars are `NOT MEASURED` in both runs.
- The run-1 report text in `run-1/` was built again from the run-1 rows with the report code at commit `a7d81466e9` (2026-12-15). The rows, the protocol of the freeze, and each number are the ones of run 1.
- The judge token counts above come from the provider log, and the statement on the Claude Code update of the host comes from the run log of run 1. Neither source is in the repository.
- Each run report has its own Limits section. A limit of one run is not repeated here.
- One file of the manifest changed after run 2: `evals/workflow_value/wv_run_start.py` now refuses three kinds of plan: a rep count below 1, a `--fixtures` or `--tracks` name that `tasks.json` does not list, and a slot named two times. Its `selector_errors` also refuses an unknown `--harness` or `--arms` name (2026-12-18). The other frozen files that changed are in the item "Frozen files changed after both freezes". Run 2 used the file of freeze commit `761938d122` (2026-12-15). Run 1 had no such file: at freeze commit `110cf2e144` (2026-12-15) its start checks were in `wv_run.py`, and the manifest of run 1 does not list `wv_run_start.py`. The default plan under the protocol of each run holds 1750 slots, names none two times and lists only registered names, so the new checks refuse no slot of either run (2026-12-18). `wv_freeze.py check` names the file, and a new scored run needs a new freeze (see the freeze section of `evals/workflow_value/README.md`).
- That change is an exception to the protocol rule. The rule is that a frozen file does not change after its freeze. Ruling D4 (2026-12-15) applied the rule to run 1: the fixes got a new freeze and a new run. For `wv_run_start.py`, no record that this report can cite allows the change after the freeze, so this item discloses it. Runs 1 and 2 stay prior runs under ADR-132 lines 323-325, with their bytes unchanged. Under the D4 rule the other paths are a new freeze with a new run, or no fix before the next freeze.
- ADR-132 (`.project-toolkit/architecture/ADR-132-workflow-value-paired-eval.md`, accepted 2026-12-18) records the method of this harness. Its rule 2 makes the gated acceptance the signal of the gate line and of each track verdict: no judge adds a term. This report follows that rule. The judged verdict, which needs every rubric item to pass, is printed as advisory. Runs 1 and 2 are older than the record: ADR-132 lines 323-325 say they "stay as prior runs with their bytes unchanged", and that they "are not evidence under this record for a release".
- Program 1 milestone of ADR-069 (revisit condition, `.project-toolkit/architecture/ADR-069-context-corpus-is-the-product.md` line 168; milestone text in `templates/skills/ai-agents-research-frontier.SKILL.md.tmpl` lines 140 to 145). These runs do not meet the milestone, and they are not a negative result under it. The milestone asks for a controlled eval in which a gated-corpus session is compared with an ungated session on a pre-declared number N of pre-registered scenarios, with a pre-declared success metric and variance controls per `scripts/eval/variance-control.py`. This harness registers its slots (1750 per run), its metric (cost per accepted outcome), and its band before each run, and it compares an installed toolkit with no toolkit, not a gated corpus with an ungated one. Its variance control is its own A/A arm and the band (0.6, 1.667) in `protocol.json`. It does not use `scripts/eval/variance-control.py`, which that file describes as a determinism check of one fixture and agent pair at temperature 0. The toolkit never wins on cost in these runs, but that is a result about the toolkit, and the milestone text defines its negative result for a corpus comparison. The owner decides if ADR-069 needs a superseding record.
- Lean against toolkit: no lean-versus-toolkit verdict is registered for these runs, so they do not answer the exit item "Accepted-task outcomes from #5422 to #5426 show no regression" of v0.7.0 (`.project-toolkit/roadmap/product-roadmap.md`, "Exit criteria", under the goal "Ship a smaller system, with matched evidence that accepted-task quality did not regress") for the smaller system. The `protocol.json` of the branch now registers the pair `lean` against `toolkit` on Claude Code, with the limit "The band evidence comes from the base and A/A pools only. No pool of the toolkit arm sets the band for this pair." (2026-12-18). The `protocol.json` copy in `run-1/` and in `run-2/` holds no `pairs` field, so a report of either run prints no pair section (`wv_report_cells.py` returns no pair readings when `cfg` has no `pairs`, checked 2026-12-18). The summary line that compares the lean ratio with the toolkit ratio gives two ratios and no verdict.
- Frozen files changed after both freezes. The scoring and report modules that the manifest covers (`wv_score_read.py`, `wv_score.py`, `wv_report_cells.py`, `wv_report_gate.py`, `wv_splits.py`, and others in the commits of this branch, 2026-12-18) now read the gated acceptance and compare exact ratios. ADR-132 lines 323-325 record the decision on what that means for these runs: "Runs 1 and 2 are older than this record. They stay as prior runs with their bytes unchanged. Rule 7 applies to them as prior runs. They are not evidence under this record for a release." The run folders keep their bytes. A new scored run needs a new freeze.

## Corrections to the run reports

The two run folders hold the files of commit `ba2e25bb6e` (2026-12-15), and those files do not change after it. This section states each correction to a sentence of a run report. The run report keeps its text.

- `run-1/report.md` line 38 and `run-2/report.md` line 38 start with the sentence "The toolkit changed cost and did not change acceptance." Read the observed counts and drop the inference. The judged accepted counts of the toolkit arm and of the base arm differ by 2 to 4 of 250 on each harness in each run (2026-12-15), and the table under "Accepted outcomes" gives each count. No equivalence test on acceptance was run, so the runs do not show that the toolkit left acceptance unchanged. The registered verdict is on cost per accepted outcome.
- `run-2/report.md` line 139 says that `registration.md` gives the run-1 exposure "of two changes" as a count out of 1769 sandboxes (2026-12-15). One of the two is a change and one is a kept behavior. The rule on the ignore file of the source scan is in the table of behavior changes. The rule on a linked `codex-home` or `sessions` folder is in the table "Behavior kept as in run 1". This correction changes no count of `registration.md`.
- `run-1/report.md` line 13 and `run-2/report.md` line 13 say "v0.7.0 stays a draft". The gate behind that sentence comes from the brief for the run, as each line says. The roadmap exit criteria do not hold that gate (see the Summary above).

## Reports

- [run 1](run-1/report.md)
- [run 2](run-2/report.md)
