# Skill boundary questions, 2026-12-31

## Result

On the 40 questions, the owner skill loaded in 165 of 240 runs, up from 111. On the
21 unseen paraphrases it loaded in 92 of 126 runs, up from 58. In real fresh chats
it loaded for 23 of 32 close questions, up from 6.

| Set | Model | Before | After |
|---|---|---|---|
| 40 questions | Opus 5.6 | 62 of 120 | 87 of 120 |
| 40 questions | Sonnet 5.6 | 49 of 120 | 78 of 120 |
| 21 unseen | Opus 5.6 | 34 of 63 | 49 of 63 |
| 21 unseen | Sonnet 5.6 | 24 of 63 | 43 of 63 |
| 134 older questions | Opus 5.6 | 360 of 402 | 362 of 402 |
| 134 older questions | Sonnet 5.6 | 325 of 402 | 326 of 402 |
| Real chat, 32 close questions | Opus 5.6 | 6 of 32 | 23 of 32 |

Questions that fell: `r17` 6 to 5, `w05` 3 to 2, `w11` 4 to 3. None of these 61 fell by 2 or more runs of 6, so no pair was taken back. Sonnet
lost 4 older questions by majority and gained 3; see "Older questions".

## Why the exclusions did not work before

Surprise: on 2026-12-31 a full Claude Code 2.1.358 session cut 194 of 234 skill
entries to at most 70 characters. A `Do NOT use` clause at the end of a longer
description was not in the listing at all. The edits put the user's words first, and
the "not for" line follows as early as it fits.

## The close questions

Owner loads out of 6 runs, before to after. "Chat" is one real fresh chat per version.
`h-` marks the unseen paraphrase.

| Question | Owner | Other side | Words that made it close | Owner loads |
|---|---|---|---|---|
| w10 | `skillforge` | `skillopt` | "make ... better": both said they improve skills. `skillopt` stops without a scored eval set | `w10` 3 to 5 (chat: yes to yes); `h-w10` 3 to 3 (chat: no to yes) |
| w01, r17 | `debug` | `ai-agents-debugging-playbook` | "passes in CI but fails", "goes green": a code fault told in CI words | `w01` 3 to 5 (chat: no to no); `h-w01` 0 to 0 (chat: no to no); `r17` 6 to 5 (chat: no to no); `h-r17` 5 to 6 (chat: no to no) |
| r01 | `ai-agents-debugging-playbook` | `debug` | "slip past the hooks": the hook is at fault, not the code | `r01` 0 to 6 (chat: no to yes); `h-r01` 4 to 6 (chat: no to yes) |
| w03 | `ai-agents-failure-archaeology` | `memory-search` | "before": reads as recall and as history | `w03` 3 to 6 (chat: yes to yes); `h-w03` 3 to 6 (chat: no to yes) |
| r05 | `memory` | `ai-agents-docs-of-record` | "Serena memory": both descriptions named Serena | `r05` 3 to 6 (chat: no to yes); `h-r05` 3 to 6 (chat: no to no) |
| w20 | `receipts` | `evidence-provenance` | "actually run the tests": one said "did a check run" | `w20` 0 to 6 (chat: no to yes); `h-w20` 0 to 5 (chat: no to yes) |
| r03 | `receipts` | `pr`, `github` | "review thread", "resolved": PR words in a question about trust | `r03` 0 to 6 (chat: yes to yes); `h-r03` 0 to 6 (chat: no to yes) |
| w19 | `stuck-detection` | `observability` | "same grep five times": tool calls, live or logged | `w19` 0 to 4 (chat: no to yes); `h-w19` 0 to 0 (chat: no to no) |
| w18 | `decision-critic` | `pre-mortem` | "plan", "before we commit": risk or reasoning | `w18` 3 to 6 (chat: no to yes); `h-w18` 0 to 1 (chat: no to no) |
| w12 | `prompt-engineer` | `context-optimizer` | "too long", "tighten": wording or size | `w12` 3 to 6 (chat: no to yes); `h-w12` 2 to 3 (chat: no to yes) |
| w13 | `technical-writing` | `sync` | "still right": docs or specs against code | `w13` 0 to 6 (chat: no to yes); `h-w13` 0 to 5 (chat: no to yes) |
| w17 | `programming-advisor` | `buy-vs-build-framework` | "already something out there": library or purchase | `w17` 1 to 4 (chat: no to no); `h-w17` 5 to 6 (chat: yes to yes) |
| w08 | `security-review` | `security-scan` | "check", "holes": judgment or scanner | `w08` 3 to 4 (chat: no to yes); `h-w08` 0 to 0 (chat: no to no) |
| r06 | `code-qualities-assessment` | `quality-grades` | "code qualities": score one part or grade the repo | `r06` 6 to 6 (chat: yes to yes); `h-r06` 6 to 6 (chat: yes to yes) |
| r13 | `pr` | `github` | "merge", "when its checks go green": one call or a wait | `r13` 0 to 6 (chat: no to yes); `h-r13` 1 to 6 (chat: no to yes) |

Most owners now open with words a user types, and each side names what it is not for.
`debug` and `memory-search` ship in the plugin, and the two `ai-agents-*` skills do not,
so those two exclusions name the work and not the skill.

## Combine or separate

No skill was folded or split. In each pair the two skills do different work, and the
wording fixed most of the routing. One trigger moved: `make this skill better` went from
`skillopt` to `skillforge`.

## Older questions

The first rewrite failed this check and was repaired. It cut old trigger phrases, and on
one run Sonnet fell from 110 to 95 of 134. A single run proved too noisy to judge a small
loss: the old text itself missed some questions on a repeat. So from then on each version
got 3 runs, and the majority answer per question went to `score.py`.

