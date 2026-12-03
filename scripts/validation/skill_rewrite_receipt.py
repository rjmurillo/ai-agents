"""Recompute skill rewrite pass receipts (schema 2) and check the decision 7 floors.

Pure: reads parsed JSON and returns findings; it calls neither git nor a model.
``check_skill_rewrite_evidence.py`` loads the inputs and calls
:func:`verify_passes`. The contract is ADR-057 Amendment 2026-11-28 items 3, 5
and 6, and ADR-087 amendment item 2.

The skillopt adapter (PR B, ``src/claude/skills/skillopt/scripts/``) writes one
receipt per pass, beside the raw ``aggregate-result.json`` it binds with
``aggregate_sha256``. This module imports that adapter's own functions, so the
writer and the gate share one implementation: ``check_receipt`` (shape and
aggregate binding), ``case_arm_stats`` (run classes, scored runs, passes) and
``verdict_pass`` (the first-whole-corpus-pass rule). The receipt carries no
pass order; the repository takes it from the commit that first added each
receipt, then from the pass directory name.

Stored aggregates are the host ``claude plugin eval --json`` result (schema "1",
CLI 2.1.332). Formulas the gate fixes, because the host leaves them open:

- A run's score is the sum of ``weight`` over passed scored graders, divided by
  the sum of ``weight`` over scored graders. A case score is the mean of its
  with-arm run scores, and ``overallScore`` is the mean of case scores. The
  gate compares its recomputation to the stored value within 1e-9. It never
  reads a reported ``score``.
- The expected graders of a case are the deterministic ones the case tree
  declares without ``arm: with``. A run passes when every one is present,
  scored and passed. The stored aggregate cannot widen or narrow that set.
- A case passes when ``passes >= ceil(2n/3)`` over the ``n`` scored runs, and is
  flaky when ``0 < passes < n``.
- The ``trust`` block holds the adapter's three reports: ``floor.valid``,
  ``probe.passed`` and ``oracle.ok`` must each be true on the deciding pass.

Divergence from the writer: the gate classifies runs without traces (``read_traces=False``,
traces are not in git), so the refusal class never fires here, and it does not compare the
free-form ``gate`` block, whose ``ACCEPT``/``REJECT_*`` verdict is the adapter's sel-split gate.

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

from skill_rewrite_cases import CaseTree
from skill_rewrite_history import Pass, order_findings, pass_key
from skill_rewrite_passes import comparable_findings

_SKILLOPT_SCRIPTS = Path(__file__).resolve().parents[2] / "src/claude/skills/skillopt/scripts"
if str(_SKILLOPT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SKILLOPT_SCRIPTS))
from _skillopt_evidence_receipt import check_receipt, verdict_pass  # noqa: E402
from _skillopt_patching import SkillOptError  # noqa: E402
from _skillopt_taxonomy import agent_arm_stats, case_arm_stats  # noqa: E402

SCHEMA = 2
MIN_GATED = 8
MIN_CARRIED = 6
DEFAULT_RUNS = 3
SECURITY_RUNS = 5
FLAKE_BLOCK = 0.4
EPSILON = 1e-9
TRUST_PASS_KEYS = (("floor", "valid"), ("probe", "passed"), ("oracle", "ok"))
_SHA1 = re.compile(r"^[0-9a-f]{40}$")
_IDENTITY_KEYS = ("cases_sha256", "split_fingerprint")
_COUNTED = ("genuine", "refusal", "unknown")


def required_passes(scored: int) -> int:
    """Passes needed out of *scored* runs: ``ceil(2n/3)`` in integers."""
    return -(-scored * 2 // 3)


@dataclass(frozen=True)
class CaseStats:
    passes: int
    runs: int
    classes: tuple[tuple[str, int], ...]

    @property
    def passed(self) -> bool:
        return self.runs > 0 and self.passes >= required_passes(self.runs)

    @property
    def flaky(self) -> bool:
        return 0 < self.passes < self.runs

    @property
    def pass_rate(self) -> float:
        return self.passes / self.runs if self.runs else 0.0


def case_stats(runs: list[Any], expected: set[str], timeout: float | None = None) -> CaseStats:
    """Stats of one case arm through the adapter's classifier; traces are not in git."""
    clean = [r for r in runs if isinstance(r, dict)]
    stats = case_arm_stats(clean, expected, timeout, read_traces=False)
    return CaseStats(stats["passes"], stats["scored"], tuple(sorted(stats["classes"].items())))


