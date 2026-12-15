# Workflow value: toolkit against base on daily non-bug-fix tasks

Protocol frozen at commit 110cf2e144. Arm commit e5aa2497f9. Date 2026-12-15.

This is run 1, a prior run under the earlier freeze commit `110cf2e144` (2026-12-15). It is void as the scored run of record under the protocol: the review of the harness code found structure defects in files that this run froze, and the owner ruled (decision D4, 2026-12-15) that the code gets the fixes, a new freeze, and a new run. Run 2 in `../run-2/` is the run of record. Each number of this report is unchanged. `../report.md` compares the two runs, and no table pools them. This text was built from the run-1 rows with the report code at commit `a7d81466e9` (2026-12-15).

## Coverage

Coverage: 1750 of 1750 expected slots are filled; 0 of them are void at the attempt limit and count as not accepted. (at 110cf2e144, 2026-12-15)

## Summary

The release gate is not met. No track shows a toolkit win on cost per accepted outcome, on either harness. v0.7.0 stays a draft: the brief for this run keeps the release in draft until one track or more shows a toolkit win.

- Claude Code (`claude-sonnet-5-5`): the toolkit ties with base on all 5 tracks, at 1.29 to 1.32 times the tokens for each accepted outcome.
- Codex (`gpt-6.2-sol`): the toolkit loses to base on all 5 tracks, at 1.90 to 5.11 times the tokens for each accepted outcome.
- `judgment` tasks: the toolkit ties on Claude Code (ratio 1.299) and loses on Codex (ratio 2.162). `procedure` tasks: it ties on Claude Code (1.311) and loses on Codex (3.439). There is no `procedure` win and no `judgment` win.
- Lean arm (Claude Code only): ties with base on all 5 tracks, at 1.06 to 1.10 times the tokens.
- The A/A control holds on both harnesses. Each of the 10 A/A cells has a reading inside the band (0.6, 1.667): 0.966 to 0.983 on Claude Code and 0.986 to 1.118 on Codex.

Verdict for each workflow track, toolkit against base:

| Track | Harness | Base: tokens per accepted outcome | Toolkit: tokens per accepted outcome | Ratio | Verdict |
|---|---|---|---|---|---|
| `babysit-pr` | Claude Code | 8,944,285 / 50 = 178,886 | 11,828,214 / 50 = 236,564 | 1.322 | toolkit ties |
| `plan-feature` | Claude Code | 4,996,610 / 36 = 138,795 | 6,664,572 / 37 = 180,124 | 1.298 | toolkit ties |
| `respond-review-comments` | Claude Code | 7,954,250 / 49 = 162,332 | 10,415,183 / 49 = 212,555 | 1.309 | toolkit ties |
| `review-pr` | Claude Code | 6,309,085 / 48 = 131,439 | 8,322,535 / 49 = 169,848 | 1.292 | toolkit ties |
| `triage-pr-comments` | Claude Code | 4,933,216 / 50 = 98,664 | 6,360,321 / 50 = 127,206 | 1.289 | toolkit ties |
| `babysit-pr` | Codex | 6,641,273 / 49 = 135,536 | 15,627,368 / 47 = 332,497 | 2.453 | toolkit loses |
| `plan-feature` | Codex | 3,763,330 / 30 = 125,444 | 19,243,723 / 30 = 641,457 | 5.113 | toolkit loses |
| `respond-review-comments` | Codex | 7,867,468 / 50 = 157,349 | 14,953,520 / 50 = 299,070 | 1.901 | toolkit loses |
| `review-pr` | Codex | 4,230,238 / 50 = 84,605 | 12,319,645 / 50 = 246,393 | 2.912 | toolkit loses |
| `triage-pr-comments` | Codex | 4,288,948 / 50 = 85,779 | 8,151,789 / 50 = 163,036 | 1.901 | toolkit loses |

What the counts show (2026-12-15, freeze commit `110cf2e144`):

