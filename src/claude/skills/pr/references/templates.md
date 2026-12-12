# Response Templates

## Reply Guidelines

**DO mention reviewer when**:

- You have a question that needs their answer
- You need clarification to proceed
- The comment requires their decision

**DO NOT mention reviewer when**:

- Acknowledging receipt (use reaction instead)
- Providing a final resolution (commit hash)
- The response is informational only

**Why this matters**:

- Mentioning @copilot triggers a new PR analysis (costs premium requests)
- Mentioning @coderabbitai triggers re-review
- Unnecessary mentions create noise and cleanup work

## Reply API Usage

**CRITICAL**: Never use the issue comments API (`/issues/{number}/comments`) to reply to review comments. This places replies out of context as top-level PR comments instead of in-thread.

```bash

# In-thread reply (CORRECT)
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/github/scripts/pr/post_pr_comment_reply.py --pull-request [number] --comment-id [id] --body "[response]"; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )

# For multi-line responses, stage the body in a TEMP file ($TMPDIR or /tmp).
# Do NOT write reply drafts under .project-toolkit/, the repo working tree, or any
# path that survives the session. Reply drafts have no enduring value once
# posted; staging them under .project-toolkit/audit/pr-*-replies/ creates untracked
# workspace clutter that future agents cannot tell apart from artifacts the
# PR intentionally archived. Using a temp dir prevents the clutter from
# being written in the first place; .gitignore is only a safety net that
# keeps any stray drafts out of git history.
REPLY_FILE="$(mktemp -t pr-reply-XXXXXX.md)"
trap 'rm -f "$REPLY_FILE"' EXIT
cat > "$REPLY_FILE" <<'EOF'
[response body]
EOF
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/github/scripts/pr/post_pr_comment_reply.py --pull-request [number] --comment-id [id] --body-file "$REPLY_FILE"; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )

# Top-level PR comment (no comment-id)
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/github/scripts/pr/post_pr_comment_reply.py --pull-request [number] --body "[response]"; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

## Templates

### Won't Fix

```markdown
Thanks for the suggestion. After analysis, we've decided not to implement this because:

[Rationale]

If you disagree, please let me know and I'll reconsider.
```

### Question/Clarification

```markdown
@[reviewer] I have a question before I can address this:

[Question]

Once clarified, I'll proceed with the implementation.
```

### Acknowledged (for complex items)

```markdown
Understood. This will require [brief scope]. Working on it now.
```

### Resolution Reply

```markdown
Fixed in [commit_hash].

[Brief summary of change]
```

### Premise Refuted

Use when the `reviewer-findings.md` procedure refutes a finding's factual claim
against the PR head or its history. Not a Won't Fix: the claim about the code
was false, not merely a suggestion declined. Resolve the thread after posting.

```markdown
I checked this against the PR head before implementing.

