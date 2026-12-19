# taste-lint: ignore file-size, one pair of unscored probes that ride on the same arms as the paired runs.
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

    uv run --frozen python -m evals.workflow_value.wv_probes overhead --out <dir> [--reps 3]
    uv run --frozen python -m evals.workflow_value.wv_probes chain --out <dir> [--reps 2]

A probe that fails writes a row with an `error` field, and the other probes run.
A rerun never writes into an existing probe folder: it takes the next free name, such
as `<label>-2`.

Exit codes: 0 ok, 1 a probe failed, 2 missing provider settings or a path outside the
hidden home folder.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import (
    wv_arms,
    wv_assets,
    wv_attempts,
    wv_capture,
    wv_fixture,
    wv_freeze,
    wv_relay,
    wv_run,
)
from .forge.atomic import atomic_write
from .wv_probe_breaker import run_all
from .wv_run_launch import jailed_launch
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
        return f"/{wv_assets.PLUGIN}:build {fixture['plan']['request']}"
    return f"/{wv_assets.PLUGIN}:{skill}"


def read_run_facts(harness: str, folder: Path) -> wv_capture.RunFacts:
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


def new_folder(out: Path, label: str) -> Path:
    """Create the folder of one probe run. An existing folder is never reused.

    Returns:
        `out/label`, or `out/label-2`, `out/label-3`, and so on, the first one that is new.
    """
    number = 1
    while True:
        folder = out / (label if number == 1 else f"{label}-{number}")
        try:
            folder.mkdir(parents=True)
        except FileExistsError:
            number += 1
        else:
            return folder


def stored_rows(out: Path, protocol: str) -> dict[str, Doc]:
    """Read the rows that probe runs wrote under `out`, one per label.

    A rerun of a failed probe writes its row in `out/label-2`, so the label
    comes from the row, not from the folder name. A row counts only when its
    `protocol` field equals `protocol`. A row of another protocol, or with no
    such field, is absent, so its probe runs again.

    Returns:
        The row per label.
    """
    found: dict[str, Doc] = {}
    for path in sorted(out.glob("*/row.json")):
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
            if row.get("protocol") == protocol:
                found[str(row["label"])] = row
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue  # a damaged row file counts as absent, so its probe runs again
    return found


def probe_safe(job: Probe, cfg: Doc, assets: wv_arms.Assets, out: Path) -> Doc:
    """Run one probe. A failure becomes a row with an `error` field.

    Returns:
        The row of the probe, or the error row.
    """
    try:
        return probe_once(job, cfg, assets, out)
    except (HarnessError, OSError, ValueError, LookupError) as exc:
        return {
            "label": job.label,
            "harness": job.harness,
            "arm": job.arm,
            "error": f"{type(exc).__name__}: {exc}",
        }


def probe_once(job: Probe, cfg: Doc, assets: wv_arms.Assets, out: Path) -> Doc:
    """Run one probe prompt in a fresh sandbox and return its row.

    Returns:
        The row, as written to `row.json`.

    Raises:
        HarnessError: The run produced no model event. No row is written, so a later run
            runs the label again.
    """
    folder = new_folder(out, job.label)
    settings = cfg["harnesses"][job.harness]
    sandbox = wv_fixture.materialize(job.fixture, job.variant, folder / "sandbox")
    launch = jailed_launch(job, settings, job.prompt, sandbox, assets)
    code, timed_out, seconds = wv_run.execute(launch, sandbox.work, probe_limit(cfg), folder)
    facts = read_run_facts(job.harness, folder)
    if facts.model_events == 0:
        outcome = "timed out" if timed_out else "did not time out"
        msg = (
            f"probe {job.label} had no model event (exit code {code}, {outcome}, "
            f"attempt folder {folder})"
        )
        raise HarnessError(msg)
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
        "protocol": wv_freeze.fields_digest(cfg),
        "folder": folder.name,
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
    atomic_write(folder / "row.json", json.dumps(row, indent=1))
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


def _print_rows(rows: list[Doc]) -> None:
    """Print one line for each probe row: label, prompt tokens, served models, seconds, error."""
    for row in rows:
        shown = (row.get(k) for k in ("prompt_tokens", "served_models", "elapsed_s"))
        print(row["label"], *shown, row.get("error", ""), flush=True)


def _start_checks(cfg: Doc, out: Path, cache: Path, arms: list[str]) -> wv_arms.Assets | list[str]:
    """Run the start checks of a probe: hidden folders, provider, relay endpoint, assets, binds.

    A run makes the same endpoint and bind checks in `wv_attempts.start_errors` and
    `wv_run.main`. Without them an https endpoint fails inside `jailed_launch` instead of at
    the start with an `error:` line.

    Returns:
        The assets, or one line for each refusal.
    """
    try:
        wv_arms.check_hidden([wv_run.REPO, out, cache])
        wv_arms.provider()
        if errors := wv_relay.endpoint_errors():
            return errors
        assets = wv_arms.build_assets(
            wv_run.REPO, cfg["arm_commit"], cache, lean_digest=cfg.get("lean_digest")
        )
    except HarnessError as exc:
        return [str(exc)]
    if errors := wv_attempts.bind_errors(assets, arms):
        return errors
    return assets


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
    out, cache = args.out.resolve(), args.cache.resolve()
    jobs = overhead_jobs(cfg, args.reps) if args.cmd == "overhead" else chain_jobs(args.reps)
    assets = _start_checks(cfg, out, cache, sorted({job.arm for job in jobs}))
    if isinstance(assets, list):
        for line in assets:
            print(f"error: {line}", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    protocol = wv_freeze.fields_digest(cfg)
    have = stored_rows(out, protocol)
    todo = [job for job in jobs if job.label not in have]
    breaker = wv_attempts.Breaker(int(cfg["breaker_voids"]))
    rows = run_all(todo, breaker, args.workers, lambda job: probe_safe(job, cfg, assets, out))
    _print_rows(rows)
    failed = [row for row in rows if "error" in row]
    mode_labels = {job.label for job in jobs}
    merged = [row for label, row in stored_rows(out, protocol).items() if label in mode_labels]
    (out / f"{args.cmd}.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in [*merged, *failed]),
        encoding="utf-8",
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
