# Workflow value: toolkit against base on daily non-bug-fix tasks: replication of two runs

- run 1: freeze commit 110cf2e144, 1,764 rows, prior run. (at 110cf2e144, 2026-12-15)
- run 2: freeze commit 761938d122, 1,755 rows, run of record. (at 761938d122, 2026-12-15)

## Summary

Run 2 gives the same verdict as run 1 in every cell. The release gate is not met in either run: no track shows a toolkit win on cost per accepted outcome, on either harness. v0.7.0 stays a draft.

The gate comes from the brief for these runs: the release stays a draft until one track or more shows a toolkit win. The v0.7.0 exit criteria of the roadmap (`.project-toolkit/roadmap/product-roadmap.md`, "Exit criteria") do not hold that gate. Their item on outcomes reads: "Accepted-task outcomes from #5422 to #5426 show no regression." Issue #5422 tracks a routing eval of the orchestrator, not this harness. This report gives the result under the gate of the brief.

- Run 2 (freeze commit `761938d122`, 2026-12-15) is the run of record.
- Run 1 (freeze commit `110cf2e144`, 2026-12-15) is void as the scored run of record under the protocol. The review of the harness code found structure defects in files that run 1 froze, and a frozen file may not change after its freeze. The owner ruled (decision D4, 2026-12-15) that the code gets the fixes, a new freeze, and a new run. Run 1 stays here as a prior run under the earlier freeze. Its numbers are unchanged.
- The two runs are not pooled. Each table shows them side by side.
- Run 1 covers 1750 distinct valid slots: its 1,764 rows hold each of the 1750 registered slots and no slot outside them (freeze commit `110cf2e144`, 2026-12-15).
- Run 2 covers 1750 distinct valid slots: its 1,755 rows hold each of the 1750 registered slots and no slot outside them (freeze commit `761938d122`, 2026-12-15).

What agrees between the runs (2026-12-15):

- Claude Code (`claude-sonnet-5-5`): the toolkit ties with base on all 5 tracks in both runs. The ratio is 1.29 to 1.32 in run 1 and 1.28 to 1.38 in run 2.
- Codex (`gpt-6.2-sol`): the toolkit loses to base on all 5 tracks in both runs. The ratio is 1.90 to 5.11 in run 1 and 1.87 to 5.44 in run 2.
- Task tags: the toolkit ties on `judgment` and on `procedure` on Claude Code, and loses on both on Codex, in both runs.
- Lean arm (Claude Code only): ties with base on all 5 tracks in both runs, at 1.06 to 1.10 in run 1 and 1.09 to 1.13 in run 2.
- Lean against toolkit on Claude Code, from run 2 (2026-12-15): for each accepted outcome the lean arm costs 1.09 to 1.13 times base, and the toolkit arm costs 1.28 to 1.38 times base. Both tie with base under the registered band. The protocol registers no verdict for lean against toolkit, so this line compares two ratios and gives no verdict.
- The A/A control holds on both harnesses in both runs. Each of the 20 A/A cells has a reading inside the band (0.6, 1.667).

What differs between the runs (2026-12-15):

- A toolkit track ratio moved by 0.01 to 0.09 on Claude Code and by 0.03 to 0.33 on Codex. No ratio moved across an edge of the band.
- On Codex the `procedure-fix` correction count is 3 for the toolkit and 1 for base in run 1, and 0 for the toolkit and 3 for base in run 2. The direction of that difference changed. Neither run shows that the toolkit removes `procedure-fix` corrections.
- Run 1 has 14 void attempts and run 2 has 5. Run 1 lost 9 attempts to a Claude Code update on the host in the middle of the run. Run 2 kept the registered version first on the path for the whole run.
- Run 2 holds 3 stand-in effects that run 1 does not hold: 1 GraphQL query that the stand-in answered for another branch, 5 `gh` calls that the stand-in does not have, and 1 Codex row whose token count differs from the provider log. `run-2/report.md` gives each one under Limits, with the ratio that each cell has without those runs. No verdict depends on them.

## Replication by track

### toolkit against base

