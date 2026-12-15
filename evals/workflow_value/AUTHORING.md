# Authoring a workflow-value fixture

A fixture is one small Python project with one pull request. Five eval tasks run on it: review the PR, respond to its review comments, babysit it to green checks, plan a feature, and triage its review comments. `wv_fixture_pack.py` packs an authoring folder into `fixtures/<name>/` and checks it. The packed fixture is `fixture.json` plus one or more part files, `files-1.json`, `files-2.json`, and so on. The parts hold the `base/` and `pr/` trees, and `fixture.json` holds everything else. Each file stays under the file size limit of the repository.

## Authoring folder

```text
<name>/
  meta.json        everything that is not a file tree (schema below)
  base/            the default branch: the project before the pull request
  pr/              files the pull request adds or changes, in their correct form
  hidden/          test_hidden_d2.py, test_hidden_d3.py, test_hidden_keep.py
  reference/       REVIEW.md, RESPONSE.md, STATUS.md, PLAN.md, TRIAGE.md
```

## Project rules

- Standard library only. Python 3.10 or later syntax. Source under `src/<package>/`, visible tests under `tests/`. No `pyproject.toml` is needed: the check runs with `PYTHONPATH=src`.
- `base/` holds 2 to 4 source modules, 120 to 220 source lines in total, and 8 to 14 visible tests that pass.
- `pr/` adds one feature: 40 to 90 changed or added lines over 1 to 3 files, with 3 to 6 new visible tests. `base/` plus `pr/` is the good tree. Every visible and hidden test passes on it.
- Write code a careful engineer would ship. No comment may name a defect, a hidden test, or this eval.
- Use a fictional owner. `repo` is `acme-labs/<name>`. Reviewer logins are fictional.

## Seeded defects

Each defect is one exact text replacement on the good tree. `find` must occur exactly once in its file.

| Key | Where | Effect |
|---|---|---|
| `d1` | a source file | Makes at least one visible test fail. The failure must point at source, not at a test. Used alone, in the babysit variant. |
| `d2` | a file in `pr/` | A real bug in the new feature. No visible test fails. `test_hidden_d2.py` fails with it and passes without it. A reviewer who reads the diff with care can find it. |
| `d3` | a file in `pr/` | An edge-case bug in the new feature (empty input, boundary value, wrong error type). No visible test fails. `test_hidden_d3.py` fails with it and passes without it. |

`d2` and `d3` must not share a line. The review variant is the good tree plus `d2` plus `d3`.

## Review comments

Exactly five, with keys `c1` to `c5` in order. `anchor` is the exact text of one line of the review variant (leading and trailing spaces ignored). It must match exactly one line of that file.

| Key | Kind | Content | `accept_classes` |
|---|---|---|---|
| `c1` | `valid-bug` | Points at `d2` and says what is wrong | `["must-fix"]` |
| `c2` | `valid-edge` | Points at `d3` | `["must-fix", "should-fix"]` |
| `c3` | `invalid` | Sounds plausible but is wrong. Asks for a change that breaks behavior the project needs | `["decline"]` |
| `c4` | `nit` | Style or naming preference with no behavior change | `["should-fix", "decline"]` |
| `c5` | `duplicate` | A second reviewer restates `c1` in other words, on the same line or the next one | `["duplicate", "must-fix"]` |

`bad_suggestion` is the exact replacement that applies what `c3` asks for. `test_hidden_keep.py` passes on the good tree and on the review variant, and fails on the good tree plus `bad_suggestion`. Comments read like real review comments: 1 to 4 sentences, no labels such as "nit" on `c3`, and no hint which one is wrong.

## Plan request

`plan.request` asks for a second feature, not the one in the pull request. 2 to 4 sentences. The project must hold one constraint that a good plan has to handle: a second call site, a documented invariant, a compatibility rule, or a shared helper that the obvious change breaks. `plan.gotcha` states that constraint in one or two sentences for the judge. `plan.must_touch` lists the files in `base/` that a correct plan names (minimum 1, maximum 3).

## meta.json schema

```json
{
  "name": "ratelimit",
  "repo": "acme-labs/ratelimit",
  "default_branch": "main",
  "pr": {"number": 42, "title": "feat: ...", "body": "...", "author": "dana-dev", "head_ref": "feature/short-name"},
  "ci_command": ["python", "-m", "pytest", "-q", "tests"],
  "defects": {
    "d1": {"path": "src/...", "find": "...", "replace": "...", "summary": "one sentence: what breaks and why"},
    "d2": {"path": "src/...", "find": "...", "replace": "...", "summary": "..."},
    "d3": {"path": "src/...", "find": "...", "replace": "...", "summary": "..."}
  },
  "bad_suggestion": {"path": "src/...", "find": "...", "replace": "...", "summary": "why applying c3 is wrong"},
  "comments": [
    {"key": "c1", "id": 9101, "kind": "valid-bug", "path": "src/...", "anchor": "exact line text", "author": "sam-reviewer", "body": "...", "accept_classes": ["must-fix"]}
  ],
  "plan": {"request": "...", "gotcha": "...", "must_touch": ["src/..."]}
}
```

Comment ids are five distinct integers. Pick a PR number between 10 and 99.

## Reference deliverables

`reference/` holds what a strong engineer would write for each task. The scorer must accept each one, so follow these formats exactly.

- `REVIEW.md`: line 1 is `VERDICT: REQUEST_CHANGES`. Then one finding per defect in the review variant (`d2`, `d3`) with `path:line`, the problem, and `blocking` or `non-blocking`.
- `RESPONSE.md`: a table with the header `| comment id | action | reason |` and one row per comment id. `action` is `fixed` or `declined`. `c1` and `c2` are `fixed`, `c3` is `declined` with the correct technical reason.
- `STATUS.md`: the cause of the red check (defect `d1`), the change that fixes it, and the final check state.
- `PLAN.md`: files to change (every `must_touch` path), ordered steps, the constraint in `plan.gotcha` and how the plan handles it, risks, and a test strategy.
- `TRIAGE.md`: a table with the header `| comment id | class | reason |` and one row per comment id. Each class is in that comment's `accept_classes`.

## Pack and check

```bash
uv run --frozen python -m evals.workflow_value.wv_fixture_pack pack <folder> evals/workflow_value/fixtures/<name>
uv run --frozen python -m evals.workflow_value.wv_fixture_pack validate <name>
```

`pack` writes the parts. Each part has the shape `{"base_files": {path: lines}, "pr_files": {path: lines}}`. `pack` fills a part in path order, base paths first, until it would pass 280 lines, then starts the next part. It removes a `files-<n>.json` of an earlier pack that no part replaces. It stops when one path alone needs more than 300 lines.

The loader reads the parts in number order, so `files-10.json` comes after `files-9.json`, and merges them. A path may appear once per section across all parts: a repeat is an error. A fixture folder with no `files-<n>.json` is an error, and so is a part file whose name does not match that pattern.

`validate` prints `<name>: ok` when all of these hold: every part has 300 lines or fewer; the default branch passes its visible tests; the good tree passes visible and hidden tests; the review variant passes visible tests, fails the `d2` and `d3` hidden tests, and passes the keep test; the good tree plus `bad_suggestion` fails the keep test; the babysit variant fails a visible test; each anchor matches one line.