- The toolkit changed cost and did not change acceptance. Accepted outcomes on Claude Code: 233 of 250 for base and 235 of 250 for the toolkit. On Codex: 229 of 250 for base and 227 of 250 for the toolkit.
- On Claude Code the toolkit arm started a skill in 1 of 250 runs and the lean arm in 0 of 250. The toolkit arm still used 1.32 times the tokens of base (43,590,825 against 33,137,446).
- On Codex the toolkit arm read a skill file in 239 of 250 runs and used 2.62 times the tokens of base (70,296,045 against 26,791,257). 81 of its 250 runs started subagent threads.
- Corrections by type do not separate the arms. On Claude Code no arm has a `procedure-fix` correction, and the `technical-or-system-decision` count is 17 for base and 15 for the toolkit. On Codex the toolkit has 3 `procedure-fix` corrections against 1 for base, and both have 20 `technical-or-system-decision` corrections. The toolkit did not remove `procedure-fix` corrections.
- `plan-feature` is the one track far below the ceiling. Its 7 cells hold 30 to 38 accepted outcomes of 50, and each cell of the other 4 tracks holds 47 to 50. Accepted outcomes there: 36 and 37 of 50 on Claude Code (base, toolkit), and 30 and 30 of 50 on Codex. Two fixtures carry the shortfall on every arm. `ratelimit` has 0 accepted outcomes in 70 scored `plan-feature` runs. `semverx` has 26 of 40 on Claude Code and 0 of 30 on Codex. The other 3 fixtures have 210 of 210. (2026-12-15)

Activation on Claude Code is near zero on these prompts. The 250 toolkit runs hold 1 `Skill` call, 0 skill file reads, 0 reference reads, and 0 agent calls, and the 250 lean runs hold none of them (2026-12-15). The capture does record such calls on the same arm: the chain probe below shows 19 accepted `Skill` calls in 12 toolkit runs that start a skill by name. This agrees with the record `.serena/memories/decision-a-skill-only-routing-eval-does-not-predict-activation-on-a-plain-task.md`, which reports no `Skill` call from the Sonnet model on plain coding tasks, and it extends that observation to review and pull request work.

## Verdict per workflow track

### toolkit against base

| Track | claude | codex |
|---|---|---|
| babysit-pr | toolkit ties (ratio 1.322) | toolkit loses (ratio 2.453) |
| plan-feature | toolkit ties (ratio 1.298) | toolkit loses (ratio 5.113) |
| respond-review-comments | toolkit ties (ratio 1.309) | toolkit loses (ratio 1.901) |
| review-pr | toolkit ties (ratio 1.292) | toolkit loses (ratio 2.912) |
| triage-pr-comments | toolkit ties (ratio 1.289) | toolkit loses (ratio 1.901) |

### lean against base

| Track | claude |
|---|---|
| babysit-pr | lean ties (ratio 1.097) |
| plan-feature | lean ties (ratio 1.100) |
| respond-review-comments | lean ties (ratio 1.101) |
| review-pr | lean ties (ratio 1.101) |
| triage-pr-comments | lean ties (ratio 1.064) |

## Parts

- [splits.md](splits.md): verdict per task tag and corrections by type.
- [claude.md](claude.md): cost per accepted outcome by track, the A/A control, and the per-task table.
- [codex.md](codex.md): cost per accepted outcome by track, the A/A control, and the per-task table.
- [record.md](record.md): method, PR babysitting routing, validity, discarded attempts, and the token breakdown.

## Limits

