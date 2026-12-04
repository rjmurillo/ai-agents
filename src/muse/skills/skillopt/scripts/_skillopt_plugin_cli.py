"""CLI for the plugin eval path: run (plugin mode), trust, taxonomy, traces, plugin-gate, ledger.

Exit codes: 0 ok, 1 logic (a trust or gate check failed), 2 config, 3 external
(host schema or version, no result, partial pass, spend ceiling), 4 auth.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

import _skillopt_taxonomy as taxonomy
import _skillopt_trust as trust
from _skillopt_evidence_receipt import normalize_aggregate
from _skillopt_gates import GATE_MODES, check_manifest, corpus_sha256, plugin_gate
from _skillopt_patching import SkillOptError
from _skillopt_plugin_eval import (
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    VALID_KINDS,
    build_command,
    build_scratch_root,
    charge_consultation,
    close_ledger,
    init_ledger,
    ledger_state,
    parse_aggregate,
    project_cost,
    reserve_pass,
    run_pass,
    settle_pass,
    unrun_cases,
)
from _skillopt_plugin_eval import _read_lines as read_ledger
from _skillopt_plugin_gate import CORPUS_KEY, PARTIAL_KEY

ROLE_ENV = "SKILLOPT_ROLE"
PROPOSER = "proposer"
EVALUATOR = "evaluator"


def _emit(value: Any) -> None:
    print(json.dumps(value, indent=2, sort_keys=True))


def _manifest(path: str) -> dict[str, Any]:
    return trust.read_json_file(path)


def _load_aggregate(path: str, prefix: str | None = None) -> dict[str, Any]:
    """Read a stored aggregate and anchor its relative trace paths to the run directory.

    With *prefix*, each case name loses a leading `<prefix>.`, so the host name
    `qa.verdict-S1` becomes the case directory id `verdict-S1` that the manifest uses.
    The repository evidence gate strips the same prefix (`_case_id` in
    `skill_rewrite_case_stats.py`); `test_plugin_eval_case_prefix.py` pins the two.
    """
    result = parse_aggregate(trust.read_json_file(path))
    if prefix:
        result["cases"] = [
            {**case, "name": case["name"].removeprefix(f"{prefix}.")}
            if isinstance(case.get("name"), str)
            else case
            for case in result.get("cases") or []
        ]
    base = Path(path).resolve().parent
    for case in result.get("cases") or []:
        for arm in (case.get("arms") or {}).values():
            for run in arm or []:
                trace = run.get("tracePath")
                if isinstance(trace, str) and not Path(trace).is_absolute():
                    for anchor in (base / "root", base):
                        if (anchor / trace).is_file():
                            run["tracePath"] = str(anchor / trace)
                            break
    return result


def _load_keyed(path: str, prefix: str | None, gated: list[str]) -> dict[str, Any]:
    """Load an aggregate for a gated check and warn when no case name is a gated id.

    Returns:
        The aggregate `_load_aggregate` returns.
    """
    result = _load_aggregate(path, prefix)
    names = {case.get("name") for case in result.get("cases") or []}
    if gated and names and names.isdisjoint(gated):
        print(
            f"skillopt: no case name in {path} matches a gated id. The host names each case "
            "<name>.<id>; pass --case-prefix <name>.",
            file=sys.stderr,
        )
    return result


def _gated(args: argparse.Namespace, manifest: dict[str, Any] | None = None) -> list[str]:
    if getattr(args, "gated", None):
        return list(trust.read_json_file(args.gated).get("gated") or [])
    tasks = (manifest or {}).get("tasks") or {}
    return [c for c, entry in tasks.items() if isinstance(entry, dict) and entry.get("gated")]


# --------------------------------------------------------------------------- #
# run (plugin mode)
# --------------------------------------------------------------------------- #
def _checked_inputs(args: argparse.Namespace) -> dict[str, Any] | None:
    """The manifest (required for scored kinds), and a fresh work directory."""
    manifest = _manifest(args.manifest) if args.manifest else None
    if manifest is None and args.kind in ("baseline", "candidate"):
        raise SkillOptError(f"plugin run --kind {args.kind} requires --manifest")
    work_root = Path(args.work_dir) / "root"
    if work_root.exists():
        raise SkillOptError(f"{work_root} already exists; use a fresh work directory")
    return manifest


def _charge_or_release(
    args: argparse.Namespace,
    ledger: Path,
    manifest: dict[str, Any],
    cases_dir: Path,
    pass_id: str,
) -> None:
    """Charge one `sel` consultation. A refusal settles the reservation at zero cost."""
    splits = manifest.get("splits") or {}
    try:
        charge_consultation(
            ledger,
            skill=args.skill,
            sel_ids=list(splits.get("sel") or []),
            corpus_sha256=corpus_sha256(
                cases_dir, {k: splits.get(k) or [] for k in ("train", "sel")}
            ),
            pass_id=pass_id,
            cap=int(manifest.get("sel_budget") or 3),
        )
    except Exception:  # Claude never starts: release the reservation whatever refused
        settle_pass(
            ledger,
            pass_id=pass_id,
            cost_usd=0.0,
            partial=True,
            partial_reason="refused before launch",
        )
        raise


def _copied_corpus_refusals(
    manifest: dict[str, Any] | None, root: Path, ledger: Path, pass_id: str
) -> list[str]:
    """Hash the copied case tree, the one the host evaluates. A changed copy releases the pass."""
    if manifest is None:
        return []
    splits = manifest.get("splits") or {}
    try:
        actual = corpus_sha256(root / "evals", {k: splits.get(k) or [] for k in ("train", "sel")})
    except Exception:
        settle_pass(
            ledger,
            pass_id=pass_id,
            cost_usd=0.0,
            partial=True,
            partial_reason="case tree unreadable",
        )
        raise
    if actual == manifest.get("corpus_sha256"):
        return []
    settle_pass(
        ledger, pass_id=pass_id, cost_usd=0.0, partial=True, partial_reason="case tree changed"
    )
    return ["the copied case tree differs from the manifest corpus_sha256; no pass started"]


def _store_aggregate(
    args: argparse.Namespace, outcome: Any, root: Path, manifest: dict[str, Any] | None
) -> Path:
    """Write the normalized aggregate with the abort flag and the verified corpus identity."""
    stored = Path(args.work_dir) / "aggregate-result.json"
    document = normalize_aggregate(outcome.result, root)
    document[PARTIAL_KEY] = bool(outcome.partial)
    if manifest is not None:
        document[CORPUS_KEY] = manifest.get("corpus_sha256")  # the copied tree matched it
    stored.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return stored


def cmd_run_plugin(args: argparse.Namespace) -> int:
    for flag in ("cases_dir", "ledger", "stage", "skill", "kind", "judge_model", "work_dir"):
        if not getattr(args, flag):
            raise SkillOptError(f"plugin run requires --{flag.replace('_', '-')}")
    ledger = Path(args.ledger)
    plugin_root, cases_dir = Path(args.plugin_root), Path(args.cases_dir)
    manifest = _checked_inputs(args)
    pass_id = args.pass_id or uuid.uuid4().hex
    if manifest is not None:
        reasons = check_manifest(
            manifest, gated=_gated(args, manifest), cases_dir=cases_dir, sel_consulted=0
        )
        if reasons:
            _emit({"refused": reasons})
            return EXIT_LOGIC
    projected = args.projected_usd
    if projected is None:
        if not args.planned_runs:
            raise SkillOptError(
                "pass --projected-usd, or --planned-runs to project from the ledger"
            )
        projected = project_cost(ledger, args.planned_runs)
    cap = reserve_pass(
        ledger,
        pass_id=pass_id,
        stage=args.stage,
        skill=args.skill,
        kind=args.kind,
        projected_usd=projected,
    )
    if args.kind == "candidate" and manifest is not None:
        _charge_or_release(args, ledger, manifest, cases_dir, pass_id)
    root = build_scratch_root(plugin_root, cases_dir, Path(args.work_dir))
    stale = _copied_corpus_refusals(manifest, root, ledger, pass_id)
    if stale:
        _emit({"refused": stale})
        return EXIT_LOGIC
    command = build_command(
        judge_model=args.judge_model,
        max_cost_usd=cap,
        model=args.model,
        runs=args.runs,
        concurrency=args.concurrency,
        tags=tuple(args.tag or ()),
        case_glob=args.case,
    )
    outcome = run_pass(
        root=root,
        command=command,
        ledger=ledger,
        pass_id=pass_id,
        expected_claude_version=args.expect_claude_version,
    )
    stored = _store_aggregate(args, outcome, root, manifest)
    headline = trust.headline_check(outcome.result)
    summary = {
        "pass_id": pass_id,
        "aggregate": str(stored),
        "partial": outcome.partial,
        "partial_reason": outcome.partial_reason,
        "not_run": unrun_cases(outcome.result),
        "overrun": outcome.overrun,
        "cost": outcome.cost,
        "headline_ok": headline["ok"],
        "headline_mismatches": headline["mismatches"],
        "classes": taxonomy.summarize(trust.case_fractions(outcome.result)),
    }
    _emit(summary)
    if outcome.partial:
        return EXIT_EXTERNAL
    return 0 if headline["ok"] else EXIT_LOGIC


def add_plugin_run_args(parser: argparse.ArgumentParser) -> None:
    g = parser.add_argument_group("plugin eval mode (selected by --plugin-root)")
    g.add_argument("--plugin-root", help="plugin directory to copy into a scratch root")
    g.add_argument("--cases-dir", help="case tree copied to <scratch>/evals")
    g.add_argument("--work-dir", help="fresh directory for the scratch root and the aggregate")
    g.add_argument("--ledger", help="spend ledger (ledger.jsonl) created by ledger-init")
    g.add_argument("--stage", help="ledger stage the pass spends from")
    g.add_argument("--skill", help="skill under test (ledger key)")
    g.add_argument("--kind", choices=VALID_KINDS)
    g.add_argument("--judge-model", help="pinned judge model; the host default is not a pin")
    g.add_argument("--model", help="pinned target model")
    g.add_argument("--runs", type=int)
    g.add_argument("--concurrency", type=int, default=1)
    g.add_argument("--tag", action="append")
    g.add_argument("--case", help="case name glob")
    g.add_argument("--manifest", help="split.json: checked before any charge")
    g.add_argument("--gated", help='JSON {"gated": [case ids]} when the manifest omits it')
    g.add_argument("--pass-id")
    g.add_argument("--projected-usd", type=float)
    g.add_argument("--planned-runs", type=int, help="runs to project from the ledger mean")
    g.add_argument("--expect-claude-version")


# --------------------------------------------------------------------------- #
# ledger
# --------------------------------------------------------------------------- #
def _cmd_ledger_init(args: argparse.Namespace) -> int:
    stages = {}
    for item in args.stage:
        name, _, cap = item.partition("=")
        if not name or not cap:
            raise SkillOptError("--stage must be NAME=CAP_USD")
        stages[name] = float(cap)
    init_ledger(Path(args.ledger), args.ceiling_usd, stages, args.inflight_allowance_usd)
    return 0


def _cmd_ledger_close(args: argparse.Namespace) -> int:
    close_ledger(Path(args.ledger))
    return 0


def _cmd_ledger_status(args: argparse.Namespace) -> int:
    state = ledger_state(read_ledger(Path(args.ledger)))
    _emit({k: v for k, v in state.items() if k != "header"} | {"header": state["header"]})
    return 0


# --------------------------------------------------------------------------- #
# trust, taxonomy, traces, gate
# --------------------------------------------------------------------------- #
def _cmd_trust(args: argparse.Namespace) -> int:
    check = args.check
    if check == "headline":
        report = trust.headline_check(_load_aggregate(args.result, args.case_prefix))
        _emit(report)
        return 0 if report["ok"] else EXIT_LOGIC
    if check == "floor":
        manifest = _manifest(args.manifest)
        gated = _gated(args, manifest)
        sel = gated if args.regression_only else (manifest.get("splits") or {}).get("sel") or []
        a = trust.case_fractions(
            _load_keyed(args.sample_a, args.case_prefix, gated), agent=args.agent
        )
        b = trust.case_fractions(
            _load_keyed(args.sample_b, args.case_prefix, gated), agent=args.agent
        )
        report = (trust.agent_floor if args.agent else trust.noise_floor)(a, b, gated, sel)
        _emit(report)
        return 0 if report["valid"] else EXIT_LOGIC
    if check == "probe":
        gated = _gated(args, _manifest(args.manifest))
        report = trust.mechanism_probe(
            _load_keyed(args.sample_a, args.case_prefix, gated),
            _load_keyed(args.sample_b, args.case_prefix, gated),
            _load_keyed(args.probe, args.case_prefix, gated),
            gated,
            agent=args.agent,
        )
        _emit(report)
        return 0 if report["passed"] else EXIT_LOGIC
    if check == "oracle":
        report = trust.oracle_check(
            _load_aggregate(args.oracle, args.case_prefix),
            _load_aggregate(args.known_bad, args.case_prefix),
        )
        _emit(report)
        return 0 if report["ok"] else EXIT_LOGIC
    if check == "served-model":
        _emit(trust.served_model(_load_aggregate(args.result, args.case_prefix), args.pinned_model))
        return 0
    manifest = _manifest(args.manifest)
    train = (manifest.get("splits") or {}).get("train") or []
    _emit(trust.spot_check(_load_aggregate(args.result, args.case_prefix), train))
    return 0


def _cmd_taxonomy(args: argparse.Namespace) -> int:
    stats = trust.case_fractions(_load_aggregate(args.result, args.case_prefix), agent=args.agent)
    keys = ("attempted", "eligible", "refused", "unknown", "unscored", "inconclusive")
    cases = {
        k: {"classes": v["classes"], **{key: v[key] for key in keys}}
        if args.agent
        else v["classes"]
        for k, v in stats.items()
    }
    _emit({"classes": taxonomy.summarize(stats), "cases": cases})
    return 0


def _cmd_traces(args: argparse.Namespace) -> int:
    role = args.role or os.environ.get(ROLE_ENV) or PROPOSER
    if args.split == "sel" and role != EVALUATOR:
        raise SkillOptError(
            "traces --split sel is refused in a proposer context: the proposer reads "
            "train only. Pass --role evaluator only from the gate process."
        )
    manifest = _manifest(args.manifest)
    members = set((manifest.get("splits") or {}).get(args.split) or [])
    result = _load_aggregate(args.result, args.case_prefix)
    rows = []
    for case in result.get("cases") or []:
        if str(case.get("name")) in members:
            for run in (case.get("arms") or {}).get("with") or []:
                rows.append({"case": case.get("name"), "tracePath": run.get("tracePath")})
    _emit({"split": args.split, "traces": rows})
    return 0


def _cmd_plugin_gate(args: argparse.Namespace) -> int:
    manifest = _manifest(args.manifest)
    gated = _gated(args, manifest)
    floor = trust.read_json_file(args.floor) if args.floor else None
    report = plugin_gate(
        manifest,
        _load_keyed(args.baseline, args.case_prefix, gated),
        _load_keyed(args.candidate, args.case_prefix, gated),
        gated=gated,
        floor=floor,
        mode=args.mode,
        probe_ok=True if args.probe_ok else None,
        cost_margin=args.cost_margin,
    )
    _emit(report)
    return 0 if report["accepted"] else EXIT_LOGIC


def _add_case_prefix(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--case-prefix",
        metavar="NAME",
        help="strip NAME. from host case names so they match the manifest ids",
    )


def add_plugin_parsers(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = sub.add_parser("ledger-init", help="write the ledger header: ceiling and stage caps")
    p.add_argument("--ledger", required=True)
    p.add_argument("--ceiling-usd", type=float, required=True)
    p.add_argument("--stage", action="append", required=True, help="NAME=CAP_USD (repeatable)")
    p.add_argument("--inflight-allowance-usd", type=float, default=0.0)
    p.set_defaults(func=_cmd_ledger_init)

    p = sub.add_parser("ledger-close", help="append the closed line; no further spend")
    p.add_argument("--ledger", required=True)
    p.set_defaults(func=_cmd_ledger_close)

    p = sub.add_parser("ledger-status", help="print committed spend per stage")
    p.add_argument("--ledger", required=True)
    p.set_defaults(func=_cmd_ledger_status)

    p = sub.add_parser("trust", help="trust checks over plugin eval results")
    p.add_argument(
        "check", choices=("headline", "floor", "probe", "oracle", "served-model", "spot-check")
    )
    p.add_argument("--result")
    p.add_argument("--sample-a")
    p.add_argument("--sample-b")
    p.add_argument("--probe")
    p.add_argument("--oracle")
    p.add_argument("--known-bad")
    p.add_argument("--manifest")
    p.add_argument("--gated")
    p.add_argument("--pinned-model")
    p.add_argument("--regression-only", action="store_true", help="floor uses all gated cases")
    p.add_argument(
        "--agent", action="store_true", help="floor and probe use the agent scoring rules"
    )
    _add_case_prefix(p)
    p.set_defaults(func=_cmd_trust)

    p = sub.add_parser("taxonomy", help="count runs by failure class")
    p.add_argument("--result", required=True)
    p.add_argument("--agent", action="store_true", help="agent classes and coverage counts")
    _add_case_prefix(p)
    p.set_defaults(func=_cmd_taxonomy)

    p = sub.add_parser("traces", help="list trace paths for one split (sel refuses a proposer)")
    p.add_argument("--result", required=True)
    p.add_argument("--manifest", required=True)
    p.add_argument("--split", choices=("train", "sel"), required=True)
    p.add_argument(
        "--role", choices=(PROPOSER, EVALUATOR), help=f"default: ${ROLE_ENV} or proposer"
    )
    _add_case_prefix(p)
    p.set_defaults(func=_cmd_traces)

    p = sub.add_parser("plugin-gate", help="gate a candidate on recomputed deterministic scores")
    p.add_argument("--manifest", required=True)
    p.add_argument("--baseline", required=True)
    p.add_argument("--candidate", required=True)
    p.add_argument("--floor", help="JSON from `trust floor`")
    p.add_argument("--gated")
    p.add_argument("--mode", choices=GATE_MODES, default="hillclimb")
    p.add_argument("--probe-ok", action="store_true", help="cost mode: the probe still passes")
    p.add_argument("--cost-margin", type=float, default=0.10)
    _add_case_prefix(p)
    p.set_defaults(func=_cmd_plugin_gate)


__all__ = ["add_plugin_parsers", "add_plugin_run_args", "cmd_run_plugin"]
