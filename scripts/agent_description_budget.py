#!/usr/bin/env python3
"""Agent description budget: per-agent cap and a total ratchet.

Every agent `description` is resident in the Claude Code agent listing on every
model request, before any task work begins. The 29 shipped descriptions were
9,522 chars on 2026-12-01 with no cap and no ratchet. This gate is the agent
sibling of `skill_description_budget.py` and reuses its frontmatter parser, cap
check, field validators, and token estimate.

The budget file (`scripts/agent_description_budget.json`) names one root of
generated agent files (`src/claude/agents`) and two limits:

- `description_cap.max_chars`: each description may hold at most this many
  chars. Nothing is grandfathered: a description over the cap fails.
- `max_total_chars`: ceiling on the summed description chars. It only goes down.
  `--tighten` lowers it to the measured total and never raises it.

The agent files are generated from `templates/agents`. Never edit one by hand.

The gate measures the Claude Code listing (`src/claude/agents`). The Copilot CLI and
VS Code trees come from the same templates, and `tests/test_agent_description_budget.py`
also holds each of them to the per-agent cap.

Exit codes (AGENTS.md): 0 ok, 1 over budget, 2 config (bad budget file, root
missing, no agents with a description).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import NamedTuple

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from scripts import skill_description_budget_cap as cap_check
from scripts.skill_description_budget_fields import (
    BudgetFileError,
    is_positive_int,
    require_object,
)
from scripts.skill_description_budget_measure import estimate_tokens, extract_frontmatter

EXIT_OK = 0
EXIT_OVER_BUDGET = 1
EXIT_CONFIG = 2

DEFAULT_BUDGET_FILE = Path("scripts/agent_description_budget.json")
LOCAL_COMMAND = (
    f"uv run python scripts/agent_description_budget.py --budget-file {DEFAULT_BUDGET_FILE}"
)
EDIT_HINT = (
    "Edit the description in templates/agents/<name>.claude.md.tmpl, <name>.copilot.md.tmpl, "
    f"and <name>.shared.md, then run `{cap_check.REBUILD_COMMAND}`. "
    "A generated agent file is never edited by hand."
)
# Named violations printed per run; the pre-PR gate shows 40 lines of output.
_VIOLATIONS_SHOWN = 10


class AgentDescription(NamedTuple):
    """One agent's description footprint. Satisfies `cap_check.Described`."""

    name: str
    chars: int
    fingerprint: str


class AgentBudget(NamedTuple):
    """The parsed budget file."""

    root: str
    max_chars: int
    max_total_chars: int


class BudgetResult(NamedTuple):
    """The agent corpus measured against its budget."""

    budget: AgentBudget
    agents: list[AgentDescription]
    cap: cap_check.CapResult

    @property
    def total_chars(self) -> int:
        return sum(a.chars for a in self.agents)

    @property
    def within_total(self) -> bool:
        return self.total_chars <= self.budget.max_total_chars

    @property
    def passed(self) -> bool:
        return self.within_total and self.cap.passed

    def top(self, n: int) -> list[AgentDescription]:
        return sorted(self.agents, key=lambda a: (-a.chars, a.name))[:n]


# Parse the budget file. Any bad shape raises BudgetFileError.
def load_agent_budget(path: Path) -> AgentBudget:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        message = f"cannot read budget file {path}: {exc}"
        raise BudgetFileError(message) from exc
    fields = require_object("budget file", data)
    cap = cap_check.parse_description_cap(fields.get("description_cap"))
    if cap.grandfathered:
        message = (
            f"budget file {path}: nothing is grandfathered, drop description_cap.grandfathered"
        )
        raise BudgetFileError(message)
    root = fields.get("root")
    total = fields.get("max_total_chars")
    if not isinstance(root, str) or not root:
        message = f"budget file {path} needs a non-empty 'root' string"
        raise BudgetFileError(message)
    if not isinstance(total, int) or not is_positive_int(total):
        message = f"budget file {path} needs a positive integer 'max_total_chars'"
        raise BudgetFileError(message)
    return AgentBudget(root=root, max_chars=cap.max_chars, max_total_chars=total)


def _measure(agent_md: Path) -> AgentDescription | None:
    try:
        text = agent_md.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    try:
        fields = extract_frontmatter(text) or {}
    except ValueError:
        # PyYAML raises ValueError, not YAMLError, for a value such as 2023-02-31.
        return None
    description = fields.get("description")
    if not isinstance(description, str) or not description:
        return None
    name = fields.get("name")
    return AgentDescription(
        name=name if isinstance(name, str) and name else agent_md.stem,
        chars=len(description),
        fingerprint=cap_check.fingerprint(description),
    )


# Measure every `<root>/*.md`, sorted by file name. Returns the measured agents and the
# names of files with no usable description (unreadable, bad frontmatter, or empty).
def measure_agents(root: Path) -> tuple[list[AgentDescription], list[str]]:
    paths = sorted(root.glob("*.md"))
    measured = [(path, _measure(path)) for path in paths]
    agents = [agent for _, agent in measured if agent is not None]
    return agents, [path.name for path, agent in measured if agent is None]


# Apply the per-agent cap (nothing grandfathered, ceiling 0) and the total ceiling.
def check_budget(budget: AgentBudget, agents: list[AgentDescription]) -> BudgetResult:
    no_grandfather = cap_check.DescriptionCap(max_chars=budget.max_chars, grandfathered={})
    return BudgetResult(budget, agents, cap_check.check_description_cap(agents, no_grandfather, 0))