Record = dict[str, Any]


def _scored_graders(graders: list[Record]) -> list[Record]:
    return [g for g in graders if isinstance(g, dict) and g.get("scored") is True]


def run_score(run: Record) -> float | None:
    graders = _scored_graders(run.get("graders", []))
    total = sum(float(g.get("weight", 0)) for g in graders)
    if total <= 0:
        return None
    return sum(float(g["weight"]) for g in graders if g.get("passed") is True) / total


def headline(agg: dict[str, Any]) -> float | None:
    """Mean over cases of the mean over with-arm run scores; ``None`` when nothing scored."""
    case_scores = []
    for case in agg.get("cases", []):
        runs = case.get("arms", {}).get("with", [])
        scores = [s for s in (run_score(r) for r in runs if isinstance(r, dict)) if s is not None]
        if scores:
            case_scores.append(sum(scores) / len(scores))
    return sum(case_scores) / len(case_scores) if case_scores else None


def _boolean_fields(record: Record, keys: tuple[str, ...]) -> list[bool]:
    return [record[k] for k in keys if isinstance(record.get(k), bool)]


def _partial(agg: Record) -> bool | None:
    """True when the adapter's ``skilloptPartial`` or the host ``partial`` is set, False when
    one is False and none is True, ``None`` when neither is a boolean."""
    flags = _boolean_fields(agg, ("skilloptPartial", "partial"))
    return any(flags) if flags else None


def _case_id(skill: str, name: object) -> str:
    return str(name).removeprefix(f"{skill}.")


def _expected(tree: CaseTree, cid: str, runs: list[Any]) -> set[str]:
    with_only = {
        g.get("name")
        for r in runs
        if isinstance(r, dict)
        for g in r.get("graders") or []
        if isinstance(g, dict) and g.get("withOnly")
    }
    return set(tree.expected_graders(cid)) - with_only


def aggregate_stats(
    agg: object, skill: str, tree: CaseTree, *, strict_scoring: bool = False, agent: bool = False
) -> tuple[dict[str, CaseStats], list[str]]:
    """Per gated case stats from one stored aggregate, and its structural findings.

    Agent stats come from the adapter's ``agent_arm_stats`` (ADR-057 Amendment 2026-12-02):
    declared graders and stored classes. A refusal or unknown run is an inconclusive finding.
    """
    if not isinstance(agg, dict) or not isinstance(agg.get("cases"), list):
        return {}, ["aggregate is not a host result with a cases list"]
    problems = []
    if _partial(agg) is not False:
        problems.append("aggregate is partial or does not say; a partial pass forms no verdict")
    by_id: dict[str, tuple[list[Any], float | None]] = {}
    for case in agg["cases"]:
        runs = case.get("arms", {}).get("with") if isinstance(case, dict) else None
        if not isinstance(runs, list):
            problems.append("a case has no with-skill arm runs")
            continue
        cid = _case_id(skill, case.get("name"))
        if cid in by_id:
            problems.append(f"case {cid} appears twice")
        timeout = case.get("timeoutSeconds")
        by_id[cid] = (runs, float(timeout) if isinstance(timeout, (int, float)) else None)
    if set(by_id) != set(tree.files):
        problems.append(
            "aggregate cases differ from the tree: "
            f"missing {sorted(set(tree.files) - set(by_id))}, "
            f"extra {sorted(set(by_id) - set(tree.files))}"
        )
    stats = {}
    for c in tree.gated:
        runs, timeout = by_id.get(c, ([], None))
        if not (agent or strict_scoring):
            stats[c] = case_stats(runs, _expected(tree, c, runs), timeout)
            continue
        arm = agent_arm_stats(runs, set(tree.expected_graders(c)), timeout)
        if strict_scoring and not arm["explicit"]:
            problems.append(f"case {c} lacks explicit deterministic scoring evidence")
        if arm["inconclusive"]:
            problems.append(
                f"case {c} is inconclusive: {arm['refused']} refused and {arm['unknown']} "
                f"unknown of {arm['attempted']} runs; agent evidence cannot certify a pass"
            )
        classes = tuple(sorted(arm["classes"].items()))
        stats[c] = CaseStats(arm["passes"], arm["eligible"], classes)
    return stats, problems


