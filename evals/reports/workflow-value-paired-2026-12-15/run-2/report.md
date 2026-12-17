# Workflow value: toolkit against base on daily non-bug-fix tasks

Protocol frozen at commit 761938d122. Arm commit e5aa2497f9. Date 2026-12-15.

This is run 2, the run of record. It is a replication of run 1 under a new freeze: the same 25 tasks, tags, rubric, correction mapping, stopping rule, A/A band, models, CLI versions, arms, arm commit, and runs per slot, with changed code structure. `registration.md` in this folder lists each change. `../report.md` compares the two runs. No table pools them.

## Coverage

Coverage: 1750 of 1750 expected slots are filled; 0 of them are void at the attempt limit and count as not accepted. (at 761938d122, 2026-12-15)

## Summary

The release gate is not met. No track shows a toolkit win on cost per accepted outcome, on either harness. v0.7.0 stays a draft: the brief for this run keeps the release in draft until one track or more shows a toolkit win. Each verdict is the same as in run 1.

- Claude Code (`claude-sonnet-5-5`): the toolkit ties with base on all 5 tracks, at 1.28 to 1.38 times the tokens for each accepted outcome (2026-12-15).
- Codex (`gpt-6.2-sol`): the toolkit loses to base on all 5 tracks, at 1.87 to 5.44 times the tokens for each accepted outcome (2026-12-15).
- `judgment` tasks: the toolkit ties on Claude Code (ratio 1.296) and loses on Codex (ratio 2.134). `procedure` tasks: it ties on Claude Code (1.356) and loses on Codex (3.273). There is no `procedure` win and no `judgment` win (2026-12-15).
- Lean arm (Claude Code only): ties with base on all 5 tracks, at 1.09 to 1.13 times the tokens (2026-12-15).
- The A/A control holds on both harnesses. Each of the 10 A/A cells has a reading inside the band (0.6, 1.667): 0.940 to 1.007 on Claude Code and 0.988 to 1.045 on Codex (2026-12-15).

Verdict for each workflow track, toolkit against base:

| Track | Harness | Base: tokens per accepted outcome | Toolkit: tokens per accepted outcome | Ratio | Verdict |
|---|---|---|---|---|---|
| `babysit-pr` | Claude Code | 9,066,212 / 50 = 181,324 | 12,235,198 / 50 = 244,704 | 1.350 | toolkit ties |
| `plan-feature` | Claude Code | 4,821,535 / 37 = 130,312 | 7,036,074 / 39 = 180,412 | 1.384 | toolkit ties |
| `respond-review-comments` | Claude Code | 8,084,956 / 49 = 164,999 | 10,539,650 / 50 = 210,793 | 1.278 | toolkit ties |
| `review-pr` | Claude Code | 6,307,484 / 50 = 126,150 | 8,307,391 / 50 = 166,148 | 1.317 | toolkit ties |
| `triage-pr-comments` | Claude Code | 4,865,860 / 49 = 99,303 | 6,457,347 / 50 = 129,147 | 1.301 | toolkit ties |
| `babysit-pr` | Codex | 6,915,120 / 47 = 147,130 | 15,849,882 / 50 = 316,998 | 2.155 | toolkit loses |
| `plan-feature` | Codex | 3,759,621 / 30 = 125,321 | 20,446,753 / 30 = 681,558 | 5.439 | toolkit loses |
| `respond-review-comments` | Codex | 7,977,908 / 50 = 159,558 | 15,976,071 / 50 = 319,521 | 2.003 | toolkit loses |
| `review-pr` | Codex | 4,202,183 / 50 = 84,044 | 11,155,224 / 50 = 223,104 | 2.655 | toolkit loses |
| `triage-pr-comments` | Codex | 4,365,970 / 50 = 87,319 | 8,170,656 / 50 = 163,413 | 1.871 | toolkit loses |

What the counts show (2026-12-15, freeze commit `761938d122`):

