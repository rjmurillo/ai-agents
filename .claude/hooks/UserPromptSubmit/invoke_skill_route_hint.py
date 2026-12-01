#!/usr/bin/env python3
"""Add a short skill route hint to the model context on each user prompt.

Plain coding prompts name no skill, and the model starts none (issue #7914).
This hook adds one fixed line that maps a task shape to the lifecycle skill
that fits it. The line is guidance the model decides on. It holds no rules
and the hook never rewrites the prompt (SPEC-skill-activation-on-plain-tasks
REQ-3).

Customer value: plugin users get build, test, and review skills offered on plain prompts.
Off: AI_AGENTS_SKILL_ROUTE_HINT=0|off|false.

Hook Type: UserPromptSubmit (non-blocking, fail-open, standard library only)
Exit Codes:
    0 = always. Exit code 2 on this event would block the prompt and erase
        it, so this hook never returns it and never emits a block decision.
        Bad input, an empty prompt, a slash command, or an opt-out prints
        nothing and exits 0.
Output: one ``hookSpecificOutput.additionalContext`` JSON document on stdout.
"""

from __future__ import annotations

import json
import os
import re
import sys
from typing import TYPE_CHECKING, TextIO

if TYPE_CHECKING:
    from collections.abc import Mapping

HOOK_NAME = "skill-route-hint"
EVENT = "UserPromptSubmit"
OPT_OUT_ENV = "AI_AGENTS_SKILL_ROUTE_HINT"
OPT_OUT_VALUES = frozenset({"0", "off", "false"})
PLUGIN_NAME = "project-toolkit"
# Lifecycle skills the hint routes to. A test checks each one exists in the
# plugin tree, so a rename or removal fails the build and not a user prompt.
ROUTED_SKILLS = ("build", "test", "review")
# A slash command is one leading token such as /build or /project-toolkit:build.
# An absolute path (/home/dev/app.py) holds a second slash, so it is a plain prompt.
SLASH_COMMAND = re.compile(r"/[A-Za-z][\w.:-]*(?:\s|$)")

HINT = (
    "Skill routing (project-toolkit). Skills hold the workflow for these tasks:"
    " a code change, bug fix, or new tests: project-toolkit:build;"
    " proving a finished change works: project-toolkit:test;"
    " before a merge or PR: project-toolkit:review."
    " If one fits, call it with the Skill tool before you edit."
    " A plain question needs none."
)


def _opted_out(env: Mapping[str, str]) -> bool:
    return env.get(OPT_OUT_ENV, "").strip().lower() in OPT_OUT_VALUES


def _prompt_from(stdin: TextIO) -> str:
    """Read the submitted prompt from the hook payload.

    Returns:
        The stripped prompt, or an empty string on any bad input.
    """
    try:
        prompt: str = json.load(stdin)["prompt"].strip()
    except (OSError, ValueError, RecursionError, KeyError, TypeError, AttributeError):
        return ""
    return prompt


def run(stdin: TextIO, stdout: TextIO, env: Mapping[str, str]) -> int:
    """Print the hint for a plain prompt. Print nothing otherwise.

    Returns:
        Always 0.
    """
    if _opted_out(env):
        return 0
    prompt = _prompt_from(stdin)
    # A slash command means the user already chose the skill.
    if not prompt or SLASH_COMMAND.match(prompt):
        return 0
    document = {"hookSpecificOutput": {"hookEventName": EVENT, "additionalContext": HINT}}
    print(json.dumps(document), file=stdout, flush=True)
    return 0


def main() -> int:
    """Entry point. An output failure exits 0 with no hint.

    Returns:
        Always 0.
    """
    try:
        return run(sys.stdin, sys.stdout, os.environ)
    except OSError as exc:  # fail-open: a closed stdout must not erase a prompt
        print(f"[WARNING] {HOOK_NAME} error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 0


if __name__ == "__main__":
    sys.exit(main())
