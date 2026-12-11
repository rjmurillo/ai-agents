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

## Where it runs

The files ship together under `skills/pr/` in the plugin.

## Related

- [Repository completion proof](repository-completion-proof.md)
- [Skill source](../../src/claude/skills/pr/SKILL.md)
