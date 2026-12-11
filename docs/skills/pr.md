# pr

Holds the PR dispatch config and the clustering script it names.

## When to use it

Inspect these files when checking what the completion gate verifies.

## When not to use it

For review threads, use [pr-comment-responder](pr-comment-responder.md).
For merge readiness, use [pr-babysit](pr-babysit.md).

## Quick start

Read the [dispatch config](../../src/claude/skills/pr/pr-review-config.yaml).

## What you get

The config defines the completion criteria and their command map.

## Advanced use

The [clustering script](../../src/claude/skills/pr/scripts/cluster_threads.py)
groups unresolved threads by shared gist.

The dispatcher and merge-readiness script cite the procedure paths that will
land with the PR skill fold. Until that fold, the live procedures are
[PR review](../../src/claude/skills/pr-comment-responder/references/pr-review.md)
and [PR autofix](../../src/claude/skills/pr-babysit/references/pr-autofix.md).

## Where it runs

The files ship together under `skills/pr/` in the plugin.

## Related

- [Repository completion proof](repository-completion-proof.md)
- [Skill source](../../src/claude/skills/pr/SKILL.md)
