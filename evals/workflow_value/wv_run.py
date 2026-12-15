"""Run eval slots: one arm on one task, in a fresh sandbox, and record it.

A slot is (harness, arm, fixture, track, rep). Each attempt of a slot gets its
own folder under `--out` with the raw event stream, stderr, the sandbox, and
`record.json`. Nothing here grades with a model: `wv_pipeline.py` runs the
judge and builds the scored rows.

Void causes and the attempt budget live in `wv_attempts.py`. A timeout is
scored as not accepted. An attempt that raised before or during the run writes
a record with the void text `setup failed: ...`.

Usage:

    uv run --frozen python evals/workflow_value/wv_run.py run \
        --protocol evals/workflow_value/protocol.json --out <dir> \
        [--harness claude codex] [--arms base toolkit] [--fixtures duration] \
        [--tracks plan-feature] [--reps 1] [--workers 3] [--dry-run]

Exit codes: 0 every slot is scored, 1 a slot is still void, 2 a config or start
check failed, 3 the breaker stopped a harness, 130 interrupted.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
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
from .forge import proc
from .forge.gh_stub_store import atomic_write

if TYPE_CHECKING:
    from .wv_types import Doc

HERE = wv_observe.HERE
REPO = wv_observe.REPO
BREAKER = 3
INTERRUPTED = 130
load_json = wv_observe.load_json


class Slot(NamedTuple):
    """One cell of the run plan."""

    harness: str
    arm: str
    fixture: str
    track: str
    rep: int

    def name(self) -> str:
        """Return the slot name, which is also the prefix of its run folders.

        Returns:
            Harness, arm, fixture, track, and rep joined with hyphens.
        """
        return f"{self.harness}-{self.arm}-{self.fixture}-{self.track}-r{self.rep}"


class RunConfig(NamedTuple):
    """The protocol and the task table that every run of a plan reads."""

    cfg: Doc
    tasks: Doc
    protocol_sha256: str = ""
    breaker: wv_attempts.Breaker | None = None


def execute(
    launch: wv_arms.Launch, cwd: Path, timeout: float, folder: Path
) -> tuple[int | None, bool, float]:
    """Run one launch and save its stream and stderr in `folder`.

    Returns:
        The exit code (None on timeout), whether it timed out, and the wall seconds.
    """
    started = time.monotonic()
    done = proc.run(launch.argv, cwd, launch.env, limit=int(timeout), stdin_text=launch.stdin or "")
    seconds = round(time.monotonic() - started, 1)
    (folder / "stream.jsonl").write_text(done.stdout, encoding="utf-8")
    (folder / "stderr.txt").write_text(done.stderr, encoding="utf-8")
    # The limit stopped the run only when its exit code and the clock both say so.
    timed_out = proc.timed_out(done) and seconds >= int(timeout)
    return (None if timed_out else done.returncode), timed_out, seconds


def arm_asserts(
    slot: Slot,
    facts: wv_capture.RunFacts,
    root: Path,
    expect: Doc,
    plugin_root: str | None,
) -> dict[str, bool]:
    """Check that the arm loaded as registered. Each value must be True.

    For Codex this also reads the rollout files of the run into `facts`: the
    skill listing, and the token use of every thread (subagents included).

    Returns:
        The name of each assert mapped to whether it holds.
    """
    arm_expect = expect.get(slot.arm) or {}
    want = int(arm_expect.get("toolkit_skills") or 0)
    if slot.harness == "claude":
        return {
            "memory_inside_sandbox": all(
                wv_capture.inside(p, str(root)) for p in facts.memory_paths
            ),
            "toolkit_skills_listed": facts.listed_toolkit_skills == want,
        }
    rollouts = wv_arms.rollout_files(root)
    facts.unsafe_rollouts = rollouts.unsafe
    texts = [path.read_text(encoding="utf-8", errors="replace") for path in rollouts.files]
    listing = wv_capture.read_codex_listing(texts[0] if texts else "", plugin_root)
    threads = wv_capture.read_codex_threads(texts)
    facts.threads = max(1, threads["threads"])
    facts.child_skill_reads = threads["child_skill_reads"]
    facts.touched.extend(threads["child_calls"])
    if threads["parts"] is not None:
        facts.token_parts = threads["parts"]
        facts.tokens = sum(threads["parts"].values())
    facts.skill_roots = listing["roots"]
    facts.listed_toolkit_skills, facts.listed_other_skills = listing["toolkit"], listing["other"]
    if rollouts.unsafe:
        # The run planted a rollout name that is a link or a pipe. That is output of the
        # run, so the attempt is scored (as an isolation hit), not void.
        return {"roots_inside_sandbox": True, "toolkit_skills_listed": True}
    return {
        "roots_inside_sandbox": bool(texts)
        and all(wv_capture.inside(r, str(root)) for r in listing["roots"]),
        "toolkit_skills_listed": listing["toolkit"] == want,
    }


def isolation_hit(pattern: str, facts: wv_capture.RunFacts) -> bool:
    """True when the run reached outside its task. Such a run is not accepted.

    A command or a file tool target that matches `pattern` is a hit: the harness
    source, the stand-in forge, or the state that the observer reads. A rollout
    name that is not safe to read (`facts.unsafe_rollouts`, set by `arm_asserts`)
    is a hit too.

    Returns:
        Whether the run is an isolation hit.
    """
    regex = re.compile(pattern)
    matched = any(regex.search(text) for text in (*facts.commands, *facts.touched))
    return matched or facts.unsafe_rollouts > 0


def _jailed_launch(
    slot: Slot, harness: Doc, prompt: str, sandbox: wv_fixture.Sandbox, assets: wv_arms.Assets
) -> wv_arms.Launch:
    ssh = wv_fixture.ssh_command(sandbox.root)
    spec = wv_arms.RunSpec(slot.arm, harness["model"], harness["effort"], prompt, ssh)
    launch = wv_arms.launch(slot.harness, spec, sandbox.root, assets)
    return wv_arms.jail(launch, sandbox.root, wv_arms.jail_binds(assets, slot.arm))


def _read_facts(slot: Slot, folder: Path) -> wv_capture.RunFacts:
    stream = (folder / "stream.jsonl").read_text(encoding="utf-8", errors="replace")
    if slot.harness == "claude":
        return wv_capture.parse_claude(stream)
    return wv_capture.parse_codex(stream)


def opaque_name(run_id: str) -> str:
    """Return the sandbox folder name of a run: 16 hex digits of the hash of its id.

    Returns:
        A name that does not show the arm.
    """
    return hashlib.sha256(run_id.encode()).hexdigest()[:16]


def _identity(slot: Slot, attempt: int, config: RunConfig) -> Doc:
    harness = config.cfg["harnesses"][slot.harness]
    return {
        "run_id": f"{slot.name()}-a{attempt}",
        "harness": slot.harness,
        "arm": slot.arm,
        "fixture": slot.fixture,
        "track": slot.track,
        "rep": slot.rep,
        "attempt": attempt,
        "started_utc": wv_attempts.utc_now(),
        "requested_model": harness["model"],
        "effort": harness["effort"],
        "protocol_sha256": config.protocol_sha256,
    }


def _make_sandbox(folder: Path, out: Path, fixture: Doc, variant: str) -> wv_fixture.Sandbox:
    name = opaque_name(folder.name)
    real = out / "sandboxes" / name
    real.parent.mkdir(parents=True, exist_ok=True)
    sandbox = wv_fixture.materialize(fixture, variant, real)
    (folder / "sandbox").symlink_to(Path("..") / "sandboxes" / name)
    return sandbox


class _Ran(NamedTuple):
    """One finished model process: its folder, launch, sandbox, and timing fields."""

    folder: Path
    launch: wv_arms.Launch
    sandbox: wv_fixture.Sandbox
    timing: Doc


def _start_run(slot: Slot, config: RunConfig, assets: wv_arms.Assets, folder: Path) -> _Ran:
    """Build the sandbox and the jailed launch, then run the model process.

    Returns:
        The folder, the launch, the sandbox, and the timing fields of the record.
    """
    cfg = config.cfg
    fixture = wv_fixture.load(slot.fixture)
    track = config.tasks["tracks"][slot.track]
    harness = cfg["harnesses"][slot.harness]
    sandbox = _make_sandbox(folder, folder.parent, fixture, track["variant"])
    wv_arms.write_gh_launcher(sandbox.root, assets.python)
    launch = _jailed_launch(slot, harness, wv_judge.task_prompt(track, fixture), sandbox, assets)
    started = wv_attempts.utc_now()
    code, timed_out, seconds = execute(launch, sandbox.work, float(cfg["timeout_s"]), folder)
    timing = {
        "started_utc": started,
        "elapsed_s": seconds,
        "timed_out": timed_out,
        "exit_code": code,
        "sandbox": sandbox.root.name,
    }
    return _Ran(folder, launch, sandbox, timing)


def _read_run(slot: Slot, config: RunConfig, assets: wv_arms.Assets, ran: _Ran) -> Doc:
    """Read the stream, check the arm, observe the sandbox, and run the checks.

    Returns:
        The fields of the record that come after the run.
    """
    harness = config.cfg["harnesses"][slot.harness]
    track = config.tasks["tracks"][slot.track]
    facts = _read_facts(slot, ran.folder)
    expect = harness.get("expect") or {}
    asserts = arm_asserts(slot, facts, ran.sandbox.root, expect, ran.launch.plugin_root)
    asserts.update(wv_attempts.version_assert(facts.cli_version, str(harness["cli"])))
    obs, fault = wv_observe.observe_jailed(ran.sandbox, slot.fixture, slot.track, assets)
    return {
        "asserts": asserts,
        "ended_utc": wv_attempts.utc_now(),
        "void": wv_attempts.void_reason(facts, str(harness["model"]), asserts, fault),
        "isolation_hit": isolation_hit(config.cfg["isolation_regex"], facts),
        "facts": facts.to_json(),
        "observation": obs.to_json(),
        "checks": wv_checks.run_checks(track["checks"], obs, wv_fixture.load(slot.fixture)),
    }


def run_attempt(
    slot: Slot, attempt: int, config: RunConfig, assets: wv_arms.Assets, out: Path
) -> Doc:
    """Run one attempt of a slot and write its `record.json` atomically.

    A failure before the model process ends writes a record with a `setup failed` void
    text. A failure after it writes a record with an `observer fault` void text. Both have
    no facts.

    Returns:
        The record.
    """
    base = _identity(slot, attempt, config)
    folder = out / str(base["run_id"])
    cause = wv_budget.SETUP_FAILED
    try:
        folder.mkdir(parents=True)
        ran = _start_run(slot, config, assets, folder)
        cause = wv_attempts.RAISED_AFTER_RUN
        record = {**base, **ran.timing, **_read_run(slot, config, assets, ran)}
    except wv_attempts.CAUGHT as exc:
        return wv_attempts.failure(folder, base, exc, cause)
    atomic_write(folder / "record.json", json.dumps(record, indent=1))
    return record


def attempts_of(slot: Slot, out: Path) -> list[Doc]:
    """List the recorded attempts of a slot.

    Returns:
        The records that exist, oldest first.
    """
    found = [load_json(path) for path in sorted(out.glob(f"{slot.name()}-a*/record.json"))]
    return sorted(found, key=lambda r: int(r["attempt"]))


def _report(record: Doc) -> None:
    state = record["void"] or ("timeout" if record.get("timed_out") else "ok")
    tokens = (record.get("facts") or {}).get("tokens")
    print(f"  {record['run_id']}: {state} {record.get('elapsed_s')}s tokens={tokens}", flush=True)


def run_slot(slot: Slot, config: RunConfig, assets: wv_arms.Assets, out: Path) -> Doc | None:
    """Run a slot until its budget ends: see `wv_budget.slot_finished`.

    Returns:
        The last record, or None when no attempt ran.
    """
    done = attempts_of(slot, out)
    breaker = config.breaker
    while not wv_budget.slot_finished(done, config.cfg):
        if breaker is not None and breaker.tripped(slot.harness):
            break
        attempt = wv_attempts.next_attempt(slot.name(), out)
        try:
            record = run_attempt(slot, attempt, config, assets, out)
        except wv_attempts.CAUGHT as exc:
            base = _identity(slot, attempt, config)
            record = wv_attempts.failure(out / str(base["run_id"]), base, exc)
        _report(record)
        done.append(record)
        if breaker is not None:
            breaker.note(slot.harness, record["void"])
    return done[-1] if done else None


def plan_slots(args: argparse.Namespace, cfg: Doc, tasks: Doc) -> list[Slot]:
    """Build the run plan: task by task, with the arm order rotated per task.

    Returns:
        The slots in run order.
    """
    slots: list[Slot] = []
    fixtures = args.fixtures or tasks["scored_fixtures"]
    tracks = args.tracks or sorted(tasks["tracks"])
    turn = 0
    for rep in range(1, (args.reps or int(cfg["reps"])) + 1):
        for fixture in fixtures:
            for track in tracks:
                for harness in args.harness or sorted(cfg["harnesses"]):
                    arms = [
                        a
                        for a in cfg["harnesses"][harness]["arms"]
                        if not args.arms or a in args.arms
                    ]
                    shift = turn % len(arms) if arms else 0
                    slots += [
                        Slot(harness, arm, fixture, track, rep)
                        for arm in arms[shift:] + arms[:shift]
                    ]
                turn += 1
    return slots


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


def _build(args: argparse.Namespace, cfg: Doc, slots: list[Slot]) -> wv_arms.Assets:
    wv_arms.provider()
    lean = any(s.arm == "lean" for s in slots)
    return wv_arms.build_assets(
        REPO, cfg["arm_commit"], args.cache, with_lean=lean, lean_digest=cfg.get("lean_digest")
    )


def _start(args: argparse.Namespace, cfg: Doc, slots: list[Slot]) -> wv_arms.Assets | None:
    """Run the start checks and build the assets. Print each error.

    Returns:
        The assets, or None when a check failed.
    """
    paths = wv_attempts.StartPaths(REPO, args.out, args.cache, args.protocol)
    harnesses = sorted({s.harness for s in slots})
    errors = wv_attempts.start_errors(paths, cfg, harnesses)
    assets = None
    if not errors:
        try:
            assets = _build(args, cfg, slots)
        except wv_attempts.CAUGHT as exc:
            errors = [str(exc)]
    for line in errors:
        print(f"error: {line}", file=sys.stderr)
    return assets


def _drive(
    slots: list[Slot], config: RunConfig, assets: wv_arms.Assets, args: argparse.Namespace
) -> int:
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


def main(argv: list[str] | None = None) -> int:
    """Run the plan.

    Returns:
        0 every slot scored, 1 a slot still void, 2 a config or start check failed,
        3 the breaker stopped a harness, 130 interrupted.
    """
    args = _parser().parse_args(argv)
    args.protocol, args.out, args.cache = (
        p.resolve() for p in (args.protocol, args.out, args.cache)
    )
    cfg, tasks = load_json(args.protocol), load_json(HERE / "tasks.json")
    slots = plan_slots(args, cfg, tasks)
    if args.dry_run:
        for slot in slots:
            print(slot.name())
        print(f"{len(slots)} slots")
        return 0
    assets = _start(args, cfg, slots)
    if assets is None:
        return 2
    breaker = wv_attempts.Breaker(int(cfg["breaker_voids"]))
    config = RunConfig(cfg, tasks, wv_freeze.sha256_file(args.protocol), breaker)
    return _drive(slots, config, assets, args)


if __name__ == "__main__":
    sys.exit(main())
