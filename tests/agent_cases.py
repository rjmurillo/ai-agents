"""Load the converted agent verdict cases under `evals/agents/` as scenario dicts.

The agent verdict corpus moved from `tests/evals/<name>-scenarios.json` to one case directory
per scenario, `evals/agents/<agent>/verdict-<id>/`. Contract tests that pinned a scenario field
read it back here. Each dict carries the keys `eval-prompt-change.py` accepts (`id`, `desc`,
`input`, `expected_verdict`, `verdict_options`, `rationale`) plus `expected_reason_contains`
when the case has a `reason-contains` grader, so a test can pass the rows to that runner's
`parse_scenarios` unchanged.

Where each field lives (writer: `scripts/eval/convert_agent_scenarios.py`):

* `id`: the directory name without the `verdict-` prefix, checked against the `name` field.
* `desc`, `input`, `verdict_options`: the `prompt.md` body, in the fixed framing the converter
  writes (`Scenario:`, `Context:`, the label sentence).
* `rationale`: the `expected_outcome` frontmatter field of `prompt.md`.
* `expected_verdict`: the `graders/verdict-label.md` pattern.
* `expected_reason_contains`: the `graders/reason-contains.md` pattern.

Differences from the old JSON rows: `expected_verdict` and `verdict_options` are stripped and
uppercased (the converter normalizes them), and a row that declared no `verdict_options` reads
back as `[<expected>, OTHER]`, the framing the model saw.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENTS_DIR = REPO_ROOT / "evals" / "agents"
VERDICT_PREFIX = "verdict-"

_FRAME = re.compile(
    r"Scenario: (?P<desc>.*?)\n\nContext:\n(?P<input>.*?)\n\n"
    r"Based on your instructions, classify your action\.\n"
    r"Your verdict MUST be exactly one of these labels \(uppercase, no extra words\): "
    r"(?P<options>.*?)\.\n",
    re.DOTALL,
)
_VERDICT_PATTERN = re.compile(r'"verdict"\\s\*:\\s\*"(?P<label>.*)"')
_JS_ESCAPE = re.compile(r"\\(.)")


class AgentCaseError(AssertionError):
    """A case directory is missing a file or does not have the converter's shape."""


def _frontmatter(path: Path) -> tuple[dict[str, Any], str]:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    head, sep, body = text.removeprefix("---\n").partition("\n---\n")
    if not text.startswith("---\n") or not sep:
        msg = f"{path}: no frontmatter block"
        raise AgentCaseError(msg)
    data = yaml.safe_load(head)
    if not isinstance(data, dict):
        msg = f"{path}: frontmatter is not a mapping"
        raise AgentCaseError(msg)
    return data, body


def _unescape(pattern: str) -> str:
    """Undo the converter's `js_escape`, which prefixes each special character with `\\`."""
    return _JS_ESCAPE.sub(r"\1", pattern)


def _grader_pattern(case_dir: Path, grader: str) -> str | None:
    path = case_dir / "graders" / f"{grader}.md"
    if not path.is_file():
        return None
    data, _ = _frontmatter(path)
    pattern = data.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        msg = f"{path}: no regex pattern"
        raise AgentCaseError(msg)
    return pattern


def load_case(case_dir: Path) -> dict[str, Any]:
    """Read one `verdict-<id>` directory into a scenario dict.

    Raises:
        AgentCaseError: A file is missing, or the prompt or verdict grader departs from the
            converter's framing.
    """
    prompt = case_dir / "prompt.md"
    if not prompt.is_file():
        msg = f"{case_dir}: no prompt.md"
        raise AgentCaseError(msg)
    meta, body = _frontmatter(prompt)
    framed = _FRAME.match(body.lstrip("\n"))
    if framed is None:
        msg = f"{prompt}: body does not match the converter's verdict framing"
        raise AgentCaseError(msg)
    label = _grader_pattern(case_dir, "verdict-label")
    verdict = _VERDICT_PATTERN.fullmatch(label) if label else None
    if verdict is None:
        msg = f"{case_dir}: graders/verdict-label.md is missing or not a verdict pattern"
        raise AgentCaseError(msg)
    case_id = case_dir.name.removeprefix(VERDICT_PREFIX)
    if not str(meta.get("name", "")).endswith(f".{VERDICT_PREFIX}{case_id}"):
        msg = f"{prompt}: name {meta.get('name')!r} does not match directory {case_dir.name}"
        raise AgentCaseError(msg)
    case: dict[str, Any] = {
        "id": case_id,
        "desc": framed["desc"],
        "input": framed["input"],
        "rationale": str(meta.get("expected_outcome", "")),
        "expected_verdict": _unescape(verdict["label"]),
        "verdict_options": framed["options"].split(", "),
    }
    reason = _grader_pattern(case_dir, "reason-contains")
    if reason is not None:
        case["expected_reason_contains"] = _unescape(reason)
    return case


def list_agents(root: Path = AGENTS_DIR) -> list[str]:
    """Names of the agent directories under *root* that hold `verdict-*` cases.

    Directories that start with an underscore (`_trust`) hold probe cases and are skipped.
    """
    if not root.is_dir():
        return []
    return sorted(
        d.name
        for d in root.iterdir()
        if d.is_dir() and d.name[0] != "_" and any(d.glob(f"{VERDICT_PREFIX}*"))
    )


def load_agent_cases(agent: str, root: Path = AGENTS_DIR) -> list[dict[str, Any]]:
    """Read every `verdict-*` case of one agent, ordered by directory name.

    Args:
        agent: The directory name under *root*, such as `critic`.
        root: The case tree; tests pass a temporary tree.

    Raises:
        AgentCaseError: The agent has no cases, or a case is malformed.
    """
    dirs = sorted(p for p in (root / agent).glob(f"{VERDICT_PREFIX}*") if p.is_dir())
    if not dirs:
        msg = f"{root / agent}: no {VERDICT_PREFIX}* case directories"
        raise AgentCaseError(msg)
    return [load_case(d) for d in dirs]


def find_agent_case(agent: str, case_id: str, root: Path = AGENTS_DIR) -> dict[str, Any]:
    """Return the one case of *agent* with *case_id*.

    Raises:
        AgentCaseError: The case is absent or present more than once.
    """
    matches = [c for c in load_agent_cases(agent, root) if c["id"] == case_id]
    if len(matches) != 1:
        msg = (
            f"{root / agent} must carry exactly one case {case_id!r}; found {len(matches)}. "
            "This case is the graded evidence for the behavior; removing it leaves the "
            "acceptance criterion unmeasured."
        )
        raise AgentCaseError(msg)
    return matches[0]
