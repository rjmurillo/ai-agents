"""The kinds of subject the skill rewrite evidence check gates: a skill or an agent.

A :class:`Subject` is what the gate protects (ADR-057 Amendment 2026-12-01 item 4). It carries the
cases root, the evidence root, and the path patterns that name the subject a changed path
belongs to.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, NamedTuple

from skill_rewrite_agent_rows import AGENT_DIR
from skill_rewrite_skills import SKILL_DIRS

if TYPE_CHECKING:
    from collections.abc import Sequence

    from skill_rewrite_context import Context

EVIDENCE_ROOT = "evals/skill-rewrites"
AGENT_EVIDENCE_ROOT = "evals/agent-rewrites"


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


def lacks_case_tree(ctx: Context, name: str, *, renamed_from: Sequence[str] = ()) -> bool:
    """Tell whether an agent was never gated for want of a case tree.

    The tree must be absent at HEAD, at the merge base, and at the base ref, so a branch
    that deletes the tree, or that forked before the tree landed, still fails closed. A new
    agent file beside deleted ones may be a rename, so the trees of *renamed_from* count too.

    Returns:
        True when no ref holds a case tree for the agent or for an agent it may replace.
    """
    roots = [f"{ctx.subject.cases_root}/{n}/" for n in (name, *renamed_from)]
    refs = (ctx.head, ctx.merge_base, ctx.base_ref)
    return not any(ctx.git.files(ref, root) for ref in refs for root in roots)