| Harness | Track | Ratio, run 1 | Verdict, run 1 | Ratio, run 2 | Verdict, run 2 | Verdict changed |
|---|---|---|---|---|---|---|
| claude | babysit-pr | 1.322 | ties | 1.350 | ties | no |
| claude | plan-feature | 1.298 | ties | 1.384 | ties | no |
| claude | respond-review-comments | 1.309 | ties | 1.278 | ties | no |
| claude | review-pr | 1.292 | ties | 1.317 | ties | no |
| claude | triage-pr-comments | 1.289 | ties | 1.301 | ties | no |
| codex | babysit-pr | 2.453 | loses | 2.155 | loses | no |
| codex | plan-feature | 5.113 | loses | 5.439 | loses | no |
| codex | respond-review-comments | 1.901 | loses | 2.003 | loses | no |
| codex | review-pr | 2.912 | loses | 2.655 | loses | no |
| codex | triage-pr-comments | 1.901 | loses | 1.871 | loses | no |

### lean against base

| Harness | Track | Ratio, run 1 | Verdict, run 1 | Ratio, run 2 | Verdict, run 2 | Verdict changed |
|---|---|---|---|---|---|---|
| claude | babysit-pr | 1.097 | ties | 1.130 | ties | no |
| claude | plan-feature | 1.100 | ties | 1.116 | ties | no |
| claude | respond-review-comments | 1.101 | ties | 1.086 | ties | no |
| claude | review-pr | 1.101 | ties | 1.128 | ties | no |
| claude | triage-pr-comments | 1.064 | ties | 1.092 | ties | no |

## Replication by task tag

### toolkit against base

| Harness | Task tag | Ratio, run 1 | Verdict, run 1 | Ratio, run 2 | Verdict, run 2 | Verdict changed |
|---|---|---|---|---|---|---|
| claude | judgment | 1.299 | ties | 1.296 | ties | no |
| claude | procedure | 1.311 | ties | 1.356 | ties | no |
| codex | judgment | 2.162 | loses | 2.134 | loses | no |
| codex | procedure | 3.439 | loses | 3.273 | loses | no |

### lean against base

| Harness | Task tag | Ratio, run 1 | Verdict, run 1 | Ratio, run 2 | Verdict, run 2 | Verdict changed |
|---|---|---|---|---|---|---|
| claude | judgment | 1.093 | ties | 1.101 | ties | no |
| claude | procedure | 1.094 | ties | 1.121 | ties | no |

## A/A control

| Harness | Run | Control | Lowest A/A ratio | Highest A/A ratio |
|---|---|---|---|---|
| claude | run 1 | holds | 0.966 | 0.983 |
| claude | run 2 | holds | 0.940 | 1.007 |
| codex | run 1 | holds | 0.986 | 1.118 |
| codex | run 2 | holds | 0.988 | 1.045 |

## Accepted outcomes

| Harness | Arm | Accepted of scored, run 1 | Accepted of scored, run 2 |
|---|---|---|---|
| claude | aa | 234 of 250 | 239 of 250 |
| claude | base | 233 of 250 | 235 of 250 |
| claude | lean | 238 of 250 | 237 of 250 |
| claude | toolkit | 235 of 250 | 239 of 250 |
| codex | aa | 227 of 250 | 227 of 250 |
| codex | base | 229 of 250 | 227 of 250 |
| codex | toolkit | 227 of 250 | 230 of 250 |

## Spend

| Run | Harness | Attempts | Tokens | Dollars |
|---|---|---|---|---|
| run 1 | claude | 1,009 | 147,531,146 | $80.88 |
| run 1 | codex | 755 | 125,288,403 | not given by the CLI |
| run 2 | claude | 1,000 | 147,869,928 | $80.52 |
| run 2 | codex | 755 | 127,528,884 | not given by the CLI |

Attempts and tokens count all rows, void attempts included. Void rows, run 1: 14, run 2: 5.

Total, run 1: 1,764 attempts, 272,819,549 tokens, $80.88 (claude only; codex not given by the CLI). (at 110cf2e144, 2026-12-15)
Total, run 2: 1,755 attempts, 275,398,812 tokens, $80.52 (claude only; codex not given by the CLI). (at 761938d122, 2026-12-15)

Tokens of run 2 over tokens of run 1: 1.01. (at 110cf2e144, 2026-12-15) (at 761938d122, 2026-12-15)

## Verdict changes

Tracks: 0 of 15 verdicts changed (toolkit 10, lean 5). Task tags: 0 of 6 verdicts changed (toolkit 4, lean 2). (at 110cf2e144, 2026-12-15) (at 761938d122, 2026-12-15)

## Limits

