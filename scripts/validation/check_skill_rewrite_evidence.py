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

# Sibling modules import by name, so the repo root and this directory go on sys.path first.
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import skill_rewrite_history as history
from skill_rewrite_agent_rows import read_agent, rows_digest
from skill_rewrite_cases import CaseTree, corpus_sha256, load_cases, split_fingerprint
from skill_rewrite_context import Context
from skill_rewrite_expected import agent_expected, lacks_case_tree, run_subject, surface_reasons
from skill_rewrite_owner_decision import OWNER_DECISION_FILE, new_decisions, parse_decisions
from skill_rewrite_receipt import MIN_GATED, Expected, verify_passes
from skill_rewrite_skills import (
    MOVE_MIN_LINES,
    Git,
    GitError,
    SkillSide,
    moved_lines,
    read_skill,
    reference_grant_findings,
)
from skill_rewrite_subject import AGENT, SKILL, Subject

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


def gate_reasons(
    name: str, base: SkillSide, head: SkillSide, paths: dict[str, str], subject: Subject = SKILL
) -> list[str]:
    """Find the ADR-127 decision 7 triggers this branch fires for *name* (a skill or an agent).

    Returns:
        One reason per trigger that fires.
    """
    reasons: list[str] = surface_reasons(name, base, head, paths, subject)
    root = subject.evidence_root
    if any(p.startswith(f"{root}/{name}/") for p in paths):
        reasons.append(f"the branch changes {root}/{name}/")
    moved = moved_lines(base, head)
    if subject.kind == "skill" and base.skill_md_path and moved >= MOVE_MIN_LINES:
        reasons.append(f"{moved} lines move from SKILL.md into references/")
    return reasons


def _tree_digest(git: Git, ref: str, skill_dir: str, keep: Callable[[str], bool]) -> str:
    """SHA-256 of canonical JSON over sorted ``[relative path, file sha256]`` rows.

    The encoding is the one ``_skillopt_evidence_receipt.digest_files`` writes (PR B,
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


def _load_passes(ctx: Context, results_dir: str) -> tuple[list[history.Pass], list[str]]:
    """Pass directories at head, sorted by name, each flagged new when absent at the merge base.

    Order of decision is not decided here: ``verify_passes`` orders by the aggregate
    ``startedAt``. A pass is ``<results_dir><pass-dir>/receipt.json`` beside
    ``aggregate-result.json``.
    Files directly under the skill directory belong to the legacy layout and are not passes.
    """
    problems: list[str] = []
    found: list[history.Pass] = []
    receipts = [
        f
        for f in ctx.git.files(ctx.head, results_dir)
        if f.endswith(f"/{history.RECEIPT_FILE}") and f[len(results_dir) :].count("/") == 1
    ]
    for lone in ctx.git.files(ctx.head, results_dir):
        directory = lone.rsplit("/", 1)[0]
        if (
            lone.endswith(f"/{history.AGGREGATE_FILE}")
            and lone[len(results_dir) :].count("/") == 1
            and f"{directory}/{history.RECEIPT_FILE}" not in receipts
        ):
            problems.append(f"{lone} has no {history.RECEIPT_FILE} beside it")
    for receipt_path in receipts:
        directory = receipt_path.rsplit("/", 1)[0]
        name = directory[len(results_dir) :]
        receipt, error = _load_json(ctx, receipt_path)
        aggregate, agg_error = _load_json(ctx, f"{directory}/{history.AGGREGATE_FILE}")
        if error or agg_error:
            problems += [e for e in (error, agg_error) if e]
            continue
        is_new = receipt_path not in ctx.git.files(ctx.merge_base, receipt_path)
        found.append(history.Pass(name, receipt, aggregate, is_new))
    return sorted(found, key=lambda p: p.name), problems


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Build an object and refuse a repeated key, so the diff and the gate read one value."""
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError("an object repeats a key")
    return dict(pairs)


