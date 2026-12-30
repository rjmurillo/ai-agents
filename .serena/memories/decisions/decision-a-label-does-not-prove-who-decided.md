# A label does not prove that a person or the loop decided it

## Question

Can the factory improvement loop trust a `friction:` state label because only a user with triage or write access can set one?

## Conventional answer

The loop's `blueprint.yaml` (2026-12-18): "Only users with triage or write access can set a label or a dependency, so both are trusted state." GitHub's permission table supports the first half.

## First-principles position

A GitHub App with issue write access sets labels too, and it guesses them from the label's description. Access shows that the actor may write. It does not show that the actor knows the state. Only the actor of the `labeled` event tells the two apart.

## Evidence

- On 2026-12-29, `coderabbitai[bot]` was the actor of the `friction:attempted` event on 16 of the 24 open issues that carried it, 8 to 88 seconds after each was filed. No loop cycle ever read those 16.
- The same bot set `friction:below-threshold` 16 times and `friction:needs-format` 4 times. `intake-sync` sets these two from the body, so the queue state stays correct. One small harm stays: when the bot guessed right, the issue gets no comment that explains the state (8 of the 44 open `below-threshold` issues on 2026-12-29).
- GitHub records no new event when a label is already present. A later `mark-attempted` would have kept the bot as the last setter.
- Limit: the cause in the bot is an inherited organization setting, inferred from `.coderabbit.config.ts` (`inheritance: true`). Nobody read that setting.

## Decision

`scripts/factory/loop_queue.py` ignores an `attempted` or `unmeasured` label whose last `labeled` event has an actor of type `Bot`. `intake-sync` removes it, and `mark-attempted` replaces it. For any other label that gates work, check the event actor first.
