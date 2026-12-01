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

Exit codes (AGENTS.md): 0 ok, 1 over budget, 2 config (bad budget file, root
missing, no agents with a description).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from scripts import skill_description_budget_cap as cap_check  # noqa: E402
from scripts.skill_description_budget import estimate_tokens, extract_frontmatter  # noqa: E402
from scripts.skill_description_budget_fields import (  # noqa: E402
    BudgetFileError,
    is_positive_int,
    require_object,
)

EXIT_OK = 0
EXIT_OVER_BUDGET = 1
EXIT_CONFIG = 2

DEFAULT_BUDGET_FILE = Path("scripts/agent_description_budget.json")
LOCAL_COMMAND = (
    f"uv run python scripts/agent_description_budget.py --budget-file {DEFAULT_BUDGET_FILE}"
)
EDIT_HINT = (
    "Edit the description in templates/agents/<name>.claude.md.tmpl, "
    "<name>.copilot.md.tmpl, and <name>.shared.md, then run "
    f"`{cap_check.REBUILD_COMMAND}`. A generated agent file is never edited by hand."
)
# Named violations printed per run; the pre-PR gate shows 40 lines of output.
_VIOLATIONS_SHOWN = 10


@dataclass(frozen=True)
class AgentDescription:
    """One agent's description footprint. Satisfies `cap_check.Described`."""

    name: str
    chars: int
    fingerprint: str


@dataclass(frozen=True)
class AgentBudget:
    """Parsed budget file."""

    root: str
    max_chars: int
    max_total_chars: int


def load_agent_budget(path: Path) -> AgentBudget:
    """Parse the budget file, or raise BudgetFileError on any bad shape."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BudgetFileError(f"cannot read budget file {path}: {exc}") from exc
    fields = require_object("budget file", data)
    root = fields.get("root")
    if not isinstance(root, str) or not root:
        raise BudgetFileError(f"budget file {path} needs a non-empty 'root' string")
    cap = cap_check.parse_description_cap(fields.get("description_cap"))
    total = fields.get("max_total_chars")
    if not isinstance(total, int) or not is_positive_int(total):
        raise BudgetFileError(f"budget file {path} needs a positive integer 'max_total_chars'")
    return AgentBudget(root=root, max_chars=cap.max_chars, max_total_chars=total)


def measure_agents(root: Path) -> list[AgentDescription]:
    """Measure every `<root>/*.md` with a usable `description`. Sorted by name."""
    agents: list[AgentDescription] = []
    for agent_md in sorted(root.glob("*.md")):
        try:
            frontmatter = extract_frontmatter(agent_md.read_text(encoding="utf-8"))
        except OSError:
            continue
        description = (frontmatter or {}).get("description")
        if not isinstance(description, str) or not description:
            continue
        name = (frontmatter or {}).get("name")
        agents.append(
            AgentDescription(
                name=name if isinstance(name, str) and name else agent_md.stem,
                chars=len(description),
                fingerprint=cap_check.fingerprint(description),
            )
        )
    return agents


@dataclass(frozen=True)
class BudgetResult:
    """The agent corpus measured against its budget."""

    budget: AgentBudget
    agents: tuple[AgentDescription, ...]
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


def check_budget(budget: AgentBudget, agents: list[AgentDescription]) -> BudgetResult:
    """Apply the per-agent cap (nothing grandfathered, ceiling 0) and the total ceiling."""
    cap = cap_check.check_description_cap(
        agents, cap_check.DescriptionCap(max_chars=budget.max_chars, grandfathered={}), 0
    )
    return BudgetResult(budget=budget, agents=tuple(agents), cap=cap)


def to_human(result: BudgetResult, *, top: int) -> str:
    total = result.total_chars
    ceiling = result.budget.max_total_chars
    lines = [
        f"[{'OK' if result.passed else 'OVER BUDGET'}] {result.budget.root}: "
        f"{len(result.agents)} agent(s), {total} chars (~{estimate_tokens(total)} est. tokens), "
        f"ceiling {ceiling} chars (~{estimate_tokens(ceiling)} est. tokens)",
        f"  per-agent cap {result.budget.max_chars} chars: {result.cap.over_cap} over",
    ]
    for v in result.cap.violations[:_VIOLATIONS_SHOWN]:
        lines.append(f"    {v.name}: {v.chars} chars, {v.chars - result.budget.max_chars} over")
    hidden = len(result.cap.violations) - _VIOLATIONS_SHOWN
    if hidden > 0:
        lines.append(f"    and {hidden} more: add `--output-format json` for the full list")
    if not result.within_total:
        lines.append(f"  total is {total - ceiling} chars over the ceiling; largest descriptions:")
        lines.extend(f"    {a.chars:>5} chars  {a.name}" for a in result.top(top))
    if not result.passed:
        lines.extend(
            [
                "  How to fix:",
                f"    1. Cut each named description to {result.budget.max_chars} chars or fewer. "
                f"{EDIT_HINT}",
                f"    2. Check before you push: `{LOCAL_COMMAND}`",
                "    Never raise `max_total_chars` or `description_cap.max_chars`.",
            ]
        )
    return "\n".join(lines)


def to_json(result: BudgetResult, *, top: int) -> dict[str, object]:
    return {
        "root": result.budget.root,
        "agents": len(result.agents),
        "total_chars": result.total_chars,
        "total_tokens_est": estimate_tokens(result.total_chars),
        "max_total_chars": result.budget.max_total_chars,
        "within_total": result.within_total,
        "description_cap": cap_check.cap_to_json(result.cap),
        "top": [{"name": a.name, "chars": a.chars} for a in result.top(top)],
    }


def tighten_file(path: Path, result: BudgetResult) -> bool:
    """Lower `max_total_chars` to the measured total. Never raises it.

    Returns True when the file changed. The caller refuses a failing tree first.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    if result.total_chars >= data["max_total_chars"]:
        return False
    data["max_total_chars"] = result.total_chars
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    return True


def run_budget_file(
    path: Path, *, top: int = 10, output_format: str = "human", tighten: bool = False
) -> int:
    """Gate the agent root named in a budget file. A relative root resolves against the repo."""
    try:
        budget = load_agent_budget(path)
        root = _REPO_ROOT / budget.root
        if not root.is_dir():
            raise BudgetFileError(f"budget root {budget.root} is not a directory at {root}")
        agents = measure_agents(root)
        if not agents:
            raise BudgetFileError(f"budget root {budget.root} has no agents with a description")
    except BudgetFileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    result = check_budget(budget, agents)
    if tighten:
        if not result.passed:
            print("error: --tighten needs a passing tree; run without it first", file=sys.stderr)
            return EXIT_OVER_BUDGET
        changed = tighten_file(path, result)
        print(
            f"tightened {path}: max_total_chars is now {result.total_chars}"
            if changed
            else f"{path} already at the measured total of {result.total_chars} chars"
        )
        return EXIT_OK
    if output_format == "json":
        print(json.dumps(to_json(result, top=top), indent=2, sort_keys=True))
    else:
        print(to_human(result, top=top), file=sys.stdout if result.passed else sys.stderr)
        if result.passed and result.total_chars < budget.max_total_chars:
            print(
                f"note: ceiling is {budget.max_total_chars - result.total_chars} chars above "
                f"the total. Lower it with `{LOCAL_COMMAND} --tighten`."
            )
    return EXIT_OK if result.passed else EXIT_OVER_BUDGET


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Gate the shipped agent descriptions: per-agent cap and a total ratchet."
    )
    parser.add_argument("--budget-file", type=Path, default=DEFAULT_BUDGET_FILE)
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