def _owner_decisions(ctx: Context, results_dir: str) -> tuple[list[dict[str, str]], list[str]]:
    """The owner-decision entries this branch adds, and the findings of the record file.

    The file is append-only: entries at the merge base are history, kept unchanged at head.
    A record that vanishes at head, or is not readable JSON of the fixed shape, is a finding.
    """
    path = f"{results_dir}{OWNER_DECISION_FILE}"
    at_base = path in ctx.git.files(ctx.merge_base, path)
    if path not in ctx.git.files(ctx.head, path):
        return [], [f"{path} was deleted: the record is append-only"] if at_base else []
    try:
        doc = json.loads(ctx.git.blob(ctx.head, path), object_pairs_hook=_unique_pairs)
    except (ValueError, UnicodeDecodeError) as exc:
        return [], [f"{path} is not readable JSON: {exc}"]
    head_entries, problems = parse_decisions(doc)
    if problems:
        return [], [f"{path}: {p}" for p in problems]
    base_entries: list[dict[str, str]] = []
    if at_base:
        try:
            base_doc = json.loads(
                ctx.git.blob(ctx.merge_base, path), object_pairs_hook=_unique_pairs
            )
        except (ValueError, UnicodeDecodeError) as exc:
            return [], [f"{path} at the merge base is not readable JSON: {exc}"]
        base_entries, base_problems = parse_decisions(base_doc)
        if base_problems:
            return [], [f"{path} at the merge base: {p}" for p in base_problems]
    added, order_problems = new_decisions(head_entries, base_entries)
    return added, [f"{path}: {p}" for p in order_problems]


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
    if agent and tree.tier == "security":
        problems += [
            f"security tier needs deterministic graders: {c}"
            for c in sorted(set(tree.files) - set(tree.gated))
        ]
    if agent and len(tree.gated) < MIN_GATED:
        problems.append(
            f"{ctx.subject.cases_root}/{name}/ holds {len(tree.gated)} gated cases, "
            f"at least {MIN_GATED} needed: an agent under the floor cannot be gated"
        )
        return problems
    results_dir = f"{ctx.subject.evidence_root}/{name}/"
    passes, load_problems = _load_passes(ctx, results_dir)
    problems += load_problems
    decisions: list[dict[str, str]] = []
    if not agent:
        decisions, decision_problems = _owner_decisions(ctx, results_dir)
        problems += decision_problems + history.aggregate_history(ctx, results_dir)
    expected = agent_expected(ctx, name, tree) if agent else _skill_expected(ctx, name, head, tree)
    problems += verify_passes(
        passes,
        expected,
        lambda sha: ctx.git.is_ancestor(sha, ctx.base_ref),
        report=_log,
        owner_decisions=decisions,
    )
    return problems


# A gated change may not change the code that judges it: any module the check or runner imports.
# Tests: ``test_skill_rewrite_judge_paths.py`` walks the imports of this check and the eval runner;
# ``test_agent_rewrite_gate.py`` loads the gate and both ``run.py`` runners (``tests/validation/``).
JUDGE_PATHS = (
    "scripts/__init__.py",
    "scripts/cli_exec.py",
    "scripts/eval/_",
    # On sys.path ahead of this directory: a new module there could shadow an imported one.
    "src/claude/skills/skillopt/scripts/",
    # The whole package: a new module or subpackage could shadow an imported one.
    "scripts/hook_utilities/",
    "scripts/validation/__init__.py",
    "scripts/validation/check_skill_rewrite_evidence.py",
    "scripts/validation/checks_common.py",
    "scripts/validation/evidence.py",
    "scripts/validation/models.py",
    "scripts/validation/pre_pr_console.py",
    "scripts/validation/skill_rewrite_",
    "scripts/validation/subprocess_runner.py",
    "scripts/validation/windows_pipes.py",
    "scripts/validation/checks_ci_parity.py",
    "scripts/validation/pre_pr_sequence.py",
    ".github/workflows/pr-validation.yml",
    # The trust-check inputs live outside the case trees, so the freeze rule does not cover them.
    "evals/skills/_trust/",
    "evals/skills/run.py",
    "evals/agents/_trust/",
    *(
        f"evals/agents/{name}.py"
        for name in ("run", "run_aggregate", "run_args", "run_guards", "run_probe")
    ),
)


def _log(message: str) -> None:
    print(f"[skill-rewrite-evidence] {message}")


def _gate_or_skip(
    name: str,
    sides: tuple[SkillSide, SkillSide],
    paths: dict[str, str],
    subject: Subject = SKILL,
    *,
    deleted: list[str],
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
    if base.skill_md_path is None and not deleted and kind == "skill":
        _log(f"{kind} {name} is new; it has no base to hold against")
        return []
    reasons = gate_reasons(name, base, side, paths, subject)
    if base.skill_md_path is None and deleted:
        reasons.append(f"a new {kind} lands beside a deleted one, so it may be a rename")
    return reasons


def _examine(
    ctx: Context,
    name: str,
    sides: tuple[SkillSide, SkillSide],
    paths: dict[str, str],
    *,
    deleted: list[str],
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
    renamed = deleted
    if base.skill_md_path is not None:
        renamed = []
    if subject.kind == "agent" and lacks_case_tree(ctx, name, renamed_from=renamed):
        _log(f"agent {name} is not gated: {subject.cases_root}/{name}/ holds no case tree")
        return [], False
    findings: list[str] = []
    if side.shape == "reference":
        findings += [f"{name}: {f}" for f in reference_grant_findings(name, side.allowed_tools)]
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
        if subject.kind == "agent":
            findings += history.agent_history(ctx, paths)
        found, seen, was_gated = run_subject(ctx, paths, read, _examine)
        findings += found
        examined += seen
        gated += was_gated
    return findings, examined, gated


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[2]),
        help="Repository root path.",
    )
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
