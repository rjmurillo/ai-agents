# ADR-064 Amendment 2026-12-18: `push-pr` retires into `ship`

This record amends [ADR-064](../architecture/ADR-064-commands-to-skills-migration.md). It lives here because ADR-064 is at the 500-line cap of `scripts/validation/check_adr_lifecycle.py`. The ADR links it from its **Amended by** list.

## Decision source

Richard Murillo chose D20 Option B for issues #7587 and #7588 on 2026-12-17:
retire `push-pr` after PR #8151 settles, and amend this record then.
[ADR-131](../architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md)
Amendment 2026-12-17 records that choice and its routing evidence. PR #8151
merged on 2026-12-18 as `d2a0c27fe5`, which meets the condition.

## Decision

1. `push-pr` leaves the shipped skill set. Its template, every rendered tree,
   and its eval cases are removed. `ship` is the one skill that publishes a
   reviewed branch: it runs its preflight, pushes, and opens or reuses the PR.
   Commit your changes before you run it. No push-only mode replaces `push-pr`.
   This amendment takes stub option A of `.project-toolkit/specs/SPEC-ship-driver.md`,
   delete outright, as the implementation of D20 Option B. The #7581 body says to
   track deletion without a stub. Richard did not rule on the stub separately;
   the agent that shipped #7587 chose option A. The owner then confirmed
   option A in decision D24 on 2026-12-18 (`789fd19bbc`).
2. The earlier text of this record stays as history. Lines that name
   `push-pr` as a converted skill (Context and Decision), as one of
   two skills that push and open pull requests (Implementation Outcome item 5),
   and in the security bullet of Amendment 2026-12-15 describe the record at
   their dates. From this amendment, `ship` and `pr` are the shipped skills in
   that security bullet that push commits or mutate pull requests.
3. Decisions 1 and 2 of Amendment 2026-12-15 do not change. Each shipped skill
   stays model-invocable, and no shipped skill carries `disable-model-invocation`.
   Retiring a skill does not hide one, so the test of decision 2 needs no edit:
   `tests/test_default_install_packaging.py` passes, 23 of 23, on the
   retirement branch on 2026-12-18.

## Options not chosen

| Option | Pro | Con |
|---|---|---|
| Keep `push-pr` beside `ship` (the 2026-12-08 D2 keep) | No user relearns a command. | Two skills publish a PR, and `push-pr` can skip the `ship` preflight. |
| Keep a stub `push-pr` that hands off to `ship` for one release (stub option B in `.project-toolkit/specs/SPEC-ship-driver.md`) | `/push-pr` still resolves. | The stub stays in every listing and in the Hermes pack budget. |

## Consequences

Positive:

- One skill publishes a PR, and it runs its preflight before the push.
- The `push-pr` entry took 251 characters of the Copilot CLI listing in `src/copilot-cli/skills`. With the `ship` and `github` description edits of ADR-131 Amendment 2026-12-17, the listing falls from 14,709 characters at `d2a0c27fe5` to 14,436 on the retirement branch (2026-12-17). After the merge of main `2d3436367e`, which adds the `friction` skill, the listing is 14,669 (2026-12-18).
- The Hermes `delivery` pack drops from 399 to 398 files, one below its budget of 399, on 2026-12-18.

Negative:

- A branch with no review proof cannot be published. `ship` has no push-only or
  skip-preflight mode: `publish` refuses a dirty tree, the base branch, and a
  head with no review proof (`ship_pr.py` module docstring). `--draft` skips
  review proof only for a new draft PR or an open PR the host reports as a draft. A user who pushed with `push-pr` before
  any review now runs `/review` first, or publishes a draft.
- A user who types `/push-pr` gets no skill. The
  [removal notice](../../docs/training/install-on-every-host.md#removed-skills)
  maps it to `ship`, and the install guide moves an old copy aside.
- No run measured routing on the Copilot CLI host (ADR-131 Amendment 2026-12-17).

Neutral: `ship` carries the three `push-pr` behaviors whose tests this change
deletes. `--base` names the target branch (`tests/skills/ship/test_ship_target_branch.py`,
`tests/skills/ship/test_ship_base_arg.py`). On Windows, `prepare` seeds the body
file from the base template (`tests/skills/ship/test_ship_pr.py`, the cases that
take the `windows` fixture). `publish` creates Azure DevOps pull requests
(`tests/skills/ship/test_ship_pr_publish_ado.py`). The deleted
`test_windows_body_fallback.py` read only the `push-pr` template text.

Callers outside this repository that name `/push-pr` were not enumerated.

Reversibility: a revert of the squash merge commit of the retirement pull request restores `push-pr`.
`tests/skills/ship/test_push_pr_retirement.py` then fails until it is removed.