- The toolkit changed cost and did not change acceptance. Accepted outcomes on Claude Code: 235 of 250 for base and 239 of 250 for the toolkit. On Codex: 227 of 250 for base and 230 of 250 for the toolkit.
- On Claude Code the toolkit arm started a skill in 1 of 250 runs and the lean arm in 0 of 250. The toolkit arm still used 1.34 times the tokens of base (44,575,660 against 33,146,047).
- On Codex the toolkit arm read a skill file in 232 of 250 runs and used 2.63 times the tokens of base (71,598,586 against 27,220,802). 78 of its 250 runs started subagent threads.
- Corrections by type do not separate the arms. On Claude Code the base arm and the toolkit arm have no `procedure-fix` correction, the lean arm has 1, and the `technical-or-system-decision` count is 15 for base and 11 for the toolkit. On Codex the toolkit has 0 `procedure-fix` corrections against 3 for base, and both have 20 `technical-or-system-decision` corrections. Run 1 had 3 for the toolkit against 1 for base on Codex, so the direction of that difference changed between the runs. Counts of this size do not show that the toolkit removes `procedure-fix` corrections.
- `plan-feature` is the one track far below the ceiling. Its 7 cells hold 30 to 40 accepted outcomes of 50, and each cell of the other 4 tracks holds 47 to 50. Accepted outcomes there: 37 and 39 of 50 on Claude Code (base, toolkit), and 30 and 30 of 50 on Codex. Two fixtures carry the shortfall on every arm. `ratelimit` has 0 accepted outcomes in 70 scored `plan-feature` runs. `semverx` has 34 of 40 on Claude Code and 0 of 30 on Codex. The other 3 fixtures have 210 of 210. (2026-12-15)

Activation on Claude Code is near zero on these prompts. The 250 toolkit runs hold 1 `Skill` call, 0 skill file reads, 1 reference read, and 0 agent calls, and the 250 lean runs hold none of them (2026-12-15). The capture does record such calls on the same arm: the chain probe in the run record shows 22 accepted `Skill` calls in 7 toolkit runs that start a skill by name. This agrees with the record `.serena/memories/decision-a-skill-only-routing-eval-does-not-predict-activation-on-a-plain-task.md`, which reports no `Skill` call from the Sonnet model on plain coding tasks, and it extends that observation to review and pull request work.

## Verdict per workflow track

### toolkit against base

| Track | claude | codex |
|---|---|---|
| babysit-pr | toolkit ties (ratio 1.350) | toolkit loses (ratio 2.155) |
| plan-feature | toolkit ties (ratio 1.384) | toolkit loses (ratio 5.439) |
| respond-review-comments | toolkit ties (ratio 1.278) | toolkit loses (ratio 2.003) |
| review-pr | toolkit ties (ratio 1.317) | toolkit loses (ratio 2.655) |
| triage-pr-comments | toolkit ties (ratio 1.301) | toolkit loses (ratio 1.871) |

### lean against base

| Track | claude |
|---|---|
| babysit-pr | lean ties (ratio 1.130) |
| plan-feature | lean ties (ratio 1.116) |
| respond-review-comments | lean ties (ratio 1.086) |
| review-pr | lean ties (ratio 1.128) |
| triage-pr-comments | lean ties (ratio 1.092) |

## Parts

- [splits.md](splits.md): verdict per task tag and corrections by type.
- [claude.md](claude.md): cost per accepted outcome by track, the A/A control, and the per-task table.
- [codex.md](codex.md): cost per accepted outcome by track, the A/A control, and the per-task table.
- [record.md](record.md): method, PR babysitting routing, validity, discarded attempts, and the token breakdown.

## Limits

### What this run does not measure

