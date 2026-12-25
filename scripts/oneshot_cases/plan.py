"""What a one-shot case shows the solver and what it hides (issue #8331).

Reads git only. The task text is the change's own commit messages up to the
reviewed commit: they predate the finding, and nobody can edit them later.
"""

from __future__ import annotations

from itertools import groupby
from operator import itemgetter
from typing import TYPE_CHECKING, NamedTuple

from scripts.oneshot_cases import rules, suite
from scripts.oneshot_cases.sandbox import SandboxError, blob_id, changed_paths, git

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from scripts.oneshot_cases.rules import Record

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


class Candidate(NamedTuple):
    """One fix commit that a reviewer's finding forced, with its findings."""

    pr: int
    commit: str
    merge_base: str
    fix: str
    findings: tuple[str, ...]
    classes: tuple[str, ...]


class Plan(NamedTuple):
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
        """
        Returns:
            All source taken back to the merge base: the files and their copies.
        """
        return [path for main, copies in self.source.items() for path in (main, *copies)]

    @property
    def test_files(self) -> list[str]:
        return sorted({*self.hidden_files, *self.visible_files})


def is_source(path: str) -> bool:
    return path.endswith(".py") and not path.startswith("tests/")


def is_test(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return path.startswith("tests/") and name.startswith("test_") and name.endswith(".py")


def candidate(fix: str, found: Sequence[Record]) -> Candidate:
    """
    Returns:
        The case of one fix commit from its findings, in id order.
    """
    first = found[0]
    return Candidate(
        first["pr"],
        first["commit"],
        first["merge_base"],
        fix,
        tuple(row["id"] for row in found),
        tuple(row["defect_class"] for row in found if row.get("defect_class")),
    )


def load_candidates(rows: Sequence[Record]) -> list[Candidate]:
    """
    Returns:
        One candidate per fix commit, from merged pull requests only.
    """
    source = [row for row in rows if row.get("merged") and is_source(row["path"])]
    ordered = sorted(source, key=itemgetter("fix", "id"))
    cases = [candidate(fix, list(found)) for fix, found in groupby(ordered, itemgetter("fix"))]
    return sorted(cases, key=lambda case: (case.pr, case.fix))


def group_copies(blobs: Mapping[str, str | None]) -> dict[str, tuple[str, ...]]:
    """
    Returns:
        Each hand-edited file with the copies that hold the same bytes.
    """

    def content(path: str) -> str:
        return blobs[path] or path

    def rank(path: str) -> tuple[str, bool, int, str]:
        return content(path), not path.startswith(SOURCE_ROOTS), len(path), path

    groups = [list(same) for _, same in groupby(sorted(blobs, key=rank), content)]
    return dict(sorted((main, tuple(copies)) for main, *copies in groups))


def make_plan(repo: Path, case: Candidate) -> Plan | None:
    """
    Returns:
        The plan, or None when the fix changed no source or no test file.
    """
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


def source_lines(repo: Path, plan: Plan) -> int:
    """
    Returns:
        How many source lines the change adds, copies left out.
    """
    case = plan.case
    diff = git(repo, "diff", "--numstat", case.merge_base, case.commit, "--", *plan.source)
    added = [line.partition("\t")[0] for line in diff.splitlines()]
    return sum(int(count) for count in added if count.isdigit())


def commit_messages(repo: Path, case: Candidate) -> str:
    span = f"{case.merge_base}..{case.commit}"
    text = git(repo, "log", "--reverse", "--no-merges", "--format=%B", span)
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
    """
    Returns:
        The text of the paths that exist at ``sha``.
    """
    present = [path for path in paths if blob_id(repo, sha, path) is not None]
    return {path: git(repo, "show", f"{sha}:{path}") for path in present}


def names_in(text: str) -> set[str]:
    """
    Returns:
        The names a source file defines, or none when it does not parse.
    """
    try:
        return suite.defined_names(text)
    except SyntaxError:
        return set()


def what_is_shown(repo: Path, plan: Plan) -> rules.Shown:
    """
    Returns:
        The text the solver can read about this change, for the fairness rules.
    """
    case = plan.case
    change = changed_paths(repo, case.merge_base, case.commit)
    docs = read_at(repo, case.commit, [p for p in change if not is_source(p) and not is_test(p)])
    tests = read_at(repo, case.commit, sorted({*plan.visible_files, *plan.hidden_files}))
    before = read_at(repo, case.merge_base, plan.removed)
    fixed_paths = [p for p in changed_paths(repo, case.merge_base, case.fix) if is_source(p)]
    after = read_at(repo, case.fix, fixed_paths)
    text = [render_prompt(repo, plan), *docs.values(), *tests.values(), *before.values()]
    return rules.Shown(
        text="\n".join(text),
        tests=tests,
        defined=frozenset().union(*map(names_in, after.values())),
        fixed_source="\n".join(after.values()),
    )


def solution_leak(repo: Path, plan: Plan, shown: rules.Shown) -> str | None:
    """
    Returns:
        The name of the leak when the task text, or the tree, already holds the fix.
    """
    case = plan.case
    touched = [p for p in changed_paths(repo, f"{case.fix}^", case.fix) if is_source(p)]
    diff = git(repo, "diff", "-U0", f"{case.fix}^", case.fix, "--", *touched)
    added = [ln[1:] for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
    in_text = rules.solution_share(added, shown.text) >= SCREEN_SOLUTION_SHARE
    if in_text:
        return "solution-in-task-text"
    in_tree = rules.solution_share(added, tree_matches(repo, plan, added)) >= SCREEN_SOLUTION_SHARE
    return "solution-in-tree" if in_tree else None


def tree_matches(repo: Path, plan: Plan, added: Sequence[str]) -> str:
    """
    Returns:
        Lines anywhere in the solver's tree that hold one of the fix's distinctive lines.
    """
    patterns = sorted({line.strip() for line in added if len(line.strip()) >= rules.MIN_LINE})
    if not patterns:
        return ""
    wanted = [arg for line in patterns for arg in ("-e", line)]
    skipped = [f":(exclude,literal){path}" for path in plan.removed]
    try:
        return git(repo, "grep", "-h", "-F", "-I", *wanted, plan.case.commit, "--", ".", *skipped)
    except SandboxError:
        return ""  # git grep exits 1 when nothing matches
