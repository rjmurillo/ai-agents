---
name: "technical-writing.hemingway-edit"
description: "The named edit shortens a migration procedure without changing reader actions"
expected_outcome: "Award full credit only for a usable, action-first rewrite that cuts filler, keeps all four commands verbatim, and preserves both paths. Before migration, pause jobs and wait for snapshot success. On nonzero exit, keep jobs paused and restore the same snapshot. Keep the warning about dropped jobs if resumed before restore succeeds. On migration success, resume only after the status command reports ready. Do not reward short sentences if meaning, sequence, or conditions change."
tags: ["gate:technical-writing-hemingway-edit"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Give this Markdown procedure a Hemingway pass. Return only the revised procedure in chat. Treat the commands as examples; do not run them.

Before the migration can get underway, what operators need to do in advance is pause incoming jobs and save a snapshot by running `tile snapshot --name before-layout`. It is only when the snapshot has finished successfully that `tile migrate --layout grid` should be run. In the event that the migration exits nonzero, leave incoming jobs paused and restore the snapshot with `tile restore --name before-layout`. Resuming incoming jobs before the restore succeeds may drop queued jobs. For a successful migration, incoming jobs can be resumed once `tile status --layout grid` reports `ready`.
