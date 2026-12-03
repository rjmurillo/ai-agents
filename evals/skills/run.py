#!/usr/bin/env python3
"""Run converted skill cases through `claude plugin eval` from a scratch plugin root.

The host reads cases only from below the plugin root, and `src/claude` is a shipped plugin, so
cases must not live there. This wrapper copies the plugin and `evals/skills/` cases into a
throwaway root, runs the host on it, and appends one line to `evals/skills/ledger.jsonl`.

The plugin and case copy is `build_scratch_root` from the skillopt skill. This file adds only the
repo-specific steps: repo-local skills the cases name, and the `--only` prune.

Every pass carries `--no-publish`, `--max-cost-usd`, and `--judge-model`. Publishing to claude.ai
is the host default, so this wrapper refuses to build a command line without the flag.

    python3 evals/skills/run.py --out ~/src/scratch/plugin-eval/p1 --max-cost-usd 1.00 \
        --judge-model haiku --stage 0 --kind trust -- --case 'autoplan.R*' --runs 1

Host flags such as `--case` and `--runs` go after `--`; the wrapper forwards only what follows it.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

REPO = Path(__file__).resolve().parents[2]
CASES = Path(__file__).resolve().parent
LEDGER = CASES / "ledger.jsonl"
PLUGIN = REPO / "src" / "claude"
EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
PASS_TIMEOUT_SECONDS = 2 * 60 * 60


def _skillopt() -> Any:
    """Import the skillopt plugin-eval adapter, which ships beside its skill, not as a package."""
    scripts = str(PLUGIN / "skills" / "skillopt" / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import _skillopt_plugin_eval

    return _skillopt_plugin_eval


def build_root(
    repo: Path, work: Path, cases: Path | None = None, only: list[str] | None = None
) -> Path:
    """Copy the plugin, the repo-local skills the cases name, and the cases into *work*/root."""
    cases = cases or repo / "evals" / "skills"
    plugin = repo / "src" / "claude"
    if work.resolve().is_relative_to(repo.resolve()) and ".project-toolkit/scratch" not in str(
        work
    ):
        raise ValueError("--out must be outside the repository (or under .project-toolkit/scratch)")
    with tempfile.TemporaryDirectory() as staging:
        staged = Path(staging) / "cases"
        shutil.copytree(
            cases, staged, ignore=shutil.ignore_patterns("*.jsonl", "*.py", "*.json", "__pycache__")
        )
        root: Path = _skillopt().build_scratch_root(plugin, staged, work)
    for case_skill in sorted(p for p in cases.iterdir() if p.is_dir()):
        if (plugin / "skills" / case_skill.name).is_dir():
            continue
        local = repo / ".claude" / "skills" / case_skill.name
        if local.is_dir() and not local.is_symlink():
            shutil.copytree(
                local,
                root / "skills" / case_skill.name,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
    if only:
        keep = {Path(o) for o in only}
        for prompt in sorted((root / "evals").rglob("prompt.md")):
            case_dir = prompt.parent
            if case_dir.relative_to(root / "evals") not in keep:
                shutil.rmtree(case_dir)
        missing = [o for o in only if not (root / "evals" / o / "prompt.md").is_file()]
        if missing:
            raise ValueError(f"--only names no case: {missing}")
    return root


def build_command(
    root: Path, out: Path, *, max_cost: float, judge_model: str, extra: list[str]
) -> list[str]:
    """The host command line. Refuses a missing ceiling or judge model, always adds --no-publish."""
    if max_cost <= 0:
        raise ValueError("--max-cost-usd must be above 0")
    if not judge_model:
        raise ValueError("--judge-model is required")
    if any(arg.startswith("--publish") for arg in extra):
        raise ValueError("a host argument that starts with --publish is not allowed")
    return [
        "claude",
        "plugin",
        "eval",
        str(root),
        "--trust-plugin",
        "--no-publish",
        "--max-cost-usd",
        f"{max_cost:.2f}",
        "--judge-model",
        judge_model,
        "--output-dir",
        str(out),
        "--json",
        str(out / "result.json"),
        *extra,
    ]


def sum_costs(result: dict[str, Any]) -> tuple[float, float]:
    """(sum of per-run costUsd + judgeCostUsd, reported top-level costUsd)."""
    total = 0.0
    for case in result.get("cases", []):
        for runs in case.get("arms", {}).values():
            for run in runs:
                total += float(run.get("costUsd") or 0) + float(run.get("judgeCostUsd") or 0)
    return round(total, 6), float(result.get("costUsd") or 0)


def read_result(path: Path) -> dict[str, Any] | None:
    """The host result object, or None after a printed reason. The agent aggregate uses it too.

    A file that cannot be read or decoded, is not JSON, or has the wrong shape is None, so the
    caller logs the ceiling cost. `sum_costs` and the `suite` read check the fields `run_pass` uses.
    """
    try:
        result: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        sum_costs(result)
    except (OSError, ValueError, AttributeError, TypeError) as exc:
        print(f"FAILED: cannot use {path}: {exc}", file=sys.stderr)
        return None
    if not isinstance(result.get("suite"), dict | None):
        print(f"FAILED: cannot use {path}: suite is not an object", file=sys.stderr)
        return None
    return result


def cumulative(ledger: Path) -> float:
    if not ledger.exists():
        return 0.0
    last = 0.0
    for line in ledger.read_text(encoding="utf-8").splitlines():
        if line.strip():
            last = float(json.loads(line).get("cumulative_usd", last))
    return last


def append_ledger(ledger: Path, entry: dict[str, Any]) -> dict[str, Any]:
    entry = {**entry, "cumulative_usd": round(cumulative(ledger) + float(entry["cost_usd"]), 6)}
    with ledger.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry


def _text(data: str | bytes | None) -> str:
    """Decode the output a `TimeoutExpired` holds; on POSIX it is bytes or None.

    Returns:
        The text, or an empty string.
    """
    if isinstance(data, bytes):
        return data.decode("utf-8", errors="replace")
    return data or ""


def _run_host(
    cmd: list[str], out: Path, label: str
) -> tuple[subprocess.CompletedProcess[str], str | None]:
    """Run the host once, with `PASS_TIMEOUT_SECONDS` as the limit.

    Returns:
        The host process and the timeout reason, or None. After a timeout the process holds the
        partial output and exit code 3, and a result file in *out* is set aside, never read.
    """
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=PASS_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        # A killed host leaves no result to trust. Keep its output, set any result file aside, and
        # never read it: the ledger line gets the ceiling, and the caller gets the reason.
        timed_out = f"host timeout after {exc.timeout:g} s"
        if (out / "result.json").exists():
            try:
                (out / "result.json").replace(out / "result.timeout.json")
            except OSError as err:
                timed_out += "; result.json not set aside"
                print(f"FAILED: cannot set aside {out / 'result.json'}: {err}", file=sys.stderr)
        print(f"FAILED: {label}: {timed_out}; partial output in {out}", file=sys.stderr)
        stdout, stderr = _text(exc.stdout), _text(exc.stderr)
        return subprocess.CompletedProcess(cmd, EXIT_EXTERNAL, stdout, stderr), timed_out
    return proc, None


def _keep_output(out: Path, proc: subprocess.CompletedProcess[str]) -> None:
    """Write the host stdout and stderr to *out*; report a failed write on stderr.

    A failed write must not stop the ledger line that follows, which is the record of the spend.
    """
    for name, text in (("stdout.txt", proc.stdout), ("stderr.txt", proc.stderr)):
        try:
            (out / name).write_text(text, encoding="utf-8")
        except OSError as err:
            print(f"FAILED: cannot write {out / name}: {err}", file=sys.stderr)


def main(argv: list[str] | None = None, *, build: Callable[..., Path] = build_root) -> int:
    """Run one pass with `run_pass`.

    Returns:
        Process exit code: 0 ok, 2 config error, 3 host failure.
    """
    return run_pass(argv, build=build)[0]


def run_pass(
    argv: list[str] | None = None,
    *,
    build: Callable[..., Path] = build_root,
    ledger: Path | None = None,
) -> tuple[int, str | None]:
    """Run one pass. *build* makes the scratch root; the cost line goes to *ledger*.

    *ledger* defaults to `LEDGER`, read at call time. The agent wrapper passes its own path.

    Returns:
        The exit code (0 ok, 2 config error, 3 host failure or an unusable result file) and the
        timeout reason, or None. A caller that reads the result file must skip it when the
        reason is set. An unusable result file logs the ceiling cost, as a missing one does.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True, help="scratch directory, outside git")
    parser.add_argument("--max-cost-usd", type=float, required=True)
    parser.add_argument("--judge-model", required=True)
    parser.add_argument("--stage", type=int, required=True)
    parser.add_argument("--kind", choices=["baseline", "trust", "candidate"], required=True)
    parser.add_argument("--note", default="", help="free text for the ledger line")
    parser.add_argument("--skill", default="*", help="ledger label")
    parser.add_argument(
        "--only",
        action="append",
        default=None,
        help="keep only this case dir (skill/id); repeatable",
    )
    parser.add_argument("--dry-run", action="store_true", help="build the root, print the command")
    parser.add_argument("host_args", nargs="*", help="extra host flags after --")
    args = parser.parse_args(argv)
    out = args.out.expanduser().resolve()
    try:
        root = build(REPO, out, only=args.only)
        out.mkdir(parents=True, exist_ok=True)
        cmd = build_command(
            root,
            out,
            max_cost=args.max_cost_usd,
            judge_model=args.judge_model,
            extra=args.host_args,
        )
    except (ValueError, OSError) as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return EXIT_CONFIG, None
    print(" ".join(cmd))
    if args.dry_run:
        return EXIT_OK, None
    started = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    proc, timed_out = _run_host(cmd, out, args.skill)
    _keep_output(out, proc)
    result: dict[str, Any] | None = {}
    if (out / "result.json").exists() and not timed_out:
        result = read_result(out / "result.json")
    usable = result is not None
    result = result or {}
    per_run, top = sum_costs(result)
    # No result JSON means the spend is unknown. Log the ceiling so the total never undercounts.
    cost = per_run if result else args.max_cost_usd
    entry = append_ledger(
        ledger or LEDGER,
        {
            "pass_id": out.name,
            "utc": started,
            "stage": args.stage,
            "skill": args.skill,
            "kind": args.kind,
            "command": " ".join(cmd[:3] + cmd[4:])
            .replace(str(REPO) + "/", "")
            .replace(str(out), "<out>"),
            "runs": sum(
                len(r) for c in result.get("cases", []) for r in c.get("arms", {}).values()
            ),
            "ablation": (result.get("suite") or {}).get("ablation"),
            "cost_usd": cost,
            "reported_cost_usd": top,
            "partial": bool(result.get("partial", not result)),
            "partial_reason": result.get("partialReason")
            or timed_out
            or (None if usable else "unusable result file"),
            "exit_code": None if timed_out else proc.returncode,
            "served_model": None,
            "note": args.note,
        },
    )
    status = "timeout" if timed_out else proc.returncode
    print(f"exit={status} cost={cost} reported={top} cumulative={entry['cumulative_usd']}")
    return (EXIT_OK if proc.returncode == 0 and usable else EXIT_EXTERNAL), timed_out


if __name__ == "__main__":
    sys.exit(main())
