#!/usr/bin/env python3
"""Run converted agent cases through `claude plugin eval`, one agent per scratch root.

The host selects the main-thread agent from the plugin root `settings.json` key `agent`, so each
root stages one agent's cases and writes that file. Calling `evals/skills/run.py` `run_pass`
keeps the cost ceiling, `--no-publish`, and the ledger logic in one place.

    python3 evals/agents/run.py --agent qa --out ~/src/scratch/plugin-eval/a1 \
        --max-cost-usd 1.00 --judge-model haiku --stage 0 --kind trust --dry-run
    python3 evals/agents/run.py --trust --out ~/src/scratch/plugin-eval/a2 ...

The cost line goes to `evals/agents/ledger.jsonl`, labeled `agent:<name>`. A paid pass (no
`--dry-run`) needs an owner read (`owner_read_refusal`). Host flags go after `--`.

A paid `--agent` pass also writes `<out>/aggregate-result.json`: the host result with each
with-arm run class stored under `skilloptClass` (ADR-057 Amendment 2026-12-02), read from the
local traces, and with trace paths relative to `--out`. Only this file can carry agent evidence:
`receipt-write --agent-file` refuses an aggregate without the classes. A run with no readable
trace is stored as `unknown`. The pass exits 3 when the file cannot be written.

A healthy `--trust` pass makes the host exit 1, because the known-bad case must fail. So the
`--trust` exit code comes from `<out>/result.json`: 0 when the oracle scores 1 and the known-bad
case scores 0, 1 for other scores, 3 when the file is missing or partial. The runner reads the
file first for the cost, so a file that is not JSON stops the runner with a traceback before
this check. A paid pass refuses an `--out` that already holds `result.json` or
`aggregate-result.json`, because the checks must read the files of this pass. An `--agent` pass
exit code is the host result, and it does not prove the host selected the agent. A host timeout exits 3 on both
passes and reads no result file; the runner logs the ceiling, as the spend is unknown.

Write `--out` and `--dry-run` in full. The runner accepts a unique prefix of an option name, but
this wrapper reads `--out`, `--dry-run`, and `--skill` by full name, so it refuses a prefix of
these three (exit 2). It also refuses `--skill`, because it sets that ledger label.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import sys
import tempfile
from collections import Counter
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable

REPO = Path(__file__).resolve().parents[2]
CASES = Path(__file__).resolve().parent
VALIDATION = CASES.parents[1] / "scripts" / "validation"
SKILLOPT_SCRIPTS = REPO / "src" / "claude" / "skills" / "skillopt" / "scripts"
TRUST_AGENT = "zz-probe"
TRUST_ORACLE = "trust.oracle"
TRUST_KNOWN_BAD = "trust.known-bad"
EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
_AGENT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
# The runner options that `main` reads before it calls the runner.
_PEEKED = ("--out", "--dry-run", "--skill")


class _SkillsRunner(Protocol):
    """The part of `evals/skills/run.py` this wrapper uses."""

    REPO: Path

    run_pass: Callable[..., tuple[int, str | None]]

    def build_root(
        self, repo: Path, work: Path, cases: Path | None = None, only: list[str] | None = None
    ) -> Path: ...


def _skills_run() -> _SkillsRunner:
    """Load `evals/skills/run.py` as a module.

    Returns:
        The loaded skills runner module.

    Raises:
        ImportError: The runner file has no import spec.
    """
    path = CASES.parent / "skills" / "run.py"
    spec = importlib.util.spec_from_file_location("skills_run", path)
    if not (spec and spec.loader):
        msg = f"cannot load {path}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return cast("_SkillsRunner", module)


def _require_regular_inputs(repo: Path, root: Path) -> None:
    """Require ordinary input directories and files below the trusted repository root.

    Raises:
        ValueError: The input tree is outside the repo or contains non-regular paths.
    """
    parents = [root, *(p for p in root.parents if p.is_relative_to(repo))]
    if (
        not root.is_relative_to(repo)
        or any(p.is_symlink() or not p.is_dir() for p in reversed(parents))
        or any(p.is_symlink() or not (p.is_file() or p.is_dir()) for p in root.rglob("*"))
    ):
        msg = f"{root} has non-regular inputs"
        raise ValueError(msg)


def _stage_root(repo: Path, work: Path, cases: Path, agent: str, only: list[str] | None) -> Path:
    """Build the scratch root from *cases* with the skills builder, then select *agent*.

    `build_root` in `evals/skills/run.py` owns the out-path guard and the `only` prune.

    Returns:
        The scratch root.

    Raises:
        ValueError: The scratch root already exists or the plugin contains a non-regular input.
    """
    _require_regular_inputs(repo, repo / "src" / "claude")
    # The shared builder raises `SkillOptError` here, which the runner does not report as a
    # config error. This check gives the documented exit code 2.
    if (work / "root").exists():
        msg = f"{work / 'root'} exists; pass a new --out"
        raise ValueError(msg)
    root: Path = _skills_run().build_root(repo, work, cases=cases, only=only)
    settings = root / "settings.json"
    data = json.loads(settings.read_text(encoding="utf-8")) if settings.is_file() else {}
    data["agent"] = agent
    settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    return root


def build_agent_root(repo: Path, work: Path, agent: str, only: list[str] | None = None) -> Path:
    """Scratch root with the plugin, only *agent*'s cases, and `agent` set in `settings.json`.

    Cases land at `<root>/evals/<agent>/<case-id>/`; `only` entries use that `<agent>/<case-id>`.

    Returns:
        The scratch root.

    Raises:
        ValueError: Bad name, missing agent or case directory, or non-regular input.
    """
    if not _AGENT_NAME.fullmatch(agent):
        msg = f"bad agent name {agent!r}"
        raise ValueError(msg)
    if not (repo / "src" / "claude" / "agents" / f"{agent}.md").is_file():
        msg = f"no agent file src/claude/agents/{agent}.md"
        raise ValueError(msg)
    source = repo / "evals" / "agents" / agent
    if not source.is_dir():
        msg = f"no case directory evals/agents/{agent}"
        raise ValueError(msg)
    _require_regular_inputs(repo, source)
    with tempfile.TemporaryDirectory() as holder:
        cases = Path(holder) / "cases"
        shutil.copytree(source, cases / agent)
        return _stage_root(repo, work, cases, agent, only)


def build_trust_root(repo: Path, work: Path, only: list[str] | None = None) -> Path:
    """Scratch root with the trust cases and the probe agent selected in `settings.json`.

    Reject non-regular inputs and an invalid scratch root.

    Returns:
        The scratch root.
    """
    trust = repo / "evals" / "agents" / "_trust"
    _require_regular_inputs(repo, trust)
    root = _stage_root(repo, work, trust / "cases", TRUST_AGENT, only)
    (root / "agents").mkdir(exist_ok=True)
    shutil.copy2(trust / "agents" / f"{TRUST_AGENT}.md", root / "agents" / f"{TRUST_AGENT}.md")
    return root


def trust_exit(result_path: Path) -> int:
    """Turn the result file of a `--trust` pass into an exit code.

    The check is `oracle_check` from the skillopt skill: the oracle case must score 1 and the
    known-bad case 0 on the grader pass flags. A pass that ran one of the two cases is not healthy.

    Returns:
        0 for a healthy pass, 1 for other scores, 3 when the file is missing, unreadable, or
        partial.
    """
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"trust: cannot read {result_path}: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL
    if not isinstance(result, dict) or result.get("partial"):
        print(f"trust: {result_path} is partial or not an object", file=sys.stderr)
        return EXIT_EXTERNAL
    cases = [c for c in result.get("cases") or [] if isinstance(c, dict)]
    if str(SKILLOPT_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SKILLOPT_SCRIPTS))
    check = importlib.import_module("_skillopt_trust").oracle_check(
        {"cases": [c for c in cases if c.get("name") == TRUST_ORACLE]},
        {"cases": [c for c in cases if c.get("name") == TRUST_KNOWN_BAD]},
    )
    print(f"trust: oracle={check['oracle']} known_bad={check['known_bad']} ok={check['ok']}")
    return EXIT_OK if check["ok"] else EXIT_FAILURE


LEDGER_FILE = "ledger.jsonl"
AGGREGATE_FILE = "aggregate-result.json"


def host_model(rest: list[str]) -> str | None:
    """The last `--model` value among the host flags after `--`, else None."""
    host = rest[rest.index("--") + 1 :] if "--" in rest else []
    model = None
    for i, flag in enumerate(host):
        if flag == "--model" and i + 1 < len(host):
            model = host[i + 1]
        elif flag.startswith("--model="):
            model = flag.split("=", 1)[1]
    return model.strip() or None if model is not None else None


def _read_result(source: Path) -> dict | None:
    """The host result object, or None after a printed reason."""
    try:
        result = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"aggregate: cannot read {source}: {exc}", file=sys.stderr)
        return None
    if not isinstance(result, dict):
        print(f"aggregate: {source} is not an object", file=sys.stderr)
        return None
    return result


def write_agent_aggregate(out: Path, pinned_model: str | None = None) -> int:
    """Store the agent evidence aggregate from `<out>/result.json` while the traces are local.

    *pinned_model* is the host `--model` of the pass. It is stored as `pinned_model` before
    the aggregate is hashed, so an unverified served model can match it. Without it the field
    is absent, and a receipt with an unverified served model is refused.

    Returns:
        0 when written, 3 when the result is missing, unreadable, not an object, holds a case
        or run of the wrong shape, or the write fails.
    """
    source = out / "result.json"
    result = _read_result(source)
    if result is None:
        return EXIT_EXTERNAL
    if str(SKILLOPT_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SKILLOPT_SCRIPTS))
    taxonomy = importlib.import_module("_skillopt_taxonomy")
    receipt = importlib.import_module("_skillopt_evidence_receipt")
    try:
        document = receipt.normalize_aggregate(taxonomy.annotate_classes(result), out)
    except (AttributeError, TypeError, ValueError) as exc:
        print(f"aggregate: {source} holds a case or run of the wrong shape: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL
    if pinned_model:
        document["pinned_model"] = pinned_model
    target = out / AGGREGATE_FILE
    try:
        target.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8", newline="\n")
    except OSError as exc:
        print(f"FAILED: cannot write {target}: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL
    classes = Counter(
        str(run.get(taxonomy.CLASS_KEY))
        for case in result.get("cases") or []
        for run in (case.get("arms") or {}).get("with") or []
        if isinstance(run, dict)
    )
    counts = ", ".join(f"{name}={n}" for name, n in sorted(classes.items())) or "no runs"
    print(f"aggregate: {target} stores the class of each run ({counts})")
    unknown = classes[taxonomy.UNKNOWN]
    if unknown:
        print(
            f"aggregate: WARNING {unknown} run(s) are unknown, most often a missing trace; "
            "this pass cannot certify a change",
            file=sys.stderr,
        )
    return EXIT_OK


def owner_read_refusal(repo: Path, agent: str | None, *, trust: bool) -> str:
    """The reason to refuse a paid pass, or an empty string.

    A paid pass is any pass that is not a dry run. The checks live in
    `scripts/validation/skill_rewrite_owner_read.py`, `refusal`, which this function loads.

    Returns:
        The reasons joined by `; `, or an empty string.
    """
    if agent is not None and not _AGENT_NAME.fullmatch(agent):
        return f"bad agent name {agent!r}"
    # The guard module imports PyYAML through the rewrite gate. Under an interpreter without it,
    # the pass is refused with a reason (exit 2), not stopped with a traceback.
    if str(VALIDATION) not in sys.path:
        sys.path.insert(0, str(VALIDATION))
    try:
        guard = importlib.import_module("skill_rewrite_owner_read")
    except ImportError as exc:
        return f"the rewrite gate cannot load ({exc}); run the runner with `uv run python`"
    return str(guard.refusal(repo, agent, trust=trust))


def _refusal(rest: list[str], seen: argparse.Namespace, result: Path | None) -> str:
    """The reason to refuse the runner arguments, or an empty string.

    Args:
        rest: Arguments that go to the runner.
        seen: The `_PEEKED` options that `main` read from *rest*.
        result: Result file of a paid pass, read for the trust exit code or the agent
            aggregate, else None.

    Returns:
        The reason, without the `config error:` prefix.
    """
    # Reject abbreviations of peeked options before the host argument separator.
    before = rest[: rest.index("--")] if "--" in rest else rest
    names = [token.split("=", 1)[0] for token in before if token.startswith("--")]
    short = [n for n in names if any(full != n and full.startswith(n) for full in _PEEKED)]
    if short:
        return f"write {' '.join(short)} in full; this wrapper reads {' '.join(_PEEKED)} by name"
    if seen.skill is not None:
        return "this wrapper sets the --skill ledger label; remove it"
    for path in (result, result.parent / AGGREGATE_FILE) if result is not None else ():
        if path.exists():
            return f"{path} exists and can be from an earlier pass; pass a new --out"
    return ""


def _peek(rest: list[str]) -> argparse.Namespace:
    """Read the `_PEEKED` options. Flags after `--` go to the host and are not read here.

    Returns:
        The namespace with `out`, `dry_run`, and `skill`.
    """
    peek = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    peek.add_argument("--out", type=Path)
    peek.add_argument("--dry-run", action="store_true")
    peek.add_argument("--skill")
    return peek.parse_known_args(rest)[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    parser.add_argument("--agent", help="agent name under evals/agents/")
    parser.add_argument("--trust", action="store_true", help="run the probe trust cases")
    args, rest = parser.parse_known_args(argv)
    if bool(args.agent) == args.trust:
        print("config error: pass exactly one of --agent NAME or --trust", file=sys.stderr)
        return EXIT_CONFIG
    seen = _peek(rest)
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
    label = f"agent:{TRUST_AGENT if args.trust else args.agent}"
    build = build_trust_root if args.trust else partial(build_agent_root, agent=args.agent)
    ledger = REPO / "evals" / "agents" / LEDGER_FILE
    code, timed_out = runner.run_pass(["--skill", label, *rest], build=build, ledger=ledger)
    # A healthy trust pass also returns 3, so only the reason tells a timeout apart.
    if result is None or code == EXIT_CONFIG or timed_out:
        return code
    if args.trust:
        return trust_exit(result)
    stored = write_agent_aggregate(result.parent, host_model(rest))
    return code if stored == EXIT_OK else stored


if __name__ == "__main__":
    sys.exit(main())
