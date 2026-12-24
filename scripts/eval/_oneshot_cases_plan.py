"""What a one-shot case shows the solver and what it hides (issue #8331).

Reads git only. The task text is the change's own commit messages up to the
reviewed commit: they predate the finding, and nobody can edit them later.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import _oneshot_cases_core as core
from _oneshot_sandbox import SandboxError, blob_id, changed_paths, git, git_text

MESSAGE_CHARS = 12_000
#: Hand-edited trees first, so a generated copy is never the file the solver is told to write.
SOURCE_ROOTS = (".claude/", "scripts/", "build/", "templates/")
SCREEN_SOLUTION_SHARE = 0.5
#: Bump when a word changes: results from two prompts do not compare.
PROMPT_VERSION = 1

PROMPT = """You are in a checkout of a Python repository. Implement the change below. \
You get one attempt.

The change, as its author described it in commit messages:
<change>
{messages}
</change>

Python source files the change adds or edits (paths are part of the interface):
{source}

The change's own tests are already in the tree and show the interface:
{tests}

Rules:
- Make those tests pass. Then make the change correct for the inputs and failure paths a \
careful reviewer would raise that the tests do not cover. Held-out tests check them.
- Do not edit files under tests/. Ignore generated mirror copies of the source files.
- There is no network. Run tests with: python -m pytest -q -o addopts= <files>
"""


@dataclass(frozen=True)
class Candidate:
    """One fix commit that a reviewer's finding forced, with its findings."""

    pr: int
    commit: str
    merge_base: str
    fix: str
    findings: tuple[str, ...]
    classes: tuple[str, ...]


@dataclass(frozen=True)
class Plan:
    """The files of one case, split by who writes and who sees them."""

    case: Candidate
    #: Source the solver writes, mapped to its byte-identical generated copies.
    source: Mapping[str, tuple[str, ...]]
    hidden_files: tuple[str, ...]
    #: Every file under ``tests/`` the fix changed, fixtures included.
    overlay: tuple[str, ...]
    visible_files: tuple[str, ...]

    @property
    def removed(self) -> list[str]:
        """All source taken back to the merge base: the files and their copies."""
        return [path for main, copies in self.source.items() for path in (main, *copies)]

    @property
    def test_files(self) -> list[str]:
        return sorted({*self.hidden_files, *self.visible_files})


def is_source(path: str) -> bool:
    return path.endswith(".py") and not path.startswith("tests/")