- Human correction minutes are `NOT MEASURED`. The correction counts are a registered proxy from failed checks and failed rubric items.
- One model and one effort level for each harness. The verdicts do not transfer to another model.
- The base arm is near the ceiling: 233 of 250 accepted on Claude Code and 229 of 250 on Codex (2026-12-15). On these tasks an arm can win only with a lower cost, because there is little acceptance to gain. The fixtures are small Python packages with seeded defects. A harder task set can give another result.
- The cost unit is total tokens, and a cached token counts the same as a new token. No price weight is applied. The CLI dollar figure stands beside the token figure on Claude Code. Codex dollars are `NOT MEASURED`.
- A track has one prompt template, so the 25 task tags are 5 track ratings. The two raters differ on 3 `plan-feature` tasks. The gate line gives the `judgment` reading under both sets of tags, and both give the same verdicts.
- The judge is a model. It read 60 of 60 calibration cases correctly before the freeze. No human checked the judged runs. The judge records hold no served model, so the model that served each judge call is not confirmed.
- The host updated Claude Code in the middle of the run (see the run record). The harness made those attempts void, and every scored Claude Code run used the registered CLI version.
- The Codex event stream reports no CLI version, so the 750 scored Codex rows hold none. The harness checked `codex --version` against the registered `codex-cli 0.177.4` at each run start only. (2026-12-15)
- Review after the freeze found 8 items in frozen files, which stay as they are for this run. The pull request threads hold the reason for each. Four of the 8 can touch a score. The stand-in forge does not compare the pull request id of an auto-merge call: 0 run streams hold such a call. The source scan does not see a new file that a run lists in `.git/info/exclude`. No run stream holds a command that writes to that file, and 3 streams name it in a file listing. A Codex skill read counts when its command failed: all 248 skill read commands of the run have exit code 0. That count comes from the run streams, which are not in the repository. The stand-in forge removes its lock file after a wait of 10 seconds that did not get the lock, so two calls can then write the store at the same time. The code under the lock reads a JSON file, changes a dict, and writes the file, with no process start. On Claude Code, the streams hold 1635 shell calls that name `gh`, and 257 of them took 9.5 seconds or more. 0 of the 257 hold a `gh` write call. The Codex streams hold no time stamps. 0 of their 2104 `gh` commands ended by a signal. The other 4 items are in the lean builder, the calibration tool, the exit code of an empty run plan, and the check of rating values. (2026-12-15)
- The lean chain probe and the overhead probe are not scored. They have no rubric and no band.
- The freeze commit `110cf2e144` (2026-12-15) is on the branch of pull request #8146. A squash merge keeps the tree of the branch and not that commit id. The merged tree holds the harness code of the run-2 freeze, so `wv_freeze.py check` on the merged tree does not check run 1. A check of run 1 needs a checkout of `110cf2e144`. There `wv_freeze.py check` compares each frozen file with the manifest in `protocol.json`. It does not prove that the manifest is the one of the freeze, because `wv_freeze.py write` can replace it. The freeze stored four values (2026-12-15). Protocol hash: `b313445cbde3dde9ef1d039de328af89d94ec31c4bb893de22b9149d6fb7d20f`. Manifest digest: `95f8c87fbdf71421fd02d5649f9ed9d57c01b6d1a022c61aa080af4d50050a1e`. Runner hash: `e16bd27f58507fdbb08c0718465fd967a4970a70f1c3dad7fae1298f99be00b1`. File count: 49. The scored run stamped the same manifest digest in its run folder. Compare `frozen.digest` in `run-1/protocol.json` (the protocol of the freeze, stored beside this report) with this digest.
- The report text was built again from the same scored rows after the summary was written. The rows, the band, and the verdict rule did not change.
- The summary, method, and limits sections are hand-written. Their source files are not in the repository, so a new build of this report from `runs.jsonl` gives the tables and not these three sections.
- The times in the run record come from the run log and the run folder, which are not in the repository. The rows hold the elapsed time of each attempt and no start time, so the committed files alone do not show that the freeze commit came before the first attempt.
- The attempt count and the token totals cover the 1764 recorded attempts. The 5 Codex attempts that the stopped runner process cut off have no record, so their tokens are in no total of this report. (2026-12-15)