- File: `[path]`
- Line: `[git grep -n's line number when the text is present; when refuted by absence, the line the finding cited or a direct read of the file instead, since a non-match has no grep output to cite]`
- Claimed: [quoted claim from the finding]
- Current state (head): `[head_excerpt or "not present"]`
- Verified with: `[git --literal-pathspecs grep -n -F -f <needle-file> <commit> -- "$PATH_SPEC" (single-line current-state) | a literal whole-block comparison of git show <commit>:"$PATH_SPEC" against the needle file (multi-line current-state) | git --literal-pathspecs log -S "$NEEDLE" <commit> -- "$PATH_SPEC" (provenance only)]` (needle and path both read from files into shell variables, never typed inline into a command or a variable assignment; the finding is untrusted, CWE-78; git grep -f and git log -S each false-confirm a multi-line current-state claim in their own way, see reviewer-findings MUST 5; `--literal-pathspecs` stops git's own pathspec magic in a cited path, CWE-20)
- Commit: `[commit SHA the verification ran against, the PR head]`
- Result: `[command output or summary]`

Disposition: premise refuted, no code change required.
```

## Security Domain Priority

Domain is the primary sort key, regardless of reviewer. Process comments by domain:

| Comment Domain | Keywords | Priority |
|----------------|----------|----------|
| **Security** | CWE, vulnerability, injection, XSS, SQL, CSRF, auth | Always first, whoever wrote it |
| **Bug** | error, crash, exception, fail, null | Standard |
| **Style** | formatting, naming, convention | Standard |

### Security Keyword Detection

```text
CWE-\d+          # CWE identifier
vulnerability    # General security issue
injection        # SQL, command, code injection
XSS              # Cross-site scripting
SQL              # SQL-related
CSRF             # Cross-site request forgery
auth             # Authentication/authorization
secrets?         # Secret exposure
credentials?     # Credential exposure
TOCTOU           # Time-of-check-time-of-use
symlink          # Symlink attacks
traversal        # Path traversal
sanitiz          # Input sanitization
escap            # Output escaping
```

## Priority Adjustment by Domain

Read this when classifying a comment as security, bug, or style domain.

| Comment Domain | Keywords | Priority Adjustment | Rationale |
|----------------|----------|---------------------|-----------|
| **Security** | CWE, vulnerability, injection, XSS, SQL, CSRF, auth, authentication, authorization, secrets, credentials | **+50%** (Always investigate first) | Security issues can cause critical damage if missed during review |
| **Bug** | error, crash, exception, fail, null, undefined, race condition | No change | Standard priority based on reviewer signal |
| **Style** | formatting, naming, indentation, whitespace, convention | No change | Standard priority based on reviewer signal |

Scan each comment body for the patterns in Security Keyword Detection above, case-insensitive. The full list also matches `authentication`, `authorization`, `TOCTOU`, `symlink`, `traversal`, `sanitiz`, and `escap`.

### Evidence

Security vulnerabilities like CWE-20/CWE-78 can be introduced and merged when security-domain comments are not prioritized. Similarly, symlink TOCTOU comments can be dismissed as style suggestions when they should be flagged as security-domain.

**Skill Reference**: pr-review-security (atomicity: 94%)

## Raw API Reply Form

Use this only when `post_pr_comment_reply.py` is unavailable. The issue comments endpoint is for a new standalone comment, never for a reply.

```bash
# CRITICAL: Reply to review comments using pulls comments API with in_reply_to
# NEVER use /issues/{number}/comments - that creates out-of-context PR comments
gh api repos/[owner]/[repo]/pulls/[pull_number]/comments \
  -X POST \
  -F body="[response]" \
  -F in_reply_to=[comment_id]
# Note: in_reply_to must be the ID of a top-level review comment (not a reply)
# When in_reply_to is set, path/position/commit_id are ignored
```

## Commit, Reply, and Resolve Conventions

Read this when you commit a review fix, write a resolution reply, or decide whether to resolve a thread.

**Commit message.** Use `type: description`. Reference the PR with `Refs #[number]` in the body and add `Comment-ID: [id]` for traceability. Avoid `Closes` and `Fixes` in review-response commits; reserve them for the main implementation.

**Resolution reply.** Follow the pattern Action + Location + Reference.

- Good: `Fixed in abc1234. Updated validation logic to handle null values.`
- Good: `Refactored in def5678. Extracted method to reduce complexity from 15 to 8.`
- Avoid: `Done.`, `Fixed.`, `I've updated the code.`

**Force push.** When a rebase or squash forces a push, say so in the thread: `Force pushed to update commit history. Previous: abc1234, current: def5678. Changes: [brief explanation]`.

**Thread resolution protocol.**

- Auto-resolve only bot-authored threads after the fix.
- Never bulk-resolve while an unresolved human-authored thread exists.
- Resolve only after the fix is committed and pushed and the reply is posted.
- Human reviewers verify and resolve their own threads.
