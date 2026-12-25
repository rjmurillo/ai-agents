"""Spend ledger of the plugin eval path (`ledger.jsonl`, one JSON object per line, append only).

  header   {"type":"header","ceiling_usd":N|null,"stages":{"<stage>":cap|null},"inflight_allowance_usd":N}
  reserve  {"type":"reserve","pass_id","stage","skill","kind","projected_usd","cap_usd","ts"}
  settle   {"type":"settle","pass_id","cost_usd","partial","partial_reason","overrun","runs","ts"}
  consult  {"type":"consult","skill","sel_key","corpus_sha256","pass_id","cap","ts"}
  closed   {"type":"closed","ts"}

The ceiling and the stage caps are parameters in the header. This module holds no
repository policy. Both are optional: a null value sets no price limit, and the ledger
only records. A reservation is charged at its cap, or at its projection when it has no
cap, until its settle line lands, so a killed pass still counts. The lock covers the
check and the append together, so concurrent passes cannot both pass the same check.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from _skillopt_patching import SkillOptError
from _skillopt_plugin_errors import ExternalError

VALID_KINDS = ("baseline", "trust", "candidate")


@contextmanager
def _locked(path: Path) -> Iterator[None]:
    """Hold an exclusive lock on `<ledger>.lock` for the check and the append."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path.with_name(path.name + ".lock"), "a+b")
    try:
        try:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        except ImportError:  # Windows
            import msvcrt

            handle.seek(0)
            while True:
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                    break
                except OSError:
                    time.sleep(0.05)
        yield
    finally:
        handle.close()


def _read_lines(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    lines = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw)
        except ValueError as exc:
            raise ExternalError(f"{path}:{number} is not valid JSON: {exc}") from exc
        if not isinstance(obj, dict):
            raise ExternalError(f"{path}:{number} is not a JSON object")
        lines.append(obj)
    return lines


