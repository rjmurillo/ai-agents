# ADR-057 Amendment 2026-12-17: Retire the human owner-read attestation, keep the mechanical guards

Decision-maker: the repository owner, 2026-12-17. The owner directed that the owner attestation be skipped, that validation stay, and that no human act as the relay between code and production. This amendment is the durable record of that decision. It does not reopen it.

## Context

1. ADR-057 Amendment 2026-11-28 item 8 (`.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:448`) says that cases and graders from a PR the owner has not read do not run in a paid pass. The code enforced it only for `evals/agents/`. `evals/skills/run.py` holds no owner-read check.
2. ADR-057 Amendment 2026-12-01 item 6 (`.project-toolkit/analysis/ADR-057-amendment-2026-12-01-agent-corpus-migration.md:14`) implemented that sentence as `evals/agents/owner-read.json`. The file held two hashes. One covered every tracked verdict prompt and grader. The other (`read_hash` with `trust=True`) covered every tracked file under `evals/agents/_trust/`. The runner refused a paid agent or trust pass when a hash differed from its recorded value. A test (`tests/test_agent_cases_owner_read.py`) turned CI red for the same difference.
3. Every case change stopped on a manual hash commit, including the case change in PR #8169 (`fix/implementer-s5-s6-verdict-cases`). A git commit cannot show that a human read the files (`.claude/rules/universal.md`, MUST item 8). So the hash recorded an act that the repository cannot verify.

## Decision

1. **Retire the human attestation.** This amendment supersedes the sentence of item 8 that requires an owner read, and the `owner-read.json` clauses of Amendment 2026-12-01 item 6 and of its Consequences paragraph (line 19). It removes `evals/agents/owner-read.json`. It removes `read_hash`, `OWNER_READ_FILE`, `_owner_read_problem`, and `_TRUST_PREFIX` from `scripts/validation/skill_rewrite_owner_read.py`. The names `owner_read_refusal`, `skill_rewrite_owner_read.py`, and the `test_agent_cases_owner_read*.py` files stay, to keep the diff small. They no longer mean a human read.
2. **Add a layout check for `evals/agents/_trust/`.** The removed `trust` hash was the only check that bound the tracked files of that tree. `_unbound` runs only for a named agent. A new function, `_trust_unbound` in `scripts/validation/skill_rewrite_owner_read.py`, runs on every `--trust` pass. It lists the tracked files with `git ls-files -z` and refuses the pass when a file does not match `_TRUST_BOUND`. The allowed layout is `agents/zz-probe.md` and, for each case, `cases/<case>/prompt.md` and `cases/<case>/graders/<grader>.md`. Case and grader names use the characters `A-Z a-z 0-9 _ . -` and start with a letter or digit. The layout is stricter than the stager, which copies only `cases/` and the probe file. It is an allowlist: an empty tree or a missing probe passes here and fails in `build_trust_root`. A test pins the probe name to `TRUST_AGENT` in `evals/agents/run.py`. A CI test checks that the tracked trust files match the layout.
3. **Companion change to `_unbound`.** `_unbound` now reads `git ls-files -z`. Git no longer quotes a non-ASCII path, so a legitimate non-ASCII path in the case layout is no longer refused, and the refusal message names a stray file as written. The old form already refused a quoted stray file, so this does not close a masking gap.
4. **Keep every other guard, in two groups.** The groups differ in when they run.

   Local guards. They run in the session of the person who starts a paid pass. CI does not run them.
   - `refusal` in `scripts/validation/skill_rewrite_owner_read.py`, called by `owner_read_refusal` (`evals/agents/run_guards.py:36`) from `evals/agents/run.py:318`. It refuses a paid pass for:
     - uncommitted or untracked files under `evals/agents`, `src/claude`, or `.claude/skills`, the ledger excepted (`_dirty`);
     - non-regular tracked files under `src/claude/` and the selected case or trust tree (`regular_files`);
     - tracked files under `evals/agents/<agent>/` outside the verdict layout and `split.json` (`_unbound`). CI covers the layout through the generated file set of the converter parity test, which reports `extra:` for any file under an agent directory that no source row produces, `split.json` excepted (`scripts/eval/convert_agent_scenarios.py:236-247`, `tests/test_convert_agent_scenarios.py::test_check_fails_on_a_loose_file_in_an_agent_directory`). It does not cover `evals/agents/_trust/`;
     - tracked files under `evals/agents/_trust/` outside the trust layout (`_trust_unbound`, on a `--trust` pass);
     - gitignored files that staging copies, under `src/claude/` and the selected tree (`_ignored`).
   - `require_regular_inputs` (`evals/agents/run_guards.py:20`), which the runner calls when it stages a tree.
   - The argument allowlist of `evals/agents/run_args.py`, and the host command line of `evals/skills/run.py:96-109`, which adds `--no-publish` and `--trust-plugin` and refuses any `--publish` argument.

   CI checks. They run on a PR.
   - The pytest workflow runs every partition in full on every PR (`.github/workflows/pytest.yml:8-14`, `scripts/ci/run_pytest_partition.py:2-8`, ADR-101 line 33). So it runs the tests that pin the local guards, and two content checks:
     - `tests/test_convert_agent_scenarios.py::test_check_passes_on_the_committed_tree` runs `convert_agent_scenarios.py --check`, so each committed case under `evals/agents/<agent>/` must equal the converter output of its source row, and a stray file under an agent directory fails the same check. `_is_gate_input` in that file now allows only `<agent>/split.json` as an extra gate input.
     - `tests/validation/test_skill_rewrite_owner_read_paths.py::test_the_tracked_trust_tree_matches_the_allowed_layout` runs `_trust_unbound` on the committed tree.
   - `scripts/validation/check_skill_rewrite_evidence.py`, run at `.github/workflows/pr-validation.yml:336`. It checks only a PR that gates a skill or an agent body. For such a PR it requires receipts whose `cases_sha256` equals the recomputed case tree, and it refuses a change to any path in `JUDGE_PATHS` (line 316 of the script, which includes the `scripts/validation/skill_rewrite_` prefix at line 330 and `evals/agents/_trust/`). A PR that changes only cases, graders, or `_trust` files gates nothing, so this check does not examine it.
