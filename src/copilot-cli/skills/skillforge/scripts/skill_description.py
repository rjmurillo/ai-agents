#!/usr/bin/env python3
"""
skill_description.py - Read what a skill description claims, for discovery and triage

This helper is used by:
- discover_skills.py (keywords and domain assignment)
- triage_skill_request.py (term coverage)
"""

from __future__ import annotations

import re

# A description ends with what the skill is not for: "Do NOT use for X (use Y).",
# "Not X (Y).", or "; not for X." Those words name another skill's work, so they
# are no evidence for this one. A "not" inside a phrase ("what not to flag") stays.
_EXCLUSION_CLAUSE = re.compile(
    r"(?:\b(?:Do NOT|Do not|Not)\b|(?<=; )not for\b).*?(?:\.(?=[\"\s]|$)|$)", re.DOTALL
)


def claimed_text(description: str) -> str:
    """
    Drop the exclusion clauses from a skill description.

    Returns:
        The description with a space in place of each clause
    """
    return _EXCLUSION_CLAUSE.sub(" ", description)
