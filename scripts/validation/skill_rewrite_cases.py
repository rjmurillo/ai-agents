"""Case-tree rules of the skill rewrite evidence check (ADR-057 Amendment 2026-11-28).

Reads ``evals/skills/<skill>/<case>/prompt.md`` and ``graders/*.md`` at a git
revision. The files hash into ``cases_sha256`` (the manifest ``corpus_sha256``)
and ``split_fingerprint``. The cases must land before any commit that touches
the skill and stay frozen after it. A case that is dropped or edited since the
merge base needs a row in ``retired.json`` with a test that pytest collects.
``check_skill_rewrite_evidence.py`` owns the gate.

``corpus_sha256`` encoding (ADR-087 amendment item 2 leaves the bytes open, so
this module fixes them): the SHA-256 of canonical UTF-8 JSON
(``sort_keys``, separators ``,`` and ``:``, ``ensure_ascii`` off) of an array of
``{"split": <name>, "cases": [{"id": <id>, "files": [[<path>, <sha256>], ...]}]}``.
Splits sort by name, case ids by id, files by path relative to the case
directory. Each file hash is the SHA-256 of the raw bytes. Sidecars
(``decision.json``, ``proof-points.json``, ``before-after.json``) are not hashed.
The tag filter plays no part.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from skill_rewrite_collection import PYTEST_FILE_GLOB, defines_test, is_collected_file
from skill_rewrite_context import RETIRED_FILE, Context

if TYPE_CHECKING:
    from skill_rewrite_skills import Git

CASES_ROOT = "evals/skills"
SPLIT_FILE = "split.json"
ALL_SPLIT = "all"
DETERMINISTIC = frozenset({"regex", "tool_used", "tool_order", "file_exists"})
_CASE_FILE = re.compile(r"^(?P<id>[^/]+)/(?:prompt\.md|graders/[^/]+\.md)$")


@dataclass
class Grader:
    name: str
    type: str
    arm: str | None


@dataclass
class CaseTree:
    """One skill's cases at one revision."""

    files: dict[str, dict[str, str]] = field(default_factory=dict)
    graders: dict[str, list[Grader]] = field(default_factory=dict)
    splits: dict[str, list[str]] = field(default_factory=dict)
    tier: str | None = None
    declared_fingerprint: str | None = None
    problems: list[str] = field(default_factory=list)

    def expected_graders(self, case_id: str) -> list[str]:
        """Deterministic graders scored in the with-skill gate arm; with-only ones are excluded."""
        return [g.name for g in self.graders.get(case_id, []) if _gate_arm(g)]

    @property
    def gated(self) -> list[str]:
        """Case ids with at least one expected deterministic grader, sorted."""
        return sorted(c for c in self.files if self.expected_graders(c))


def _gate_arm(grader: Grader) -> bool:
    return grader.type in DETERMINISTIC and grader.arm != "with"


def _front(text: str) -> dict[str, Any]:
    """Frontmatter of ``key: <json>`` lines; a line that is not JSON keeps its raw text."""
    lines = text.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        return {}
    out: dict[str, Any] = {}
    for line in lines[1 : lines.index("---", 1)]:
        key, _, raw = line.partition(": ")
        try:
            out[key] = json.loads(raw)
        except json.JSONDecodeError:
            out[key] = raw
    return out


def case_inputs(git: Git, ref: str, name: str, root: str = CASES_ROOT) -> dict[str, str]:
    """Path to blob id for each case file and the split file of *name* at *ref*."""
    prefix = f"{root}/{name}/"
    found = {}
    for path, blob in git.tree_blobs(ref, prefix).items():
        rest = path[len(prefix) :]
        if _CASE_FILE.match(rest) or rest == SPLIT_FILE:
            found[path] = blob
    return found