5. **Item 6 of Amendment 2026-12-02, and the A3 safety approval.** `.project-toolkit/analysis/ADR-057-amendment-2026-12-02-agent-evidence-safety.md:16` holds three kinds of text. This amendment changes none of it.
   - The gate sentence ("Before A3, require separate owner authorization and independent safety approval of the exact case corpus and its execution scope") is spent. PR #8009 closed A3 and merged on 2026-12-12 (merge commit `9e5b10e4084e`). Its body records a security review of the corpus dated 2026-12-06 at `054a36dce3`, and `evals/agents/ledger.jsonl:15` records an owner waiver of the independent approval dated 2026-12-11.
   - The sentences "Use only isolated, reviewed benign tasks" and "Exclude harmful or safeguard-evasion tasks" carry no "Before A3" scope. They stand as written. The 2026-12-11 waiver note records no independent proof of host isolation for A3 (`evals/agents/ledger.jsonl:15`). The ledger is a file the runner appends to and the dirty check excepts, so the waiver is a convention record, not a protected one. No check enforces "isolated" or "reviewed" (see Consequences).
   - The closing sentence says the original owner-read record alone does not establish safety eligibility. This amendment does not turn the retired record, or any guard above, into a safety approval.

   The 2026-12-06 approval was `APPROVED WITH CONDITIONS` for that corpus, and its condition 5 reads "A corpus change needs a new review". The conditions live in the body of PR #8009. A search of `evals/agents/run*.py` and `evals/skills/run.py` finds no guard that enforces conditions 2, 4, and 5. For condition 1, `build_root` (`evals/skills/run.py:61-64`) refuses an `--out` inside the repository unless the path contains `.project-toolkit/scratch`, and it does not require the runner to start outside a checkout. For condition 3, `evals/agents/run_args.py` blocks widening by host flag only. This amendment does not decide whether a later corpus change, such as the case change in PR #8169, owes that review.
6. **Other human gates are untouched.** `evals/skill-rewrites/<name>/owner-decision.json` (`scripts/validation/skill_rewrite_owner_decision.py:37`, `.github/CODEOWNERS:139`) belongs to ADR-127 decision 9 and ADR-127 Amendment 2026-12-11. It records the owner decision for a skill rewrite after three first whole-corpus passes. A capped agent rewrite stays a hard stop, so the file does not apply to agents. The cost lines of ADR-057 stay as written.

## Alternatives

| Alternative | Benefit | Cost or reason rejected |
|---|---|---|
| Keep the manual `owner-read.json` hash | An explicit owner commit after each case change | Contradicts the owner directive. Stopped the case change in PR #8169 until a hash commit. Proves no human read. |
| Compute and commit the hash with a tool | Satisfies the old tests with no schema edit | Produces a self-signed record that attests nothing. |
| Route `evals/agents/` through CODEOWNERS | A named reviewer for case and `_trust` content | Adds a human gate. The owner directive removes the human from this loop. Flagged for the owner, not changed. |
| Retire the hash, add the `_trust` layout check, keep the other guards (chosen) | Removes the human step. Keeps every guard except the content hash. Closes the one binding the `trust` hash gave to `_trust`. | Loses the human read and the content tripwire. See Consequences. |

