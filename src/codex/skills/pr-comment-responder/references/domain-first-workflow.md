# Domain-first processing workflow

**Domain-First Processing Workflow:**

```bash
# Get comments grouped by domain
comments=$( ( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/github/scripts/pr/get_pr_review_comments.py --pull-request 908 --group-by-domain --include-issue-comments; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 ) )

# Process domains first: Security, Bug, Style, General, then Summary.
# Within each domain, take P0 cursor[bot], then P1 humans, then P2 bots.
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/github/scripts/pr/get_pr_review_comments.py --pull-request 908 --group-by-reviewer-priority --group-by-domain --include-issue-comments; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )

# Skip summary comments (bot-generated noise)
# .Summary contains informational summaries only
```

**Benefits:**

- Security issues processed before everything else, whoever reported them
- Higher-priority reviewers processed first within each domain
- Reduces noise from bot-generated summaries
- Enables metrics tracking (security vs style comment distribution)
