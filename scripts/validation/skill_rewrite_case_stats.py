"""Per-case run statistics of the skill rewrite gate, and the baseline-to-candidate comparison.

Pure: reads parsed aggregates and returns stats and findings. ``skill_rewrite_receipt.py``
calls these from :func:`verify_passes`. Formulas the gate fixes, because the host leaves them
open (ADR-057 Amendment 2026-11-28 item 5):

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

Skill stats come from the skillopt adapter's ``case_arm_stats`` and agent stats from
``skill_rewrite_agent_stats``, so writer and gate share one implementation.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypedDict

from skill_rewrite_agent_stats import agent_counts, strict_skill_findings

if TYPE_CHECKING:
    from skill_rewrite_cases import CaseTree

_SKILLOPT_SCRIPTS = Path(__file__).resolve().parents[2] / "src/claude/skills/skillopt/scripts"
if str(_SKILLOPT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SKILLOPT_SCRIPTS))
from _skillopt_taxonomy import case_arm_stats  # noqa: E402

FLAKE_BLOCK = 0.4
EPSILON = 1e-9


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


def _undeclared_with_only(tree: CaseTree, cid: str, expected: set[str]) -> list[str]:
    """The strict finding for a required grader a run reports with-only.

    Only a grader the case declares ``arm: "with-only"`` may leave the expected set.

    Returns:
        One finding naming the dropped graders, or nothing.
    """
    declared = {g.name for g in tree.graders.get(cid, ()) if g.arm == "with-only"}
    dropped = sorted(set(tree.expected_graders(cid)) - expected - declared)
    return [f"case {cid} reports required grader(s) {dropped} as with-only"] if dropped else []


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

    Agent stats come from ``skill_rewrite_agent_stats`` (ADR-057 Amendment 2026-12-02):
    declared graders and stored classes. A refusal or unknown run is an inconclusive finding.
    Skill aggregates store no run class, so skill stats always use the skill classifier.
    Under ``strict_scoring`` a skill case needs explicit scoring on every run, and the
    caller blocks each skill run that is not genuine.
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
        if not agent:
            # Skill aggregates store no run class, so skills keep the skill classifier. The
            # strict check reads the same grader set, so an activation grader stays out of it.
            expected = _expected(tree, c, runs)
            stats[c] = case_stats(runs, expected, timeout)
            if strict_scoring:
                problems += _undeclared_with_only(tree, c, expected)
                problems += strict_skill_findings(c, runs, expected)
            continue
        counts, found = agent_counts(
            c, runs, set(tree.expected_graders(c)), timeout, strict_scoring=strict_scoring
        )
        problems += found
        stats[c] = CaseStats(*counts)
    return stats, problems


def headline_findings(agg: dict[str, Any], where: str) -> list[str]:
    stored = agg.get("aggregates", {}).get("overallScore") if isinstance(agg, dict) else None
    mine = headline(agg)
    if not isinstance(stored, (int, float)) or mine is None:
        return [f"{where}: aggregates.overallScore is missing or no run was scored"]
    if abs(mine - float(stored)) > EPSILON:
        return [f"{where}: overallScore {stored} recomputes to {mine} from the stored graders"]
    return []


def unstable(before: CaseStats, required: int) -> bool:
    return before.runs < required or (before.passed and before.flaky)


def compare(
    before: dict[str, CaseStats], after: dict[str, CaseStats], required: int, security: bool
) -> dict[str, Any]:
    """The baseline-to-candidate gate over gated cases; the baseline is always the anchor."""
    ids = sorted(before)
    unstable_ids = [c for c in ids if unstable(before[c], required)]
    stable = [c for c in ids if c not in unstable_ids]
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
        if (c in unstable_ids or not before[c].passed) and after[c].passes != after[c].runs
    ]
    return {
        "verdict": "FAIL" if reasons else "PASS",
        "reasons": reasons,
        "regressions": regressions,
    }


class NoiseAwareResult(TypedDict):
    verdict: str
    reasons: list[str]
    regressions: list[str]
    notes: list[str]


def _mean_rate(stats: dict[str, CaseStats]) -> float:
    return sum(s.pass_rate for s in stats.values()) / max(1, len(stats))


def compare_noise_aware(
    before: dict[str, CaseStats], after: dict[str, CaseStats], required: int, floor: float
) -> NoiseAwareResult:
    """The regression gate for the non-security tier of agents and skills.

    ADR-057 Amendment 2026-12-08 sets it for agents; Amendment 2026-12-12 extends it to skills.
    `compare` blocks a pair of passes of an unchanged agent or skill on run noise alone.
    This gate keeps the structural rules and the stable-case flip block, replaces the exact
    score test with the measured noise floor, and reports, without blocking, the rules that
    sample noise trips.

    Returns:
        The verdict, its blocking reasons, the flipped cases, and the report-only notes.
    """
    ids = sorted(before)
    unstable_ids = [c for c in ids if unstable(before[c], required)]
    stable = [c for c in ids if c not in unstable_ids]
    # A flip needs a case that passed every baseline run, so a 2-of-3 case cannot flip on noise.
    regressions = [c for c in stable if before[c].passed and not after[c].passed]
    insufficient = [c for c in ids if after[c].runs < required]
    drop = _mean_rate(before) - _mean_rate(after)
    reasons = []
    if len(stable) < max(1, -(-len(ids) // 2)):
        reasons.append(f"only {len(stable)} of {len(ids)} gated cases have a stable baseline")
    if drop > floor + EPSILON:
        reasons.append(f"mean pass rate drops {drop:.4f}, above the noise floor {floor:.4f}")
    reasons += [f"flip pass to fail: {c}" for c in regressions]
    reasons += [f"scored fewer than {required} after runs: {c}" for c in insufficient]
    flaky = [
        c
        for c in ids
        if after[c].flaky and after[c].runs > 1 and 1 - after[c].pass_rate > FLAKE_BLOCK
    ]
    notes = [f"flake above {FLAKE_BLOCK:.0%}: {c}" for c in flaky]
    notes += [
        f"{c} fails or is unstable on the baseline and does not pass every after run"
        for c in ids
        if (c in unstable_ids or not before[c].passed) and after[c].passes != after[c].runs
    ]
    return {
        "verdict": "FAIL" if reasons else "PASS",
        "reasons": reasons,
        "regressions": regressions,
        "notes": notes,
    }


def whole_corpus(agg: object, skill: str, tree: CaseTree) -> bool:
    if not isinstance(agg, dict) or _partial(agg) is not False:
        return False
    cases = agg.get("cases")
    if not isinstance(cases, list):
        return False
    ids = {_case_id(skill, c.get("name")) for c in cases if isinstance(c, dict)}
    return ids == set(tree.files)