def _read_splits(git: Git, ref: str, case_dir: str, ids: list[str], tree: CaseTree) -> None:
    path = f"{case_dir}/{SPLIT_FILE}"
    if path not in git.files(ref, path):
        tree.splits = {ALL_SPLIT: sorted(ids)}
        return
    try:
        data = json.loads(git.blob(ref, path))
        splits = {str(k): [str(i) for i in v] for k, v in data["splits"].items()}
        tree.tier = data.get("tier")
        declared = data.get("split_fingerprint")
        tree.declared_fingerprint = declared if isinstance(declared, str) else None
    except (json.JSONDecodeError, UnicodeDecodeError, KeyError, TypeError, AttributeError) as exc:
        tree.problems.append(f"{path} is not valid split JSON: {exc}")
        tree.splits = {ALL_SPLIT: sorted(ids)}
        return
    listed = [i for members in splits.values() for i in members]
    if sorted(listed) != sorted(ids):
        tree.problems.append(f"{path} must list every case id exactly once")
    tree.splits = {k: sorted(v) for k, v in splits.items()}


def read_tree(git: Git, ref: str, name: str, root: str = CASES_ROOT) -> CaseTree:
    """Hash every case file of *name* at *ref* and read its graders and splits."""
    tree = CaseTree()
    prefix = f"{root}/{name}/"
    for path in sorted(case_inputs(git, ref, name, root)):
        rest = path[len(prefix) :]
        match = _CASE_FILE.match(rest)
        if not match:
            continue
        data = git.blob(ref, path)
        case_id = match.group("id")
        tree.files.setdefault(case_id, {})[rest[len(case_id) + 1 :]] = hashlib.sha256(
            data
        ).hexdigest()
        if "/graders/" in f"/{rest}":
            fm = _front(data.decode("utf-8", "replace"))
            stem = rest.rsplit("/", 1)[1].removesuffix(".md")
            arm = fm.get("arm") if isinstance(fm.get("arm"), str) else None
            tree.graders.setdefault(case_id, []).append(Grader(stem, str(fm.get("type")), arm))
    _read_splits(git, ref, f"{root}/{name}", list(tree.files), tree)
    return tree


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def corpus_sha256(tree: CaseTree) -> str:
    """The manifest corpus hash; see the module docstring for the encoding."""
    doc = [
        {
            "split": split,
            "cases": [
                {"id": cid, "files": sorted([p, h] for p, h in tree.files[cid].items())}
                for cid in sorted(ids)
                if cid in tree.files
            ],
        }
        for split, ids in sorted(tree.splits.items())
    ]
    return hashlib.sha256(_canonical(doc)).hexdigest()


def split_fingerprint(tree: CaseTree) -> str:
    """The split fingerprint the receipt must carry.

    ``split.json`` may declare ``split_fingerprint``: skillopt computes it from the
    seed, the ratios and the membership, and the repository cannot recompute the
    seed, so a declared value is used as written (the file is frozen with the cases).
    Without one, the hash of split membership alone: a moved case changes it, a
    reworded one does not.
    """
    if tree.declared_fingerprint is not None:
        return tree.declared_fingerprint
    doc = {name: sorted(ids) for name, ids in sorted(tree.splits.items())}
    return hashlib.sha256(_canonical(doc)).hexdigest()


def _is_case_input(path: str, name: str, root: str) -> bool:
    prefix = f"{root}/{name}/"
    rest = path[len(prefix) :]
    return path.startswith(prefix) and bool(_CASE_FILE.match(rest) or rest == SPLIT_FILE)


def freeze_findings(ctx: Context, name: str) -> list[str]:
    """Cases land before the skill changes and stay frozen, whatever the commit order.

    For every commit in ``merge_base..head``: none changes a case input and the
    skill surface together; every commit that touches the surface holds the
    case inputs head holds; no commit after a surface commit changes them.
    """
    root = ctx.subject.cases_root
    head_inputs = case_inputs(ctx.git, ctx.head, name, root)
    surface = [c for c in ctx.commits if ctx.subject.touches_surface(ctx.changes(c), name)]
    problems = []
    where = f"{root}/{name}/"
    for commit in ctx.commits:
        files = ctx.changes(commit)
        edits_cases = any(_is_case_input(f, name, root) for f in files)
        differs = case_inputs(ctx.git, commit, name, root) != head_inputs
        if commit not in surface:
            after_surface = any(ctx.git.is_ancestor(s, commit) is True for s in surface)
            if after_surface and (edits_cases or differs):
                problems.append(
                    f"{where} changes at {commit[:10]}, after a commit that touches the skill; "
                    "cases stay frozen once the skill changes"
                )
        elif edits_cases:
            problems.append(
                f"{where} changes in the same commit as the skill ({commit[:10]}); "
                "cases land in their own earlier commit and stay frozen"
            )
        elif differs:
            problems.append(
                f"{where} differs at {commit[:10]}, a commit that touches the skill; "
                "cases must land before the skill changes and stay frozen"
            )
    return problems


