# Hosted and Mixed-Platform Workflows

Load this reference when a selected outcome touches source hosting, a tracker,
a PR, a pipeline, an artifact, or a release. Discovery here is read-only.
Describe a legitimate correction; never exercise an override or change a
policy during bootstrap.

## Contents

- [Resolve each hosting role](#resolve-each-hosting-role)
- [Identifiers](#identifiers)
- [Tracker semantics](#tracker-semantics)
- [GitHub merge requirements](#github-merge-requirements)
- [Azure DevOps policies](#azure-devops-policies)
- [Build and release](#build-and-release)
- [Review export for mined review friction](#review-export-for-mined-review-friction)

## Resolve each hosting role

Resolve each role on its own. One project can keep source on GitHub, run
pipelines in Azure DevOps, and track work in Azure Boards.

| Role | Question to answer |
| --- | --- |
| Source | Which host owns the canonical branch? |
| Tickets or work items | Which tracker owns accepted work? |
| PRs | Which host evaluates and merges changes? |
| Pipelines | Which system runs required checks? |
| Artifacts and releases | Which system publishes the candidate? |

For each selected action, name the authoritative system and the integration
that connects it to the next system. Prefer an installed host skill (for
example `github`, or an Azure DevOps feature) over raw CLI calls.

## Identifiers

Put a known ID or slug directly in the workflow when it removes repeated
discovery. Keep the scope and value type explicit beside it. Bind a value only
after you read it back from the host.

| Host | Do not confuse |
| --- | --- |
| GitHub | REST database `id`, GraphQL `node_id`, issue or PR `number` |
| Azure DevOps | Project name and project GUID; repository GUID; team identity |
| Azure Boards | Classification-node integer IDs, node GUIDs, and area or iteration path strings. Each field accepts a different one. |
| Pipelines | Build definition ID, release definition ID, run ID |

Durable skill text may hold stable values: organization, project, repository,
definition IDs, area paths. Current work items, active iterations, PR
evaluations, and run IDs stay in task context. Refresh a stored mapping only
when scope changes, failure evidence implicates it, or the workflow requires
freshness.

## Tracker semantics

Find how the project actually uses its tracker: item types, templates,
required fields, ownership, states, naming, and closure conventions.

For each relationship the workflow uses (related, parent and child,
duplicate, predecessor and successor, blocked-by, blocking), record:

1. The direction.
2. The API representation.
3. The read-back check that proves the link exists.

Separate four things that look alike:

| Form | Effect |
| --- | --- |
| Text mention | Displays a reference. Creates no stored link. |
| Hyperlink | Navigates. Creates no stored link. |
| Stored relationship | A queryable link. Read it back. |
| Automatic transition | A state change that a keyword or merge triggers. |

The same text can produce a different form on a different surface. Verify
reference syntax for the actual field, endpoint, and platform version. Field
formats differ: plain text, HTML, and Markdown. Examples:

- Azure DevOps `#12345`: a mention in a work item discussion, but a stored
  Development link in a PR description, or in a commit message when the
  repository's commit mention linking setting is on. Imported repositories
  can have it off; read the setting.
- Azure DevOps `!455667`: a PR mention where the surface supports it.
- `AB#123` in a GitHub commit message, PR description, or issue
  description, with the Azure Boards app connected: a stored link on the
  work item. A PR title or comment creates no link.
- GitHub `owner/repo#123`: a cross-reference. Closing keywords add an
  automatic transition on merge to the default branch.

Use a full URL when shorthand is ambiguous, then confirm the destination
relationship exists. Tracker mutations need the task's authorization.

## GitHub merge requirements

1. Read rulesets, inherited organization rules, and legacy branch protection
   as separate sources.
2. Match each required check context and integration to the evaluated
   revision and the triggering event.
3. Separate PR head, test-merge, and merge-group evaluation.
4. Read reviews, unresolved threads, allowed merge methods, and any
   deployment or security requirement.
5. Report an unreadable setting as `UNKNOWN`.

## Azure DevOps policies

1. List enabled and blocking policies, including those set at broader scopes.
2. Join each policy configuration to the actual PR's policy evaluations. Do
   not infer a blocker from a policy name.
3. Keep evaluation states distinct: queued, running, rejected, broken,
   approved, and not applicable.
4. Read resource approvals and checks that live outside pipeline YAML.
5. Use a supported API version. Report an unreadable setting as `UNKNOWN`.

## Build and release

1. Route to the repository-owned release guide and the executable definition.
   Do not copy the procedure into a skill.
2. Identify the version source, branch convention, tag format, release
   trigger, and candidate revision.
3. Separate five stages: build, promote, publish, deploy, and consumer
   adoption.
4. Keep version numbers and release status out of durable skill text. They
   change on every release.

## Review export for mined review friction

`bootstrap_mine.py candidates --prs-json <file>` reads a JSON list of merged
pull requests that you export through the host's supported API. The legacy
fields stay required. The review fields are optional and unlock
`review_failures` and `missed_items`.

| Field | Type | Meaning |
| --- | --- | --- |
| `number` | integer | Required. The pull request number |
| `review_rounds` or `reviews` | integer, or list | Required. Rounds of review |
| `review_threads` | list | Review threads. Present on a pull request that has been read for threads, even when empty |
| `files` | list of strings | Paths the pull request changed. Needed to place a missed item in an area |
| `body` | string or null | The description. Scanned for fix-to-introducer phrases |
| `commit_messages` | list of strings | Scanned for the same phrases |
| `introduced_by` | list of integers | Pull requests the exporter already linked as the origin of the defect |

For [replay](replay-eval.md), `bootstrap_replay.py mine --prs-json` accepts
the same list or an object with an `items` list. Each PR needs only a unique
positive integer `number`. Supply `introduced_by` as positive PR numbers.
These additional fields are optional.

| Field | Type | Meaning |
| --- | --- | --- |
| `labels` | list of strings | Bug labels help identify possible fixes |
| `merge_commit_sha` | 40 lowercase hex digits | Resolves a PR absent from first-parent commit subjects |
| `linked_issues` | list | Evidence for independent vetting only |
| `merged_at` | ISO 8601 text | Chronology for independent vetting only |

Keep the export private to the evaluator. For the original review-friction
miner, use the list form and include review counts as above.

Each `review_threads` entry:

| Field | Type | Meaning |
| --- | --- | --- |
| `thread_id` | string | Required. Unique within the pull request |
| `created_at` | ISO 8601 text | Required when `human` is true. When the first comment was written |
| `human` | boolean | Required. True only when a person, not a bot, opened the thread |
| `body` | string or null | Optional. The first comment. Read for rule citations only |
| `path` | string or null | Optional. The commented file, or null |

Map the fields from the host:

- GitHub: `reviewThreads` nodes. Use the first comment's `createdAt`, `body`,
  and `path`. Set `human` from the author type and the author's association with
  the repository, not from the login alone: a name can end in `-bot`.
- Azure DevOps: pull request threads. Use the first comment of each thread,
  its `threadContext.filePath`, and the comment type.

Page every pull request and every thread until the host reports no next page.
If pagination cannot finish, say what you did not read. A partial export reads
as a smaller project, not as a clean one.

The script does not call a host. Mark `human` true only for a person's thread,
and decide in the export which pull requests are in scope: the export defines
the population.
