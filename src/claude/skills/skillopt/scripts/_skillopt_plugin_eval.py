"""The one adapter to `claude plugin eval` (host CLI 2.1.332, result schemaVersion 1).

Everything that touches the host schema lives here: the scratch plugin root, the
command line, the result parse, and the spend ledger. Gates and trust checks read
the parsed result and never the host CLI.

Exit codes this module raises through `SkillOptError.exit_code`:

  2  config: bad input, missing path, or an unsafe command line
  3  external: host schema or version mismatch, no result file, a timeout, or a
     spend ceiling that the pass would break
  4  auth: the host reported `partialReason: auth_failed`

The host's own exit codes are never passed through. Host 1 (threshold miss) and
host 2 (cost abort) collide with the repository meanings, so the adapter reads
the result file and maps by content.

Spend ledger (`ledger.jsonl`, one JSON object per line, append only):

  header   {"type":"header","ceiling_usd":N,"stages":{"<stage>":cap},"inflight_allowance_usd":N}
  reserve  {"type":"reserve","pass_id","stage","skill","kind","projected_usd","ts"}
  settle   {"type":"settle","pass_id","cost_usd","partial","partial_reason","overrun","runs","ts"}
  consult  {"type":"consult","skill","sel_key","corpus_sha256","pass_id","cap","ts"}
  closed   {"type":"closed","ts"}

The ceiling and the stage caps are parameters in the header. This module holds no
repository policy. A reservation is charged at its projected cost until its settle
line lands, so a killed pass still counts. The lock covers the check and the append
together, so concurrent passes cannot both pass the same check.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from _skillopt_patching import SkillOptError

SUPPORTED_SCHEMA_VERSION = 1
HOST_EVAL_TIMEOUT_SECONDS = 4 * 60 * 60
SCRATCH_IGNORE = (".git", ".in_use", "evals", "__pycache__")
VALID_KINDS = ("baseline", "trust", "candidate")
JSON_NAME = "result.json"

EXIT_LOGIC = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
EXIT_AUTH = 4


class ExternalError(SkillOptError):
    """An external dependency failed or a spend ceiling would break. Exit 3."""

    exit_code = EXIT_EXTERNAL


class AuthError(SkillOptError):
    """The host reported an authentication failure. Exit 4."""

    exit_code = EXIT_AUTH


class LogicError(SkillOptError):
    """A trust or gate check failed. Exit 1."""

    exit_code = EXIT_LOGIC


# --------------------------------------------------------------------------- #
# Scratch root and command line
# --------------------------------------------------------------------------- #
def build_scratch_root(plugin_root: Path, cases_dir: Path, work: Path) -> Path:
    """Copy the plugin and the cases into `<work>/root`. Refuse a work dir in the plugin."""
    plugin_root, cases_dir, work = plugin_root.resolve(), cases_dir.resolve(), work.resolve()
    if not plugin_root.is_dir():
        raise SkillOptError(f"--plugin-root {plugin_root} is not a directory")
    if not cases_dir.is_dir():
        raise SkillOptError(f"--cases-dir {cases_dir} is not a directory")
    if work == plugin_root or work.is_relative_to(plugin_root):
        raise SkillOptError("the work directory must not sit inside --plugin-root")
    if (
        not (plugin_root / ".claude-plugin" / "plugin.json").is_file()
        and not (plugin_root / "plugin.json").is_file()
    ):
        raise SkillOptError(f"{plugin_root} holds no .claude-plugin/plugin.json or plugin.json")
    root = work / "root"
    if root.exists():
        raise SkillOptError(f"{root} already exists; use a fresh work directory")
    work.mkdir(parents=True, exist_ok=True)
    shutil.copytree(plugin_root, root, ignore=shutil.ignore_patterns(*SCRATCH_IGNORE))
    shutil.copytree(cases_dir, root / "evals")
    return root


def build_command(
    *,
    judge_model: str,
    max_cost_usd: float,
    model: str | None = None,
    runs: int | None = None,
    threshold: float = 0.0,
    concurrency: int = 1,
    tags: tuple[str, ...] = (),
    case_glob: str | None = None,
    ablation: str = "with-without",
    trust_plugin: bool = True,
) -> list[str]:
    """Build the argv of one pass. Always carries `--no-publish`; runs from the scratch root."""
    if not judge_model or not judge_model.strip():
        raise SkillOptError("--judge-model is required: the host default is not a pin")
    if max_cost_usd <= 0:
        raise SkillOptError("--max-cost-usd must be positive")
    if ablation not in ("none", "with-without"):
        raise SkillOptError("ablation must be 'none' or 'with-without'")
    command = [
        "claude", "plugin", "eval", ".",
        "--no-publish",
        "--ablation", ablation,
        "--threshold", repr(float(threshold)),
        "--judge-model", judge_model,
        "--max-cost-usd", f"{max_cost_usd:.4f}",
        "--concurrency", str(int(concurrency)),
        "--json", JSON_NAME,
    ]  # fmt: skip
    if trust_plugin:
        command.append("--trust-plugin")
    if model:
        command += ["--model", model]
    if runs is not None:
        command += ["--runs", str(int(runs))]
    for tag in tags:
        command += ["--tag", tag]
    if case_glob:
        command += ["--case", case_glob]
    assert_no_publish(command)
    return command


def assert_no_publish(command: list[str]) -> None:
    """Refuse any command line that could publish. Publishing is the host default."""
    if "--no-publish" not in command:
        raise SkillOptError("refusing a plugin eval command line without --no-publish")
    if "--publish-report" in command:
        raise SkillOptError("refusing a plugin eval command line with --publish-report")


# --------------------------------------------------------------------------- #
# Result parse
# --------------------------------------------------------------------------- #
def parse_aggregate(result: Any, expected_claude_version: str | None = None) -> dict[str, Any]:
    """Validate the host result shape. A mismatch exits 3 so a host change fails closed."""
    if not isinstance(result, dict):
        raise ExternalError("host result is not a JSON object")
    version = result.get("schemaVersion")
    if version != SUPPORTED_SCHEMA_VERSION:
        raise ExternalError(
            f"host result schemaVersion {version!r} is not {SUPPORTED_SCHEMA_VERSION}; "
            "update the adapter before trusting a pass"
        )
    claude_version = result.get("claudeVersion")
    if not isinstance(claude_version, str) or not claude_version:
        raise ExternalError("host result has no claudeVersion")
    if expected_claude_version and claude_version != expected_claude_version:
        raise ExternalError(
            f"claudeVersion {claude_version} differs from {expected_claude_version}; "
            "results from different host versions are not compared"
        )
    if not isinstance(result.get("cases"), list):
        raise ExternalError("host result has no cases array")
    return result


def iter_runs(result: dict[str, Any]) -> Iterator[dict[str, Any]]:
    for case in result.get("cases") or []:
        for arm in ("with", "without"):
            yield from (case.get("arms") or {}).get(arm) or []


def pass_cost(result: dict[str, Any]) -> dict[str, float]:
    """Per-run `costUsd` plus `judgeCostUsd`, summed, beside the top-level `costUsd`.

    The settled cost is the larger of the two, so a top-level total that excludes
    judge cost, or a run list that omits a run, never lowers the recorded spend.
    """
    per_run = sum(
        float(run.get("costUsd") or 0) + float(run.get("judgeCostUsd") or 0)
        for run in iter_runs(result)
    )
    top = float(result.get("costUsd") or 0)
    return {"per_run_usd": per_run, "top_level_usd": top, "settled_usd": max(per_run, top)}


# --------------------------------------------------------------------------- #
# Ledger
# --------------------------------------------------------------------------- #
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
    ceiling_usd: float,
    stages: dict[str, float],
    inflight_allowance_usd: float = 0.0,
) -> None:
    """Write the header once. A second header is refused: the ceiling is pinned."""
    if ceiling_usd <= 0 or any(cap < 0 for cap in stages.values()):
        raise SkillOptError("ceiling must be positive and stage caps non-negative")
    with _locked(path):
        if any(line.get("type") == "header" for line in _read_lines(path)):
            raise SkillOptError("the ledger already has a header; the ceiling is pinned")
        _append(
            path,
            {
                "type": "header",
                "ceiling_usd": float(ceiling_usd),
                "stages": {k: float(v) for k, v in stages.items()},
                "inflight_allowance_usd": float(inflight_allowance_usd),
            },
        )


def _header(lines: list[dict[str, Any]]) -> dict[str, Any]:
    headers = [line for line in lines if line.get("type") == "header"]
    if not headers:
        raise ExternalError("the ledger has no header; run `ledger-init` first")
    return headers[0]


def ledger_state(lines: list[dict[str, Any]]) -> dict[str, Any]:
    """Committed spend per pass: the settle cost when settled, else the reservation."""
    header = _header(lines)
    reserves = {line["pass_id"]: line for line in lines if line.get("type") == "reserve"}
    settles = {line["pass_id"]: line for line in lines if line.get("type") == "settle"}
    total = 0.0
    by_stage: dict[str, float] = {}
    for pass_id, reserve in reserves.items():
        cost = float(
            settles[pass_id]["cost_usd"] if pass_id in settles else reserve["projected_usd"]
        )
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
    ledger: Path, *, pass_id: str, stage: str, skill: str, kind: str, projected_usd: float
) -> float:
    """Reserve spend before a pass. Returns the `--max-cost-usd` value for the pass.

    Refuses (exit 3) when the projection exceeds the remaining stage or total
    balance, the ledger is closed, a prior pass overran, or the pass id exists.
    """
    if kind not in VALID_KINDS:
        raise SkillOptError(f"kind must be one of {', '.join(VALID_KINDS)}")
    if projected_usd <= 0:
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
        remaining_total = float(header["ceiling_usd"]) - state["total_usd"]
        remaining_stage = float(stages[stage]) - state["by_stage"].get(stage, 0.0)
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
        cap = min(remaining_total, remaining_stage) - allowance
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
                "projected_usd": float(projected_usd),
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
    """Record the actual cost of a pass. Returns True when it overran its cap."""
    with _locked(ledger):
        lines = _read_lines(ledger)
        reserve = next(
            (x for x in lines if x.get("type") == "reserve" and x.get("pass_id") == pass_id), None
        )
        if reserve is None:
            raise SkillOptError(f"pass id {pass_id!r} has no reservation")
        if any(x.get("type") == "settle" and x.get("pass_id") == pass_id for x in lines):
            raise SkillOptError(f"pass id {pass_id!r} is already settled")
        overrun = cost_usd > float(reserve.get("cap_usd", reserve["projected_usd"])) + 1e-9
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


# --------------------------------------------------------------------------- #
# One pass
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class PassOutcome:
    pass_id: str
    result: dict[str, Any]
    result_path: Path
    cost: dict[str, float]
    partial: bool
    partial_reason: str | None
    overrun: bool


def run_pass(
    *,
    root: Path,
    command: list[str],
    ledger: Path,
    pass_id: str,
    expected_claude_version: str | None = None,
    timeout: float = HOST_EVAL_TIMEOUT_SECONDS,
) -> PassOutcome:
    """Run a built command from the scratch root, parse, and settle. Reserve first.

    The caller reserves with `reserve_pass` and builds `command` with the returned
    cap. This function settles on every path after the host starts: no result file
    leaves the reservation standing at the projected cost.
    """
    assert_no_publish(command)
    result_path = root / JSON_NAME
    try:
        subprocess.run(command, cwd=root, check=False, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise ExternalError(f"claude plugin eval exceeded {timeout}s; reservation stands") from exc
    except OSError as exc:
        raise ExternalError(f"claude plugin eval could not start: {exc}") from exc
    if not result_path.is_file():
        raise ExternalError("claude plugin eval wrote no result; reservation stands")
    try:
        raw = json.loads(result_path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ExternalError(f"result.json is not valid JSON: {exc}") from exc
    cost = {"per_run_usd": 0.0, "top_level_usd": 0.0, "settled_usd": 0.0}
    if isinstance(raw, dict) and isinstance(raw.get("cases"), list):
        cost = pass_cost(raw)
    partial = bool(isinstance(raw, dict) and raw.get("partial"))
    reason = raw.get("partialReason") if isinstance(raw, dict) else None
    overrun = settle_pass(
        ledger,
        pass_id=pass_id,
        cost_usd=cost["settled_usd"],
        partial=partial,
        partial_reason=reason,
        runs=sum(1 for _ in iter_runs(raw)) if isinstance(raw, dict) else 0,
    )
    result = parse_aggregate(raw, expected_claude_version)
    if reason == "auth_failed":
        raise AuthError("claude plugin eval reported auth_failed; sign in and rerun")
    return PassOutcome(pass_id, result, result_path, cost, partial, reason, overrun)


def unrun_cases(result: dict[str, Any]) -> list[str]:
    """Cases of a partial pass with no scored run. Report these as NOT RUN."""
    if not result.get("partial"):
        return []
    return [
        str(case.get("name"))
        for case in result.get("cases") or []
        if not (case.get("arms") or {}).get("with")
    ]
