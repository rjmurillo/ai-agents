"""Recompute a skill rewrite receipt (schema 2) and check the decision 7 floors.

Pure: reads parsed JSON and returns findings; it calls neither git nor a model.
``check_skill_rewrite_evidence.py`` loads the inputs and calls
:func:`verify_receipt`. The contract is ADR-057 Amendment 2026-11-28 items 3, 5
and 6, and ADR-087 amendment item 2.

Stored aggregates are the host ``claude plugin eval --json`` result (schema "1",
CLI 2.1.332) kept by the skillopt adapter. The gate reads these fields:
``claudeVersion``, ``partial``, ``suite.judgeModel``, ``suite.ablation``,
``aggregates.overallScore`` and, per case, ``name``, ``arms.with[].graders[]``
(``name``, ``passed``, ``weight``, ``scored``) and ``arms.with[].error``.
One field is the adapter's: ``runClass``, one of ``genuine``, ``timeout``,
``harness_or_serving``, ``refusal``, ``grader_error``. Without it a run with an
``error`` is ``harness_or_serving`` and any other run is ``genuine``.

Formulas the gate fixes, because the host leaves them open:

- A run's score is the sum of ``weight`` over passed scored graders, divided by
  the sum of ``weight`` over scored graders. A case score is the mean of its
  with-arm run scores, and ``overallScore`` is the mean of case scores. The
  gate compares its recomputation to the stored value within 1e-9. It never
  reads a reported ``score``.
- A run passes when every expected deterministic grader of the case is present
  and scored in that run, and every one passed. A missing or unscored expected
  grader makes the run ``grader_error``, which is unscored.
- A case passes when ``passes >= ceil(2n/3)`` over the ``n`` scored runs, and is
  flaky when ``0 < passes < n``.

Limit, carried from ADR-127 decision 9: this proves the receipt is consistent
with itself and the tree. It cannot prove the host produced the aggregates.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

from skill_rewrite_cases import CaseTree

SCHEMA = 2
MIN_GATED = 8
MIN_CARRIED = 6
DEFAULT_RUNS = 3
SECURITY_RUNS = 5
FLAKE_BLOCK = 0.4
EPSILON = 1e-9
MAX_FIRST_PASSES = 3
RUN_CLASSES = frozenset({"genuine", "timeout", "harness_or_serving", "refusal", "grader_error"})
ROLES = frozenset({"baseline", "candidate", "floor_rerun", "probe"})
TRUST_KEYS = ("floor", "probe", "oracle")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SHA1 = re.compile(r"^[0-9a-f]{40}$")
_HASH_KEYS = ("prompt_surface_sha256", "skill_tree_sha256", "cases_sha256", "split_fingerprint")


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


def run_class(run: dict[str, Any]) -> str:
    declared = run.get("runClass")
    if declared in RUN_CLASSES:
        return str(declared)
    return "harness_or_serving" if run.get("error") else "genuine"


def run_result(run: dict[str, Any], expected: list[str]) -> tuple[str, bool | None]:
    """(class, passed). ``None`` means unscored: it lowers n and counts as neither side."""
    cls = run_class(run)
    if cls == "refusal":
        return cls, False
    if cls != "genuine":
        return cls, None
    scored = {
        g.get("name"): g
        for g in run.get("graders", [])
        if isinstance(g, dict) and g.get("scored") is True
    }
    if not expected or any(name not in scored for name in expected):
        return "grader_error", None
    return cls, all(scored[name].get("passed") is True for name in expected)


def case_stats(runs: list[Any], expected: list[str]) -> CaseStats:
    outcomes = [run_result(r, expected) for r in runs if isinstance(r, dict)]
    scored = [passed for _, passed in outcomes if passed is not None]
    classes = Counter(cls for cls, _ in outcomes)
    return CaseStats(sum(scored), len(scored), tuple(sorted(classes.items())))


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


def _case_id(skill: str, name: object) -> str:
    return str(name).removeprefix(f"{skill}.")


def aggregate_stats(
    agg: object, skill: str, tree: CaseTree
) -> tuple[dict[str, CaseStats], list[str]]:
    """Per gated case stats from one stored aggregate, and its structural findings."""
    if not isinstance(agg, dict) or not isinstance(agg.get("cases"), list):
        return {}, ["aggregate is not a host result with a cases list"]
    problems = []
    if agg.get("partial") is not False:
        problems.append("aggregate is partial or does not say; a partial pass forms no verdict")
    by_id: dict[str, list[Any]] = {}
    for case in agg["cases"]:
        runs = case.get("arms", {}).get("with") if isinstance(case, dict) else None
        if not isinstance(runs, list):
            problems.append("a case has no with-skill arm runs")
            continue
        cid = _case_id(skill, case.get("name"))
        if cid in by_id:
            problems.append(f"case {cid} appears twice")
        by_id[cid] = runs
    if set(by_id) != set(tree.files):
        problems.append(
            "aggregate cases differ from the tree: "
            f"missing {sorted(set(tree.files) - set(by_id))}, "
            f"extra {sorted(set(by_id) - set(tree.files))}"
        )
    stats = {c: case_stats(by_id.get(c, []), tree.expected_graders(c)) for c in tree.gated}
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
    """What the repository says a receipt must match."""

    skill: str
    prompt_surface_sha256: str
    skill_tree_sha256: str
    cases_sha256: str
    split_fingerprint: str
    tree: CaseTree


def aggregates_digest(entries: list[dict[str, Any]]) -> str:
    """The ``aggregate_sha256``: hash of the sorted role, path and file hash of each aggregate."""
    rows = sorted([str(e.get("role")), str(e.get("path")), str(e.get("sha256"))] for e in entries)
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def _identity_findings(receipt: dict[str, Any], expected: Expected) -> list[str]:
    problems = []
    if receipt.get("skill") != expected.skill:
        problems.append(f"skill is {receipt.get('skill')!r}, not {expected.skill!r}")
    for key in _HASH_KEYS:
        got, want = receipt.get(key), getattr(expected, key)
        if not isinstance(got, str) or not _SHA256.match(got):
            problems.append(f"{key} is missing or not a 64-hex sha256")
        elif got != want:
            problems.append(f"{key} is {got}; the tree recomputes {want}")
    base = receipt.get("base_commit")
    if not isinstance(base, str) or not _SHA1.match(base):
        problems.append("base_commit is missing or not a 40-hex commit")
    return problems


def _field_findings(receipt: dict[str, Any], expected: Expected) -> list[str]:
    if receipt.get("schema") != SCHEMA:
        return [f"schema is {receipt.get('schema')!r}; this gate reads schema {SCHEMA} only"]
    problems = _identity_findings(receipt, expected)
    for key in ("claude_version", "served_model", "judge_model", "ablation"):
        if not isinstance(receipt.get(key), str) or not str(receipt[key]).strip():
            problems.append(f"{key} is missing or empty")
    if not isinstance(receipt.get("served_model_verified"), bool):
        problems.append("served_model_verified must be true or false")
    cost = receipt.get("cost_usd")
    if not isinstance(cost, (int, float)) or cost < 0:
        problems.append("cost_usd is missing or negative")
    trust = receipt.get("trust")
    for key in TRUST_KEYS:
        block = trust.get(key) if isinstance(trust, dict) else None
        if not isinstance(block, dict) or block.get("status") != "pass":
            problems.append(f"trust.{key} is missing or not a pass")
    return problems


def _entry_findings(receipt: dict[str, Any], actual: dict[str, str]) -> list[str]:
    entries = receipt.get("aggregates")
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        return ["aggregates must be a list of {role, path, sha256}"]
    problems = [
        f"aggregate role {e.get('role')!r} is not one of {sorted(ROLES)}"
        for e in entries
        if e.get("role") not in ROLES
    ]
    roles = Counter(e.get("role") for e in entries)
    if roles["baseline"] != 1 or not roles["candidate"]:
        problems.append("the receipt needs exactly one baseline and at least one candidate")
    for e in entries:
        path = e.get("path")
        if path not in actual:
            problems.append(f"aggregate {path} is not stored at HEAD")
        elif actual[str(path)] != e.get("sha256"):
            problems.append(
                f"aggregate {path} hashes to {actual[str(path)]}, not {e.get('sha256')}"
            )
    if receipt.get("aggregate_sha256") != aggregates_digest(entries):
        problems.append("aggregate_sha256 does not match the listed aggregates")
    return problems


def _deciding(
    entries: list[dict[str, Any]], surface: str
) -> tuple[dict[str, Any] | None, list[str]]:
    """The first whole-corpus candidate pass for the head surface sets the verdict."""
    candidates = [e for e in entries if e.get("role") == "candidate"]
    passes = [e.get("pass") for e in candidates]
    if not all(isinstance(p, int) and p >= 1 for p in passes) or len(set(passes)) != len(passes):
        return None, ["each candidate needs a distinct integer pass number of 1 or more"]
    if len({e.get("prompt_surface_sha256") for e in candidates}) > MAX_FIRST_PASSES:
        return None, [f"more than {MAX_FIRST_PASSES} first passes; the owner decides"]
    mine = [e for e in candidates if e.get("prompt_surface_sha256") == surface]
    if not mine:
        return None, ["no candidate pass records the HEAD prompt surface sha256"]
    return min(mine, key=lambda e: e["pass"]), []


def verify_receipt(
    receipt: object, expected: Expected, loaded: dict[str, Any], actual: dict[str, str]
) -> list[str]:
    """Every finding for one receipt.

    *loaded* maps a path to its parsed aggregate and *actual* maps it to the file hash.
    """
    if not isinstance(receipt, dict):
        return ["receipt is not a JSON object"]
    problems = _field_findings(receipt, expected)
    if problems and receipt.get("schema") != SCHEMA:
        return problems
    problems += _entry_findings(receipt, actual)
    entries = [e for e in receipt.get("aggregates", []) if isinstance(e, dict)]
    first, found = _deciding(entries, expected.prompt_surface_sha256)
    problems += found
    base = next((e for e in entries if e.get("role") == "baseline"), None)
    if first is None or base is None or any(e.get("path") not in loaded for e in (first, base)):
        return problems
    security = expected.tree.tier == "security"
    required = SECURITY_RUNS if security else DEFAULT_RUNS
    runs = receipt.get("runs")
    if not isinstance(runs, int) or runs < required:
        problems.append(f"runs {runs!r} is below the required {required}")
    for e in entries:
        agg = loaded.get(str(e.get("path")))
        if isinstance(agg, dict):
            problems += _meta_findings(agg, receipt, str(e["path"]))
            problems += _headline_findings(agg, str(e["path"]))
    before, p1 = aggregate_stats(loaded[base["path"]], expected.skill, expected.tree)
    after, p2 = aggregate_stats(loaded[first["path"]], expected.skill, expected.tree)
    problems += [f"{base['path']}: {p}" for p in p1] + [f"{first['path']}: {p}" for p in p2]
    if p1 or p2:
        return problems
    problems += floor_findings(before, required)
    gate = compare(before, after, required, security)
    recorded = (
        receipt.get("gate", {}).get("verdict") if isinstance(receipt.get("gate"), dict) else None
    )
    if recorded != gate["verdict"]:
        problems.append(
            f"gate.verdict says {recorded!r} but the aggregates recompute to {gate['verdict']!r}"
        )
    problems += [f"gate: {r}" for r in gate["reasons"]]
    return problems


def _meta_findings(agg: dict[str, Any], receipt: dict[str, Any], where: str) -> list[str]:
    problems = []
    raw_suite = agg.get("suite")
    suite: dict[str, Any] = raw_suite if isinstance(raw_suite, dict) else {}
    suite_ablation = suite.get("ablation")
    if suite_ablation != receipt.get("ablation"):
        problems.append(f"{where}: suite.ablation {suite_ablation!r} differs from the receipt")
    if agg.get("claudeVersion") != receipt.get("claude_version"):
        problems.append(
            f"{where}: claudeVersion {agg.get('claudeVersion')!r} differs from the receipt"
        )
    if suite.get("judgeModel") != receipt.get("judge_model"):
        problems.append(f"{where}: suite.judgeModel differs from the receipt judge_model")
    return problems