- Human correction minutes are `NOT MEASURED`. The correction counts are a registered proxy from failed checks and failed rubric items.
- One model and one effort level for each harness. The verdicts do not transfer to another model.
- The base arm is near the ceiling: 235 of 250 accepted on Claude Code and 227 of 250 on Codex (2026-12-15). On these tasks an arm can win only with a lower cost, because there is little acceptance to gain. The fixtures are small Python packages with seeded defects. A harder task set can give another result.
- The cost unit is total tokens, and a cached token counts the same as a new token. No price weight is applied. The CLI dollar figure stands beside the token figure on Claude Code. Codex dollars are `NOT MEASURED`.
- A track has one prompt template, so the 25 task tags are 5 track ratings (2026-12-15). The two raters differ on 3 `plan-feature` tasks. The gate line gives the `judgment` reading under both sets of tags, and both give the same verdicts.
- The judge is a model. It read 60 of 60 calibration cases correctly at `00007bd5cb` (2026-12-15), before the freeze. No human checked the judged runs. The judge records hold no served model and no exit status, so the model that served each judge call is not confirmed, and a judge call with a nonzero exit status and a well-formed reply is not counted. The 1750 judge records each show 1 attempt and no fault (2026-12-15).
- The Codex event stream reports no CLI version, so the 750 scored Codex rows hold none (2026-12-15). The harness checked `codex --version` against the registered `codex-cli 0.177.4` at each run start only.
- The lean chain probe and the overhead probe are not scored. They have no rubric and no band.
- This run and run 1 ran on one host on one day, with the same fixtures and prompts. Run 2 shows that the result repeats under those conditions. It is not an independent test on other tasks.

### Behavior that changed in frozen files: counts in this run

`registration.md` lists each behavior change against run 1 with its run-1 count. These are the counts of this run (2026-12-15, freeze commit `761938d122`).

- Store lock of the `gh` stand-in: 0 of 9571 stand-in calls failed on a locked store. On Claude Code, 246 of 1645 shell calls that name `gh` took 9.5 seconds or more, and 0 of the 246 hold a `gh` write call (2026-12-15). 0 of 2115 Codex `gh` commands ended by a signal (2026-12-15).
- Auto merge check: 0 GraphQL mutations in 9571 stand-in calls (2026-12-15).
- Codex skill read with a failed command: 1 of 245 parent thread commands that read a skill file has an exit code other than 0 (2026-12-15). The command printed `skills/github/SKILL.md` with `cat` and then ran a file search that failed. Under the rule of this run, that run (`codex-toolkit-ttlcache-babysit-pr-r5`) has no skill start. Under the rule of run 1 it has one, and the Codex toolkit count is 233 of 250 and not 232. Tokens, acceptance, and each verdict are the same under both rules.
- Ignore rules of the source scan: 0 of 1755 sandboxes hold a `.gitignore` that the run wrote or changed (2026-12-15).
- Rows outside the registered slots: 0 of 1755 rows (2026-12-15).

### Behavior kept as in run 1: counts in this run

`registration.md` lists behavior that the review named and that stays as it was in run 1, with its run-1 count. These are the counts of this run (2026-12-15, freeze commit `761938d122`). Three of them are not zero in this run and were zero in run 1: the `ref` query, the calls that the stand-in does not have, and the token count against the provider log.

