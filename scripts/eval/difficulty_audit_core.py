#!/usr/bin/env python3
"""Score and plan rules for `difficulty_audit.py` (issue #8334). No model call, no file write.

A corpus is one case directory of a plugin eval tree: `skills/github` is `evals/skills/github`.
A cold run gives the model the case and an empty plugin, so no skill, agent, or rule of this
repository is in context. A case the model passes cold on its first try cannot show that the
toolkit helped, and it cannot rank two versions of a skill.

The first try is the earliest cold run that got a score. An errored run, or one whose paid graders
the host skipped, is no try: the case is counted as errored until a later run scores it.
First-try rate: cases whose first try passed, over cases that have one.

Exit codes (AGENTS.md): this module has no entry point; `difficulty_audit.py` owns them.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import TYPE_CHECKING, NamedTuple, TypedDict

from convert_agent_scenarios import PROTECTED_CASES
from skill_cases import CaseTreeError, parse_frontmatter

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from pathlib import Path

TREES = {"skills": "evals/skills", "agents": "evals/agents"}
#: A corpus above this first-try rate is saturated (issue #8334 acceptance).
THRESHOLD = 0.90
#: One pass is weak evidence, so a case retires only after this many cold runs, all passed.
RETIRE_RUNS = 3
#: Retiring never takes a corpus below this many cases. It is `MIN_GATED` of the rewrite
#: evidence gate (scripts/validation/skill_rewrite_receipt.py); a test keeps the two equal.
KEEP_CASES = 8
#: The gate of a request the skill must not act on.
NEGATIVE_GATE = "gate:skip-rule-not-applicable"


class AuditError(Exception):
    """The audit cannot go on. `code` is the exit code: 2 for an input, 3 for a GitHub call."""

    def __init__(self, message: str, code: int = 2) -> None:
        """Keep the message and the exit code."""
        super().__init__(message)
        self.code = code


class HostRun(TypedDict, total=False):
    """The fields of one run in the host `result.json` that the audit reads."""

    startedAt: str
    passed: bool
    error: str | None
    skippedPaidGraders: bool
    costUsd: float
    judgeCostUsd: float


class HostCase(TypedDict):
    """One case in the host `result.json`."""

    dir: str
    arms: dict[str, list[HostRun]]


class HostSuite(TypedDict, total=False):
    """The settings one host run used."""

    modelOverride: str
    judgeModel: str


class HostResult(TypedDict, total=False):
    """The fields of the host `result.json` that the audit reads."""

    startedAt: str
    claudeVersion: str
    partial: bool
    partialReason: str | None
    suite: HostSuite
    cases: list[HostCase]


class Run(NamedTuple):
    """One scored or errored cold run of a case."""

    started_at: str
    passed: bool | None


class CaseInfo(NamedTuple):
    """What the plan needs from a case on disk."""

    corpus: str
    case: str
    gate: str
    guard: bool
    security: bool = False


class PlanRow(TypedDict):
    """One saturated case and what to do with it."""

    case: str
    action: str
    reason: str
    cold_runs: int
    cold_passes: int


class CorpusRow(TypedDict):
    """One corpus in the report."""

    corpus: str
    cases: int
    scored: int
    errored: int
    not_run: int
    first_try_passes: int
    rate: float | None
    saturated: bool
    plan: list[PlanRow]


def _security_tier(folder: Path) -> bool:
    """Say whether `split.json` declares the security tier, whose cases never retire.

    Returns:
        True for the security tier.

    Raises:
        AuditError: The file exists and cannot be read.
    """
    path = folder / "split.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except (OSError, ValueError) as exc:
        msg = f"cannot read {path}: {exc}"
        raise AuditError(msg) from exc
    return isinstance(data, dict) and data.get("tier") == "security"


def read_case(prompt: Path, corpus: str, *, security: bool = False) -> CaseInfo:
    """Read one `prompt.md`.

    A guard is a negative control: it fails when the toolkit fires on the wrong request. Its tag
    is `forbid-route:` or the `NEGATIVE_GATE`. A model alone passes it by design, so passing cold
    says nothing about its worth.

    Returns:
        The case facts the plan uses.

    Raises:
        AuditError: The frontmatter cannot be read.
    """
    try:
        meta, _ = parse_frontmatter(prompt.read_text(encoding="utf-8"), str(prompt))
    except (OSError, UnicodeDecodeError, CaseTreeError) as exc:
        msg = f"cannot read case {prompt}: {exc}"
        raise AuditError(msg) from exc
    listed = meta.get("tags")
    tags = [t for t in listed if isinstance(t, str)] if isinstance(listed, list) else []
    gate = next((t for t in tags if t.startswith("gate:")), "")
    guard = gate == NEGATIVE_GATE or any(t.startswith("forbid-route:") for t in tags)
    return CaseInfo(corpus, prompt.parent.name, gate, guard, security)


def scaffold_cases(root: Path) -> list[str]:
    """Name the cases whose `case.yaml` builds a repository first.

    They need `claude plugin eval --scaffold` and granted tools. A cold run has neither, so its
    failure says nothing about difficulty.

    Returns:
        The names, as `<tree>/<folder>/<case>`.
    """
    return sorted(
        f"{tree}/{path.parent.relative_to(root / rel).as_posix()}"
        for tree, rel in TREES.items()
        for path in (root / rel).glob("*/*/case.yaml")
    )


def read_cases(root: Path) -> dict[str, list[CaseInfo]]:
    """Read every active case, by corpus name. `_`-prefixed directories hold no corpus.

    The `scaffold_cases` are left out.

    Returns:
        The cases of each corpus, both sorted by name.

    Raises:
        AuditError: A tree is missing or holds no case.
    """
    corpora: dict[str, list[CaseInfo]] = {}
    for tree, rel in TREES.items():
        base = root / rel
        found = 0
        dirs = [p for p in base.iterdir() if p.is_dir()] if base.is_dir() else []
        for folder in sorted(p for p in dirs if not p.name.startswith("_")):
            name = f"{tree}/{folder.name}"
            tier = _security_tier(folder)
            prompts = sorted(
                p for p in folder.glob("*/prompt.md") if not p.with_name("case.yaml").exists()
            )
            cases = [
                read_case(
                    p, name, security=tier or f"{folder.name}/{p.parent.name}" in PROTECTED_CASES
                )
                for p in prompts
            ]
            if cases:
                corpora[name] = cases
                found += len(cases)
        if not found:
            msg = f"no cases under {base}"
            raise AuditError(msg)
    return corpora


def _start(run: Run) -> str:
    return run.started_at


def _first_try(runs: list[Run]) -> bool | None:
    scored = [run for run in runs if run.passed is not None]
    return min(scored, key=_start).passed if scored else None


def _score(run: HostRun) -> bool | None:
    if run.get("error") or run.get("skippedPaidGraders"):
        return None
    return run.get("passed")


def read_runs(result: HostResult, tree: str) -> dict[tuple[str, str], list[Run]]:
    """Take the runs of each case from one host `result.json`.

    Returns:
        The runs by (corpus, case).

    Raises:
        AuditError: The result does not have the host shape.
    """
    runs: dict[tuple[str, str], list[Run]] = {}
    try:
        for case in result["cases"]:
            _, folder, name = str(case["dir"]).split("/")
            rows = [Run(str(r["startedAt"]), _score(r)) for a in case["arms"].values() for r in a]
            runs.setdefault((f"{tree}/{folder}", name), []).extend(rows)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        msg = f"result does not have the plugin eval shape: {exc!r}"
        raise AuditError(msg) from exc
    return runs


def _plan_case(info: CaseInfo, runs: list[Run], *, can_drop: bool, gate_shared: bool) -> PlanRow:
    scored = [r.passed for r in runs if r.passed is not None]
    passes = sum(scored)
    action = "harden"
    if info.guard:
        action, reason = "keep", "guard case: a cold pass is its expected result"
    elif passes < len(scored):
        action, reason = "keep", "a repeat cold run failed, so the case still separates"
    elif len(scored) < RETIRE_RUNS:
        reason = f"{len(scored)} cold run(s); a retirement needs {RETIRE_RUNS} passes"
    elif info.security:
        reason = "security tier: keep it, and add a harder variant"
    elif not gate_shared:
        reason = "the only case for its gate: add a harder variant before it goes"
    elif not can_drop:
        reason = f"the corpus keeps at least {KEEP_CASES} cases: add a harder variant, drop nothing"
    else:
        action, reason = "retire", f"passed {passes} of {len(scored)} cold runs"
    return PlanRow(
        case=info.case, action=action, reason=reason, cold_runs=len(scored), cold_passes=passes
    )


def plan_corpus(cases: list[CaseInfo], runs: Mapping[tuple[str, str], list[Run]]) -> list[PlanRow]:
    """Plan each case of a saturated corpus whose first cold run passed.

    Returns:
        One row per such case, in case order. Retirements stop at the corpus floor and never
        remove the last case of a gate.
    """
    left = len(cases)
    gates = Counter(info.gate for info in cases)
    rows = []
    for info in cases:
        seen = runs.get((info.corpus, info.case)) or []
        if not _first_try(seen):
            continue
        shared = not info.gate or gates[info.gate] > 1
        row = _plan_case(info, seen, can_drop=left > KEEP_CASES, gate_shared=shared)
        if row["action"] == "retire":
            left -= 1
            gates[info.gate] -= 1
        rows.append(row)
    return rows


def audit(
    corpora: Mapping[str, list[CaseInfo]], runs: Mapping[tuple[str, str], list[Run]]
) -> list[CorpusRow]:
    """Score every corpus, and plan the saturated ones.

    Returns:
        One row per corpus, highest first-try rate first. A corpus with no scored case has
        rate None and is not saturated.
    """
    rows: list[CorpusRow] = []
    for name, cases in corpora.items():
        firsts = [_first_try(runs[key]) for c in cases if runs.get(key := (name, c.case))]
        scored = [p for p in firsts if p is not None]
        rate = sum(scored) / len(scored) if scored else None
        saturated = bool(rate and rate > THRESHOLD)
        rows.append(
            CorpusRow(
                corpus=name,
                cases=len(cases),
                scored=len(scored),
                errored=len(firsts) - len(scored),
                not_run=len(cases) - len(firsts),
                first_try_passes=sum(scored),
                rate=round(rate, 4) if scored and rate else rate,
                saturated=saturated,
                plan=plan_corpus(cases, runs) if saturated else [],
            )
        )
    return sorted(rows, key=lambda r: (not r["scored"], -(r["rate"] or 0), r["corpus"]))


def crossed(rows: Iterable[CorpusRow], previous: Iterable[CorpusRow]) -> list[str]:
    """Name the corpora that are saturated now and were not in the previous audit.

    Returns:
        The corpus names, in report order.
    """
    before = {row["corpus"] for row in previous if row["saturated"]}
    return [row["corpus"] for row in rows if row["saturated"] and row["corpus"] not in before]
