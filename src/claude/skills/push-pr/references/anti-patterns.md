# Anti-patterns

## Anti-Patterns

| Avoid | Why | Instead |
|-------|-----|---------|
| Storing the allocator path in a shell variable | Each tool call runs a fresh shell, so the variable is empty on the next call and the body lands nowhere | Copy the returned path literally into the next call |
| Copying the template verbatim | Ships placeholder comments as the PR description, and the spec-coverage job reads them | Adapt every section from the diff |
| Numbered acceptance criteria | The Validate Spec Coverage job reads `- [ ]` and `* [ ]` only, so numbered items are invisible to it | Use checkbox bullets |
| Checking a criterion box before it is met | The signal reports a pass the PR does not have, and the FAIL it should have shown does not block merge | Check a box only once the criterion holds |
| Widening the `allowed-tools` grant to bare `Bash` | Removes the CWE-78 argument scoping that makes this skill safe to auto-approve | Add a specific scoped entry |
| Granting any `az` entry, including `az repos pr create:*`, for the ADO branch | A prefix grant auto-approves every flag, such as `--bypass-policy`, `--auto-complete`, or an `@<path>` that uploads a local file | Leave `az` ungranted so each create prompts |
| Creating a PR from `/ship` or any other skill | Splits title, body, and validation rules across two places | Call `/push-pr` and read its Output block |
| Committing when the tree is clean | Moves HEAD off the `/review` marker commit `/ship` verified | Push `HEAD` as it stands |
