"""CLI subcommands for the evidence checks in _skillopt_evidence."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from _skillopt_bundle import overlaps
from _skillopt_evidence import (
    TIER_HINT,
    check_manifesto,
    check_pins,
    check_weakness,
    make_pins,
    proposer_tier,
    verify_manifesto,
)
from _skillopt_evidence_receipt import (
    RECEIPT_SCHEMA,
    agent_plugin_dir,
    agent_prompt_surface_sha256,
    agent_tree_sha256,
    build_receipt,
    canonical_sha256,
    check_receipt,
    prompt_surface_sha256,
    skill_tree_sha256,
)
from _skillopt_patching import SkillOptError


def _load(path: str) -> Any:
    return json.loads(Path(path).read_bytes().decode("utf-8"))


def _load_object(path: str, label: str) -> dict[str, Any]:
    value = _load(path)
    if not isinstance(value, dict):
        raise SkillOptError(f"{label} must be a JSON object")
    return value


def _cmd_weakness_check(args: argparse.Namespace) -> int:
    report = check_weakness(
        _load_object(args.eval, "eval input"),
        _load_object(args.incumbent_results, "incumbent results"),
        _load(args.weakness),
    )
    print(json.dumps(report, indent=2))
    return 0


def _cmd_manifesto_check(args: argparse.Namespace) -> int:
    report = check_manifesto(
        _load_object(args.eval, "eval input"),
        _load_object(args.incumbent_results, "incumbent results"),
        _load(args.weakness),
        _load(args.manifesto),
        _load(args.patches),
    )
    for warning in report["warnings"]:
        sys.stderr.write(f"WARN: {warning}\n")
    print(json.dumps(report, indent=2))
    return 0


def _cmd_manifesto_verify(args: argparse.Namespace) -> int:
    report = verify_manifesto(
        _load_object(args.eval, "eval input"),
        _load(args.manifesto),
        _load_object(args.incumbent_results, "incumbent results"),
        _load_object(args.candidate_results, "candidate results"),
    )
    print(json.dumps(report, indent=2))
    return 0 if report["verdict"] == "PREDICTIONS_HELD" else 1


def _parse_surface(text: str) -> tuple[str, Path]:
    name, sep, path = text.partition("=")
    if not sep or not name.strip() or not path.strip():
        raise SkillOptError(f"--surface must be NAME=PATH, got {text!r}")
    return name.strip(), Path(path)


def _file_identity(path: Path) -> set[tuple[int, int]]:
    info = path.stat()
    return {(info.st_dev, info.st_ino)}


def _pinned_identities(paths: Any) -> set[tuple[int, int]]:
    """Device and inode of every pinned file, so a hard-linked --out is caught."""
    found: set[tuple[int, int]] = set()
    for path in paths:
        files = [p for p in path.rglob("*") if p.is_file()] if path.is_dir() else [path]
        for item in files:
            found |= _file_identity(item)
    return found


def _write_atomic(out: Path, text: str) -> None:
    """Write a sibling temp file, then replace, so an alias of --out is never truncated."""
    fd, tmp = tempfile.mkstemp(dir=out.parent, prefix=f".{out.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            if os.name == "posix":
                umask = os.umask(0)
                os.umask(umask)
                os.fchmod(handle.fileno(), 0o666 & ~umask)
            handle.write(text)
        os.replace(tmp, out)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _cmd_pin(args: argparse.Namespace) -> int:
    surfaces: dict[str, Path] = {}
    for text in args.surface or []:
        name, path = _parse_surface(text)
        if name in surfaces:
            raise SkillOptError(f"--surface name {name!r} given twice; each name pins one path")
        surfaces[name] = path
    if "eval" in surfaces:
        raise SkillOptError("pass the eval manifest with --eval, not --surface eval=...")
    surfaces["eval"] = Path(args.eval)
    pins = make_pins(surfaces, args.model)
    out = Path(args.out)
    if any(overlaps(out, p) for p in surfaces.values()):
        raise SkillOptError("--out must not overwrite or sit inside a pinned surface")
    if out.exists() and _file_identity(out) & _pinned_identities(surfaces.values()):
        raise SkillOptError("--out is a hard link to a pinned file; choose another path")
    _write_atomic(out, json.dumps(pins, indent=2) + "\n")
    sys.stderr.write(f"pinned {len(pins['surfaces'])} read-only surface(s) -> {out}\n")
    return 0


def _cmd_pin_check(args: argparse.Namespace) -> int:
    report = check_pins(_load(args.pins), args.model)
    print(json.dumps(report, indent=2))
    return 0 if report["verdict"] == "MATCH" else 1


def _cmd_proposer_check(args: argparse.Namespace) -> int:
    tier = proposer_tier(args.model)
    print(tier.upper())
    if tier != "capable":
        sys.stderr.write(f"WARN: proposer tier {tier}: {TIER_HINT}\n")
        return 1
    return 0


def _surface_hashes(args: argparse.Namespace) -> tuple[str, str]:
    """The prompt surface and tree hashes of a skill directory or of one agent file."""
    if bool(args.skill_dir) == bool(args.agent_file):
        raise SkillOptError("pass exactly one of --skill-dir or --agent-file")
    if args.skill_dir:
        skill_dir = Path(args.skill_dir)
        return prompt_surface_sha256(skill_dir), skill_tree_sha256(skill_dir)
    agent_file = Path(args.agent_file)
    plugin_dir = agent_plugin_dir(args.skill, agent_file)
    return agent_prompt_surface_sha256(agent_file), agent_tree_sha256(plugin_dir, agent_file)


def _cmd_receipt_write(args: argparse.Namespace) -> int:
    aggregate = _load_object(args.aggregate, "receipt aggregate")
    surface_sha256, tree_sha256 = _surface_hashes(args)
    receipt = build_receipt(
        {
            "schema": RECEIPT_SCHEMA,
            "skill": args.skill,
            "prompt_surface_sha256": surface_sha256,
            "skill_tree_sha256": tree_sha256,
            "cases_sha256": args.cases_sha256,
            "split_fingerprint": args.split_fingerprint,
            "base_commit": args.base_commit,
            "claude_version": aggregate.get("claudeVersion"),
            "served_model": args.served_model,
            "served_model_verified": args.served_model_verified,
            "ablation": (aggregate.get("suite") or {}).get("ablation") or "none",
            "runs": sum(
                len(arm)
                for case in aggregate.get("cases") or []
                for arm in (case.get("arms") or {}).values()
            ),
            "aggregate_sha256": canonical_sha256(aggregate),
            "gate": _load_object(args.gate, "receipt gate"),
            "trust": _load_object(args.trust, "receipt trust"),
            "cost_usd": args.cost_usd,
            "judge_model": args.judge_model,
            "pass_kind": args.pass_kind,
        }
    )
    _write_atomic(Path(args.out), json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    return 0


def _cmd_receipt_check(args: argparse.Namespace) -> int:
    receipt = _load_object(args.receipt, "receipt")
    reasons = check_receipt(receipt, _load_object(args.aggregate, "receipt aggregate"))
    for reason in reasons:
        sys.stderr.write(f"REFUSED: {reason}\n")
    print("REFUSED" if reasons else "OK")
    return 1 if reasons else 0


def add_evidence_parsers(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register weakness-check, manifesto-check, manifesto-verify, pin, pin-check, proposer-check."""
    p = sub.add_parser(
        "weakness-check", help="validate failing train tasks clustered into patterns"
    )
    p.add_argument("--eval", required=True)
    p.add_argument("--incumbent-results", required=True)
    p.add_argument("--weakness", required=True, help="skillopt-weakness/1 file")
    p.set_defaults(func=_cmd_weakness_check)

    p = sub.add_parser("manifesto-check", help="require one evidence entry per proposed patch")
    p.add_argument("--eval", required=True)
    p.add_argument("--incumbent-results", required=True)
    p.add_argument("--weakness", required=True)
    p.add_argument("--manifesto", required=True, help="skillopt-manifesto/1 file")
    p.add_argument("--patches", required=True)
    p.set_defaults(func=_cmd_manifesto_check)

    p = sub.add_parser("manifesto-verify", help="score manifesto predictions on train results")
    p.add_argument("--eval", required=True)
    p.add_argument("--manifesto", required=True)
    p.add_argument("--incumbent-results", required=True)
    p.add_argument("--candidate-results", required=True)
    p.set_defaults(func=_cmd_manifesto_verify)

    p = sub.add_parser("pin", help="record sha256 of the read-only surfaces at baseline")
    p.add_argument("--eval", required=True)
    p.add_argument(
        "--surface", action="append", help="NAME=PATH, e.g. verifier=check.py (repeatable)"
    )
    p.add_argument("--model", required=True, help="model configuration the rollouts use")
    p.add_argument("--out", required=True)
    p.set_defaults(func=_cmd_pin)

    p = sub.add_parser("pin-check", help="confirm no read-only surface changed")
    p.add_argument("--pins", required=True)
    p.add_argument("--model", help="model in use now; a different value is a mismatch")
    p.set_defaults(func=_cmd_pin_check)

    p = sub.add_parser("receipt-write", help="write a schema 2 evidence receipt")
    p.add_argument("--skill", required=True)
    p.add_argument("--skill-dir", help="skill directory to hash")
    p.add_argument(
        "--agent-file",
        help="agent receipt: src/claude/agents/<name>.md for the agent named by --skill",
    )
    p.add_argument("--aggregate", required=True, help="stored aggregate-result.json")
    p.add_argument("--gate", required=True, help="JSON from plugin-gate")
    p.add_argument("--trust", required=True, help="JSON of the trust block")
    p.add_argument("--cases-sha256", required=True)
    p.add_argument("--split-fingerprint", required=True)
    p.add_argument("--base-commit", required=True)
    p.add_argument("--served-model")
    p.add_argument("--served-model-verified", action="store_true")
    p.add_argument("--judge-model", required=True)
    p.add_argument("--cost-usd", type=float, required=True)
    p.add_argument("--pass-kind", choices=("baseline", "trust", "candidate"), required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(func=_cmd_receipt_write)

    p = sub.add_parser("receipt-check", help="check a receipt against its stored aggregate")
    p.add_argument("--receipt", required=True)
    p.add_argument("--aggregate", required=True)
    p.set_defaults(func=_cmd_receipt_check)

    p = sub.add_parser("proposer-check", help="warn on a lightweight-tier proposer model")
    p.add_argument("--model", required=True)
    p.set_defaults(func=_cmd_proposer_check)
