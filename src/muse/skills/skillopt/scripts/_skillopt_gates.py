"""Validation gates and scoring over held-out eval splits."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Any

from _skillopt_patching import SkillOptError
from _skillopt_taxonomy import case_arm_stats, expected_deterministic
from _skillopt_trust import improvement_kept, mean_fraction

# Statuses that mark a selection task as unusable for gating.
BAD_TASK_STATUSES = ("invalid", "exposed")

# Values the optional eval-manifest "scorer" field may take.
SCORER_VALUES = ("deterministic", "nondeterministic")

_SHA256_RE = re.compile(r"[0-9a-fA-F]{64}")

# Next step printed with REJECT_CEILING. The incumbent already passes every
# held-out task, so no candidate can show a gain on this split.
CEILING_HINT = (
    "The incumbent already passes every held-out task, so no candidate can show a gain. "
    "Freeze a new sel set of harder tasks that sample the failure mode, re-score the "
    "incumbent, then author a fresh candidate. "
    "Never re-gate this candidate on tasks written after it. "
    "For a first draft whose sel tasks came from its own requirements, hand back to skillforge."
)


# --------------------------------------------------------------------------- #
# Validation gates: scalar strict-greater and per-task strict Pareto
# --------------------------------------------------------------------------- #
def gate(candidate_score: float, incumbent_best: float) -> bool:
    """True iff the candidate strictly improves on the incumbent best.

    Strict, not >=: a tie is a reject. Equal score means the edit bought nothing,
    so it does not earn the added text. This is the load-bearing rule.
    """
    return candidate_score > incumbent_best


def _task_status(tasks: dict[str, Any], tid: str) -> str | None:
    """The string `status` of task `tid`, or None when it has no entry or status."""
    entry = tasks.get(tid)
    if not isinstance(entry, dict) or "status" not in entry:
        return None
    status = entry["status"]
    if not isinstance(status, str):
        raise SkillOptError(f"task {tid!r} status must be a string")
    return status


def _assert_selection_usable(eval_set: dict[str, Any], task_ids: list[str]) -> None:
    """Refuse to gate on selection tasks that are exposed or marked unusable."""
    exposed = eval_set.get("exposed", [])
    if not isinstance(exposed, list):
        raise SkillOptError("eval set 'exposed' must be a list of task ids")
    tasks = eval_set.get("tasks", {})
    if not isinstance(tasks, dict):
        raise SkillOptError("eval set 'tasks' must be an object keyed by task id")
    bad: list[str] = []
    for tid in task_ids:
        if tid in exposed or _task_status(tasks, tid) in BAD_TASK_STATUSES:
            bad.append(tid)
    if bad:
        raise SkillOptError(
            f"selection task(s) exposed or invalid: {', '.join(bad)}; "
            "replace them with untouched holdout tasks before gating"
        )


def _passing(task_ids: list[str], results: dict[str, Any]) -> set[str]:
    """Task ids whose result is the literal True. Truthy values do not count."""
    return {tid for tid in task_ids if results.get(tid) is True}


def _unverified(task_ids: list[str], *result_sets: dict[str, Any]) -> list[str]:
    """Task ids whose value is missing or not a bool in ANY of the result sets."""
    return [
        tid
        for tid in task_ids
        if any(not isinstance(results.get(tid), bool) for results in result_sets)
    ]


def _null_control(
    task_ids: list[str], incumbent: set[str], null_results: dict[str, Any], gains: list[str]
) -> dict[str, Any]:
    """Compare a no-op rerun of the incumbent against the incumbent itself."""
    null_pass = _passing(task_ids, null_results)
    null_gains = [t for t in task_ids if t in null_pass and t not in incumbent]
    null_regressions = [t for t in task_ids if t in incumbent and t not in null_pass]
    return {
        "null_gains": null_gains,
        "null_regressions": null_regressions,
        "genuine_gains": [t for t in gains if t not in null_gains],
    }


def _verdict(report: dict[str, Any], has_null: bool) -> str:
    """Map a pair-gate report to its verdict string."""
    if report["unverified"]:
        return "REJECT_UNVERIFIED"
    if has_null:
        null_moved = report["null_gains"] or report["null_regressions"]
        if null_moved and not report["genuine_gains"]:
            return "REJECT_NULL_CONTROL"
    if (
        report["split"] == "sel"
        and report["incumbent_passes"] == report["selection_tasks"]
        and not report["regressions"]
    ):
        return "REJECT_CEILING"
    gained = report["genuine_gains"] if has_null else report["gains"]
    return "ACCEPT_PARETO" if gained and not report["regressions"] else "REJECT"


def _assert_null_ran_on_incumbent(incumbent_sha256: object, null_sha256: object) -> None:
    """The null control must come from a rerun of the byte-identical incumbent."""
    for value in (incumbent_sha256, null_sha256):
        if not isinstance(value, str) or not _SHA256_RE.fullmatch(value.strip()):
            raise SkillOptError(
                "null control needs --incumbent-sha256 and --null-sha256 "
                "(64 hex characters each, from `skillopt.py hash`)"
            )
    if str(incumbent_sha256).strip().lower() != str(null_sha256).strip().lower():
        raise SkillOptError("null control did not run on the byte-identical incumbent")


def _assert_gate_preconditions(
    eval_set: dict[str, Any],
    split: str,
    null_results: dict[str, Any] | None,
    incumbent_sha256: object,
    null_sha256: object,
) -> None:
    """Scorer declaration and null-control provenance checks, before comparing."""
    scorer = eval_set.get("scorer")
    if scorer is not None and scorer not in SCORER_VALUES:
        raise SkillOptError(f"eval set 'scorer' must be one of {SCORER_VALUES}, got {scorer!r}")
    if null_results is None:
        if split == "sel" and scorer == "nondeterministic":
            raise SkillOptError("nondeterministic scorer requires --null-results")
        return
    _assert_null_ran_on_incumbent(incumbent_sha256, null_sha256)


def pair_gate(
    eval_set: dict[str, Any],
    incumbent_results: dict[str, Any],
    candidate_results: dict[str, Any],
    split: str = "sel",
    null_results: dict[str, Any] | None = None,
    *,
    incumbent_sha256: str | None = None,
    null_sha256: str | None = None,
) -> dict[str, Any]:
    """Compare per-task results and accept only a strict Pareto improvement.

    The candidate must preserve every incumbent pass and add at least one new
    pass. This lets a declared resource objective such as context reduction
    count as a real gain without allowing an aggregate score to hide a semantic
    regression.

    Checks beyond the Pareto rule:
      - on the "sel" split only, tasks listed in eval_set["exposed"] or marked
        invalid/exposed raise SkillOptError (the gate would be measuring a
        leaked task). Other splits such as "train" may hold exposed tasks;
      - eval_set["scorer"], when present, is "deterministic" or
        "nondeterministic"; a nondeterministic scorer on "sel" requires
        null_results;
      - a task whose result is missing or not a bool in any result set makes
        the verdict REJECT_UNVERIFIED (only literal True is a pass);
      - when null_results (a no-op rerun of the byte-identical incumbent) is
        given, gains the null control also shows are noise, not improvement.
        If the null run moved and no genuine gain remains, REJECT_NULL_CONTROL.
        null_results requires incumbent_sha256 and null_sha256 (from the
        `hash` subcommand) and they must match, proving the null run used the
        byte-identical incumbent;
      - on the "sel" split, an incumbent that already passes every task with
        no candidate regression is REJECT_CEILING, not REJECT: no gain is
        possible, so the report adds a `hint` naming the next step. Verdict
        precedence is UNVERIFIED, NULL_CONTROL, CEILING, then ACCEPT_PARETO or
        REJECT.
    """
    task_ids = _split_task_ids(eval_set, split)
    _assert_gate_preconditions(eval_set, split, null_results, incumbent_sha256, null_sha256)
    if split == "sel":
        _assert_selection_usable(eval_set, task_ids)
    result_sets = [incumbent_results, candidate_results]
    if null_results is not None:
        result_sets.append(null_results)

    incumbent_set = _passing(task_ids, incumbent_results)
    candidate_set = _passing(task_ids, candidate_results)
    gains = [t for t in task_ids if t in candidate_set and t not in incumbent_set]
    regressions = [t for t in task_ids if t in incumbent_set and t not in candidate_set]
    report: dict[str, Any] = {
        "split": split,
        "selection_tasks": len(task_ids),
        "incumbent_passes": len(incumbent_set),
        "candidate_passes": len(candidate_set),
        "gains": gains,
        "regressions": regressions,
        "unverified": _unverified(task_ids, *result_sets),
    }
    if null_results is not None:
        report.update(_null_control(task_ids, incumbent_set, null_results, gains))
    report["verdict"] = _verdict(report, null_results is not None)
    report["accepted"] = report["verdict"] == "ACCEPT_PARETO"
    if report["verdict"] == "REJECT_CEILING":
        report["hint"] = CEILING_HINT
    ordered = ["accepted", "verdict", *[k for k in report if k not in ("accepted", "verdict")]]
    return {key: report[key] for key in ordered}


# --------------------------------------------------------------------------- #
# Scoring: count pass/fail on the held-out split. No eval set, no score, no gate.
# --------------------------------------------------------------------------- #
def _split_task_ids(eval_set: dict[str, Any], split: str) -> list[str]:
    """Return a nonempty, unique task-id list for a declared eval split."""
    splits = eval_set.get("splits")
    if not isinstance(splits, dict) or split not in splits:
        raise SkillOptError(f"eval set has no '{split}' split")
    task_ids = splits[split]
    if not isinstance(task_ids, list) or not task_ids:
        raise SkillOptError(f"'{split}' split is empty; the gate would be vacuous")
    if not all(isinstance(task_id, str) and task_id for task_id in task_ids):
        raise SkillOptError(f"'{split}' split must contain nonempty string task ids")
    if len(set(task_ids)) != len(task_ids):
        raise SkillOptError(f"'{split}' split contains duplicate task ids")
    return task_ids


def score_results(eval_set: dict[str, Any], results: dict[str, Any], split: str = "sel") -> float:
    """Pass-rate over the named split. eval_set names which task ids are held out.

    eval_set: {"splits": {"sel": [task_id, ...], "train": [...]}, ...}
    results : {"<task_id>": true|false, ...}  (verifier pass/fail per task)
    Returns pass count / split size in [0,1]. A held-out task with no result is a
    fail (you do not get credit for a task you did not run).
    """
    task_ids = _split_task_ids(eval_set, split)
    return len(_passing(task_ids, results)) / len(task_ids)


# --------------------------------------------------------------------------- #
# Plugin eval path (ADR-057 Amendment 2026-11-28 item 3, ADR-087 Amendment 2026-11-28)
# --------------------------------------------------------------------------- #
DEFAULT_RUNS = 3
SECURITY_RUNS = 5
FLAKE_BLOCK_THRESHOLD = 0.4
MIN_GATED_SEL = 3
GATE_MODES = ("regress", "hillclimb", "cost")
MIN_COST_MARGIN = 0.10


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


def corpus_sha256(cases_dir: Path, splits: dict[str, list[str]]) -> str:
    """Hash split membership and case content from the actual tree.

    Canonical UTF-8 JSON array of `{"split", "cases"}` sorted by split name; each
    case is `{"id", "files"}` sorted by id, with `[relative path, sha256]` pairs for
    `prompt.md` and `graders/*.md` sorted by path. Independent of any tag filter.
    """
    document = []
    for split in sorted(splits):
        cases = []
        for case_id in sorted(splits[split]):
            base = cases_dir / case_id
            if not (base / "prompt.md").is_file():
                raise SkillOptError(f"case {case_id!r} has no prompt.md under {cases_dir}")
            paths = [base / "prompt.md", *sorted((base / "graders").glob("*.md"))]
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
    reasons: list[str] = []
    splits = manifest.get("splits") or {}
    train, sel = splits.get("train") or [], splits.get("sel") or []
    if set(train) & set(sel):
        reasons.append(f"train and sel overlap: {sorted(set(train) & set(sel))}")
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
    if cases_dir is not None:
        actual = corpus_sha256(cases_dir, {"train": train, "sel": sel})
        if actual != claimed:
            reasons.append("corpus_sha256 does not match the case tree")
    for role, digest in (identities or {}).items():
        if digest != claimed:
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
        if base is None or cand is None:
            if base is not None and base["passed"] and not base["unstable"]:
                flips.append(name)  # a stable pass with no candidate result fails closed
            continue
        if base["unstable"]:
            unstable.append(name)
        elif base["passed"] and not cand["passed"]:
            flips.append(name)
        elif not base["passed"] and cand["passed"]:
            gains.append(name)
        fail_rate = 1 - cand["passes"] / cand["scored"] if cand["scored"] else 0.0
        if cand["flaky"] and fail_rate > FLAKE_BLOCK_THRESHOLD:
            flaky_after.append(name)
    return flips, gains, flaky_after, unstable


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
    flips, gains, flaky_after, unstable = _compare_cases(states, scope)
    gated = scope
    stable_count = len(gated) - len(unstable)
    base_fr = {n: {"fraction": s["fraction"]} for n, s in states["base"].items()}
    cand_fr = {n: {"fraction": s["fraction"]} for n, s in states["cand"].items()}
    base_mean, cand_mean = mean_fraction(base_fr, sel), mean_fraction(cand_fr, sel)
    gain = (cand_mean - base_mean) if base_mean is not None and cand_mean is not None else None
    report: dict[str, Any] = {
        "mode": mode,
        "gated": len(gated),
        "stable_base": stable_count,
        "flips": flips,
        "gains": gains,
        "high_flake": flaky_after,
        "unstable_base": unstable,
        "sel_gain": gain,
        "floor": (floor or {}).get("floor"),
    }
    verdict = "ACCEPT"
    if flips:
        verdict = "REJECT_FLIP"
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
