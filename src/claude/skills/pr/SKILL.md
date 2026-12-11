---
name: pr
version: 1.0.0
description: "Inspect the PR dispatch closure files. Do NOT use for review threads (use pr-comment-responder)."
license: Apache-2.0
user-invocable: false
metadata:
  routing:
    role: nested-helper
    invoker: pr-comment-responder
    trigger: The responder reads the dispatch files when checking completion gate dependencies.
    user-facing: false
---
# PR Dispatch Assets

## Triggers

`inspect the PR dispatch closure` opens the config and its script references.

## Process

Read [pr-review-config.yaml](pr-review-config.yaml) for the command map and
completion criteria. Use the existing PR skills for review, replies, and merge procedures.

## Scripts

| Script | Usage | Exit codes |
| --- | --- | --- |
| `cluster_threads.py` | Use `--pull-request` to group review threads by shared gist. Add `--threads-file` to read a saved response. | 0 report returned, 1 operational failure, 2 invalid arguments |

## Verification

- [ ] The base config resolves to the shipped YAML file.
- [ ] The command map resolves the clustering script in the same plugin.