# Load the budget and measure its root. A relative root resolves against the repo root.
def _load(path: Path) -> tuple[AgentBudget, list[AgentDescription]]:
    budget = load_agent_budget(path)
    root = _REPO_ROOT / budget.root
    if not root.is_dir():
        message = f"budget root {budget.root} is not a directory at {root}"
        raise BudgetFileError(message)
    agents, unmeasured = measure_agents(root)
    if unmeasured:
        # A file the gate cannot measure would escape the cap and the total, so fail.
        names = ", ".join(unmeasured)
        message = f"budget root {budget.root} has agent file(s) with no usable description: {names}"
        raise BudgetFileError(message)
    if not agents:
        message = f"budget root {budget.root} has no agents with a description"
        raise BudgetFileError(message)
    return budget, agents


def _fix_lines(max_chars: int) -> list[str]:
    cut = f"    1. Cut each named description to {max_chars} chars or fewer. {EDIT_HINT}"
    check = f"    2. Check before you push: `{LOCAL_COMMAND}`"
    never = (
        "    Never raise `description_cap.max_chars`. Raise `max_total_chars` only with a "
        "reviewed reason in the same PR."
    )
    return ["  How to fix:", cut, check, never]


def to_human(result: BudgetResult, top: int) -> str:
    total, ceiling = result.total_chars, result.budget.max_total_chars
    status = "OK" if result.passed else "OVER BUDGET"
    header = (
        f"[{status}] {result.budget.root}: {len(result.agents)} agent(s), {total} chars "
        f"(~{estimate_tokens(total)} est. tokens), ceiling {ceiling} chars "
        f"(~{estimate_tokens(ceiling)} est. tokens)"
    )
    cap_line = f"  per-agent cap {result.budget.max_chars} chars: {result.cap.over_cap} over"
    lines = [header, cap_line]
    shown = result.cap.violations[:_VIOLATIONS_SHOWN]
    lines.extend(
        f"    {v.name}: {v.chars} chars, {v.chars - result.budget.max_chars} over" for v in shown
    )
    hidden = len(result.cap.violations) - len(shown)
    if hidden > 0:
        lines.append(f"    and {hidden} more: add `--output-format json` for the full list")
    if not result.within_total:
        lines.append(f"  total is {total - ceiling} chars over the ceiling; largest descriptions:")
        lines.extend(f"    {a.chars:>5} chars  {a.name}" for a in result.top(top))
    if not result.passed:
        lines.extend(_fix_lines(result.budget.max_chars))
    elif total < ceiling:
        lines.append(
            f"note: ceiling is {ceiling - total} chars above the total. Lower it with `--tighten`."
        )
    return "\n".join(lines)


def render_json(result: BudgetResult, top: int) -> str:
    payload = {
        "root": result.budget.root,
        "agents": len(result.agents),
        "total_chars": result.total_chars,
        "total_tokens_est": estimate_tokens(result.total_chars),
        "max_total_chars": result.budget.max_total_chars,
        "within_total": result.within_total,
        "description_cap": cap_check.cap_to_json(result.cap),
        "top": [{"name": a.name, "chars": a.chars} for a in result.top(top)],
    }
    return json.dumps(payload, indent=2, sort_keys=True)


# Lower `max_total_chars` to the measured total. Never raises it. A failing tree is refused.
def _tighten(path: Path, result: BudgetResult) -> int:
    if not result.passed:
        print("error: --tighten needs a passing tree; run without it first", file=sys.stderr)
        return EXIT_OVER_BUDGET
    if result.total_chars < result.budget.max_total_chars:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["max_total_chars"] = result.total_chars
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        # Write beside the file, then replace, so an interrupted write cannot truncate it.
        staged = path.with_name(path.name + ".tmp")
        staged.write_text(text, encoding="utf-8", newline="\n")
        staged.replace(path)
        print(f"tightened {path}: max_total_chars is now {result.total_chars}")
    else:
        print(f"{path} already at the measured total of {result.total_chars} chars")
    return EXIT_OK


def run_budget_file(
    path: Path, *, top: int = 10, output_format: str = "human", tighten: bool = False
) -> int:
    try:
        budget, agents = _load(path)
    except BudgetFileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    result = check_budget(budget, agents)
    if tighten:
        return _tighten(path, result)
    if output_format == "json":
        print(render_json(result, top))
    else:
        print(to_human(result, top), file=sys.stdout if result.passed else sys.stderr)
    return EXIT_OK if result.passed else EXIT_OVER_BUDGET


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Gate the shipped agent descriptions: per-agent cap and a total ratchet."
    )
    parser.add_argument("--budget-file", type=Path, default=_REPO_ROOT / DEFAULT_BUDGET_FILE)
    parser.add_argument("--top", type=int, default=10, help="Largest descriptions to list.")
    parser.add_argument(
        "--tighten", action="store_true", help="Lower max_total_chars to the measured total."
    )
    parser.add_argument("--output-format", choices=("human", "json"), default="human")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv if argv is not None else sys.argv[1:])
    if args.top < 0:
        print(f"error: --top must be non-negative, got {args.top}", file=sys.stderr)
        return EXIT_CONFIG
    return run_budget_file(
        args.budget_file, top=args.top, output_format=args.output_format, tighten=args.tighten
    )


if __name__ == "__main__":
    raise SystemExit(main())