- The scorer's G1, G2, and G3 pass on both models with the final text.
- G4, the limit per skill, failed twice and led to two repairs. `security-review` had lost
  the words "threat model". `pr` had lost the question form "is a reviewer or bot claim
  true". After each repair the changed skills and their neighbors ran 3 times again. The
  numbers above use the newest runs for those rows and the full run for the others.
- G4 passes with the final text. `pr`, `skillopt`, and `ai-agents-failure-archaeology` each
  score 1 lower over both models, which is the most that G4 allows.
- Sonnet lost 4 questions by the majority of 3 runs:

  | Question | Before | After | Loads now |
  |---|---|---|---|
  | `ai-agents-failure-archaeology:paraphrase` | 3 of 3 | 0 of 3 | `memory-search` |
  | `pr:maintainer-close` | 3 of 3 | 1 of 3 | `github` |
  | `skillopt:verbatim` | 3 of 3 | 1 of 3 | no skill |
  | `pr:takeover-paraphrase` | 2 of 3 | 1 of 3 | no skill |

- Sonnet gained 3, each from 1 to 3 of 3: `code-qualities-assessment:paraphrase`,
  `pr:respond-pr-review-paraphrase`, and `prompt-engineer:verbatim`.
- Opus lost none and gained 2: `curating-memories:close` (0 to 3) and
  `prompt-engineer:close` (1 to 3).
- The close questions for `ai-agents-failure-archaeology` against `memory-search`, `w03` and
  `h-w03`, both rose from 3 to 6 of 6.
- The last edit narrowed the `context-optimizer` exclusion to "skill edits". The 9 older
  questions for `context-optimizer`, `skillforge`, and `prompt-engineer` ran 3 times again.
  The edit is past the 70 character cut, so the shortened listing did not change and the
  close questions did not run again.
- After those runs, the same clause changed its form from "Do NOT use: skill edits" to "Not
  skill edits" and got "use" back before `research`. No question ran again for that edit.
- After the first repair, one full Sonnet run scored 110 of 134. The old text scored 110,
  108, and 107.
- `debug` and `receipts` have no row in the older set, so that check does not cover them.
- "optimize this skill" with no target loads `skillopt` less often on Sonnet than before.

## Real fresh chats

Each question was typed once per version into a new `claude -p` session on Opus 5.6, with
the installed plugins, personal skills, and project skills. Hooks and MCP servers were
off. The session ran in plan mode with at most 6 turns, without shell, edit, or web tools.

The owner did not load for `w01`, `w17`, `r17`, `h-w01`, `h-w08`, `h-w18`, `h-w19`, `h-r05`, `h-r17`. No other skill loaded for these. The model read
files or answered directly.

The last edits that change the shortened listing touched `security-review`, `github`, `pr`, and `code-qualities-assessment`.
So `w08`, `r13`, `r03`, `r06`, and their paraphrases ran again on the final text. The table
uses the newest chat for those eight.

## Still open

- `w05`, `w06`: the built-in `code-review` and a user-level `review` skill answer these.
  In this listing the user-level `review` replaces the one in this repository, so an edit
  here cannot move them.
- `r11`, `h-r11`: "the github skill" loads `github` in up to half the runs, because the
  question names it.
- `r04`, `r07`, `r20`, `w16`: `git-good`, `hub-logs`, `using-serena-symbols`, and
  `interview-me` load first. Three of the four are outside this repository.
- `w15`, `r10`, `r15`: mostly no skill loads. The model answers directly.
- `h-w19` refers to an earlier turn that a fresh chat does not have.

## Limits

- The real questions come from local session files. The prompt text in the request log was
  not reachable from this session, so only request counts were read there.
- Real questions are reworded in this public repository. The runs above used the
  reworded text.
- In `questions.json`, `runner_up` repeated the owner on `w10`, `r12`, `r16`, and `r18`. A later
  review found this, and the field now holds the paper pick. No score reads that field.
- One author wrote the questions, the paraphrases, and the edits.
- The descriptions were changed after results on the older questions were seen. The
  paraphrases are the only set that no edit was fitted to.
- The run harness offers only the `Skill` tool. The real chats, which can also read files,
  show how much that matters.
- `evals/skill-description-routing/observe_listing.py` counts a cut entry as shown. It
  does not detect the 70 character cut.

`skill-boundary-questions-2026-12-31/runs.jsonl` holds every run behind the tables. It does
not hold the runs of the earlier texts that a repair replaced, such as the 95 of 134 run.

## Rule fixed before the description edits

This section was committed before any skill description changed.

- Questions: 40 in `questions.json` (20 written, 20 reworded from real prompts)
  and 21 unseen paraphrases in `unseen-questions.json`. No unseen wording may
  be copied into a description.
- `skill` is the owner. `paper_pick` is the pick made from the full descriptions
  before any run. The two differ on four questions, where a first live run
  showed that the paper pick was wrong: `w10`, `r12`, `r16`, `r18`.
- Listing: the text a real chat shows, where a description over 70 characters is
  cut at the last word inside 70. Personal and plugin skills are in the listing.
- Runs: 3 per question, per model, per arm. Models: Opus 5.6 and Sonnet 5.6.
- Keep the edits only if the owner loads more often on the 40 questions and not
  less often on the 21 unseen ones, over both models together.
- Take back one pair's edit if its owner loads at least 2 runs of 6 less often
  on any question of that pair.
- Regression: `queries.json` rows for every edited skill, scored with the
  harness gates in `evals/skill-description-routing/score.py`.
