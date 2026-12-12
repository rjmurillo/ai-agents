"""Recompute skill rewrite pass receipts (schema 2) and check the decision 7 floors.

Pure: reads parsed JSON and returns findings; it calls neither git nor a model.
``check_skill_rewrite_evidence.py`` loads the inputs and calls
:func:`verify_passes`. The contract is ADR-057 Amendment 2026-11-28 items 3, 5
and 6, and ADR-087 amendment item 2.

The skillopt adapter (``src/claude/skills/skillopt/scripts/``) writes one receipt per pass,
beside the ``aggregate-result.json`` it binds with ``aggregate_sha256``. The gate imports the
adapter's ``verdict_pass``, and ``skill_rewrite_case_stats.py`` imports its ``case_arm_stats``,
so writer and gate share one implementation. Pass order comes from the aggregate ``startedAt``
(bound by ``aggregate_sha256``; ``order_findings`` in ``skill_rewrite_passes.py``), then the
pass directory name. A missing or equal ``startedAt`` among candidates is a finding.

Stored aggregates are the host ``claude plugin eval --json`` result (schema "1",
CLI 2.1.332). The run, case and headline formulas the gate fixes, because the host
leaves them open, are in ``skill_rewrite_case_stats.py``. The ``trust`` block holds the
adapter's three reports: ``floor.valid``, ``probe.passed`` and ``oracle.ok`` must each be
true on the deciding pass. :func:`floor_findings` checks the ADR-127 decision 7
floors on the baseline pass: ``MIN_GATED`` gated cases, of which ``MIN_CARRIED`` pass
every baseline run.

Divergence from the writer: the gate reads no traces (``read_traces=False``). A skill run never
gets the refusal class here; an agent run whose fields look genuine keeps a stored refusal. The
gate skips the free-form ``gate`` block, whose ``ACCEPT``/``REJECT_*`` verdict is the sel gate.

Limit, carried from ADR-127 decision 9: this proves the receipts are consistent
with themselves and the tree. It cannot prove the host produced the aggregates.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from skill_rewrite_agent_stats import receipt_findings
from skill_rewrite_case_stats import (
    CaseStats,
    Record,
    aggregate_stats,
    compare,
    compare_noise_aware,
    headline_findings,
    unstable,
    whole_corpus,
)
from skill_rewrite_cases import CaseTree
from skill_rewrite_history import Pass, order_findings, pass_key
from skill_rewrite_owner_decision import Entry, decision_findings
from skill_rewrite_passes import comparable_findings, log_coverage

_SKILLOPT_SCRIPTS = Path(__file__).resolve().parents[2] / "src/claude/skills/skillopt/scripts"
if str(_SKILLOPT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SKILLOPT_SCRIPTS))
from _skillopt_evidence_receipt import verdict_pass  # noqa: E402
from _skillopt_patching import SkillOptError  # noqa: E402

SCHEMA = 2
MIN_GATED = 8
MIN_CARRIED = 6
DEFAULT_RUNS = 3
SECURITY_RUNS = 5
# Ceiling on the attested noise floor of an agent receipt (ADR-057 Amendment 2026-12-08 item 4).
# The measured orchestrator floors were 0.0286 and 0.0438; a larger floor disables the drop test.
FLOOR_MAX = 0.1
TRUST_PASS_KEYS = (("floor", "valid"), ("probe", "passed"), ("oracle", "ok"))
_SHA1 = re.compile(r"^[0-9a-f]{40}$")
_IDENTITY_KEYS = ("cases_sha256", "split_fingerprint")


def floor_findings(before: dict[str, CaseStats], required: int) -> list[str]:
    """ADR-127 decision 7 floors on gated cases: 8 gated, 6 carried."""
    problems = []
    if len(before) < MIN_GATED:
        problems.append(f"gated-case floor: {len(before)} gated cases, at least {MIN_GATED} needed")
    carried = sum(
        1
        for b in before.values()
        if not unstable(b, required) and b.runs >= required and b.passes == b.runs
    )
    if carried < MIN_CARRIED:
        problems.append(
            f"carried floor: {carried} gated cases pass every baseline run, "
            f"at least {MIN_CARRIED} needed"
        )
    return problems


@dataclass(frozen=True)
class Expected:
    """What the tree at head and at the merge base say the receipts must hold."""

    skill: str
    prompt_surface_sha256: str
    skill_tree_sha256: str
    base_skill_tree_sha256: str
    cases_sha256: str
    split_fingerprint: str
    tree: CaseTree
    agent: bool = False
    base_prompt_surface_sha256: str = ""

    @property
    def tree_key(self) -> str:
        """The key of the deciding pass: the head tree, plus the head surface for an agent."""
        return pass_key(self.skill_tree_sha256, self.prompt_surface_sha256, agent=self.agent)

    @property
    def base_tree_key(self) -> str:
        """The key of the baseline pass.

        A skill baseline holds the merge-base skill tree. An agent baseline holds the head
        plugin tree (``skill_tree_sha256`` leaves the agent file out, so a baseline on the
        merge-base tree would not compare when a skill changes too) and the merge-base agent file.
        """
        return pass_key(
            self.base_skill_tree_sha256, self.base_prompt_surface_sha256, agent=self.agent
        )


def _pass_findings(
    p: Pass, expected: Expected, ancestor: Callable[[str], bool | None]
) -> list[str]:
    where = f"pass {p.name}"
    if not isinstance(p.receipt, dict) or not isinstance(p.aggregate, dict):
        return [f"{where}: receipt or aggregate is not a JSON object"]
    try:
        problems = [
            f"{where}: {r}" for r in receipt_findings(p.receipt, p.aggregate, agent=expected.agent)
        ]
    except SkillOptError as exc:
        return [f"{where}: {exc}"]
    r = p.receipt
    if r["skill"] != expected.skill:
        problems.append(f"{where}: receipt names skill {r['skill']!r}, not {expected.skill!r}")
    for key in _IDENTITY_KEYS:
        if r[key] != getattr(expected, key):
            problems.append(f"{where}: {key} does not match the case tree at HEAD")
    if not _SHA1.match(r["base_commit"]):
        problems.append(f"{where}: base_commit is not a 40-hex commit")
    else:
        found = ancestor(r["base_commit"])
        if found is None:
            problems.append(
                f"{where}: base_commit {r['base_commit']} is not a commit in this clone"
            )
        elif found is False:
            problems.append(
                f"{where}: base_commit {r['base_commit']} is not an ancestor of the base ref"
            )
    stored_corpus = p.aggregate.get("skilloptCorpusSha256")
    if stored_corpus is not None and stored_corpus != r["cases_sha256"]:
        problems.append(f"{where}: aggregate skilloptCorpusSha256 differs from cases_sha256")
    raw_suite = p.aggregate.get("suite")
    suite: dict[str, Any] = raw_suite if isinstance(raw_suite, dict) else {}
    if suite.get("judgeModel") != r["judge_model"]:
        problems.append(f"{where}: judge_model differs from the aggregate suite.judgeModel")
    if suite.get("ablation") != r["ablation"]:
        problems.append(f"{where}: ablation differs from the aggregate suite.ablation")
    return problems + headline_findings(p.aggregate, where)


def _trust_findings(receipt: dict[str, Any], where: str) -> list[str]:
    trust = receipt["trust"]
    problems = []
    for section, key in TRUST_PASS_KEYS:
        block = trust.get(section)
        if not (isinstance(block, dict) and block.get(key) is True):
            problems.append(f"{where}: trust.{section}.{key} is not true")
    return problems


def _noise_aware(
    before: dict[str, CaseStats],
    after: dict[str, CaseStats],
    required: int,
    deciding: Pass,
    report: Callable[[str], None] | None,
) -> list[str]:
    """The noise-aware gate for non-security trees, with the floor from the deciding receipt.

    ADR-057 Amendment 2026-12-08 sets it for agents; Amendment 2026-12-12 extends it to skills.

    Returns:
        The blocking reasons; a floor that is not a number in (0, FLOOR_MAX] blocks the pass.
    """
    block = deciding.receipt["trust"].get("floor")
    floor = block.get("floor") if isinstance(block, dict) else None
    # JSON numbers with a fraction parse as float; bool, int, str and None are not floats.
    if not isinstance(floor, float) or not 0 < floor <= FLOOR_MAX:
        where = f"pass {deciding.name}: trust.floor.floor"
        return [f"{where} is not a number in (0, {FLOOR_MAX}]: {floor!r}"]
    result = compare_noise_aware(before, after, required, floor)
    if report:
        for note in result["notes"]:
            report(f"note (does not block): {note}")
    return result["reasons"]


def _scoring(expected: Expected) -> dict[str, bool]:
    security = expected.tree.tier == "security"
    return {"strict_scoring": security, "agent": expected.agent}


def _near_miss_findings(
    history: list[Record], expected: Expected, baseline: Record | None, deciding: Record | None
) -> list[str]:
    """Findings of the pass nearest to each side without a whole-corpus pass.

    Returns:
        Structural findings, prefixed by the pass name.
    """
    problems: list[str] = []
    options = _scoring(expected)
    for kind, tree_hash, found in (
        ("baseline", expected.base_tree_key, baseline),
        ("candidate", expected.tree_key, deciding),
    ):
        near = next(
            (
                e["pass"]
                for e in history
                if found is None and e["pass_kind"] == kind and e["skill_tree_sha256"] == tree_hash
            ),
            None,
        )
        if near is not None:
            issues = aggregate_stats(near.aggregate, expected.skill, expected.tree, **options)[1]
            problems += [f"pass {near.name}: {i}" for i in issues]
    return problems


def verify_passes(
    passes: list[Pass],
    expected: Expected,
    ancestor: Callable[[str], bool | None],
    *,
    report: Callable[[str], None] | None = None,
    owner_decisions: list[Entry] | None = None,
) -> list[str]:
    """Findings for new passes; merge-base passes are append-only history.

    ADR-127 decision 9 limits first passes to three. The aggregate hash binds
    the recorded start time. The first whole-corpus candidate for the head tree
    decides, through the adapter's ``verdict_pass``. ``owner_decisions`` holds the
    owner-decision entries this change adds (``skill_rewrite_owner_decision.py``).
    """
    passes = [p for p in passes if p.new]
    if not passes:
        return [
            "no pass directory added by this change holds a receipt.json and aggregate-result.json"
        ]
    problems: list[str] = []
    for p in passes:
        problems += _pass_findings(p, expected, ancestor)
    if problems:
        return problems
    passes, order_problems = order_findings(passes, agent=expected.agent)
    if order_problems:
        return order_problems
    tree, skill = expected.tree, expected.skill
    history = [
        {
            "skill_tree_sha256": pass_key(
                p.receipt["skill_tree_sha256"],
                p.receipt["prompt_surface_sha256"],
                agent=expected.agent,
            ),
            "pass_kind": p.receipt["pass_kind"],
            "whole_corpus": whole_corpus(p.aggregate, skill, tree),
            "aggregate_sha256": p.receipt["aggregate_sha256"],
            "pass": p,
        }
        for p in passes
    ]
    verdict = verdict_pass(history)
    deciding = next(
        (e for e in verdict["verdicts"] if e["skill_tree_sha256"] == expected.tree_key),
        None,
    )
    judgment = decision_findings(
        owner_decisions or [],
        first_passes=len(verdict["verdicts"]),
        tree_key=expected.tree_key,
        deciding_pass=deciding["pass"].name if deciding else None,
        deciding_aggregate=deciding["aggregate_sha256"] if deciding else None,
    )
    problems += judgment.findings
    if verdict["owner_decides"] and not judgment.approved:
        problems.append("three skill trees have a first whole-corpus pass: the owner decides")
    baseline = next(
        (
            e
            for e in history
            if e["pass_kind"] == "baseline"
            and e["whole_corpus"]
            and e["skill_tree_sha256"] == expected.base_tree_key
        ),
        None,
    )
    held = "agent file on the head plugin tree" if expected.agent else "skill tree"
    if baseline is None:
        problems.append(f"no whole-corpus baseline pass holds the merge-base {held}")
    if deciding is None:
        problems.append(f"no whole-corpus candidate pass holds the head {held}")
    if baseline is None or deciding is None:
        # Say why the pass does not cover the corpus: the structural findings name the cases.
        return problems + _near_miss_findings(history, expected, baseline, deciding)
    b, d = baseline["pass"], deciding["pass"]
    if d.receipt["prompt_surface_sha256"] != expected.prompt_surface_sha256:
        problems.append(f"pass {d.name}: prompt_surface_sha256 does not match the head surface")
    problems += _trust_findings(d.receipt, f"pass {d.name}")
    problems += comparable_findings(b, d, agent=expected.agent)
    security = tree.tier == "security"
    options = _scoring(expected)
    before, issues_b = aggregate_stats(b.aggregate, skill, tree, **options)
    after, issues_d = aggregate_stats(d.aggregate, skill, tree, **options)
    problems += [f"pass {b.name}: {i}" for i in issues_b] + [
        f"pass {d.name}: {i}" for i in issues_d
    ]
    if options["strict_scoring"]:
        problems += [
            f"security tier has non-genuine runs in {side}: {c}"
            for side, stats in (("baseline", before), ("candidate", after))
            for c, case in stats.items()
            if any(kind != "genuine" and count for kind, count in case.classes)
        ]
    required = SECURITY_RUNS if security else DEFAULT_RUNS
    problems += floor_findings(before, required)
    problems += (
        compare(before, after, required, security)["reasons"]
        if security
        else _noise_aware(before, after, required, d, report)
    )
    if expected.agent and report:
        log_coverage(
            report, skill, (before, after), fallback=not b.receipt["served_model_verified"]
        )
    return problems