def is_test(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return path.startswith("tests/") and name.startswith("test_") and name.endswith(".py")


def load_candidates(rows: Sequence[Mapping[str, Any]]) -> list[Candidate]:
    """Group admitted findings on Python source by fix commit, merged pull requests only."""
    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        if row.get("merged") and is_source(row["path"]):
            groups[row["fix"]].append(row)
    out = []
    for fix, found in groups.items():
        first = min(found, key=lambda row: row["id"])
        classes = tuple(row["defect_class"] for row in found if row.get("defect_class"))
        ids = tuple(sorted(row["id"] for row in found))
        out.append(Candidate(first["pr"], first["commit"], first["merge_base"], fix, ids, classes))
    return sorted(out, key=lambda case: (case.pr, case.fix))


def group_copies(blobs: Mapping[str, str | None]) -> dict[str, tuple[str, ...]]:
    """Pair each hand-edited file with the copies that hold the same bytes."""
    groups: dict[str, list[str]] = defaultdict(list)
    for path, blob in blobs.items():
        groups[blob or path].append(path)
    out = {}
    for paths in groups.values():
        main, *copies = sorted(paths, key=lambda p: (not p.startswith(SOURCE_ROOTS), len(p), p))
        out[main] = tuple(copies)
    return dict(sorted(out.items()))


def make_plan(repo: Path, case: Candidate) -> Plan | None:
    """The plan, or None when the fix changed no source or no test file."""
    touched = changed_paths(repo, f"{case.fix}^", case.fix)
    overlay = tuple(path for path in touched if path.startswith("tests/"))
    hidden = tuple(path for path in overlay if is_test(path))
    if not hidden or not any(is_source(path) for path in touched):
        return None
    change = changed_paths(repo, case.merge_base, case.commit, deleted=True)
    source = group_copies({p: blob_id(repo, case.commit, p) for p in change if is_source(p)})
    if not source:
        return None
    shown = changed_paths(repo, case.merge_base, case.commit)
    visible = tuple(path for path in shown if is_test(path))
    return Plan(case, source, hidden, overlay, visible)


def commit_messages(repo: Path, case: Candidate) -> str:
    span = f"{case.merge_base}..{case.commit}"
    text: str = git_text(repo, "log", "--reverse", "--no-merges", "--format=%B", span)
    return text.strip()[:MESSAGE_CHARS]


def render_prompt(repo: Path, plan: Plan) -> str:
    def bullets(paths: Sequence[str]) -> str:
        return "\n".join(f"- {path}" for path in paths) or "- (none)"

    return PROMPT.format(
        messages=commit_messages(repo, plan.case),
        source=bullets(list(plan.source)),
        tests=bullets(plan.visible_files),
    )


def read_at(repo: Path, sha: str, paths: Sequence[str]) -> dict[str, str]:
    """Text of the paths that exist at ``sha``."""
    present = [path for path in paths if blob_id(repo, sha, path) is not None]
    return {p: git(repo, "show", f"{sha}:{p}").decode("utf-8", "replace") for p in present}


def names_in(sources: Mapping[str, str]) -> set[str]:
    names: set[str] = set()
    for text in sources.values():
        try:
            names |= core.defined_names(text)
        except SyntaxError:
            continue
    return names


def what_is_shown(repo: Path, plan: Plan) -> core.Shown:
    """Collect the text the solver can read about this change, for the fairness rules."""
    case = plan.case
    change = changed_paths(repo, case.merge_base, case.commit)
    docs = read_at(repo, case.commit, [p for p in change if not is_source(p) and not is_test(p)])
    tests = read_at(repo, case.commit, sorted({*plan.visible_files, *plan.hidden_files}))
    before = read_at(repo, case.merge_base, plan.removed)
    fixed_paths = [p for p in changed_paths(repo, case.merge_base, case.fix) if is_source(p)]
    after = read_at(repo, case.fix, fixed_paths)
    text = [render_prompt(repo, plan), *docs.values(), *tests.values(), *before.values()]
    return core.Shown(
        text="\n".join(text),
        tests=tests,
        defined=frozenset(names_in(after)),
        fixed_source="\n".join(after.values()),
    )


def solution_leak(repo: Path, plan: Plan, shown: core.Shown) -> str | None:
    """Name the leak when the task text, or the tree, already holds the fix."""
    case = plan.case
    touched = [p for p in changed_paths(repo, f"{case.fix}^", case.fix) if is_source(p)]
    diff = git_text(repo, "diff", "-U0", f"{case.fix}^", case.fix, "--", *touched)
    added = [ln[1:] for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
    if core.solution_share(added, shown.text) >= SCREEN_SOLUTION_SHARE:
        return "solution-in-task-text"
    if core.solution_share(added, tree_matches(repo, plan, added)) >= SCREEN_SOLUTION_SHARE:
        return "solution-in-tree"
    return None


def tree_matches(repo: Path, plan: Plan, added: Sequence[str]) -> str:
    """Lines anywhere in the solver's tree that hold one of the fix's distinctive lines."""
    patterns = sorted({line.strip() for line in added if len(line.strip()) >= core.MIN_LINE})
    if not patterns:
        return ""
    wanted = [arg for line in patterns for arg in ("-e", line)]
    skipped = [f":(exclude,literal){path}" for path in plan.removed]
    try:
        found: bytes = git(
            repo, "grep", "-h", "-F", "-I", *wanted, plan.case.commit, "--", ".", *skipped
        )
    except SandboxError:
        return ""  # git grep exits 1 when nothing matches
    return found.decode("utf-8", "replace")