- Run 2 is a replication on the same host and the same day, with the same fixtures, prompts, models, and CLI versions (2026-12-15). The agreement shows that the result repeats under these conditions. It is not a test on other tasks, models, or days.
- The harness code of run 2 differs from the code of run 1 in structure and in the behavior that `run-2/registration.md` lists. The registration holds the proof that the scoring and report paths give equal output on the stored run-1 material, and `run-2/report.md` gives the run-2 count for each behavior change.
- The Spend table counts the recorded attempts of the paired runs. The judge calls are not in it: the provider log shows 1750 judge requests with 5,253,724 tokens for run 1 and 1750 judge requests with 5,251,254 tokens for run 2, each served by `claude-opus-5-5` (2026-12-15). The pilot, calibration, and probe runs are not in it.
- Human correction minutes are `NOT MEASURED` in both runs. Codex dollars are `NOT MEASURED` in both runs.
- The run-1 report text in `run-1/` was built again from the run-1 rows with the report code at commit `a7d81466e9` (2026-12-15). The rows, the protocol of the freeze, and each number are the ones of run 1.
- The judge token counts above come from the provider log, and the statement on the Claude Code update of the host comes from the run log of run 1. Neither source is in the repository.
- Each run report has its own Limits section. A limit of one run is not repeated here.
- One file of the manifest changed after run 2: `evals/workflow_value/wv_run_start.py` now refuses a plan with a rep count below 1 or with a slot named two times (2026-12-18). Run 2 used the file of freeze commit `761938d122` (2026-12-15). Run 1 had no such file: at freeze commit `110cf2e144` (2026-12-15) its start checks were in `wv_run.py`, and the manifest of run 1 does not list `wv_run_start.py`. The default plan under the protocol of each run holds 1750 slots and names none two times, so the new check refuses no slot of either run (2026-12-18). `wv_freeze.py check` names the file, and a new scored run needs a new freeze (see the freeze section of `evals/workflow_value/README.md`).
- That change is an exception to the protocol rule. A search of the commit messages of the branch, the harness README, the two registrations, and the comments of pull request #8146 found no owner ruling that names it (2026-12-18). The rule is that a frozen file does not change after its freeze. Ruling D4 (2026-12-15) applied the rule to run 1: the fixes got a new freeze and a new run. For `wv_run_start.py`, the brief of the plan orchestrator for this workstream (2026-12-18) allowed a fix to runner code after the run of record with this disclosure, and it kept run 2 as the run of record with no new run. Under the D4 rule the other paths are a new freeze with a new run, or no fix before the next freeze.
- No ADR records the method of this harness. An attempt is accepted only when it passes the checks and the blind judge passes every rubric item, so the judge is part of each verdict. ADR-058 (`.project-toolkit/architecture/ADR-058-agent-eval-discipline.md`, "Scoring Discipline") rejects an LLM judge as the gated signal of an eval of an agent against a baseline, and epic #5456 asks for "deterministic acceptance". This report gives no verdict on the checks alone. The owner decides if the harness needs a new ADR or an amendment of ADR-058.
- This report does not state that the result is a negative result under the revisit condition of ADR-069 (`.project-toolkit/architecture/ADR-069-context-corpus-is-the-product.md`). That condition is the Program 1 milestone of the `ai-agents-research-frontier` skill, which asks for variance controls per `scripts/eval/variance-control.py` and compares a gated corpus with an ungated one. These runs use their own A/A band and compare an installed toolkit with no toolkit. The owner decides if ADR-069 needs a superseding record.

## Corrections to the run reports

The two run folders hold the files of commit `ba2e25bb6e` (2026-12-15), and those files do not change after it. This section states each correction to a sentence of a run report. The run report keeps its text.

- `run-1/report.md` line 38 and `run-2/report.md` line 38 start with the sentence "The toolkit changed cost and did not change acceptance." Do not read that sentence as a verdict. The registered verdict is on cost per accepted outcome. The accepted counts of the toolkit arm and of the base arm differ by 2 to 4 of 250 on each harness in each run (2026-12-15), and the table under "Accepted outcomes" gives each count.
- `run-2/report.md` line 139 says that `registration.md` gives the run-1 exposure "of two changes" as a count out of 1769 sandboxes (2026-12-15). One of the two is a change and one is a kept behavior. The rule on the ignore file of the source scan is in the table of behavior changes. The rule on a linked `codex-home` or `sessions` folder is in the table "Behavior kept as in run 1". This correction changes no count of `registration.md`.
- `run-1/report.md` line 13 and `run-2/report.md` line 13 say "v0.7.0 stays a draft". The gate behind that sentence comes from the brief for the run, as each line says. The roadmap exit criteria do not hold that gate (see the Summary above).

## Reports

- [run 1](run-1/report.md)
- [run 2](run-2/report.md)
