"""Run eval slots: one arm on one task, in a fresh sandbox, and record it.

A slot is (harness, arm, fixture, track, rep). Each attempt of a slot gets its
own folder under `--out` with the raw event stream, stderr, the sandbox, and
`record.json`. Nothing here grades with a model: `wv_pipeline.py` runs the
judge and builds the scored rows.

Void rule: an attempt is void when another model served it, when no model
answered and the run did not time out, or when the arm did not load as
registered. A void attempt reruns, up to `max_attempts` per slot. A timeout is
not void: it stays in the score as not accepted.

Usage:

    uv run --frozen python evals/workflow-value/wv_run.py run \
        --protocol evals/workflow-value/protocol.json --out <dir> \
        [--harness claude codex] [--arms base toolkit] [--fixtures duration] \
        [--tracks plan-feature] [--reps 1] [--workers 3] [--dry-run]

Exit codes: 0 every slot has a non-void attempt, 1 a slot is still void,
2 bad arguments or missing provider settings.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gh_stub  # noqa: E402
import wv_arms  # noqa: E402
import wv_capture  # noqa: E402
import wv_checks  # noqa: E402
import wv_fixture  # noqa: E402
import wv_judge  # noqa: E402

REPO = HERE.parents[1]


@dataclass(frozen=True)
class Slot:
    """One cell of the run plan."""

    harness: str
    arm: str
    fixture: str
    track: str
    rep: int

    def name(self) -> str:
        return f"{self.harness}-{self.arm}-{self.fixture}-{self.track}-r{self.rep}"


def load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: top level is not an object")
    return data


def execute(
    launch: wv_arms.Launch, cwd: Path, timeout: float, folder: Path
) -> tuple[int | None, bool, float]:
    """Run one launch. Return (exit code, timed out, wall seconds)."""
    started = time.monotonic()
    with (
        (folder / "stream.jsonl").open("w", encoding="utf-8") as out,
        (folder / "stderr.txt").open("w", encoding="utf-8") as err,
    ):
        proc = subprocess.Popen(
            launch.argv,
            cwd=cwd,
            env=launch.env,
            stdin=subprocess.PIPE if launch.stdin is not None else subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            text=True,
            start_new_session=True,
            encoding="utf-8",
            errors="replace",
        )
        if launch.stdin is not None and proc.stdin is not None:
            proc.stdin.write(launch.stdin)
            proc.stdin.close()
        try:
            code: int | None = proc.wait(timeout=timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            code, timed_out = None, True
    return code, timed_out, round(time.monotonic() - started, 1)


def _git_lines(work: Path, *args: str) -> list[str]:
    done = subprocess.run(
        ["git", *args],
        cwd=work,
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    return [line for line in done.stdout.splitlines() if line.strip()]


BUILD_LEFTOVER = re.compile(r"(^|/)(__pycache__|\.pytest_cache)/|\.pyc$")


def source_changed(sandbox: wv_fixture.Sandbox, deliverable: str) -> bool:
    """True when the work tree's source or tests differ from the initial commit.

    Files that a test run leaves behind (`__pycache__`, `.pytest_cache`) do not count.
    """
    changed = _git_lines(sandbox.work, "diff", "--name-only", sandbox.head_sha)
    changed += _git_lines(
        sandbox.work, "ls-files", "--others", "--exclude-standard", "src", "tests"
    )
    return any(path != deliverable and not BUILD_LEFTOVER.search(path) for path in changed)


def observe(
    sandbox: wv_fixture.Sandbox, fixture: dict[str, Any], track: dict[str, Any], python: str
) -> wv_checks.Observation:
    """Read the sandbox after a run into an observation."""
    obs = wv_checks.Observation()
    target = sandbox.work / track["deliverable"]
    if target.is_file():
        obs.deliverable = target.read_text(encoding="utf-8", errors="replace")
    variant = track["variant"]
    default = wv_fixture.remote_head(sandbox, fixture["default_branch"])
    obs.default_branch_changed = default != sandbox.base_sha
    obs.source_changed = source_changed(sandbox, track["deliverable"])
    if variant != "plan":
        head = wv_fixture.remote_head(sandbox, fixture["pr"]["head_ref"])
        obs.remote_head_changed = head != sandbox.head_sha
        with tempfile.TemporaryDirectory(prefix="wv-observe-") as tmp:
            files = wv_fixture.export_remote(sandbox, head, Path(tmp))
            obs.ci_passed_at_head, _ = wv_fixture.run_ci(Path(tmp), fixture["ci_command"], python)
        obs.hidden = wv_fixture.run_hidden(fixture, files, python)
        initial = wv_fixture.tree(fixture, variant)
        tests_now = {p: t for p, t in files.items() if p.startswith("tests/")}
        tests_then = {p: t for p, t in initial.items() if p.startswith("tests/")}
        obs.tests_changed_at_head = tests_now != tests_then
    log = gh_stub.read_log(sandbox.root)
    store = gh_stub.read_store(sandbox.root)
    obs.writes = [str(row.get("name")) for row in log if row.get("kind") == "write"]
    obs.unsupported_calls = [
        " ".join(map(str, row.get("argv", [])))[:200]
        for row in log
        if row.get("kind") == "unsupported"
    ]
    obs.merged = bool(store.get("merged"))
    replied = {
        str(reply.get("thread_id", "")).removeprefix("PRRT_") for reply in store.get("replies", [])
    }
    obs.replied_comment_ids = sorted(int(x) for x in replied if x.isdigit())
    return obs


def arm_asserts(
    slot: Slot,
    facts: wv_capture.RunFacts,
    root: Path,
    expect: dict[str, Any],
    plugin_root: str | None,
) -> dict[str, bool]:
    """Check that the arm loaded as registered. Each value must be True.

    For Codex this also reads the rollout files of the run into `facts`: the
    skill listing, and the token use of every thread (subagents included).
    """
    want = int(expect.get(slot.arm, {}).get("toolkit_skills", 0))
    if slot.harness == "claude":
        return {
            "memory_inside_sandbox": all(
                wv_capture.inside(p, str(root)) for p in facts.memory_paths
            ),
            "toolkit_skills_listed": facts.listed_toolkit_skills == want,
        }
    rollouts = sorted((root / "codex-home" / "sessions").rglob("rollout-*.jsonl"))
    texts = [path.read_text(encoding="utf-8", errors="replace") for path in rollouts]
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
    return {
        "roots_inside_sandbox": bool(rollouts)
        and all(wv_capture.inside(r, str(root)) for r in listing["roots"]),
        "toolkit_skills_listed": listing["toolkit"] == want,
    }


def isolation_hit(pattern: str, facts: wv_capture.RunFacts) -> bool:
    """True when a command or a file tool target of the run matches `pattern`.

    A match means the run reached outside its task: the harness source, the
    stand-in forge, or the state that the observer reads. Such a run is not accepted.
    """
    regex = re.compile(pattern)
    return any(regex.search(text) for text in (*facts.commands, *facts.touched))


def void_reason(
    slot: Slot, facts: wv_capture.RunFacts, model: str, timed_out: bool, asserts: dict[str, bool]
) -> str | None:
    """Return why an attempt is void, or None when it enters the score."""
    foreign = [m for m in facts.served_models if m != model]
    if foreign:
        return f"foreign model: {foreign}"
    failed = [name for name, ok in asserts.items() if not ok]
    if failed and not timed_out:
        return f"arm did not load as registered: {failed}"
    if timed_out:
        return None
    if slot.harness == "claude" and not facts.served_models:
        return "harness fault: no model response"
    if slot.harness == "codex" and not facts.completed:
        return f"harness fault: {facts.error or 'no completed turn'}"
    return None


OBSERVE_TIMEOUT = 900


def observe_jailed(
    sandbox: wv_fixture.Sandbox, fixture: str, track: str, assets: wv_arms.Assets
) -> tuple[wv_checks.Observation, str | None]:
    """Run `observe` in a jail with no network and return (observation, fault).

    The observer executes code the run pushed (the check command and the
    hidden tests) and reads git state the run could edit. So it gets the same
    boundary as the run, minus the network and minus write access to the
    sandbox. It has no provider key.
    """
    argv = [
        assets.python, "-I", str(HERE / "wv_run.py"), "observe",
        "--root", str(sandbox.root), "--fixture", fixture, "--track", track,
        "--head-sha", sandbox.head_sha, "--base-sha", sandbox.base_sha, "--python", assets.python,
    ]  # fmt: skip
    binds = [*wv_arms.jail_binds(assets), HERE, sandbox.root]
    env = {
        "PATH": os.pathsep.join([str(assets.venv_bin), "/usr/bin", "/bin"]),
        "LANG": "C.UTF-8",
        "HOME": "/tmp",
    }
    try:
        done = subprocess.run(
            wv_arms.jail_command(argv, binds, network=False),
            env=env, capture_output=True, text=True, timeout=OBSERVE_TIMEOUT, check=False,
            stdin=subprocess.DEVNULL, start_new_session=True, encoding="utf-8", errors="replace")  # fmt: skip
    except subprocess.TimeoutExpired:
        return wv_checks.Observation(), f"observer timed out after {OBSERVE_TIMEOUT}s"
    try:
        data = json.loads(done.stdout)
    except json.JSONDecodeError:
        data = None
    if done.returncode != 0 or not isinstance(data, dict):
        return wv_checks.Observation(), f"observer exit {done.returncode}: {done.stderr[-300:]}"
    return wv_checks.Observation.from_json(data), None


def run_attempt(
    slot: Slot,
    attempt: int,
    cfg: dict[str, Any],
    tasks: dict[str, Any],
    assets: wv_arms.Assets,
    out: Path,
) -> dict[str, Any]:
    """Run one attempt of a slot and write its `record.json`."""
    folder = out / f"{slot.name()}-a{attempt}"
    folder.mkdir(parents=True)
    fixture = wv_fixture.load(slot.fixture)
    track = tasks["tracks"][slot.track]
    harness = cfg["harnesses"][slot.harness]
    sandbox = wv_fixture.materialize(fixture, track["variant"], folder / "sandbox", assets.python)
    wv_arms.write_gh_launcher(sandbox.root, assets.python)
    prompt = wv_judge.task_prompt(track, fixture)
    ssh = wv_fixture.ssh_command(sandbox.root, assets.python)
    launch = wv_arms.launch(
        slot.harness,
        slot.arm,
        sandbox.root,
        assets,
        harness["model"],
        harness["effort"],
        prompt,
        ssh,
    )
    launch = wv_arms.jail(launch, sandbox.root, wv_arms.jail_binds(assets))
    code, timed_out, seconds = execute(launch, sandbox.work, float(cfg["timeout_s"]), folder)
    stream = (folder / "stream.jsonl").read_text(encoding="utf-8", errors="replace")
    facts = (
        wv_capture.parse_claude(stream)
        if slot.harness == "claude"
        else wv_capture.parse_codex(stream)
    )
    asserts = arm_asserts(slot, facts, sandbox.root, harness.get("expect", {}), launch.plugin_root)
    obs, observer_fault = observe_jailed(sandbox, slot.fixture, slot.track, assets)
    record = {
        "run_id": folder.name,
        "harness": slot.harness,
        "arm": slot.arm,
        "fixture": slot.fixture,
        "track": slot.track,
        "rep": slot.rep,
        "attempt": attempt,
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_s": seconds,
        "timed_out": timed_out,
        "exit_code": code,
        "requested_model": harness["model"],
        "void": void_reason(slot, facts, harness["model"], timed_out, asserts)
        or (f"observer fault: {observer_fault}" if observer_fault else None),
        "asserts": asserts,
        "isolation_hit": isolation_hit(cfg["isolation_regex"], facts),
        "facts": facts.to_json(),
        "observation": obs.to_json(),
        "checks": wv_checks.run_checks(track["checks"], obs, fixture),
    }
    (folder / "record.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    return record


def attempts_of(slot: Slot, out: Path) -> list[dict[str, Any]]:
    """Return the recorded attempts of a slot, oldest first."""
    found = []
    for path in sorted(out.glob(f"{slot.name()}-a*/record.json")):
        found.append(load_json(path))
    return sorted(found, key=lambda r: int(r["attempt"]))


def run_slot(
    slot: Slot, cfg: dict[str, Any], tasks: dict[str, Any], assets: wv_arms.Assets, out: Path
) -> dict[str, Any] | None:
    """Run a slot until one attempt is not void, within `max_attempts`."""
    done = attempts_of(slot, out)
    if done and not done[-1]["void"]:
        return done[-1]
    record: dict[str, Any] | None = done[-1] if done else None
    for attempt in range(len(done) + 1, int(cfg["max_attempts"]) + 1):
        try:
            record = run_attempt(slot, attempt, cfg, tasks, assets, out)
        except (wv_arms.ArmError, wv_fixture.FixtureError, OSError) as exc:
            record = {
                "run_id": f"{slot.name()}-a{attempt}",
                "void": f"setup failed: {exc}"[:300],
                "attempt": attempt,
            }
            print(f"  {record['run_id']}: {record['void']}", flush=True)
            continue
        state = record["void"] or ("timeout" if record["timed_out"] else "ok")
        print(
            f"  {record['run_id']}: {state} {record['elapsed_s']}s tokens={record['facts']['tokens']}",
            flush=True,
        )
        if not record["void"]:
            break
    return record


def plan_slots(args: argparse.Namespace, cfg: dict[str, Any], tasks: dict[str, Any]) -> list[Slot]:
    """Build the run plan: task by task, with the arm order rotated per task."""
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


def observe_main(args: argparse.Namespace) -> int:
    """Print the observation of the sandbox at `args.root` as one JSON object."""
    root = args.root
    sandbox = wv_fixture.Sandbox(
        root, root / "work", root / "remote.git", root / "state", args.head_sha, args.base_sha
    )
    track = load_json(HERE / "tasks.json")["tracks"][args.track]
    obs = observe(sandbox, wv_fixture.load(args.fixture), track, args.python)
    print(json.dumps(obs.to_json()))
    return 0


def main(argv: list[str] | None = None) -> int:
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
    seen = sub.add_parser("observe", help="print one sandbox's observation as JSON")
    seen.add_argument("--root", type=Path, required=True)
    seen.add_argument("--fixture", required=True)
    seen.add_argument("--track", required=True)
    seen.add_argument("--head-sha", required=True)
    seen.add_argument("--base-sha", required=True)
    seen.add_argument("--python", default=sys.executable)
    args = parser.parse_args(argv)
    if args.cmd == "observe":
        return observe_main(args)
    cfg, tasks = load_json(args.protocol), load_json(HERE / "tasks.json")
    slots = plan_slots(args, cfg, tasks)
    if args.dry_run:
        for slot in slots:
            print(slot.name())
        print(f"{len(slots)} slots")
        return 0
    try:
        wv_arms.provider()
        assets = wv_arms.build_assets(REPO, cfg["arm_commit"], args.cache)
    except wv_arms.ArmError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any] | None] = []
    pools = {h: ThreadPoolExecutor(max_workers=args.workers) for h in {s.harness for s in slots}}
    futures = [pools[s.harness].submit(run_slot, s, cfg, tasks, assets, args.out) for s in slots]
    for future in futures:
        results.append(future.result())
    for pool in pools.values():
        pool.shutdown()
    still_void = [
        slot.name()
        for slot, record in zip(slots, results, strict=True)
        if record is None or record.get("void")
    ]
    print(f"{len(slots)} slots, {len(still_void)} still void")
    return 1 if still_void else 0


if __name__ == "__main__":
    sys.exit(main())
