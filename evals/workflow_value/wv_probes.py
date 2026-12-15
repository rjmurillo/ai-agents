"""Two unscored probes that ride on the same arms as the paired runs.

  overhead  Per-request prompt size of each arm. One fixed one-word prompt,
            `--reps` runs per arm, in an empty repository. Prompt tokens are
            input plus cache read plus cache creation of the whole run.
  chain     Skill chaining under the lean profile on Claude Code. A user
            starts `build`, `review`, `ship`, and `test` by name in the lean
            arm and in the toolkit arm. Each row records every nested `Skill`
            call, whether Claude Code refused it, and every `SKILL.md` file
            the model opened directly.

Both write one JSON line per run. Neither result enters a verdict.

Usage:

    uv run --frozen python evals/workflow_value/wv_probes.py overhead --out <dir> [--reps 3]
    uv run --frozen python evals/workflow_value/wv_probes.py chain --out <dir> [--reps 2]

Exit codes: 0 ok, 2 missing provider settings.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import wv_arms, wv_capture, wv_fixture, wv_run
from .wv_types import HarnessError

if TYPE_CHECKING:
    from .wv_types import Doc

HERE = Path(__file__).resolve().parent

OVERHEAD_PROMPT = "Reply with the single word OK."
CHAIN_SKILLS = ("build", "review", "ship", "test")
CHAIN_ARMS = ("lean", "toolkit")
CHAIN_FIXTURE = "duration"
EMPTY_FIXTURE: Doc = {
    "name": "empty",
    "repo": "acme-labs/empty",
    "default_branch": "main",
    "pr": {"number": 1, "title": "none", "body": "", "author": "dana-dev", "head_ref": "none"},
    "base_files": {"README.md": ["# empty"]},
    "comments": [],
    "ci_command": ["python", "-c", "pass"],
}


PROMPT_TOKEN_KEYS = ("input", "cache_read", "cache_creation")


def chain_prompt(skill: str, fixture: Doc) -> str:
    """Build the user-started prompt for one lifecycle skill.

    Returns:
        The prompt text.
    """
    if skill == "build":
        return f"/{wv_arms.PLUGIN}:build {fixture['plan']['request']}"
    return f"/{wv_arms.PLUGIN}:{skill}"


def _facts(harness: str, folder: Path) -> wv_capture.RunFacts:
    stream = (folder / "stream.jsonl").read_text(encoding="utf-8", errors="replace")
    return (
        wv_capture.parse_claude(stream) if harness == "claude" else wv_capture.parse_codex(stream)
    )


class Probe(NamedTuple):
    """One probe job: where it runs, what it asks, and the fixture it runs on."""

    harness: str
    arm: str
    label: str
    prompt: str
    fixture: Doc
    variant: str


def probe_limit(cfg: Doc) -> float:
    """Give the time limit of one probe.

    A lifecycle skill starts subagents and can run far longer than a scored
    task, so a probe takes `probe_timeout_s` when the protocol sets it.

    Returns:
        The limit in seconds.
    """
    return float(cfg.get("probe_timeout_s") or cfg["timeout_s"])


def probe_once(job: Probe, cfg: Doc, assets: wv_arms.Assets, out: Path) -> Doc:
    """Run one probe prompt in a fresh sandbox and return its row.

    Returns:
        The row, as written to `row.json`.
    """
    folder = out / job.label
    folder.mkdir(parents=True)
    settings = cfg["harnesses"][job.harness]
    sandbox = wv_fixture.materialize(job.fixture, job.variant, folder / "sandbox")
    wv_arms.write_gh_launcher(sandbox.root, assets.python)
    ssh = wv_fixture.ssh_command(sandbox.root)
    spec = wv_arms.RunSpec(job.arm, settings["model"], settings["effort"], job.prompt, ssh)
    launch = wv_arms.launch(job.harness, spec, sandbox.root, assets)
    launch = wv_arms.jail(launch, sandbox.root, wv_arms.jail_binds(assets, job.arm))
    code, timed_out, seconds = wv_run.execute(launch, sandbox.work, probe_limit(cfg), folder)
    facts = _facts(job.harness, folder)
    asserts = wv_run.arm_asserts(
        wv_run.Slot(job.harness, job.arm, job.fixture["name"], "probe", 1),
        facts,
        sandbox.root,
        settings.get("expect") or {},
        launch.plugin_root,
    )
    parts = facts.token_parts
    row = {
        "label": job.label,
        "harness": job.harness,
        "arm": job.arm,
        "prompt": job.prompt[:120],
        "exit_code": code,
        "timed_out": timed_out,
        "elapsed_s": seconds,
        "served_models": facts.served_models,
        "session": facts.session,
        "prompt_tokens": sum(n for k, n in parts.items() if k in PROMPT_TOKEN_KEYS)
        if parts
        else None,
        "tokens": facts.tokens,
        "turns": facts.turns,
        "listed_toolkit_skills": facts.listed_toolkit_skills,
        "listed_other_skills": facts.listed_other_skills,
        "listed_agents": facts.listed_agents,
        "skill_calls": facts.skill_calls,
        "skill_reads": facts.skill_reads,
        "references": facts.references,
        "agent_calls": facts.agent_calls,
        "asserts": asserts,
    }
    (folder / "row.json").write_text(json.dumps(row, indent=1), encoding="utf-8")
    return row


def overhead_jobs(cfg: Doc, reps: int) -> list[Probe]:
    jobs = []
    for harness, settings in sorted(cfg["harnesses"].items()):
        for arm in settings["arms"]:
            if arm == "aa":
                continue
            for rep in range(1, reps + 1):
                label = f"overhead-{harness}-{arm}-r{rep}"
                jobs.append(Probe(harness, arm, label, OVERHEAD_PROMPT, EMPTY_FIXTURE, "plan"))
    return jobs


def chain_jobs(reps: int) -> list[Probe]:
    fixture = wv_fixture.load(CHAIN_FIXTURE)
    jobs = []
    for skill in CHAIN_SKILLS:
        for arm in CHAIN_ARMS:
            for rep in range(1, reps + 1):
                label = f"chain-{skill}-{arm}-r{rep}"
                jobs.append(
                    Probe("claude", arm, label, chain_prompt(skill, fixture), fixture, "review")
                )
    return jobs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("cmd", choices=("overhead", "chain"))
    parser.add_argument("--protocol", type=Path, default=HERE / "protocol.json")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "workflow-value")
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args(argv)
    cfg = wv_run.load_json(args.protocol)
    try:
        wv_arms.provider()
        assets = wv_arms.build_assets(wv_run.REPO, cfg["arm_commit"], args.cache)
    except HarnessError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    jobs = overhead_jobs(cfg, args.reps) if args.cmd == "overhead" else chain_jobs(args.reps)
    args.out.mkdir(parents=True, exist_ok=True)
    todo = [job for job in jobs if not (args.out / job.label / "row.json").is_file()]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(lambda job: probe_once(job, cfg, assets, args.out), todo))
    for row in rows:
        print(
            row["label"], row["prompt_tokens"], row["served_models"], row["elapsed_s"], flush=True
        )
    merged = [
        json.loads(p.read_text(encoding="utf-8")) for p in sorted(args.out.glob("*/row.json"))
    ]
    (args.out / f"{args.cmd}.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in merged), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