def _append(path: Path, line: dict[str, Any]) -> None:
    line = {**line, "ts": line.get("ts") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def init_ledger(
    path: Path,
    ceiling_usd: float | None,
    stages: dict[str, float | None],
    inflight_allowance_usd: float = 0.0,
) -> None:
    """Write the header once. A second header is refused: the ceiling is pinned.

    `None` for the ceiling or a stage cap sets no price limit there.
    """
    limits = [cap for cap in (ceiling_usd, *stages.values()) if cap is not None]
    if ceiling_usd == 0 or not all(0 <= cap < math.inf for cap in limits):
        raise SkillOptError("ceiling must be positive and stage caps non-negative, all finite")
    with _locked(path):
        if any(line.get("type") == "header" for line in _read_lines(path)):
            raise SkillOptError("the ledger already has a header; the ceiling is pinned")
        _append(
            path,
            {
                "type": "header",
                "ceiling_usd": ceiling_usd,
                "stages": stages,
                "inflight_allowance_usd": float(inflight_allowance_usd),
            },
        )


def _header(lines: list[dict[str, Any]]) -> dict[str, Any]:
    headers = [line for line in lines if line.get("type") == "header"]
    if not headers:
        raise ExternalError("the ledger has no header; run `ledger-init` first")
    return headers[0]


def ledger_state(lines: list[dict[str, Any]]) -> dict[str, Any]:
    """Committed spend per pass: the settle cost when settled, else the cap or the projection."""
    header = _header(lines)
    reserves = {line["pass_id"]: line for line in lines if line.get("type") == "reserve"}
    settles = {line["pass_id"]: line for line in lines if line.get("type") == "settle"}
    total = 0.0
    by_stage: dict[str, float] = {}
    for pass_id, reserve in reserves.items():
        # An open pass may spend up to the cap it was given, not its projection. With no
        # cap, the projection is the best estimate, and it is optional.
        open_cost = reserve.get("cap_usd")
        if open_cost is None:
            open_cost = reserve.get("projected_usd") or 0.0
        cost = float(settles[pass_id]["cost_usd"] if pass_id in settles else open_cost)
        total += cost
        by_stage[reserve["stage"]] = by_stage.get(reserve["stage"], 0.0) + cost
    return {
        "header": header,
        "total_usd": total,
        "by_stage": by_stage,
        "closed": any(line.get("type") == "closed" for line in lines),
        "overrun": any(line.get("overrun") for line in settles.values()),
        "open_passes": sorted(set(reserves) - set(settles)),
    }


def reserve_pass(
    ledger: Path, *, pass_id: str, stage: str, skill: str, kind: str, projected_usd: float | None
) -> float | None:
    """Reserve spend before a pass. Returns the `--max-cost-usd` value for the pass.

    Returns None when neither the ledger nor the stage has a price limit. Then the
    projection is optional. Refuses (exit 3) when the projection exceeds the
    remaining stage or total balance, the ledger is closed, a prior pass overran,
    or the pass id exists.
    """
    if kind not in VALID_KINDS:
        raise SkillOptError(f"kind must be one of {', '.join(VALID_KINDS)}")
    if projected_usd is not None and projected_usd <= 0:
        raise SkillOptError("projected spend must be positive")
    with _locked(ledger):
        lines = _read_lines(ledger)
        state = ledger_state(lines)
        header = state["header"]
        if state["closed"]:
            raise ExternalError("the ledger is closed; no further spend")
        if state["overrun"]:
            raise ExternalError("a settled pass overran its ceiling; spending stops until reviewed")
        if any(line.get("pass_id") == pass_id for line in lines if line.get("type") == "reserve"):
            raise SkillOptError(f"pass id {pass_id!r} already reserved")
        stages = header.get("stages") or {}
        if stage not in stages:
            raise SkillOptError(f"stage {stage!r} is not in the ledger header")
        ceiling, stage_cap = header["ceiling_usd"], stages[stage]
        cap = None
        if ceiling is not None or stage_cap is not None:
            if projected_usd is None:
                raise SkillOptError(
                    "a price limit is set: pass --projected-usd, or --planned-runs to project "
                    "from the ledger"
                )
            remaining_total = (math.inf if ceiling is None else ceiling) - state["total_usd"]
            stage_used = state["by_stage"].get(stage, 0.0)
            remaining_stage = (math.inf if stage_cap is None else stage_cap) - stage_used
            if projected_usd > remaining_total + 1e-9:
                raise ExternalError(
                    f"projected {projected_usd:.2f} USD exceeds the remaining total "
                    f"{remaining_total:.2f} USD"
                )
            if projected_usd > remaining_stage + 1e-9:
                raise ExternalError(
                    f"projected {projected_usd:.2f} USD exceeds the remaining stage "
                    f"{stage!r} balance {remaining_stage:.2f} USD"
                )
            allowance = float(header.get("inflight_allowance_usd") or 0.0)
            # The host may spend up to `cap`, and an open pass counts at `cap`, so two open
            # passes cannot together authorize more than the balance.
            cap = min(projected_usd, remaining_total - allowance, remaining_stage - allowance)
            if cap <= 0:
                raise ExternalError("no spend left after the in-flight allowance")
        _append(
            ledger,
            {
                "type": "reserve",
                "pass_id": pass_id,
                "stage": stage,
                "skill": skill,
                "kind": kind,
                "projected_usd": projected_usd,
                "cap_usd": cap,
            },
        )
        return cap


def settle_pass(
    ledger: Path,
    *,
    pass_id: str,
    cost_usd: float,
    partial: bool,
    partial_reason: str | None,
    runs: int = 0,
) -> bool:
    """Record the actual cost of a pass. Returns True when it overran a cap it was given."""
    with _locked(ledger):
        lines = _read_lines(ledger)
        reserve = next(
            (x for x in lines if x.get("type") == "reserve" and x.get("pass_id") == pass_id), None
        )
        if reserve is None:
            raise SkillOptError(f"pass id {pass_id!r} has no reservation")
        if any(x.get("type") == "settle" and x.get("pass_id") == pass_id for x in lines):
            raise SkillOptError(f"pass id {pass_id!r} is already settled")
        # Only a line from before caps were stored has no `cap_usd`. A null one is no limit.
        cap = reserve.get("cap_usd", reserve["projected_usd"])
        overrun = cap is not None and cost_usd > float(cap) + 1e-9
        _append(
            ledger,
            {
                "type": "settle",
                "pass_id": pass_id,
                "cost_usd": float(cost_usd),
                "partial": bool(partial),
                "partial_reason": partial_reason,
                "overrun": overrun,
                "runs": int(runs),
            },
        )
        return overrun


def close_ledger(ledger: Path) -> None:
    with _locked(ledger):
        _header(_read_lines(ledger))
        _append(ledger, {"type": "closed"})


def project_cost(ledger: Path, planned_runs: int) -> float:
    """Project a pass from the observed mean cost per run. Refuse with no history."""
    lines = _read_lines(ledger)
    spent = sum(float(x["cost_usd"]) for x in lines if x.get("type") == "settle" and x.get("runs"))
    runs = sum(int(x["runs"]) for x in lines if x.get("type") == "settle")
    if runs <= 0 or spent <= 0:
        raise SkillOptError("no settled passes to project from; pass --projected-usd")
    return spent / runs * planned_runs


def membership_key(skill: str, sel_ids: list[str]) -> str:
    """Budget key: the skill and the sorted selection membership. Corpus edits do not reset it."""
    payload = json.dumps({"skill": skill, "sel": sorted(sel_ids)}, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def charge_consultation(
    ledger: Path,
    *,
    skill: str,
    sel_ids: list[str],
    corpus_sha256: str,
    pass_id: str,
    cap: int,
) -> int:
    """Charge one candidate consultation before it starts. Returns the count used.

    The charge stands if the pass aborts, returns partial, or fails: nothing here
    refunds. A later call with a different `cap` for the same key is refused, so
    the launcher's first cap stays fixed.
    """
    if cap < 1:
        raise SkillOptError("sel_budget cap must be at least 1")
    key = membership_key(skill, sel_ids)
    with _locked(ledger):
        lines = _read_lines(ledger)
        _header(lines)
        prior = [x for x in lines if x.get("type") == "consult" and x.get("sel_key") == key]
        if prior and int(prior[0]["cap"]) != cap:
            raise SkillOptError(
                f"sel_budget cap is pinned at {prior[0]['cap']} for this membership; "
                f"{cap} is refused"
            )
        if len(prior) >= cap:
            raise ExternalError(f"sel_budget exhausted: {len(prior)} of {cap} consultations used")
        _append(
            ledger,
            {
                "type": "consult",
                "skill": skill,
                "sel_key": key,
                "corpus_sha256": corpus_sha256,
                "pass_id": pass_id,
                "cap": cap,
            },
        )
        return len(prior) + 1