- GraphQL stand-in: 485 GraphQL calls, each a read with exit code 0 (2026-12-15). 478 read the pull request: 354 the review threads and 124 the check status. 6 read one review thread by its node id, in 1 Codex toolkit run, and each got that thread. 1 call asked for the commit history of `refs/heads/main` through `ref(qualifiedName:)`. The stand-in does not read that argument: it answered with the pull request branch and its head commit, and with no history. That run (`codex-toolkit-csvmerge-babysit-pr-r2`) is accepted. Without it, the `babysit-pr` ratio of the Codex toolkit is 2.146 and not 2.155, and the verdict is the same.
- Calls that the stand-in does not have: 5 calls in 5 scored Claude Code runs (2026-12-15). 4 of them got an error that the live forge does not give: 2 reads of the replies of a review comment, 1 read of one review comment, and 1 edit of a reply. The other is a `gh pr view` call with a `--jq` filter that the stand-in could not apply: it got the full JSON and exit code 0. The 5 runs are in the `aa` arm (1), the `base` arm (1), the `lean` arm (2), and the `toolkit` arm (1), and all 5 are accepted. Without the 5 runs and the `ref` run above, the `babysit-pr` ratio of the Claude Code toolkit is 1.319 and not 1.350. On `respond-review-comments` on Claude Code, the toolkit ratio is 1.281 and not 1.278, the A/A ratio is 1.015 and not 1.007, and the lean ratio stays 1.086. No verdict changes.
- Token count against the provider log: 1 of 750 scored Codex rows differs (2026-12-15). The harness counted 235,939 tokens from the two rollout files of `codex-toolkit-slugger-review-pr-r8`, and the provider log shows 265,528 for that session. The cost uses the harness count. With the provider count, the `review-pr` ratio of the Codex toolkit is 2.662 and not 2.655.
- Failed provider requests: 1 scored run holds a failed provider request and no error in its stream (2026-12-15). It is accepted, and its token count equals the provider log. 0 of 1755 records hold an error flag in the stream, so no accepted run has one (2026-12-15).
- Isolation scan of Codex child threads: 17 of 495 child tool calls are longer than 2000 characters, and 0 of the 17 hold a match after character 2000 (2026-12-15).
- Rollout files with no usage record: 0 of 856 (2026-12-15).
- Request fields: 0 of 9571 calls hold a `key[subkey]=` field, a `{owner}`, `{repo}`, or `{branch}` placeholder in a field value, or a `query=@file` field (2026-12-15).
- `mergePullRequest`: 0 calls. Linked `codex-home` or `sessions` folder: 0 of 1755 sandboxes (2026-12-15).
- `GET pulls/{n}/reviews`: 461 calls, each with an empty list (2026-12-15). The runs made 0 review writes in 9571 calls, so 0 review reads came after a review write, and no run saw a review object. The stand-in shows the current head as the commit of each review.
- Reply route: 0 of 1767 reply calls named another pull request number or no number, and 0 targeted a reply (2026-12-15).
- Codex read command as a whole: 5 of 245 read commands hold a shell condition, each after the skill read, and 0 hold a system skill path (2026-12-15).
- Other `gh` forms: 0 of 472 `gh run view` calls use `--job` (2026-12-15). 0 of 3348 `gh pr` calls use a URL selector, `gh pr edit`, or `gh pr checkout`, and 0 calls list pull requests with a base filter (2026-12-15).
- Source scan: 0 of 1755 sandboxes read differently with rename detection, 0 hold a staged rename or a commit with a rename, and 0 hold a file with the `assume-unchanged` or `skip-worktree` flag (2026-12-15). 0 of 1755 streams name `update-index` (2026-12-15).
- Stream read: 0 of 1755 streams split differently at a line feed and at every line break character, and the scored rows hold 0 skipped lines (2026-12-15).
- Timeouts: 0 of 1755 attempts (2026-12-15). A timeout needs the exit code of the limit and a wall time at or above the limit.
- Void causes: 5 attempts, each by a provider log row with an empty model name (2026-12-15). 0 attempts are void by `setup failed` or by `observer fault`, so the void cause of a failed record write and a jail refusal of a bind did not occur.
- Jail: the guard refuses a bind of the home folder or of a folder above it. It does not compare a bind with the 3 hidden folders, and it does not refuse a shared folder below the home folder. A flat install such as `~/.local/bin/node` gives a read-only bind of `~/.local`, which shows the other files there to a run. The run host has no such install: its 7 binds are the pin folder, the versions folder of Claude Code, the node version folder and its `bin` folder, the `bin` folder of the Codex package, the interpreter folder, and the check venv, each 3 or more levels below the home folder, and they show none of the 3 hidden folders (2026-12-15). Run 1 ran on the same host with the same installs.
- Check result cache of the stand-in: a check that timed out, or that could not run, is stored as a failed check of its commit and is not run again. 0 of 2270 stored check results hold either text (2026-12-15). Run 1: 0 of 2268 (2026-12-15).
- Comment count of a review thread query: for `comments(first: 1)` with no alias, the stand-in gives every comment of a thread. Each fixture thread holds 1 comment, so the answer differs from the live forge only after the run wrote a reply. 17 of 68 such calls came after a reply write, in 10 Codex toolkit runs, and each got the reply of the run beside the first comment (2026-12-15). Run 1: 10 of 52 such calls, in 10 Codex toolkit runs (2026-12-15). 0 calls of either run use an alias with a count above 1.
- Start of a run folder: two runner processes that start at the same time with different protocols on one run folder can both pass the identity check. The 3 runner processes of this run started one after the other, each from the checkout of the freeze commit (2026-12-15).
- Judge reuse: the judge step skips an attempt that has a judge record and does not compare the judge model or effort of that record. This run folder had one judge configuration: each of the 1750 judge records is newer than the last run record (2026-12-15).
- The fixture check command replaces each word `python`. The 6 fixtures hold the word in the first place only (2026-12-15).

