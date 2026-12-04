#!/usr/bin/env python3
"""Run converted agent cases through `claude plugin eval`, one agent per scratch root.

The host selects the main-thread agent from the plugin root `settings.json` key `agent`, so each
root stages one agent's cases and writes that file. Calling `evals/skills/run.py` `run_pass`
keeps the cost ceiling, `--no-publish`, and the ledger logic in one place.

    python3 evals/agents/run.py --agent qa --out ~/src/scratch/plugin-eval/a1 \
        --max-cost-usd 1.00 --judge-model haiku --stage 0 --kind trust --dry-run
    python3 evals/agents/run.py --trust --out ~/src/scratch/plugin-eval/a2 ...
    python3 evals/agents/run.py --agent qa --mechanism-probe --out ~/src/scratch/plugin-eval/a3 ...

The cost line goes to `evals/agents/ledger.jsonl`, labeled `agent:<name>`, or
`agent:<name>:probe` for a `--mechanism-probe` pass. A paid pass (no
`--dry-run`) needs an owner read (`owner_read_refusal`). Host flags go after `--`.

A paid `--agent` pass also writes `<out>/aggregate-result.json`: the host result with each
with-arm run class stored under `skilloptClass` (ADR-057 Amendment 2026-12-02), read from the
local traces, and with trace paths relative to `--out`. Only this file can carry agent evidence:
`receipt-write --agent-file` refuses an aggregate without the classes. A run with no readable
trace is stored as `unknown`. The pass exits 3 when the file cannot be written.

`--agent NAME --mechanism-probe` stages the probe root of ADR-057 Amendment 2026-12-01 item 5:
the same root as the `--agent` pass, with the agent file kept and the `agent` key removed from
`settings.json`, so the pass measures the effect of selecting the agent. It writes the same
`<out>/aggregate-result.json`, which is the `--probe` input of `skillopt trust probe --agent`.
That command, given the baseline and noise-floor aggregates, writes the report that the receipt
stores as `trust.probe`. The runner does not compute the report. A probe result that is partial,
or does not say, or that holds fewer cases than the agent has (an `--only` prune), gets no
aggregate and exits 3, because the probe would score fewer cases.

A healthy `--trust` pass makes the host exit 1, because the known-bad case must fail. So the
`--trust` exit code comes from `<out>/result.json`: 0 when the oracle scores 1 and the known-bad
case scores 0, 1 for other scores, 3 when the file is missing, partial, or unusable. The runner
reads the file first for the cost. A file it cannot read, decode, parse, or use as a result
object logs the ceiling cost, prints the reason, and exits 3 on both passes. A paid pass refuses
an `--out` that already holds `result.json` or `aggregate-result.json`, because the checks must
read the files of this pass. An `--agent` pass exit code is the host result, and it does not
prove the host selected the agent. A host timeout exits 3 on both passes and reads no result
file; the runner logs the ceiling, as the spend is unknown.

Write `--out` and `--dry-run` in full. The runner accepts a unique prefix of an option name, but
this wrapper reads `--out`, `--dry-run`, and `--skill` by full name, so it refuses a prefix of
these three (exit 2). It also refuses `--skill`, because it sets that ledger label.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import sys
import tempfile
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

REPO = Path(__file__).resolve().parents[2]
CASES = Path(__file__).resolve().parent
TRUST_AGENT = "zz-probe"
TRUST_ORACLE = "trust.oracle"
TRUST_KNOWN_BAD = "trust.known-bad"
LEDGER_FILE = "ledger.jsonl"
Result = dict[str, Any]


class _SkillsRunner(Protocol):
    """The part of `evals/skills/run.py` this wrapper uses."""

    REPO: Path
    read_result: Callable[[Path], Result | None]
    run_pass: Callable[..., tuple[int, str | None]]

    def build_root(
        self, repo: Path, work: Path, cases: Path | None = None, only: list[str] | None = None
    ) -> Path: ...


def _load(path: Path, name: str) -> ModuleType:
    """Load the Python file *path* as a module, without a `sys.path` entry.

    Raises:
        ImportError: The file has no import spec.
    """
    spec = importlib.util.spec_from_file_location(name, path)
    if not (spec and spec.loader):
        msg = f"cannot load {path}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _skills_run() -> _SkillsRunner:
    """Load `evals/skills/run.py` as a module.

    Returns:
        The loaded skills runner module.
    """
    return cast("_SkillsRunner", _load(CASES.parent / "skills" / "run.py", "skills_run"))


# Sibling files of this runner, loaded by path like `evals/skills/run.py`.
aggregate = _load(CASES / "run_aggregate.py", "agents_run_aggregate")
guards = _load(CASES / "run_guards.py", "agents_run_guards")
EXIT_OK: int = aggregate.EXIT_OK
EXIT_FAILURE = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL: int = aggregate.EXIT_EXTERNAL
owner_read_refusal = guards.owner_read_refusal


def _stage_root(
    repo: Path, work: Path, cases: Path, agent: str | None, only: list[str] | None
) -> Path:
    """Build the scratch root from *cases* with the skills builder, then set the agent key.

    `build_root` in `evals/skills/run.py` owns the out-path guard and the `only` prune. With
    *agent* None, `settings.json` loses any `agent` key and keeps its other keys: the probe root.

    Returns:
        The scratch root.

    Raises:
        ValueError: The scratch root already exists or the plugin contains a non-regular input.
    """
    guards.require_regular_inputs(repo, repo / "src" / "claude")
    # The shared builder raises `SkillOptError` here, which the runner does not report as a
    # config error. This check gives the documented exit code 2.
    if (work / "root").exists():
        msg = f"{work / 'root'} exists; pass a new --out"
        raise ValueError(msg)
    root: Path = _skills_run().build_root(repo, work, cases=cases, only=only)
    settings = root / "settings.json"
    data = json.loads(settings.read_text(encoding="utf-8")) if settings.is_file() else {}
    if agent is None:
        data.pop("agent", None)
    else:
        data["agent"] = agent
    settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    return root


def build_agent_root(
    repo: Path, work: Path, agent: str, only: list[str] | None = None, *, select: bool = True
) -> Path:
    """Scratch root with the plugin and only *agent*'s cases; `settings.json` selects *agent*.

    Cases land at `<root>/evals/<agent>/<case-id>/`; `only` entries use that `<agent>/<case-id>`.
    With *select* False the root is the mechanism-probe root: the same plugin and cases, the
    agent file kept, and no `agent` key in `settings.json` (ADR-057 Amendment 2026-12-01 item 5).

    Returns:
        The scratch root.

    Raises:
        ValueError: Bad name, missing agent or case directory, or non-regular input.
    """
    if not guards.AGENT_NAME.fullmatch(agent):
        msg = f"bad agent name {agent!r}"
        raise ValueError(msg)
    if not (repo / "src" / "claude" / "agents" / f"{agent}.md").is_file():
        msg = f"no agent file src/claude/agents/{agent}.md"
        raise ValueError(msg)
    source = repo / "evals" / "agents" / agent
    if not source.is_dir():
        msg = f"no case directory evals/agents/{agent}"
        raise ValueError(msg)
    guards.require_regular_inputs(repo, source)
    with tempfile.TemporaryDirectory() as holder:
        cases = Path(holder) / "cases"
        shutil.copytree(source, cases / agent)
        return _stage_root(repo, work, cases, agent if select else None, only)


def build_trust_root(repo: Path, work: Path, only: list[str] | None = None) -> Path:
    """Scratch root with the trust cases and the probe agent selected in `settings.json`.

    Reject non-regular inputs and an invalid scratch root.

    Returns:
        The scratch root.
    """
    trust = repo / "evals" / "agents" / "_trust"
    guards.require_regular_inputs(repo, trust)
    root = _stage_root(repo, work, trust / "cases", TRUST_AGENT, only)
    (root / "agents").mkdir(exist_ok=True)
    shutil.copy2(trust / "agents" / f"{TRUST_AGENT}.md", root / "agents" / f"{TRUST_AGENT}.md")
    return root


def trust_exit(result_path: Path, *, read_result: Callable[[Path], Result | None]) -> int:
    """Turn the result file of a `--trust` pass into an exit code.

    The check is `oracle_check` from the skillopt skill: the oracle case must score 1 and the
    known-bad case 0 on the grader pass flags. A pass that ran one of the two cases is not healthy.
    *read_result* is `read_result` of `evals/skills/run.py`, the reader `run_pass` logs the pass
    with, so a result the ledger records as unusable exits 3 here too.

    Returns:
        0 for a healthy pass, 1 for other scores, 3 when *read_result* refuses the file, or the
        file is partial or holds a case that is not an object.
    """
    result = read_result(result_path)
    if result is None:
        return EXIT_EXTERNAL
    if result.get("partial"):
        print(f"trust: {result_path} is partial", file=sys.stderr)
        return EXIT_EXTERNAL
    cases = result.get("cases") or []
    if not isinstance(cases, list) or not all(isinstance(c, dict) for c in cases):
        print(f"trust: {result_path} holds a case that is not an object", file=sys.stderr)
        return EXIT_EXTERNAL
    check = aggregate.skillopt_module("_skillopt_trust").oracle_check(
        {"cases": [c for c in cases if c.get("name") == TRUST_ORACLE]},
        {"cases": [c for c in cases if c.get("name") == TRUST_KNOWN_BAD]},
    )
    print(f"trust: oracle={check['oracle']} known_bad={check['known_bad']} ok={check['ok']}")
    return EXIT_OK if check["ok"] else EXIT_FAILURE


def _refusal(rest: list[str], seen: argparse.Namespace, result: Path | None) -> str:
    """The reason to refuse the runner arguments, or an empty string.

    Args:
        rest: Arguments that go to the runner.
        seen: The `guards.PEEKED` options that `main` read from *rest*.
        result: Result file of a paid pass, read for the trust exit code or the agent
            aggregate, else None.

    Returns:
        The reason, without the `config error:` prefix.
    """
    # Reject abbreviations of peeked options before the host argument separator.
    before = rest[: rest.index("--")] if "--" in rest else rest
    names = [token.split("=", 1)[0] for token in before if token.startswith("--")]
    short = [n for n in names if any(full != n and full.startswith(n) for full in guards.PEEKED)]
    if short:
        return (
            f"write {' '.join(short)} in full; this wrapper reads {' '.join(guards.PEEKED)} by name"
        )
    if seen.skill is not None:
        return "this wrapper sets the --skill ledger label; remove it"
    for path in (result, result.parent / aggregate.AGGREGATE_FILE) if result is not None else ():
        if path.exists():
            return f"{path} exists and can be from an earlier pass; pass a new --out"
    return ""


def _mode_refusal(args: argparse.Namespace) -> str:
    """The reason to refuse the `--agent`, `--trust`, and `--mechanism-probe` mix, or "".

    Returns:
        The reason, without the `config error:` prefix.
    """
    if args.mechanism_probe and not args.agent:
        return "--mechanism-probe needs --agent NAME"
    if bool(args.agent) == args.trust:
        return "pass exactly one of --agent NAME or --trust"
    return ""


def _pass_plan(args: argparse.Namespace) -> tuple[str, Callable[..., Path]]:
    """The ledger label and the root builder of the pass that *args* name.

    Returns:
        `agent:<name>` (`agent:<name>:probe` for a mechanism probe) and the builder.
    """
    if args.trust:
        return f"agent:{TRUST_AGENT}", build_trust_root
    if args.mechanism_probe:
        return f"agent:{args.agent}:probe", partial(
            build_agent_root, agent=args.agent, select=False
        )
    return f"agent:{args.agent}", partial(build_agent_root, agent=args.agent)


def _keep_temp(rest: list[str]) -> list[str]:
    """*rest* with `--keep-temp` among the host flags after `--`.

    The aggregate reads each run trace (`tracePath`) under the host scaffold directory, which
    the host keeps only with `--keep-temp`, so an agent pass always sends it.

    Returns:
        The runner arguments.
    """
    rest = rest if "--" in rest else [*rest, "--"]
    return rest if "--keep-temp" in rest[rest.index("--") + 1 :] else [*rest, "--keep-temp"]


def store_agent_aggregate(
    result: Path,
    rest: list[str],
    code: int,
    read_result: Callable[[Path], Result | None],
    *,
    probe_agent: str | None,
) -> int:
    """Write the agent aggregate of a finished pass and return the pass exit code.

    *probe_agent* is the agent of a `--mechanism-probe` pass, else None. A probe result reaches
    the aggregate only when `_probe_refusal` finds nothing, and the writer gets the object that
    check read, so the file is read once.

    Returns:
        The host exit code when the aggregate is written, else 3.
    """
    if probe_agent is not None:
        data = read_result(result)
        problem = _probe_refusal(data, probe_agent) if data is not None else ""
        if problem:
            print(f"probe: {result} {problem}; no aggregate", file=sys.stderr)
            return EXIT_EXTERNAL
        read_result = partial(_same, data)
    model = aggregate.host_model(rest)
    stored = aggregate.write_agent_aggregate(result.parent, model, read_result=read_result)
    return code if stored == EXIT_OK else stored


def _same(data: Result | None, _path: Path) -> Result | None:
    """*data*, ignoring *_path*: the reader that hands the writer an object read once.

    Returns:
        *data*.
    """
    return data


def _probe_refusal(data: Result, agent: str) -> str:
    """Why a probe result must not become an aggregate, or "".

    `mechanism_probe` scores only the cases present in the probe, so a probe that ran fewer cases
    could pass on them. The result must say `partial: false` and name exactly the agent's cases:
    `<agent>.<case-dir>` for each directory with a `prompt.md`, the name every case file carries
    (an `--only` prune runs fewer). The evidence gate refuses a partial baseline or
    candidate (`aggregate_stats` in `scripts/validation/skill_rewrite_case_stats.py`, which also
    reads `skilloptPartial`, a field the host result does not carry); it does not re-read the
    probe.

    Returns:
        The reason, or an empty string.
    """
    # Only the JSON value `false` is complete: not a missing field, `0`, or `"false"`.
    if json.dumps(data.get("partial")) != "false":
        return "is partial or does not say"
    source = REPO / "evals" / "agents" / agent
    expected = {f"{agent}.{p.parent.name}" for p in source.glob("*/prompt.md")}
    cases = data.get("cases")
    rows = cases if isinstance(cases, list) else []
    # Keep only string names: a list or dict name is unhashable and names no case.
    names = {c["name"] for c in rows if isinstance(c, dict) and isinstance(c.get("name"), str)}
    if names != expected:
        return f"names {len(names & expected)} of the {len(expected)} cases of {agent}"
    return ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    parser.add_argument("--agent", help="agent name under evals/agents/")
    parser.add_argument("--trust", action="store_true", help="run the probe trust cases")
    parser.add_argument(
        "--mechanism-probe",
        action="store_true",
        help="with --agent: stage the root without the agent key (ADR-057 2026-12-01 item 5)",
    )
    args, rest = parser.parse_known_args(argv)
    mode = _mode_refusal(args)
    if mode:
        print(f"config error: {mode}", file=sys.stderr)
        return EXIT_CONFIG
    seen = guards.peek(rest)
    # A pass that is not a dry run has a result file to check or store. The runner parser exits
    # with code 2 when `--out` is absent, so the check is skipped only for an argument error.
    result = None
    if not seen.dry_run and seen.out is not None:
        result = seen.out.expanduser().resolve() / "result.json"
    problem = _refusal(rest, seen, result)
    if problem:
        print(f"config error: {problem}", file=sys.stderr)
        return EXIT_CONFIG
    if not seen.dry_run:
        paid = owner_read_refusal(REPO, args.agent, trust=args.trust)
        if paid:
            print(f"config error: a paid pass is refused: {paid}", file=sys.stderr)
            return EXIT_CONFIG
    runner = _skills_run()
    # `run_pass` in the runner passes its module `REPO` to *build*; this line points it at this
    # module's root, which the tests replace.
    runner.REPO = REPO
    label, build = _pass_plan(args)
    if args.agent:
        rest = _keep_temp(rest)
    code, timed_out = runner.run_pass(
        ["--skill", label, *rest], build=build, ledger=REPO / "evals" / "agents" / LEDGER_FILE
    )
    # A healthy trust pass also returns 3, so only the reason tells a timeout apart.
    if result is None or code == EXIT_CONFIG or timed_out:
        return code
    if args.trust:
        return trust_exit(result, read_result=runner.read_result)
    probe_agent = args.agent if args.mechanism_probe else None
    return store_agent_aggregate(result, rest, code, runner.read_result, probe_agent=probe_agent)


if __name__ == "__main__":
    sys.exit(main())
