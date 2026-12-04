"""Branch history shared by the skill rewrite evidence check and its case and history rules.

``check_skill_rewrite_evidence.py`` builds one :class:`Context` per run and subject. The
rules in ``skill_rewrite_cases.py`` and ``skill_rewrite_history.py`` take it
too, so it lives here: the checker imports them, and a second import back
would be circular.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from skill_rewrite_skills import Git
from skill_rewrite_subject import SKILL, Subject

RETIRED_FILE = "retired.json"


@dataclass
class Context:
    git: Git
    base_ref: str
    head: str
    merge_base: str
    commits: list[str]
    subject: Subject = SKILL
    _changes: dict[str, dict[str, str]] = field(default_factory=dict)
    rows: dict[str, list[list[str]]] = field(default_factory=dict)

    def changes(self, commit: str) -> dict[str, str]:
        """Path to status for one commit. ``--cc`` keeps a merge's own edits."""
        if commit in self._changes:
            return self._changes[commit]
        raw = self.git.text(
            "diff-tree",
            "--no-commit-id",
            "-r",
            "-z",
            "--cc",
            "--name-status",
            "--no-renames",
            commit,
        )
        parts = [p for p in raw.split("\0") if p]
        self._changes[commit] = {parts[i + 1]: parts[i] for i in range(0, len(parts) - 1, 2)}
        return self._changes[commit]
