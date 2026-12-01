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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from skill_rewrite_cases import CaseTree

_SKILLOPT_SCRIPTS = Path(__file__).resolve().parents[2] / "src/claude/skills/skillopt/scripts"
if str(_SKILLOPT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SKILLOPT_SCRIPTS))
from _skillopt_evidence_receipt import check_receipt, verdict_pass  # noqa: E402
from _skillopt_patching import SkillOptError  # noqa: E402
from _skillopt_taxonomy import case_arm_stats  # noqa: E402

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


def run_score(run: dict[str, Any]) -> float | None:
    graders = [g for g in run.get("graders", []) if isinstance(g, dict) and g.get("scored") is True]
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


def _partial(agg: dict[str, Any]) -> bool | None:
    """True when the adapter's ``skilloptPartial`` or the host ``partial`` is set, False when
    one is False and none is True, ``None`` when neither is a boolean."""
    flags = [agg[k] for k in ("skilloptPartial", "partial") if isinstance(agg.get(k), bool)]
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
    agg: object, skill: str, tree: CaseTree
) -> tuple[dict[str, CaseStats], list[str]]:
    """Per gated case stats from one stored aggregate, and its structural findings."""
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
        stats[c] = case_stats(runs, _expected(tree, c, runs), timeout)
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
        return pass_key(self.skill_tree_sha256, self.prompt_surface_sha256, self.agent)

    @property
    def base_tree_key(self) -> str:
        """The key of the baseline pass.

        A skill baseline holds the merge-base skill tree. An agent baseline holds the head
        plugin tree (``skill_tree_sha256`` leaves the agent file out, so a baseline on the
        merge-base tree would not compare when a skill changes too) and the merge-base agent file.
        """
        return pass_key(self.base_skill_tree_sha256, self.base_prompt_surface_sha256, self.agent)


def pass_key(tree_sha256: str, surface_sha256: str, agent: bool) -> str:
    """Key one pass by the tree it ran on. An agent also keys on its surface.

    The agent file is outside ``skill_tree_sha256``, so two edits of one agent share a tree
    hash. Keying on the tree alone would let the first candidate pass of the first edit decide
    for every later edit. Stricter than a skill key, by design.
    """
    return f"{tree_sha256}:{surface_sha256}" if agent else tree_sha256


@dataclass(frozen=True)
class Pass:
    """One pass directory: its receipt, stored aggregate, and whether this change adds it.

    A pass that exists at the merge base is history. It stays append-only, but it is
    neither re-verified against today's corpus nor counted toward the attempt limit.
    """

    name: str
    receipt: Any
    aggregate: Any
    new: bool = True


def started_at(agg: object) -> datetime | None:
    """The host run start recorded in the aggregate (``startedAt``), or None when absent or bad.

    The aggregate is hashed through ``aggregate_sha256``, so the value cannot move
    after the receipt is written. A naive timestamp is read as UTC.
    """
    raw = agg.get("startedAt") if isinstance(agg, dict) else None
    if not isinstance(raw, str):
        return None
    try:
        stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def _order_findings(passes: list[Pass], agent: bool = False) -> tuple[list[Pass], list[str]]:
    """Order *passes* by ``startedAt``; refuse an ambiguous order among candidates of one tree.

    Two candidate passes for one skill tree decide which one is the first pass, so
    their order must come from a recorded field. A missing, unreadable or equal
    ``startedAt`` among them is a finding, never a guess from names or commits.
    """
    problems: list[str] = []
    by_tree: dict[str, list[Pass]] = {}
    for p in passes:
        if p.receipt.get("pass_kind") == "candidate":
            key = pass_key(
                p.receipt["skill_tree_sha256"], p.receipt["prompt_surface_sha256"], agent
            )
            by_tree.setdefault(key, []).append(p)
    for group in by_tree.values():
        if len(group) < 2:
            continue
        stamps = {p.name: started_at(p.aggregate) for p in group}
        for name, stamp in stamps.items():
            if stamp is None:
                problems.append(
                    f"pass {name}: aggregate has no readable startedAt, so the order of"
                    f" {len(group)} candidate passes for one skill tree is ambiguous"
                )
        known = [s for s in stamps.values() if s is not None]
        if len(known) != len(set(known)):
            names = ", ".join(sorted(stamps))
            problems.append(
                f"candidate passes {names} share an equal startedAt: order is ambiguous"
            )
    missing = datetime.max.replace(tzinfo=timezone.utc)
    ordered = sorted(passes, key=lambda p: (started_at(p.aggregate) or missing, p.name))
    return ordered, problems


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
        problems = [f"{where}: {r}" for r in check_receipt(p.receipt, p.aggregate)]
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


def _comparable(base: dict[str, Any], deciding: dict[str, Any]) -> list[str]:
    return [
        f"baseline and deciding pass differ in {key}: {base[key]!r} vs {deciding[key]!r}"
        for key in ("judge_model", "claude_version", "served_model", "ablation")
        if base[key] != deciding[key]
    ]


def verify_passes(
    passes: list[Pass], expected: Expected, ancestor: Callable[[str], bool | None]
) -> list[str]:
    """Findings for one gated skill.

    Only passes this change adds are verified and counted (ADR-127 decision 9 sets
    the three-first-pass limit per change); a pass already at the merge base is
    history. Order comes from the ``startedAt`` the host wrote into each stored
    aggregate, which ``aggregate_sha256`` binds. The deciding pass is the first
    whole-corpus candidate pass for the head tree, through the adapter's
    ``verdict_pass``.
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
    passes, order_problems = _order_findings(passes, expected.agent)
    if order_problems:
        return order_problems
    tree, skill = expected.tree, expected.skill
    history = [
        {
            "skill_tree_sha256": pass_key(
                p.receipt["skill_tree_sha256"], p.receipt["prompt_surface_sha256"], expected.agent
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
    if baseline is None:
        what = (
            "the merge-base agent file on the head plugin tree"
            if expected.agent
            else ("the merge-base skill tree")
        )
        problems.append(f"no whole-corpus baseline pass holds {what}")
    if deciding is None:
        what = (
            "the head agent file on the head plugin tree"
            if expected.agent
            else ("the head skill tree")
        )
        problems.append(f"no whole-corpus candidate pass holds {what}")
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
    problems += _comparable(b.receipt, d.receipt)
    before, issues_b = aggregate_stats(b.aggregate, skill, tree)
    after, issues_d = aggregate_stats(d.aggregate, skill, tree)
    problems += [f"pass {b.name}: {i}" for i in issues_b] + [
        f"pass {d.name}: {i}" for i in issues_d
    ]
    security = tree.tier == "security"
    required = SECURITY_RUNS if security else DEFAULT_RUNS
    problems += floor_findings(before, required)
    problems += compare(before, after, required, security)["reasons"]
    return problems
