#!/usr/bin/env python3
"""Run eval cases cold for `difficulty_audit.py` (issue #8334): the case and an empty plugin.

The pass goes through `evals/skills/run.py`, which owns the host command line, the cost ceiling,
the timeout, and the ledger line. This module supplies a root with no skill, agent, hook, or rule.

Exit codes (AGENTS.md): this module has no entry point; `difficulty_audit.py` owns them.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
from typing import TYPE_CHECKING, NamedTuple, Protocol, cast

from difficulty_audit_core import TREES, AuditError, HostResult, read_runs

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from difficulty_audit_core import CaseInfo, Run

MANIFEST = {"name": "cold", "version": "0.0.0", "description": "Empty: the model runs alone."}
CONCURRENCY = 8
#: Highest cost of one cold run seen on claude-opus-5-6 on 2026-12-24, judge included, rounded up.
#: `--dry-run` multiplies it by the planned runs. The ceiling is what limits spend.
USD_PER_RUN = 0.25


class ColdPass(NamedTuple):
    """The settings of one cold pass over one tree."""

    tree: str
    model: str
    judge_model: str
    runs: int
    max_cost_usd: float
    out: Path


class SkillsRunner(Protocol):
    """The parts of `evals/skills/run.py` this module calls."""

    EXIT_CONFIG: int

    def run_pass(
        self, argv: list[str], *, build: Callable[..., Path], ledger: Path
    ) -> tuple[int, str | None]:
        """Run one pass and log its cost."""


def cold_builder(cases: Sequence[CaseInfo], tree: str) -> Callable[..., Path]:
    """Make the `build` hook `run_pass` calls.

    Returns:
        A function that writes `<work>/root` with an empty plugin and copies of `cases`.
    """

    def build(repo: Path, work: Path, **_: list[str] | None) -> Path:
        root = work / "root"
        if work.resolve().is_relative_to(repo.resolve()):
            msg = "--out must be outside the repository"
            raise ValueError(msg)
        if root.exists():
            msg = f"{root} exists; pass a new --out"
            raise ValueError(msg)
        (root / ".claude-plugin").mkdir(parents=True)
        manifest = root / ".claude-plugin" / "plugin.json"
        manifest.write_text(json.dumps(MANIFEST), encoding="utf-8")
        for info in cases:
            folder = info.corpus.split("/", 1)[1]
            source = repo / TREES[tree] / folder / info.case
            target = root / "evals" / folder / info.case
            shutil.copytree(source / "graders", target / "graders")
            shutil.copy2(source / "prompt.md", target / "prompt.md")
        return root

    return build


def load_skills_runner(repo: Path) -> SkillsRunner:
    """Import `evals/skills/run.py`, which is a script and not in a package.

    Returns:
        The module.

    Raises:
        AuditError: The file cannot be loaded.
    """
    path = repo / "evals" / "skills" / "run.py"
    spec = importlib.util.spec_from_file_location("difficulty_audit_skills_run", path)
    if not (path.is_file() and spec and spec.loader):
        msg = f"cannot load {path}"
        raise AuditError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return cast("SkillsRunner", module)


def run_cold(plan: ColdPass, cases: Sequence[CaseInfo], runner: SkillsRunner, ledger: Path) -> str:
    """Run one cold pass and log its cost to `ledger`.

    The host exits 1 when any case fails, which is the normal outcome here, so the exit code
    does not decide success. A usable, complete result file does.

    Returns:
        "" when the pass finished and every case has a scored run. Else the reason, and the name of
        each case without a score, so they can run again with `--only`.

    Raises:
        AuditError: The runner refused the pass before any call.
    """
    argv = ["--out", str(plan.out), "--max-cost-usd", f"{plan.max_cost_usd:.2f}"]
    argv += ["--judge-model", plan.judge_model, "--stage", "0", "--kind", "baseline"]
    argv += ["--skill", plan.tree, "--note", f"difficulty audit, cold, {len(cases)} cases"]
    argv += ["--", "--ablation", "none", "--runs", str(plan.runs)]
    argv += ["--concurrency", str(CONCURRENCY), "--model", plan.model]
    code, timed_out = runner.run_pass(argv, build=cold_builder(cases, plan.tree), ledger=ledger)
    if code == runner.EXIT_CONFIG:
        msg = f"{plan.tree}: the runner refused the pass; its reason is above"
        raise AuditError(msg)
    reason = timed_out or ""
    runs: Mapping[tuple[str, str], list[Run]] = {}
    if not reason:
        try:
            result = load_result(plan.out / "result.json")
            runs = read_runs(result, plan.tree)
            if result.get("partial"):
                reason = f"partial result: {result.get('partialReason', 'no reason given')}"
        except AuditError as exc:
            reason = str(exc)
    empty = [
        f"{c.corpus}/{c.case}"
        for c in cases
        if all(r.passed is None for r in runs.get((c.corpus, c.case)) or [])
    ]
    if empty:
        reason += f"{'; ' if reason else ''}no score for {len(empty)} cases: {', '.join(empty)}"
    return reason


def load_result(path: Path) -> HostResult:
    """Read one host result file.

    Returns:
        The JSON object.

    Raises:
        AuditError: The file is missing, is not JSON, or is not an object.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        msg = f"cannot read {path}: {exc}"
        raise AuditError(msg) from exc
    if not isinstance(data, dict):
        msg = f"{path} is not a JSON object"
        raise AuditError(msg)
    return cast("HostResult", data)