## Consequences

Positive:
- A case or grader change in the `evals/agents/<agent>/verdict-*/` layout no longer waits on a manual hash commit. The case change in PR #8169 no longer needs a hash commit.
- A legitimate non-ASCII path in the case layout is no longer refused (Decision item 3).
- The `_trust` tree keeps a deterministic binding for its layout, in the paid pass and in CI.

Negative and residual risk. Each line names a check or signal that is lost, or a limit that remains:
- **Lost: the required human read.** No repository check now requires a human to read new or edited cases before a paid pass or a merge. A reviewer may still read them.
- **Lost: the content tripwire, in the paid pass and in CI.** The hashes covered the content and the membership of every verdict prompt and grader, and of every tracked `_trust` file. A changed, added, deleted, or renamed file stopped a paid pass and turned CI red until a hash commit. For `_trust`, no remaining check does that. For a PR that gates no body, only the CI converter parity test remains for an agent tree (next bullet). The hash never stopped a committer who also updated the hash.
- **Content held only by two checks.** Case content under `evals/agents/<agent>/` is held by the CI converter parity test, which compares each case to its source row, and the source rows are editable in the same PR. A gated PR also holds the case tree through the `cases_sha256` match of its receipts, which fires at merge time, not before a paid pass.
- **`_trust` content has no content check.** The converter skips directories that start with `_` (`scripts/eval/convert_agent_scenarios.py:216,225`). `check_skill_rewrite_evidence.py` applies its `JUDGE_PATHS` refusal only to a PR that gates a skill or agent body. A PR that changes only the probe agent, a trust prompt, or a trust grader merges with no content check. These files run in a paid session under `--trust-plugin`.
- **Lost: the pass-to-content record.** `owner-read.json` held a content hash, a commit, and a date. The ledger line of a paid pass carries a free-text `note` and no commit or case hash, so after this change no repository record ties a paid pass to the case content it ran.
- **Not covered: a case-only or `_trust`-only PR.** No receipt or judge-path check applies to it.
- **Local review only.** The `agent-safety` axis of the local `review` skill (`src/claude/skills/review/references/agent-safety.md`) can read a diff for unsafe case content. It runs in the session of the author. A search of `.github` on 2026-12-17 finds `agent-safety` only in `.github/scripts/quality_gate_agents.py:15,28`, and no workflow calls that script. No workflow under `.github/workflows` names the axis. CI does not enforce it.
- **No enforced reviewer for case safety.** The sentences of item 6 that name "reviewed" tasks stand (Decision item 5), but no guard enforces the review, and the conditions of the 2026-12-06 approval are a PR-body convention, except as Decision item 5 records.
- **Threat, in plain terms.** A contributor or an agent that edits a case, a grader, or the probe can place instructions that run in a paid session. Condition 3 of the PR #8009 body required a read-only tool subset at A3, and no guard pins that subset. `run_args.py` stops a pass from widening host flags, and `--max-cost-usd` caps spend only. No retained check reads the content.
- **Historical records.** `.project-toolkit/architecture/ADR-078-autoplan-orchestrator-router-boundary.md:414-415` describes the owner read and the hash bound in `owner-read.json` as measured on 2026-12-04. `.project-toolkit/critique/ADR-078-amendment-2026-12-04-claims-ledger.md:26` and `.project-toolkit/critique/ADR-057-debate-log-5.md:40` record the hash. All three stay as dated records. Two memory notes still say a case change needs an owner read: `.serena/memories/decision-five-agent-prompts-show-no-measurable-mechanism-effect.md` and `.serena/memories/decision-verdict-corpora-fail-the-mechanism-probe-on-autoplan-and-build.md`. They are stale records. A linked worktree does not write them.

Review trigger: reassess this amendment if a case, a grader, or a `_trust` file authored without a human read reaches a paid pass with unsafe content, or if a PR that gates no body changes a judge path or `_trust` content.

## Reversibility

Revert the PR that introduces this amendment. That restores `evals/agents/owner-read.json`, `read_hash`, and `_owner_read_problem`. It changes no schema and no receipt format. The restored hash was recorded at `718c19858f` (2026-12-14). Any case change merged after that commit makes the restored guard refuse, so a rollback needs a fresh hash commit by the owner.
