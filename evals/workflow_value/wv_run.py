# taste-lint: ignore file-size, one run slot, from sandbox to recorded attempt.
"""Run eval slots: one arm on one task, in a fresh sandbox, and record it.

A slot is (harness, arm, fixture, track, rep). Each attempt of a slot gets its
own folder under `--out` with the raw event stream, stderr, the sandbox, and
`record.json`. Nothing here grades with a model: `wv_pipeline.py` runs the
judge and builds the scored rows.

Void causes and the attempt budget live in `wv_attempts.py`. A timeout is
scored as not accepted. An attempt that raised before or during the run writes
a record with the void text `setup failed: ...`.

Usage:

    uv run --frozen python -m evals.workflow_value.wv_run run \
        --protocol evals/workflow_value/protocol.json --out <dir> \
        [--harness claude codex] [--arms base toolkit] [--fixtures duration] \
        [--tracks plan-feature] [--reps 1] [--workers 3] [--dry-run]

Every real start (not `--dry-run`) runs the isolation probe once for each harness of the plan
after the start checks and before the first attempt (ADR-132 rule 4, `wv_isolation_probe.py`). It
spends no token. It writes `<out>/isolation-probe.json`, and a failed probe stops the start.

Exit codes: 0 every slot is scored, 1 a slot is still void, 2 a config, start, or isolation
probe check failed or the filters select no slot, 3 the breaker stopped a harness, 130
interrupted.

An interrupt cancels the slots that did not start and returns 130. The slots in flight
keep running to their end, and each may use its remaining attempts. The process exits
when they end. This is on purpose: a cut-off attempt spends tokens that no record holds.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import (
    wv_arms,
    wv_attempts,
    wv_budget,
    wv_capture,
    wv_checks,
    wv_fixture,
    wv_freeze,
    wv_judge,
    wv_observe,
)
from .forge.atomic import atomic_write
from .wv_isolation_probe import check_start as check_isolation
from .wv_run_exec import LAUNCH_PENDING, CompletedRunError, arm_asserts, execute, isolation_hit
from .wv_run_ident import identity, make_sandbox, opaque_name
from .wv_run_launch import jailed_launch
from .wv_run_plan import RunConfig, Slot, plan_slots
from .wv_run_start import dry_run, plan_errors, print_errors, selector_errors, start
from .wv_types import HarnessError

if TYPE_CHECKING:
    from .wv_types import Doc

HERE = wv_observe.HERE
REPO = wv_observe.REPO
BREAKER = 3
INTERRUPTED = 130
load_json = wv_observe.load_json
# The helpers of the split modules stay reachable here, where callers and tests look them up.
__all__ = [
    "RunConfig",
    "Slot",
    "arm_asserts",
    "execute",
    "isolation_hit",
    "opaque_name",
    "plan_slots",
]


def read_facts(slot: Slot, folder: Path) -> wv_capture.RunFacts:
    stream = (folder / "stream.jsonl").read_text(encoding="utf-8", errors="replace")
    if slot.harness == "claude":
        return wv_capture.parse_claude(stream)
    return wv_capture.parse_codex(stream)


class _Ran(NamedTuple):
    """One finished model process: its folder, launch, sandbox, and timing fields."""

    folder: Path
    launch: wv_arms.Launch
    sandbox: wv_fixture.Sandbox
    timing: Doc
    capture_error: CompletedRunError | None = None


def _start_run(slot: Slot, config: RunConfig, assets: wv_arms.Assets, folder: Path) -> _Ran:
    """Build the sandbox and the jailed launch, then run the model process.

    Returns:
        The folder, the launch, the sandbox, and the timing fields of the record.
    """
    cfg = config.cfg
    fixture = wv_fixture.load(slot.fixture)
    track = config.tasks["tracks"][slot.track]
    harness = cfg["harnesses"][slot.harness]
    sandbox = make_sandbox(folder, folder.parent, fixture, track["variant"])
    launch = jailed_launch(slot, harness, wv_judge.task_prompt(track, fixture), sandbox, assets)
    started = wv_attempts.utc_now()
    capture_error = None
    try:
        code, timed_out, seconds = execute(launch, sandbox.work, float(cfg["timeout_s"]), folder)
    except CompletedRunError as exc:
        code, timed_out, seconds = exc.execution
        capture_error = exc
    timing = {
        "started_utc": started,
        "elapsed_s": seconds,
        "timed_out": timed_out,
        "exit_code": code,
        "sandbox": sandbox.root.name,
    }
    return _Ran(folder, launch, sandbox, timing, capture_error)


def _read_run(
    slot: Slot, config: RunConfig, assets: wv_arms.Assets, ran: _Ran, record: Doc
) -> None:
    """Retain capture facts before observation, then add the completed check results."""
    record.update(ran.timing)
    harness = config.cfg["harnesses"][slot.harness]
    track = config.tasks["tracks"][slot.track]
    facts = read_facts(slot, ran.folder)
    expect = harness.get("expect") or {}
    try:
        asserts = arm_asserts(slot, facts, ran.sandbox.root, expect, ran.launch.plugin_root)
    finally:
        record.update({"facts": facts.to_json(), "observation": {}, "checks": {}})
    asserts.update(wv_attempts.version_assert(facts.cli_version, str(harness["cli"])))
    obs, fault = wv_observe.observe_jailed(ran.sandbox, slot.fixture, slot.track, assets)
    planted = wv_observe.planted_links(ran.sandbox.root, track["deliverable"])
    record.update(
        {
            "asserts": asserts,
            "ended_utc": wv_attempts.utc_now(),
            "void": wv_attempts.void_reason(facts, str(harness["model"]), asserts, fault),
            "isolation_hit": isolation_hit(config.cfg["isolation_regex"], facts, planted),
            "isolation_notes": [f"planted path under the sandbox: {name}" for name in planted],
            "observation": obs.to_json(),
            "checks": wv_checks.run_checks(track["checks"], obs, wv_fixture.load(slot.fixture)),
        }
    )


def run_attempt(
    slot: Slot, attempt: int, config: RunConfig, assets: wv_arms.Assets, out: Path
) -> Doc:
    """Run one attempt of a slot and write its `record.json` atomically.

    A failure before the model process ends writes a record with a `setup failed` void
    text. A failure after it writes a record with an `observer fault` void text and keeps the
    timing and any facts already read.

    Returns:
        The record.
    """
    record = identity(slot, attempt, config)
    folder = out / str(record["run_id"])
    folder.mkdir(parents=True)
    ran: _Ran | None = None
    try:
        ran = _start_run(slot, config, assets, folder)
        _read_run(slot, config, assets, ran, record)
        if ran.capture_error is not None:
            raise ran.capture_error
        atomic_write(folder / "record.json", json.dumps(record, indent=1))
    except wv_attempts.CAUGHT as exc:
        cause = wv_attempts.RAISED_AFTER_RUN if ran else wv_budget.SETUP_FAILED
        return _record_failure(folder, record, exc, cause, ran.timing if ran else None)
    return record


def _record_failure(folder: Path, base: Doc, exc: Exception, cause: str, timing: Doc | None) -> Doc:
    """Write the failure record of an attempt, and return it.

    The write can fail too (a full disk). Then the model may have run, so the attempt is a
    post-run fault (`RAISED_AFTER_RUN`) that no infra budget charges, and not the setup failure
    of the default cause. It keeps the timing of the run and lives in memory only, because the
    write failed. `run_slot` counts it, and `next_attempt` never reuses its folder.

    Returns:
        The record.
    """
    try:
        return wv_attempts.failure(folder, base, exc, cause, timing)
    except wv_attempts.CAUGHT as write_exc:
        fault = wv_attempts.failure_record(base, write_exc, wv_attempts.RAISED_AFTER_RUN, timing)
        return {**fault, "record_write_failed": True}


def attempts_of(slot: Slot, out: Path) -> list[Doc]:
    """List the recorded attempts of a slot.

    Returns:
        The records that exist, oldest first.

    Raises:
        HarnessError: A model launch may have spent tokens and has no finalized record.
    """
    found = []
    for folder in sorted(out.glob(f"{slot.name()}-a*")):
        path = folder / "record.json"
        if path.is_file():
            found.append(load_json(path))
        elif (folder / LAUNCH_PENDING).exists():
            msg = f"{folder.name}: launch has no record.json; recover the attempt before resuming"
            raise HarnessError(msg)
    return sorted(found, key=lambda r: int(r["attempt"]))


def _report(record: Doc) -> None:
    state = record["void"] or ("timeout" if record.get("timed_out") else "ok")
    tokens = (record.get("facts") or {}).get("tokens")
    print(f"  {record['run_id']}: {state} {record.get('elapsed_s')}s tokens={tokens}", flush=True)


def run_slot(slot: Slot, config: RunConfig, assets: wv_arms.Assets, out: Path) -> Doc | None:
    """Run a slot until its budget ends: see `wv_budget.slot_finished`.

    Hold the lock through the retry loop so another invocation reads the final budget before
    it schedules another attempt. Keep the lock file so waiters always share one inode.

    Returns:
        The last record, or None when no attempt ran.
    """
    with (out / f".{slot.name()}.lock").open("a", encoding="utf-8") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        return _run_slot(slot, config, assets, out)


def _run_slot(slot: Slot, config: RunConfig, assets: wv_arms.Assets, out: Path) -> Doc | None:
    done = attempts_of(slot, out)
    breaker = config.breaker
    while not wv_budget.slot_finished(done, config.cfg):
        if breaker is not None and breaker.tripped(slot.harness):
            break
        attempt = wv_attempts.next_attempt(slot.name(), out)
        try:
            record = run_attempt(slot, attempt, config, assets, out)
        except wv_attempts.CAUGHT as exc:
            base = identity(slot, attempt, config)
            folder = out / str(base["run_id"])
            folder.mkdir(parents=True)
            record = _record_failure(folder, base, exc, wv_budget.SETUP_FAILED, None)
        _report(record)
        done.append(record)
        if breaker is not None:
            breaker.note(slot.harness, record["void"])
        if record.get("record_write_failed"):
            msg = f"{record['run_id']}: could not finalize record.json: {record['void']}"
            raise HarnessError(msg)
    return done[-1] if done else None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    run.add_argument("--protocol", type=Path, default=HERE / "protocol.json")
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "workflow-value")
    run.add_argument("--harness", nargs="*")
    run.add_argument("--arms", nargs="*")
    run.add_argument("--fixtures", nargs="*")
    run.add_argument("--tracks", nargs="*")
    run.add_argument("--reps", type=int)
    run.add_argument("--workers", type=int, default=3, help="concurrent runs per harness")
    run.add_argument("--dry-run", action="store_true", help="print the plan and stop")
    return parser


def _drive(
    slots: list[Slot], config: RunConfig, assets: wv_arms.Assets, args: argparse.Namespace
) -> int:
    """Run every slot on one pool per harness.

    On `KeyboardInterrupt` the pools cancel the slots that did not start, and this returns 130.
    The slots in flight run to their end, and each may use its remaining attempts.

    Returns:
        The exit code of `main`.
    """
    pools = {h: ThreadPoolExecutor(max_workers=args.workers) for h in {s.harness for s in slots}}
    futures = [pools[s.harness].submit(run_slot, s, config, assets, args.out) for s in slots]
    try:
        results: list[Doc | None] = [future.result() for future in futures]
    except KeyboardInterrupt:
        for pool in pools.values():
            pool.shutdown(wait=False, cancel_futures=True)
        done = sum(1 for f in futures if f.done() and not f.cancelled())
        print(f"interrupted: {done} of {len(slots)} slots done", file=sys.stderr)
        return INTERRUPTED
    except HarnessError as exc:
        for pool in pools.values():
            pool.shutdown(cancel_futures=True)
        print_errors([str(exc)])
        return 2
    for pool in pools.values():
        pool.shutdown()
    still_void = [
        slot.name()
        for slot, record in zip(slots, results, strict=True)
        if record is None or record.get("void")
    ]
    print(f"{len(slots)} slots, {len(still_void)} still void")
    stopped = config.breaker.lines() if config.breaker else []
    for line in stopped:
        print(line, file=sys.stderr)
    if stopped:
        return BREAKER
    return 1 if still_void else 0


def _prepare(
    args: argparse.Namespace, cfg: Doc, slots: list[Slot], tasks: Doc
) -> wv_arms.Assets | None:
    """Check the plan, start the assets, and check their binds. Print each problem found.

    Returns:
        The assets, or None when the plan, the filters, the start, or the binds failed.
    """
    plan_problems = plan_errors(args, slots, tasks)
    if plan_problems:
        print_errors(plan_problems)
        return None
    if not slots:
        print("error: the filters select no slot", file=sys.stderr)
        return None
    assets = start(args, cfg, slots, tasks)
    if assets is None:
        return None
    bind_errors = wv_attempts.bind_errors(assets, [slot.arm for slot in slots])
    if bind_errors:
        print_errors(bind_errors)
        return None
    return assets


def main(argv: list[str] | None = None) -> int:
    """Run the plan.

    Returns:
        0 every slot scored, 1 a slot still void, 2 a config, start, or isolation probe check
        failed or the filters select no slot, 3 the breaker stopped a harness, 130 interrupted.
    """
    args = _parser().parse_args(argv)
    args.protocol, args.out, args.cache = (
        p.resolve() for p in (args.protocol, args.out, args.cache)
    )
    cfg, args.protocol_sha256 = wv_freeze.read_protocol(args.protocol)
    tasks = load_json(HERE / "tasks.json")
    unknown = selector_errors(args, cfg)
    if unknown:
        print_errors(unknown)
        return 2
    slots = plan_slots(args, cfg, tasks)
    if args.dry_run:
        return dry_run(args, slots, tasks)
    assets = _prepare(args, cfg, slots, tasks)
    if assets is None:
        return 2
    probe_errors = check_isolation(args.out, assets, slots, args.protocol_sha256)
    if probe_errors:
        print_errors(probe_errors)
        return 2
    breaker = wv_attempts.Breaker(int(cfg["breaker_voids"]))
    config = RunConfig(cfg, tasks, args.protocol_sha256, breaker)
    return _drive(slots, config, assets, args)


if __name__ == "__main__":
    sys.exit(main())
