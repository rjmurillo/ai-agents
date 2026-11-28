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

import json
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from _skillopt_ledger import (  # noqa: F401  (re-export)
    VALID_KINDS,
    _append,
    _header,
    _locked,
    _read_lines,
    charge_consultation,
    close_ledger,
    init_ledger,
    ledger_state,
    membership_key,
    project_cost,
    reserve_pass,
    settle_pass,
)
from _skillopt_patching import SkillOptError
from _skillopt_plugin_errors import (  # noqa: F401  (re-export)
    EXIT_AUTH,
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    AuthError,
    ExternalError,
    LogicError,
)

SUPPORTED_SCHEMA_VERSION = 1
HOST_EVAL_TIMEOUT_SECONDS = 4 * 60 * 60
SCRATCH_IGNORE = (".git", ".in_use", "evals", "__pycache__")
JSON_NAME = "result.json"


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
