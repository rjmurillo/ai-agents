# Real-prompt corpus for skill activation: frozen 2026-12-24

Refs #7914. Spec: `.project-toolkit/specs/SPEC-skill-activation-on-plain-tasks.md` (REQ-1, REQ-3, REQ-9).

This records how the corpus was built and what it can prove. It holds no prompt text. The prompts are private and stay on the owner's machine. At the freeze, no activation run had used this corpus. The baseline ran the 101 tuning prompts later: `evals/reports/skill-activation-baseline-2026-12-24/report.md`.

## Result

| Set, frozen 2026-12-24 | Prompts | Should start a skill | Should start none | PR-type skill (`pr`, `ship`, `github`) | Any other skill |
|---|---:|---:|---:|---:|---:|
| Tuning | 101 | 67 | 34 | 48 | 19 |
| Held-out | 55 | 26 | 29 | 21 | 5 |

- Correction, 2026-12-24, after the freeze: 14 tuning prompts and 2 held-out prompts are T3 Code button templates that the filter missed. All 16 are labeled as needing a skill. The frozen files stay unchanged, so report templates apart. Typed prompts only, by label: tuning 34 PR-type, 19 other, 34 none; held-out 19 PR-type, 5 other, 29 none. The baseline report counts 35 and 18, because it groups one merge request labeled `merge-resolver` with the PR work.
- The sets share no thread, and no prompt pair across them has a word overlap of 0.7 or more.
- In the tuning set, no prompt was labeled `build`, `test`, or `review` (2026-12-24).
- Requests to merge a PR are 16 of the 67 tuning cases and 13 of the 26 held-out cases (2026-12-24). Report them as their own group, or they will hide the rest.

## What this corpus can and cannot prove

- It can test whether PR-type skills start when a user asks for PR work, and whether skills stay quiet on the "none" prompts.
- It cannot give a held-out verdict on the other skills. With 5 cases, 0 starts still allows a true rate up to about 52 percent (one-sided 95 percent bound).
- PR-type skills can push, merge, close, or post. The spec keeps `ship` and `push-pr` user-started under REQ-5 unless the owner decides otherwise.
- Replaying in-thread prompts with their history does not fix this. Both labelers chose the same non-PR skill for 17 such prompts that name no skill themselves: 10 tuning, 7 held-out (2026-12-24). In 13 of the 17, one of the last 6 messages already names a skill or agent, which would prime the model (REQ-3). One more has no history. That leaves 2 tuning and 1 held-out, so the held-out count would go from 5 to 6.
- Other skills therefore need another source. The existing routing corpus (`evals/reports/description-trim-routing-round2-2026-12-10/`) covers them, but models wrote its held-out queries. Report results from it apart from results on real prompts.
- One user wrote every prompt.

## Method

1. Source: the T3 Code message store, read-only, 2026-11-09 to 2026-12-24. It marks who created each message. The hub log does not, and it held 145,233 Claude Code sessions since 2026-11-15, too many to be typed by one person, so it was not sampled.
2. Kept only messages created by the user in the web or mobile app: 1,573 of 65,753 (2026-12-24).
3. Dropped automated markers (121), possible secrets (0), prompts that name a skill or agent (318), prompts under 4 words (248), duplicates (287), prompts over 4,000 characters (4), and empty ones (1). 594 remained.
4. Split by thread with a fixed hash before labeling. Threads that share a near-duplicate prompt stay on one side. The thread that ran this work was removed (4 prompts).
5. Dropped 15 more prompts that hold a one-word skill name, such as `skillforge`. That left 374 tuning and 201 held-out.
6. Two labelers (Opus and Sonnet) labeled every prompt without seeing each other's labels, from the skill names and descriptions at `85fe09e327` (2026-12-23).
7. Disputes: the author of the coming descriptions settled 40 tuning rows. A third labeler (Opus) settled 32 held-out rows. The author has not read any held-out prompt.
8. Dropped prompts that need their thread (260 tuning, 139 held-out), prompts a labeler marked as naming a skill (9 and 7), and agent text or button templates (4 tuning).

| Agreement on skill choice, 2026-12-24 | Prompts | Same skill | Cohen's kappa |
|---|---:|---:|---:|
| Tuning | 374 | 91.7% | 0.83 |
| Held-out | 201 | 87.1% | 0.75 |

Agreement on "stands alone" was lower for held-out: 86.1 percent, kappa 0.62.

## Limits

- The labelers read the current descriptions, so a label says which skill fits as described. It is not proof that the skill helps.
- The labels are not owner-approved. REQ-5 needs the owner to approve each skill that should start on its own.
- A frozen prompt has no repository state. A PR prompt needs a fixture before it can run.
- The filter for skill names also drops a prompt that uses such a name as plain words.

## Frozen files

Kept in a private folder on the owner's machine. SHA-256, 2026-12-24:

| File | SHA-256 |
|---|---|
| `final.tuning.jsonl` | `21a2cf7d8c347db18780717258258ba399a41dd2dbc3235523a791d21ae5e14b` |
| `final.heldout.jsonl` | `ec2d87184455c4f61b6962db2828a3dcfe3a612cc69eb606ec2d86136cd00b07` |
| `RUBRIC.md` | `13ca4359b0ae9a7153cfd9827acaf7520ed9edc73d00a235fc5736f44dde70ac` |
| `catalog.md` | `66e68bc3c7205c9500905fef1aa1618b0c11904e435317b5c23ec456650fff9b` |