def retired_test_problem(ctx: Context, test: str) -> str | None:
    """Why *test* cannot replace a retired case, or None when pytest would run it."""
    if "[" in test:
        return "names a parameter id; name the function without a parameter id"
    test_path, *classes, func = test.split("::")
    if not is_collected_file(test_path):
        return (
            f"is not collected by pytest; the file must be under tests/ and match "
            f"{PYTEST_FILE_GLOB}"
        )
    found = test_path in ctx.git.files(ctx.head, test_path)
    text = ctx.git.blob(ctx.head, test_path).decode("utf-8", "replace") if found else ""
    return None if found and defines_test(text, classes, func) else "does not exist at HEAD"


def _retired_rows(ctx: Context, path: str) -> tuple[dict[str, object], list[str]]:
    if path not in ctx.git.files(ctx.head, path):
        return {}, [f"{path} does not exist"]
    try:
        rows = json.loads(ctx.git.blob(ctx.head, path)).get("retired")
    except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
        rows = None
    if not isinstance(rows, list):
        return {}, [f"{path} is not valid JSON with a 'retired' list"]
    dicts = [r for r in rows if isinstance(r, dict)]
    bad = [
        f"{path} has a retired row whose scenario id {r.get('scenario')!r} is not a string"
        for r in dicts
        if not isinstance(r.get("scenario"), str)
    ]
    return {r["scenario"]: r.get("test") for r in dicts if isinstance(r.get("scenario"), str)}, bad


def changed_case_ids(base: CaseTree, head: CaseTree) -> list[str]:
    """Ids present at the base that are gone, or whose files differ, at head."""
    return sorted(c for c, files in base.files.items() if head.files.get(c) != files)


def retired_findings(ctx: Context, name: str, changed: list[str]) -> list[str]:
    """Each dropped or edited case needs a row in ``retired.json`` with a collected test."""
    if not changed:
        return []
    path = f"{ctx.subject.evidence_root}/{name}/{RETIRED_FILE}"
    tests, problems = _retired_rows(ctx, path)
    if not tests and problems:
        return [f"cases {changed} were dropped or edited and {problems[0]}"]
    for cid in changed:
        test = tests.get(cid)
        if not isinstance(test, str) or "::" not in test:
            problems.append(f"dropped or edited case {cid} has no replacing test in {path}")
            continue
        why = retired_test_problem(ctx, test)
        if why:
            problems.append(f"dropped or edited case {cid}: test {test} {why}")
    return problems


def load_cases(ctx: Context, name: str) -> tuple[CaseTree | None, list[str]]:
    """The head case tree plus findings against the merge base."""
    root = ctx.subject.cases_root
    head = read_tree(ctx.git, ctx.head, name, root)
    if not head.files:
        kind = ctx.subject.kind
        return None, [f"{root}/{name}/ holds no cases; a gated {kind} needs a case tree"]
    problems = list(head.problems) + freeze_findings(ctx, name)
    base = read_tree(ctx.git, ctx.merge_base, name, root)
    problems += retired_findings(ctx, name, changed_case_ids(base, head))
    if ctx.subject.kind != "agent":
        return head, problems
    # Agent trees only (ADR-057 Amendment 2026-12-08); skill trees keep their behavior.
    if head.tier is not None and head.tier != "security":
        problems.append(
            f'{root}/{name}/{SPLIT_FILE} tier must be "security" or absent: {head.tier!r}'
        )
    if base.tier == "security" and head.tier != "security":
        problems.append(f"{root}/{name}/{SPLIT_FILE}: security tier removal requires a separate PR")
        head.tier = "security"
    return head, problems
