#!/usr/bin/env python3
"""Block an ADR-127 gated skill change that lacks valid eval evidence.

ADR-127 decision 9 requires a deterministic check that calls no model. For
each skill the branch changes, this script decides whether the change is
gated (decision 7) and, if so, verifies the committed receipt under
``evals/skill-rewrites/<name>/``. ADR-057 (Amendment 2026-11-25) scopes this
blocking gate to gated changes. Every other prompt file stays advisory.

What counts as a gated change, read from ``git diff <merge-base> <head>``.
``<head>`` is ``--head-ref``: CI passes the PR head commit, so CI hashes the
same tree the author ran the eval on, not the synthetic merge commit.

1. ``metadata.shape`` in the rendered ``SKILL.md`` changes. Adding
   ``reference`` where no shape existed is exempt (decision 7).
2. The skill is ``driver`` on either side and its prompt surface changed.
   The surface is the rendered ``SKILL.md`` plus each ``references/*.md``.
3. The branch touches ``evals/skill-rewrites/<name>/``. That is the author
   declaring a gated change, which covers a gap-audit row (trigger 3).
4. At least ``MOVE_MIN_LINES`` lines leave ``SKILL.md`` and reappear verbatim
   in a ``references/*.md`` file: a section moved out. This is a precision
   measure; a reworded or split move slips past it.

A new skill has no base to hold against, and a deleted one has nothing to
run, so neither is gated. A new skill that lands beside a deleted one may be
a rename, so it is gated and its eval uses the runner's ``--renamed-from``.

Not mechanical, so not detected: an untagged skill that decision 1 says must
be a driver; a step moved into a script, since prose and code share no
lines; a section moved and reworded in one commit; and a gap-audit row the
author does not declare. A reviewer still owns those.

For a gated skill the check requires, and fails closed without:

- a case tree ``evals/skills/<name>/`` at head, frozen (decision 7 item 8): no
  commit changes it with the skill, and every commit that touches the skill
  holds head's case inputs (``prompt.md``, ``graders/*.md``, ``split.json``);
- each case dropped or edited since the merge base listed in ``retired.json``
  with a test that exists at head;
- pass directories ``evals/skill-rewrites/<name>/<pass>/`` that each hold the skillopt
  adapter's ``receipt.json`` (schema 2) and the ``aggregate-result.json`` it binds
  by ``aggregate_sha256``. Each receipt names the skill, its ``cases_sha256`` and
  ``split_fingerprint`` equal what the tree recomputes, and its ``base_commit`` is an
  ancestor of the base ref. A baseline pass holds the merge-base skill tree, the
  deciding pass holds the head tree and head prompt surface
  (``skill_rewrite_receipt.py`` lists the checks);
- ``aggregate-result.json`` files that are append-only on the branch: an edit or delete of one
  fails (``skill_rewrite_history.py``);
- the headline, the 8 gated and 6 carried floors, and every flip recomputed
  from the stored aggregates, never from the receipt's own claim. The first
  whole-corpus candidate pass for the head prompt surface sets the verdict;
- no change in the same branch to a module this check imports (``JUDGE_PATHS``).

``retired.json`` is ``{"retired": [{"scenario": "<id>", "test":
"<path>::[<Class>::]<name>"}]}``. Pytest must collect it, per pyproject.toml:
the file is ``tests/**/test_*.py``, each class starts with ``Test``, the
function starts with ``test_`` and sits in that class chain. A ``[param]`` id
fails, since only a run can confirm one: name the function without it.

A skill tagged ``reference`` that the branch touches also fails when its
``allowed-tools`` holds a grant outside a read-only allowlist. Bash is
allowed only for a read-only command or a script under the skill's own
``scripts/``. A wider grant makes it a driver under decision 1, so the tag
would dodge trigger 2. This rule goes past decision 9; the ADR-127 security
seat asked for it.

Limits, which stay with the reviewer: this check cannot prove the host ran
(a hand-built aggregate with consistent arithmetic passes); the ``trust`` block
of the receipt is attested by the author's tool; a rebase can drop a failed
run; and a PR that edits this check changes what it does (the same-branch rule
stops honest drift only).

EXIT CODES (ADR-035): 0 = no findings (prints examined counts); 1 =
findings; 2 = git or config error, including no base ref resolved.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent.parent
sys.path[:0] = [p for p in (str(_REPO_ROOT), str(_SCRIPT_DIR)) if p not in sys.path]

from skill_rewrite_cases import (  # noqa: E402
    CaseTree,
    corpus_sha256,
    load_cases,
    split_fingerprint,
)
from skill_rewrite_context import AGENT, SKILL, Context, Subject  # noqa: E402
from skill_rewrite_history import AGGREGATE_FILE, RECEIPT_FILE, Pass, aggregate_history  # noqa: E402
from skill_rewrite_receipt import MIN_GATED, Expected, verify_passes  # noqa: E402
from skill_rewrite_skills import (  # noqa: E402
    AGENT_DIR,
    MOVE_MIN_LINES,
    Git,
    GitError,
    SkillSide,
    agent_prompt_surface_sha256,
    agent_tree_sha256,
    moved_lines,
    read_agent,
    read_skill,
    reference_grant_findings,
    rows_digest,
)

EXIT_OK, EXIT_FINDINGS, EXIT_CONFIG = 0, 1, 2


def changed_paths(git: Git, merge_base: str, head: str) -> dict[str, str]:
    """Map each path changed from *merge_base* to *head* to its status letter."""
    raw = git.text("diff", "--name-status", "-z", "--no-renames", merge_base, head)
    parts = [p for p in raw.split("\0") if p]
    return {parts[i + 1]: parts[i][0] for i in range(0, len(parts) - 1, 2)}


def skill_names(paths: dict[str, str], subject: Subject = SKILL) -> set[str]:
    """Find the names of the *subject* kind that the changed *paths* belong to.

    Returns:
        The subject names.
    """
    return subject.names(paths)


def _surface_reasons(
    name: str, base: SkillSide, head: SkillSide, paths: dict[str, str], subject: Subject
) -> list[str]:
    if subject.kind == "agent":
        path = f"{AGENT_DIR}/{name}.md"
        return [f"the rendered agent file {path} changes"] if path in paths else []
    reasons = []
    if base.shape != head.shape and not (base.shape is None and head.shape == "reference"):
        reasons.append(f"metadata.shape changes from {base.shape} to {head.shape}")
    if "driver" in (base.shape, head.shape) and base.surface != head.surface:
        reasons.append("the prompt surface of a driver skill changes")
    return reasons


def gate_reasons(
    name: str, base: SkillSide, head: SkillSide, paths: dict[str, str], subject: Subject = SKILL
) -> list[str]:
    """Find the ADR-127 decision 7 triggers this branch fires for *name* (a skill or an agent).

    Returns:
        One reason per trigger that fires.
    """
    reasons = _surface_reasons(name, base, head, paths, subject)
    root = subject.evidence_root
    if any(p.startswith(f"{root}/{name}/") for p in paths):
        reasons.append(f"the branch changes {root}/{name}/")
    moved = moved_lines(base, head)
    if subject.kind == "skill" and base.skill_md_path and moved >= MOVE_MIN_LINES:
        reasons.append(f"{moved} lines move from SKILL.md into references/")
    return reasons


def _tree_digest(git: Git, ref: str, skill_dir: str, keep: Callable[[str], bool]) -> str:
    """SHA-256 of canonical JSON over sorted ``[relative path, file sha256]`` rows.

    The encoding is the one ``_skillopt_evidence_receipt._digest`` writes (PR B,
    ``src/claude/skills/skillopt/scripts/``), so a receipt the adapter writes
    recomputes here: sorted rows, ``,`` and ``:`` separators, ``ensure_ascii`` off,
    over the tracked files of the skill directory.
    """
    rows = sorted(
        [rel, hashlib.sha256(git.blob(ref, path)).hexdigest()]
        for path in git.files(ref, f"{skill_dir}/")
        if keep(rel := path[len(skill_dir) + 1 :])
    )
    return rows_digest(rows)


def skill_tree_sha256(git: Git, ref: str, skill_dir: str) -> str:
    """Hash of every tracked file under the skill directory, scripts included (ADR-057 item 6)."""
    return _tree_digest(git, ref, skill_dir, lambda _rel: True)


def prompt_surface_sha256(git: Git, ref: str, skill_dir: str) -> str:
    """Hash of ``SKILL.md`` and everything under ``references/``: the prose a model reads."""
    return _tree_digest(
        git, ref, skill_dir, lambda rel: rel == "SKILL.md" or rel.startswith("references/")
    )


def _load_json(ctx: Context, path: str) -> tuple[Any, str | None]:
    if path not in ctx.git.files(ctx.head, path):
        return None, f"{path} does not exist at HEAD"
    try:
        return json.loads(ctx.git.blob(ctx.head, path)), None
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return None, f"{path} is not readable JSON: {exc}"


def _load_passes(ctx: Context, results_dir: str) -> tuple[list[Pass], list[str]]:
    """Pass directories at head, sorted by name, each flagged new when absent at the merge base.

    Order of decision is not decided here: ``verify_passes`` orders by the aggregate
    ``startedAt``. A pass is ``<results_dir><pass-dir>/receipt.json`` beside
    ``aggregate-result.json``.
    Files directly under the skill directory belong to the legacy layout and are not passes.
    """
    problems: list[str] = []
    found: list[Pass] = []
    receipts = [
        f
        for f in ctx.git.files(ctx.head, results_dir)
        if f.endswith(f"/{RECEIPT_FILE}") and f[len(results_dir) :].count("/") == 1
    ]
    for lone in ctx.git.files(ctx.head, results_dir):
        directory = lone.rsplit("/", 1)[0]
        if (
            lone.endswith(f"/{AGGREGATE_FILE}")
            and lone[len(results_dir) :].count("/") == 1
            and f"{directory}/{RECEIPT_FILE}" not in receipts
        ):
            problems.append(f"{lone} has no {RECEIPT_FILE} beside it")
    for receipt_path in receipts:
        directory = receipt_path.rsplit("/", 1)[0]
        name = directory[len(results_dir) :]
        receipt, error = _load_json(ctx, receipt_path)
        aggregate, agg_error = _load_json(ctx, f"{directory}/{AGGREGATE_FILE}")
        if error or agg_error:
            problems += [e for e in (error, agg_error) if e]
            continue
        is_new = receipt_path not in ctx.git.files(ctx.merge_base, receipt_path)
        found.append(Pass(name, receipt, aggregate, is_new))
    return sorted(found, key=lambda p: p.name), problems


def _skill_expected(ctx: Context, name: str, head: SkillSide, tree: CaseTree) -> Expected:
    skill_dir = str(head.skill_md_path).rsplit("/", 1)[0]
    return Expected(
        skill=name,
        prompt_surface_sha256=prompt_surface_sha256(ctx.git, ctx.head, skill_dir),
        skill_tree_sha256=skill_tree_sha256(ctx.git, ctx.head, skill_dir),
        base_skill_tree_sha256=skill_tree_sha256(ctx.git, ctx.merge_base, skill_dir),
        cases_sha256=corpus_sha256(tree),
        split_fingerprint=split_fingerprint(tree),
        tree=tree,
    )


def _agent_expected(ctx: Context, name: str, tree: CaseTree) -> Expected:
    """An agent baseline holds the head plugin tree and the merge-base agent file.

    The tree hash leaves the agent file out, so ``Expected.tree_key`` pairs it with the surface
    hash. The baseline runs on the head tree, so a skill or sibling-agent edit in the same branch
    leaves no baseline on a tree the candidate never ran on.

    Returns:
        The receipt fields the passes of *name* must hold.
    """
    head_tree = agent_tree_sha256(ctx.plugin_rows(ctx.head), name)
    at_base = read_agent(ctx.git, ctx.merge_base, name).skill_md_path is not None
    return Expected(
        skill=name,
        prompt_surface_sha256=agent_prompt_surface_sha256(ctx.git, ctx.head, name),
        skill_tree_sha256=head_tree,
        base_skill_tree_sha256=head_tree,
        cases_sha256=corpus_sha256(tree),
        split_fingerprint=split_fingerprint(tree),
        tree=tree,
        agent=True,
        base_prompt_surface_sha256=(
            agent_prompt_surface_sha256(ctx.git, ctx.merge_base, name) if at_base else ""
        ),
    )


def verify_skill(ctx: Context, name: str, head: SkillSide) -> list[str]:
    """Check the evidence of one gated skill or agent.

    Returns:
        The findings.
    """
    tree, loaded = load_cases(ctx, name)
    problems: list[str] = list(loaded)
    if tree is None:
        return problems
    agent = ctx.subject.kind == "agent"
    if agent and len(tree.gated) < MIN_GATED:
        problems.append(
            f"{ctx.subject.cases_root}/{name}/ holds {len(tree.gated)} gated cases, "
            f"at least {MIN_GATED} needed: an agent under the floor cannot be gated"
        )
        return problems
    results_dir = f"{ctx.subject.evidence_root}/{name}/"
    passes, load_problems = _load_passes(ctx, results_dir)
    problems += load_problems + aggregate_history(ctx, results_dir)
    expected = _agent_expected(ctx, name, tree) if agent else _skill_expected(ctx, name, head, tree)
    problems += verify_passes(passes, expected, lambda sha: ctx.git.is_ancestor(sha, ctx.base_ref))
    return problems


# A gated change may not change the code that judges it: any module the check or runner imports.
# ``test_every_module_the_gate_and_both_runners_load_is_a_judge_path`` in
# ``tests/validation/test_agent_rewrite_gate.py`` recomputes that closure.
JUDGE_PATHS = (
    "scripts/__init__.py",
    "scripts/cli_exec.py",
    "scripts/eval/_",
    # The shared writer functions the receipt module imports (check_receipt, verdict_pass).
    "src/claude/skills/skillopt/scripts/_skillopt_",
    "scripts/hook_utilities/",
    "scripts/validation/__init__.py",
    "scripts/validation/check_skill_rewrite_evidence.py",
    "scripts/validation/checks_common.py",
    "scripts/validation/evidence.py",
    "scripts/validation/models.py",
    "scripts/validation/pre_pr_console.py",
    "scripts/validation/skill_rewrite_cases.py",
    "scripts/validation/skill_rewrite_collection.py",
    "scripts/validation/skill_rewrite_context.py",
    "scripts/validation/skill_rewrite_history.py",
    "scripts/validation/skill_rewrite_receipt.py",
    "scripts/validation/skill_rewrite_skills.py",
    "scripts/validation/subprocess_runner.py",
    "scripts/validation/windows_pipes.py",
    "scripts/validation/checks_ci_parity.py",
    "scripts/validation/pre_pr_sequence.py",
    ".github/workflows/pr-validation.yml",
    # The trust-check inputs live outside the case trees, so the freeze rule does not cover them.
    "evals/skills/_trust/",
    "evals/skills/run.py",
    "evals/agents/_trust/",
    "evals/agents/run.py",
)


def _log(message: str) -> None:
    print(f"[skill-rewrite-evidence] {message}")


def _gate_or_skip(
    name: str,
    sides: tuple[SkillSide, SkillSide],
    paths: dict[str, str],
    subject: Subject = SKILL,
    *,
    deleted: bool,
) -> list[str]:
    """Find the gate reasons for one readable skill or agent.

    Returns:
        The reasons, empty when it is not gated.
    """
    base, side = sides
    kind = subject.kind
    if side.skill_md_path is None:
        _log(f"{kind} {name} is deleted; nothing to evaluate")
        return []
    if base.skill_md_path is None and not deleted:
        _log(f"{kind} {name} is new; it has no base to hold against")
        return []
    reasons = gate_reasons(name, base, side, paths, subject)
    if base.skill_md_path is None:
        reasons.append(f"a new {kind} lands beside a deleted one, so it may be a rename")
    return reasons


def _lacks_case_tree(ctx: Context, name: str, base: SkillSide, *, deleted: bool) -> bool:
    """Tell whether an agent was never gated for want of a case tree.

    The tree must be absent at the merge base and at HEAD. A tree present at the
    merge base but gone at HEAD is a deletion, and a new agent file beside a deleted
    one may be a rename: both fall through so the gate fails closed.

    Returns:
        True when the agent has no case tree at either ref and is not a possible rename.
    """
    root = f"{ctx.subject.cases_root}/{name}/"
    if ctx.git.files(ctx.head, root) or ctx.git.files(ctx.merge_base, root):
        return False
    return not (base.skill_md_path is None and deleted)


def _examine(
    ctx: Context,
    name: str,
    sides: tuple[SkillSide, SkillSide],
    paths: dict[str, str],
    *,
    deleted: bool,
) -> tuple[list[str], bool]:
    """Check one changed skill or agent.

    Returns:
        The findings, and whether it is gated.
    """
    base, side = sides
    subject = ctx.subject
    errors = [e for e in (base.error, side.error, side.tools_error) if e and side.skill_md_path]
    if errors:
        return [f"{name}: {e}" for e in errors], False
    if subject.kind == "agent" and _lacks_case_tree(ctx, name, base, deleted=deleted):
        _log(f"agent {name} is not gated: {subject.cases_root}/{name}/ holds no case tree")
        return [], False
    findings = []
    if side.shape == "reference":
        findings = [f"{name}: {f}" for f in reference_grant_findings(name, side.allowed_tools)]
    reasons = _gate_or_skip(name, sides, paths, subject, deleted=deleted)
    if not reasons:
        _log(f"{subject.kind} {name} is not gated: no ADR-127 decision 7 trigger fired")
        return findings, False
    _log(f"{subject.kind} {name} is gated: {'; '.join(reasons)}")
    judge = sorted(p for p in paths if p.startswith(JUDGE_PATHS))
    if judge:
        findings.append(f"{name}: a gated change may not also change {judge}")
    findings += [f"{name}: {f}" for f in verify_skill(ctx, name, side)]
    return findings, True


def run_check(git: Git, base_ref: str, head: str = "HEAD") -> tuple[list[str], int, int]:
    """Check the skills, then the agents, that the branch changes.

    Returns:
        The findings, the count of subjects examined, and the count gated.
    """
    # Pin both symbolic refs once, so the diff and every later read see the same commits.
    head = git.text("rev-parse", "--verify", f"{head}^{{commit}}").strip()
    base_ref = git.text("rev-parse", "--verify", f"{base_ref}^{{commit}}").strip()
    merge_base = git.text("merge-base", base_ref, head).strip()
    paths = changed_paths(git, merge_base, head)
    commits = git.text("rev-list", "--reverse", "--topo-order", f"{merge_base}..{head}").split()
    findings: list[str] = []
    examined = gated = 0
    for subject, read in ((SKILL, read_skill), (AGENT, read_agent)):
        ctx = Context(git, base_ref, head, merge_base, commits, subject)
        found, seen, was_gated = _run_subject(ctx, paths, read)
        findings += found
        examined += seen
        gated += was_gated
    return findings, examined, gated


def _run_subject(
    ctx: Context, paths: dict[str, str], read: Callable[[Git, str, str], SkillSide]
) -> tuple[list[str], int, int]:
    """Examine every skill or agent of one subject kind that the branch changes.

    Returns:
        The findings, the count of subjects examined, and the count gated.
    """
    subject, git = ctx.subject, ctx.git
    sides = {
        n: (read(git, ctx.merge_base, n), read(git, ctx.head, n))
        for n in sorted(skill_names(paths, subject))
    }
    deleted = any(b.skill_md_path and not h.skill_md_path for b, h in sides.values())
    findings: list[str] = []
    examined = gated = 0
    for name, pair in sides.items():
        if pair[0].skill_md_path is None and pair[1].skill_md_path is None:
            if any(p.startswith(f"{subject.evidence_root}/{name}/") for p in paths):
                findings.append(f"{subject.evidence_root}/{name}/ names no {subject.kind}")
            continue
        examined += 1
        found, is_gated = _examine(ctx, name, pair, paths, deleted=deleted)
        findings += found
        gated += is_gated
    return findings, examined, gated


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument("--repo-root", default=str(_REPO_ROOT), help="Repository root path.")
    parser.add_argument("--base-ref", default=None, help="Base ref (default: resolved PR base).")
    parser.add_argument(
        "--head-ref",
        default="HEAD",
        help="Commit under test. CI passes the PR head, not the synthetic merge commit.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.repo_root).resolve()
    base_ref = args.base_ref
    if base_ref is None:
        from checks_common import _resolve_default_base_ref

        base_ref = _resolve_default_base_ref(root)
        if base_ref is None:
            # A blocking gate that cannot see the diff has not run. Say so.
            print("[skill-rewrite-evidence] no base ref resolved; pass --base-ref", file=sys.stderr)
            return EXIT_CONFIG
    try:
        findings, examined, gated = run_check(Git(root), base_ref, args.head_ref)
    except GitError as exc:
        print(f"[skill-rewrite-evidence] {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except (ImportError, OSError, SyntaxError) as exc:
        print(f"[skill-rewrite-evidence] cannot load the check: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    for finding in findings:
        print(f"[skill-rewrite-evidence] FAIL {finding}")
    print(
        f"[skill-rewrite-evidence] {len(findings)} findings; {examined} changed skills "
        f"examined, {gated} gated (ADR-127 decision 9)"
    )
    return EXIT_FINDINGS if findings else EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