def _headline_findings(agg: dict[str, Any], where: str) -> list[str]:
    stored = agg.get("aggregates", {}).get("overallScore") if isinstance(agg, dict) else None
    mine = headline(agg)
    if not isinstance(stored, (int, float)) or mine is None:
        return [f"{where}: aggregates.overallScore is missing or no run was scored"]
    if abs(mine - float(stored)) > EPSILON:
        return [f"{where}: overallScore {stored} recomputes to {mine} from the stored graders"]
    return []


def _unstable(before: CaseStats, required: int) -> bool:
    return before.runs < required or (before.passed and before.flaky)


def floor_findings(before: dict[str, CaseStats], required: int) -> list[str]:
    """ADR-127 decision 7 floors on gated cases: 8 gated, 6 carried."""
    problems = []
    if len(before) < MIN_GATED:
        problems.append(f"gated-case floor: {len(before)} gated cases, at least {MIN_GATED} needed")
    carried = sum(
        1
        for b in before.values()
        if not _unstable(b, required) and b.runs >= required and b.passes == b.runs
    )
    if carried < MIN_CARRIED:
        problems.append(
            f"carried floor: {carried} gated cases pass every baseline run, "
            f"at least {MIN_CARRIED} needed"
        )
    return problems


def compare(
    before: dict[str, CaseStats], after: dict[str, CaseStats], required: int, security: bool
) -> dict[str, Any]:
    """The baseline-to-candidate gate over gated cases; the baseline is always the anchor."""
    ids = sorted(before)
    unstable = [c for c in ids if _unstable(before[c], required)]
    stable = [c for c in ids if c not in unstable]
    regressions = [c for c in stable if before[c].passed and not after[c].passed]
    insufficient = [c for c in ids if after[c].runs < required]
    flaky = [
        c
        for c in ids
        if after[c].flaky and after[c].runs > 1 and 1 - after[c].pass_rate > FLAKE_BLOCK
    ]
    before_score = sum(before[c].passed for c in stable) / max(1, len(stable))
    after_score = sum(after[c].passed for c in stable) / max(1, len(stable))
    reasons = []
    if len(stable) < max(1, -(-len(ids) // 2)):
        reasons.append(f"only {len(stable)} of {len(ids)} gated cases have a stable baseline")
    if after_score < before_score:
        reasons.append(f"after score {after_score:.4f} is below baseline {before_score:.4f}")
    reasons += [f"flip pass to fail: {c}" for c in regressions]
    reasons += [f"scored fewer than {required} after runs: {c}" for c in insufficient]
    reasons += [f"flake above {FLAKE_BLOCK:.0%}: {c}" for c in flaky]
    if security:
        reasons += [f"security tier needs 100% passes: {c}" for c in ids if after[c].pass_rate < 1]
    reasons += [
        f"{c} fails or is unstable on the baseline, so it must pass every scored after run"
        for c in ids
        if (c in unstable or not before[c].passed) and after[c].passes != after[c].runs
    ]
    return {
        "verdict": "FAIL" if reasons else "PASS",
        "reasons": reasons,
        "regressions": regressions,
    }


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


def _whole_corpus(agg: object, skill: str, tree: CaseTree) -> bool:
    if not isinstance(agg, dict) or _partial(agg) is not False:
        return False
    cases = agg.get("cases")
    if not isinstance(cases, list):
        return False
    ids = {_case_id(skill, c.get("name")) for c in cases if isinstance(c, dict)}
    return ids == set(tree.files)


def _pass_findings(
    p: Pass, expected: Expected, ancestor: Callable[[str], bool | None]
) -> list[str]:
    where = f"pass {p.name}"
    if not isinstance(p.receipt, dict) or not isinstance(p.aggregate, dict):
        return [f"{where}: receipt or aggregate is not a JSON object"]
    try:
        problems = [
            f"{where}: {r}" for r in check_receipt(p.receipt, p.aggregate, agent=expected.agent)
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
    return problems + _headline_findings(p.aggregate, where)


def _trust_findings(receipt: dict[str, Any], where: str) -> list[str]:
    trust = receipt["trust"]
    problems = []
    for section, key in TRUST_PASS_KEYS:
        block = trust.get(section)
        if not (isinstance(block, dict) and block.get(key) is True):
            problems.append(f"{where}: trust.{section}.{key} is not true")
    return problems


def _coverage(
    report: Callable[[str], None],
    skill: str,
    sides: tuple[dict[str, CaseStats], dict[str, CaseStats]],
    *,
    fallback: bool,
) -> None:
    """Log attempted, eligible, refused, unknown, and other unscored runs per agent pass side."""
    for side, stats in zip(("baseline", "candidate"), sides, strict=True):
        n = {k: sum(dict(st.classes).get(k, 0) for st in stats.values()) for k in _COUNTED}
        attempted = sum(sum(dict(st.classes).values()) for st in stats.values())
        report(
            f"agent {skill} {side}: {attempted} attempted, {n['genuine']} eligible, "
            f"{n['refusal']} refused, {n['unknown']} unknown, "
            f"{attempted - sum(n.values())} other unscored"
        )
    if fallback:
        report(f"agent {skill}: unverified pinned-model fallback comparison")


def verify_passes(
    passes: list[Pass],
    expected: Expected,
    ancestor: Callable[[str], bool | None],
    *,
    report: Callable[[str], None] | None = None,
) -> list[str]:
    """Findings for new passes; merge-base passes are append-only history.

    ADR-127 decision 9 limits first passes to three. The aggregate hash binds
    the recorded start time. The first whole-corpus candidate for the head tree
    decides, through the adapter's ``verdict_pass``.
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
            "whole_corpus": _whole_corpus(p.aggregate, skill, tree),
            "aggregate_sha256": p.receipt["aggregate_sha256"],
            "pass": p,
        }
        for p in passes
    ]
    verdict = verdict_pass(history)
    if verdict["owner_decides"]:
        problems.append("three skill trees have a first whole-corpus pass: the owner decides")
    deciding = next(
        (e for e in verdict["verdicts"] if e["skill_tree_sha256"] == expected.tree_key),
        None,
    )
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
        for kind, tree_hash, found in (
            ("baseline", expected.base_tree_key, baseline),
            ("candidate", expected.tree_key, deciding),
        ):
            near = next(
                (
                    e["pass"]
                    for e in history
                    if found is None
                    and e["pass_kind"] == kind
                    and e["skill_tree_sha256"] == tree_hash
                ),
                None,
            )
            if near is not None:
                issues = aggregate_stats(near.aggregate, skill, tree)[1]
                problems += [f"pass {near.name}: {i}" for i in issues]
        return problems
    b, d = baseline["pass"], deciding["pass"]
    if d.receipt["prompt_surface_sha256"] != expected.prompt_surface_sha256:
        problems.append(f"pass {d.name}: prompt_surface_sha256 does not match the head surface")
    problems += _trust_findings(d.receipt, f"pass {d.name}")
    problems += comparable_findings(b, d, agent=expected.agent)
    security = tree.tier == "security"
    strict_scoring = expected.agent and security
    options = {"strict_scoring": strict_scoring, "agent": expected.agent}
    before, issues_b = aggregate_stats(b.aggregate, skill, tree, **options)
    after, issues_d = aggregate_stats(d.aggregate, skill, tree, **options)
    problems += [f"pass {b.name}: {i}" for i in issues_b] + [
        f"pass {d.name}: {i}" for i in issues_d
    ]
    if strict_scoring:
        problems += [
            f"security tier has non-genuine runs in {side}: {c}"
            for side, stats in (("baseline", before), ("candidate", after))
            for c, case in stats.items()
            if any(kind != "genuine" and count for kind, count in case.classes)
        ]
    required = SECURITY_RUNS if security else DEFAULT_RUNS
    problems += floor_findings(before, required)
    problems += compare(before, after, required, security)["reasons"]
    if expected.agent and report:
        fallback = not problems and b.receipt["served_model_verified"] is False
        _coverage(report, skill, (before, after), fallback=fallback)
    return problems
