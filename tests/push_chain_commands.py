"""Commands that chain an ordinary `git push` to a later ` -f ` token (#7864).

`tests/test_action_tier_deny_rules.py` checks them against the deny rules in
`.claude/settings.json`. None of them holds a force push.
"""

from __future__ import annotations

# The push-pr step 7 call, chained after a push as in the 2026-11-26 denial.
PUSH_PR_HELPER_LOOP = (
    '( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do '
    'if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then '
    'exec python3 -I "$d/lib/ptk_run.py" skills/github/scripts/pr/new_pr.py; '
    "fi; done )"
)
PUSH_THEN_FILE_TEST = (
    f"git push -u origin docs/x 2>&1 | tail -3 && {PUSH_PR_HELPER_LOOP}",
    f"git push -u origin docs/x 2>&1 | tail -3 && \\\n  {PUSH_PR_HELPER_LOOP}",
    f"git push origin feat/x; {PUSH_PR_HELPER_LOOP}",
    "git push origin feat/x && [ -f marker ] && echo present",
    "git push origin feat/x && [[ -f marker ]] && echo present",
)

# Still refused by a whole-line matcher: the word before `-f` ends like a ref
# name, so no pattern tells these from a force push. Run the push separately.
KNOWN_FALSE_DENIALS = (
    "git push origin feat/x && [ ! -f marker ]",
    "git push origin feat/x && test -f marker && echo present",
    "git push origin feat/x && rm -f marker file",
    "git push origin feat/x; gh api graphql -f query=q",
)