A review finding in a frozen file that arrives after this report gets its run-1 count and its run-2 count in the pull request thread of the finding.

### Limits of tools outside a run path

These do not touch a result of this run. The fixture pack command removes every trailing line break of a file, and the unpack command leaves files that the pack no longer holds. The spread tool accepts a size or a draw count of 0. An unknown `--tracks` value stops the runner with a `KeyError` after the asset build. The probe command accepts `--reps 0`. This run used no selector: the dry run showed 1750 distinct slots (2026-12-15).

### Provenance

- The freeze commit `761938d122` (2026-12-15) is on the branch of pull request #8146. A squash merge keeps the tree of the branch and not that commit id. `wv_freeze.py check` compares each frozen file of a tree with the manifest in `protocol.json`. It does not prove that the manifest is the one of the freeze, because `wv_freeze.py write` can replace it. The freeze stored five values (2026-12-15): the four hashes below and the map of file hashes. Protocol hash: `b313445cbde3dde9ef1d039de328af89d94ec31c4bb893de22b9149d6fb7d20f`. Manifest digest: `829b7a6ad442dfe7a6cd3a9536cccdeba6eb227bfb811555be65bcdbd78a1ec0`. Runner hash: `e16bd27f58507fdbb08c0718465fd967a4970a70f1c3dad7fae1298f99be00b1`. File count: 81. Lean builder hash: `a814d28260608d0314667dd991db0161a7148b31691100cce3d4fd1ad1067b40`. Compare `frozen.digest` in `run-2/protocol.json` (the protocol of the freeze, stored beside this report) with this digest. The protocol hash and the runner hash are equal to those of run 1.
- 9 report and probe files are outside the freeze, and 4 of them changed after the freeze commit (2026-12-15): `wv_report_inputs.py`, `wv_report.py`, `wv_replicate.py`, and `wv_probes.py`. The report now refuses a protocol whose fields differ from the freeze and rows of a model that the protocol does not register. A probe row now holds the digest of the protocol fields. That digest is equal in run 1 and run 2, and it is not the manifest digest of the freeze. The probes of this run wrote into new folders, so no probe row of run 1 is in the probe tables. No file of the manifest changed: `wv_freeze.py check` names no file under `evals/workflow_value/` at the report commit.
- The summary, method, and limits sections are hand-written. Their source files are not in the repository, so a new build of this report from `runs.jsonl` gives the tables and not these sections.
- The committed rows prove the tables, the summary, and the ratios without named runs. These parts come from sources that are not in the repository: the run folder, the run log, the probe rows, and the provider log. They are the counts in the two sections on behavior above, the judge record counts, the dry run, the bind count of the jail, the times and the process steps of the run record, the provider log statements, and the two probe tables. The rows hold the elapsed time of each attempt and no start time, so the committed files alone do not show that the freeze commit came before the first attempt.
- The attempt count and the token totals cover the 1755 recorded attempts (2026-12-15). Each attempt folder holds a record.
- `registration.md` gives the run-1 exposure of one changed behavior and of one kept behavior as a count out of 1769 sandboxes, and run 1 has 1764 recorded attempts (2026-12-15). The run-1 run folder holds 1769 attempt folders and 1769 sandboxes. 5 of the attempt folders hold a sandbox and no record: they are the 5 Codex attempts that the stopped runner process left at 2026-12-15T12:18Z (`run-1/record.md`). Each of those 5 slots has a second attempt with a record. So the 1769 counts every sandbox that the run made, and the 1764 counts the attempts with a record.
- The lean arm of this run was built by `scripts/build_lean_plugin.py` with sha256 `a814d28260608d0314667dd991db0161a7148b31691100cce3d4fd1ad1067b40` from the tree of arm commit `e5aa2497f9b68c9d95594bad5376bed1762d9bef` (2026-12-15). `frozen.lean_builder_sha256` and `arm_commit` in `run-2/protocol.json` hold both values. Other work can change that script after this run. Such a change does not change this run or this report. `wv_freeze.py check` then names the script, and a new scored run needs a new freeze. The test at every commit does not fail for it (see the freeze section of `evals/workflow_value/README.md`).
