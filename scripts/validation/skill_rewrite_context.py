"""Branch history shared by the skill rewrite evidence check and its case and history rules.

``check_skill_rewrite_evidence.py`` builds one :class:`Context` per run and subject. The
rules in ``skill_rewrite_cases.py`` and ``skill_rewrite_history.py`` take it
too, so it lives here: the checker imports them, and a second import back
would be circular.

A :class:`Subject` is what the gate protects: a skill or an agent (ADR-057 Amendment
2026-12-01 item 4). It carries the cases root, the evidence root, and the path patterns
that name the subject a changed path belongs to.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, NamedTuple

from skill_rewrite_skills import AGENT_DIR, SKILL_DIRS, Git, plugin_rows

if TYPE_CHECKING:
    from collections.abc import Sequence

EVIDENCE_ROOT = "evals/skill-rewrites"
AGENT_EVIDENCE_ROOT = "evals/agent-rewrites"
RETIRED_FILE = "retired.json"


class Subject(NamedTuple):
    """One kind of gated subject: where its cases and evidence live and which paths name it."""

    kind: str
    cases_root: str
    evidence_root: str
    patterns: tuple[re.Pattern[str], ...]

    def names(self, paths: dict[str, str] | set[str]) -> set[str]:
        """Find the subject names that the paths name.

        Returns:
            Each name that any path in *paths* belongs to.
        """
        found = set()
        for path in paths:
            for pattern in self.patterns:
                match = pattern.match(path)
                if match:
                    found.add(match.group("n"))
        return found

    def touches_surface(self, files: dict[str, str] | set[str], name: str) -> bool:
        """Check the files against the rendered and template surface of *name*.

        Returns:
            True when *files* hold a path of that surface.
        """
        if self.kind == "agent":
            return f"{AGENT_DIR}/{name}.md" in files
        template = f"templates/skills/{name}.SKILL.md.tmpl"
        dirs = tuple(f"{d.format(n=name)}/" for d in SKILL_DIRS)
        return any(f == template or f.startswith(dirs) for f in files)


SKILL = Subject(
    kind="skill",
    cases_root="evals/skills",
    evidence_root=EVIDENCE_ROOT,
    patterns=(
        re.compile(r"^templates/skills/(?P<n>[^/]+)\.SKILL\.md\.tmpl$"),
        re.compile(r"^src/claude/skills/(?P<n>[^/]+)/"),
        re.compile(r"^\.claude/skills/(?P<n>[^/]+)/"),
        re.compile(r"^evals/skills/(?P<n>[^/_][^/]*)/[^/]+/(?:prompt\.md|graders/[^/]+\.md)$"),
        re.compile(r"^evals/skills/(?P<n>[^/_][^/]*)/split\.json$"),
        re.compile(rf"^{EVIDENCE_ROOT}/(?P<n>[^/]+)/"),
    ),
)

AGENT = Subject(
    kind="agent",
    cases_root="evals/agents",
    evidence_root=AGENT_EVIDENCE_ROOT,
    patterns=(
        re.compile(rf"^{AGENT_DIR}/(?P<n>[^/]+)\.md$"),
        re.compile(r"^evals/agents/(?P<n>[^/_][^/]*)/[^/]+/(?:prompt\.md|graders/[^/]+\.md)$"),
        re.compile(r"^evals/agents/(?P<n>[^/_][^/]*)/split\.json$"),
        re.compile(rf"^{AGENT_EVIDENCE_ROOT}/(?P<n>[^/]+)/"),
    ),
)


@dataclass
class Context:
    git: Git
    base_ref: str
    head: str
    merge_base: str
    commits: list[str]
    subject: Subject = SKILL
    _changes: dict[str, dict[str, str]] = field(default_factory=dict)
    _rows: dict[str, list[list[str]]] = field(default_factory=dict)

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

    def lacks_case_tree(self, name: str, *, renamed_from: Sequence[str] = ()) -> bool:
        """Tell whether an agent was never gated for want of a case tree.

        The tree must be absent at HEAD, at the merge base, and at the base ref, so a branch
        that deletes the tree, or that forked before the tree landed, still fails closed. A new
        agent file beside deleted ones may be a rename, so the trees of *renamed_from* count too.

        Returns:
            True when no ref holds a case tree for the agent or for an agent it may replace.
        """
        roots = [f"{self.subject.cases_root}/{n}/" for n in (name, *renamed_from)]
        refs = (self.head, self.merge_base, self.base_ref)
        return not any(self.git.files(ref, root) for ref in refs for root in roots)

    def plugin_rows(self, ref: str) -> list[list[str]]:
        """Read the plugin tree at *ref* once per ref, with one subprocess for all blobs.

        Returns:
            The ``[path, sha256]`` rows of that tree.
        """
        if ref in self._rows:
            return self._rows[ref]
        self._rows[ref] = plugin_rows(self.git, ref)
        return self._rows[ref]
