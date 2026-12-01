"""Plugin eval gate: split fingerprint, corpus hash, manifest refusals, and `plugin_gate`.

ADR-057 Amendment 2026-11-28 item 3 and ADR-087 Amendment 2026-11-28. Re-exported
from `_skillopt_gates`, so callers keep importing from there.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any

from _skillopt_patching import SkillOptError
from _skillopt_taxonomy import case_arm_stats, expected_deterministic
from _skillopt_trust import improvement_kept, mean_fraction

if TYPE_CHECKING:
    from collections.abc import Mapping

DEFAULT_RUNS = 3
SECURITY_RUNS = 5
FLAKE_BLOCK_THRESHOLD = 0.4
MIN_GATED_SEL = 3
GATE_MODES = ("regress", "hillclimb", "cost")
MIN_COST_MARGIN = 0.10
# Keys `run` adds to a stored aggregate: the manifest-verified corpus identity and the abort flag.
CORPUS_KEY = "skilloptCorpusSha256"
PARTIAL_KEY = "skilloptPartial"


def _ratio(name: str, value: Any) -> str:
    """Canonical `n/d` text of a decimal ratio, as `_optimizer_core._canonical_ratio` writes it."""
    try:
        decimal = Decimal(str(value))
    except InvalidOperation as exc:
        raise SkillOptError(f"{name} must be a decimal ratio, got {value!r}") from exc
    if not decimal.is_finite() or not Decimal("0") <= decimal <= Decimal("1"):
        raise SkillOptError(f"{name} must be a decimal ratio between 0 and 1, got {value!r}")
    fraction = Fraction(decimal)
    return f"{fraction.numerator}/{fraction.denominator}"


def split_fingerprint(
    task_ids: list[str], *, seed: str, sel_ratio: Any, test_ratio: Any = 0.0
) -> str:
    """Stdlib copy of `scripts/eval/_optimizer_core.split_fingerprint`.

    skillopt ships alone and cannot import the repository module. A conformance
    test pins this copy to the original on fixed inputs, so drift in either fails.
    """
    payload = json.dumps(
        {
            "seed": seed,
            "tasks": sorted(task_ids),
            "sel_ratio": _ratio("sel_ratio", sel_ratio),
            "test_ratio": _ratio("test_ratio", test_ratio),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _listed_splits(splits: Mapping[str, list[str]]) -> dict[str, list[str]]:
    """Keep every split whose value is a list of case ids.

    A manifest may hold splits beyond `train` and `sel` (for example `context`, cases
    that are baselined but never gated). The repository receipt gate,
    `scripts/validation/skill_rewrite_cases.py` `corpus_sha256`, hashes every split in
    `split.json`, so `corpus_sha256` here hashes the same set or the two identities differ.

    Returns:
        Split name to case ids, without any entry that is not a list.
    """
    return {str(k): [str(i) for i in v] for k, v in splits.items() if isinstance(v, list)}


def _membership_reasons(splits: Mapping[str, list[str]]) -> list[str]:
    """Refusals for a case listed in `train` and `sel`, or under more than one split.

    Returns:
        One reason per failed check, overlap first; empty when every case has one split.
    """
    train, sel = splits.get("train") or [], splits.get("sel") or []
    overlap = sorted(set(train) & set(sel))
    reasons = [f"train and sel overlap: {overlap}"] if overlap else []
    listed = Counter(i for ids in _listed_splits(splits).values() for i in ids)
    repeated = sorted(i for i, n in listed.items() if n > 1 and i not in overlap)
    if repeated:
        reasons.append(f"cases listed in more than one split: {repeated}")
    return reasons


def corpus_sha256(cases_dir: Path, splits: Mapping[str, list[str]]) -> str:
    """Hash split membership and case content from the actual tree.

    Hashes every split whose value is a list, not only `train` and `sel`. Canonical
    UTF-8 JSON array of `{"split", "cases"}` sorted by split name; each
    case is `{"id", "files"}` sorted by id, with `[relative path, sha256]` pairs for
    `prompt.md`, `graders/*.md`, and a scaffolded case's `case.yaml` and top-level
    `scaffold*` files, sorted by path. Sidecars such as `decision.json` are not
    hashed. Independent of any tag filter. The gate's reader,
    `scripts/validation/skill_rewrite_cases.py` `_CASE_FILE`, selects the same
    files; `tests/validation/test_skill_rewrite_receipt.py`
    `test_the_gate_reader_hashes_what_the_writer_hashes` fails when they differ.
    """
    listed = _listed_splits(splits)
    document = []
    for split in sorted(listed):
        cases = []
        for case_id in sorted(listed[split]):
            base = cases_dir / case_id
            if not (base / "prompt.md").is_file():
                raise SkillOptError(f"case {case_id!r} has no prompt.md under {cases_dir}")
            paths = [
                base / "prompt.md",
                *sorted((base / "graders").glob("*.md")),
                *sorted(p for p in base.glob("case.yaml") if p.is_file()),
                *sorted(p for p in base.glob("scaffold*") if p.is_file()),
            ]
            files = sorted(
                (p.relative_to(base).as_posix(), hashlib.sha256(p.read_bytes()).hexdigest())
                for p in paths
            )
            cases.append({"id": case_id, "files": [list(pair) for pair in files]})
        document.append({"split": split, "cases": cases})
    text = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_manifest(
    manifest: dict[str, Any],
    *,
    gated: list[str],
    identities: dict[str, str | None] | None = None,
    cases_dir: Path | None = None,
    sel_consulted: int = 0,
) -> list[str]:
    """Refusals that precede any comparison. Returns a list of reasons; empty means usable."""
    splits = manifest.get("splits") or {}
    reasons = _membership_reasons(splits)
    train, sel = splits.get("train") or [], splits.get("sel") or []
    exposed_sel = sorted(set(manifest.get("exposed") or []) & set(sel))
    if exposed_sel:
        reasons.append(f"exposed sel cases: {exposed_sel}")
    if len([c for c in sel if c in gated]) < MIN_GATED_SEL:
        reasons.append(f"fewer than {MIN_GATED_SEL} gated sel cases")
    try:
        fingerprint = split_fingerprint(
            [*train, *sel], seed=str(manifest.get("seed")), sel_ratio=manifest.get("sel_ratio")
        )
        if fingerprint != manifest.get("split_fingerprint"):
            reasons.append("split_fingerprint does not match the manifest")
    except SkillOptError as exc:
        reasons.append(f"split_fingerprint cannot be recomputed: {exc}")
    claimed = manifest.get("corpus_sha256")
    if not isinstance(claimed, str) or not claimed:
        reasons.append("manifest has no corpus_sha256")
    if cases_dir is not None:
        actual = corpus_sha256(cases_dir, splits)
        if actual != claimed:
            reasons.append("corpus_sha256 does not match the case tree")
    for role, digest in (identities or {}).items():
        if not digest:
            reasons.append(f"{role} result carries no corpus identity")
        elif digest != claimed:
            reasons.append(f"{role} result corpus identity {digest!r} differs from the manifest")
    budget = manifest.get("sel_budget")
    if isinstance(budget, int) and sel_consulted >= budget:
        reasons.append(f"sel_budget {budget} exhausted")
    return reasons


def _case_state(stats: dict[str, Any], required_runs: int, security: bool) -> dict[str, Any]:
    scored, passes = stats["scored"], stats["passes"]
    need = -(-scored * 2 // 3)
    unscored = sum(stats["classes"].values()) - scored
    passed = scored > 0 and (
        passes == scored and scored >= required_runs and unscored == 0
        if security
        else passes >= need
    )
    flaky = 0 < passes < scored
    return {
        "scored": scored,
        "passes": passes,
        "passed": passed,
        "flaky": flaky,
        "fraction": passes / scored if scored else None,
        "enough_runs": scored >= required_runs,
        "unstable": scored < required_runs or (passed and flaky),
    }


def _case_states(
    result: dict[str, Any], scope: list[str], required: int, security: bool
) -> dict[str, dict[str, Any]]:
    """Per gated case in the with-skill arm: stats plus pass, flake, and stability."""
    out: dict[str, dict[str, Any]] = {}
    for case in result.get("cases") or []:
        name = str(case.get("name"))
        if name not in scope:
            continue
        runs = (case.get("arms") or {}).get("with") or []
        expected = expected_deterministic(case.get("graders") or [], runs)
        stats = case_arm_stats(runs, expected)
        out[name] = {"stats": stats, **_case_state(stats, required, security)}
    return out


def _compare_cases(
    states: dict[str, dict[str, dict[str, Any]]], scope: list[str]
) -> tuple[list[str], list[str], list[str], list[str]]:
    """Flips (stable pass to fail), gains, high-flake after cases, unstable base cases."""
    flips: list[str] = []
    gains: list[str] = []
    flaky_after: list[str] = []
    unstable: list[str] = []
    for name in scope:
        base, cand = states["base"].get(name), states["cand"].get(name)
        if cand is not None:
            fail_rate = 1 - cand["passes"] / cand["scored"] if cand["scored"] else 0.0
            if cand["flaky"] and fail_rate > FLAKE_BLOCK_THRESHOLD:
                flaky_after.append(name)  # checked even when the baseline has no result
        if base is None:
            unstable.append(name)  # no baseline evidence is not a stable baseline
            continue
        if cand is None:
            if base["passed"] and not base["unstable"]:
                flips.append(name)  # a stable pass with no candidate result fails closed
            continue
        if base["unstable"]:
            unstable.append(name)
        elif base["passed"] and not cand["passed"]:
            flips.append(name)
        elif not base["passed"] and cand["passed"]:
            gains.append(name)
    return flips, gains, flaky_after, unstable


def _identity_refusals(
    manifest: dict[str, Any], baseline: dict[str, Any], candidate: dict[str, Any], gated: list[str]
) -> list[str]:
    """Manifest refusals, corpus identity of both inputs, and aborted passes."""
    reasons = check_manifest(
        manifest,
        gated=gated,
        identities={
            "baseline": baseline.get(CORPUS_KEY),
            "candidate": candidate.get(CORPUS_KEY),
        },
    )
    for role, result in (("baseline", baseline), ("candidate", candidate)):
        if result.get(PARTIAL_KEY) or result.get("partial"):
            reasons.append(f"{role} pass was partial or aborted; rerun before gating")
    return reasons


def _insufficient(cand: dict[str, dict[str, Any]], scope: list[str], security: bool) -> list[str]:
    """Candidate cases without enough scored runs, or (security) not all passing."""
    out = []
    for name in scope:
        state = cand.get(name)
        if state is None or not state["enough_runs"] or (security and not state["passed"]):
            out.append(name)
    return out


def plugin_gate(
    manifest: dict[str, Any],
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    *,
    gated: list[str],
    floor: dict[str, Any] | None = None,
    mode: str = "hillclimb",
    probe_ok: bool | None = None,
    cost_margin: float = MIN_COST_MARGIN,
) -> dict[str, Any]:
    """Accept or reject a candidate from recomputed deterministic with-skill scores.

    The anchor is always the frozen baseline. Modes:
      regress    no stable pass-to-fail flip, no high flake, stable baseline over half
      hillclimb  regress, plus the sel mean gain strictly above a valid noise floor
      cost       regress, plus quality within the floor, mean cost lower by `cost_margin`,
                 and the mechanism probe still passing (`probe_ok` is True)
    A pass-to-fail flip on a stable baseline case blocks whatever the mean does.
    """
    if mode not in GATE_MODES:
        raise SkillOptError(f"mode must be one of {GATE_MODES}")
    security = manifest.get("tier") == "security"
    required = SECURITY_RUNS if security else DEFAULT_RUNS
    sel = [c for c in (manifest.get("splits") or {}).get("sel") or [] if c in gated]
    # A hillclimb accept reads sel only (ADR-087); regress and cost read every gated case.
    scope = sel if mode == "hillclimb" else gated
    states = {
        "base": _case_states(baseline, scope, required, security),
        "cand": _case_states(candidate, scope, required, security),
    }
    refusals = _identity_refusals(manifest, baseline, candidate, gated)
    flips, gains, flaky_after, unstable = _compare_cases(states, scope)
    insufficient = _insufficient(states["cand"], scope, security)
    gated = scope
    stable_count = len(gated) - len(unstable)
    # The delta reads stable sel cases that both passes scored; unstable ones do not count.
    stable_sel = [n for n in sel if n in states["cand"] and n not in unstable]
    base_fr = {n: {"fraction": s["fraction"]} for n, s in states["base"].items()}
    cand_fr = {n: {"fraction": s["fraction"]} for n, s in states["cand"].items()}
    base_mean, cand_mean = mean_fraction(base_fr, stable_sel), mean_fraction(cand_fr, stable_sel)
    gain = (cand_mean - base_mean) if base_mean is not None and cand_mean is not None else None
    report: dict[str, Any] = {
        "mode": mode,
        "gated": len(gated),
        "stable_base": stable_count,
        "flips": flips,
        "gains": gains,
        "high_flake": flaky_after,
        "unstable_base": unstable,
        "insufficient_candidate": insufficient,
        "refusals": refusals,
        "sel_gain": gain,
        "floor": (floor or {}).get("floor"),
    }
    verdict = "ACCEPT"
    if refusals:
        verdict = "REJECT_MANIFEST"
    elif flips:
        verdict = "REJECT_FLIP"
    elif insufficient:
        verdict = "REJECT_INSUFFICIENT"
    elif flaky_after:
        verdict = "REJECT_FLAKE"
    elif stable_count < max(1, -(-len(gated) // 2)):
        verdict = "REJECT_INCONCLUSIVE"
    elif mode == "hillclimb" and (gain is None or not improvement_kept(gain, floor or {})):
        verdict = "REJECT_NOISE"
    elif mode == "cost":
        verdict = _cost_verdict(baseline, candidate, gain, floor, probe_ok, cost_margin, report)
    report["verdict"] = verdict
    report["accepted"] = verdict == "ACCEPT"
    return report


def _mean_cost(result: dict[str, Any]) -> float | None:
    costs = [
        float(run.get("costUsd") or 0) + float(run.get("judgeCostUsd") or 0)
        for case in result.get("cases") or []
        for run in (case.get("arms") or {}).get("with") or []
    ]
    return sum(costs) / len(costs) if costs else None


def _cost_verdict(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    gain: float | None,
    floor: dict[str, Any] | None,
    probe_ok: bool | None,
    margin: float,
    report: dict[str, Any],
) -> str:
    if not (floor or {}).get("valid") or gain is None:
        return "REJECT_NOISE"
    if gain < -float(floor["floor"]):
        return "REJECT_QUALITY"
    if probe_ok is not True:
        return "REJECT_PROBE"
    base_cost, cand_cost = _mean_cost(baseline), _mean_cost(candidate)
    report["mean_cost_base"], report["mean_cost_cand"] = base_cost, cand_cost
    if not base_cost or cand_cost is None or cand_cost > base_cost * (1 - margin):
        return "REJECT_COST"
    return "ACCEPT"
