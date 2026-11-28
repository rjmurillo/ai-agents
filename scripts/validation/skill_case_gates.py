"""Read the expected gate of each converted skill case under `evals/skills/`.

Split out of `check_rule_activation_coverage.py` so that gate stays under the file-size limit.
`CoverageConfigError` lives here and is re-exported there, so callers keep one import path.
"""

from __future__ import annotations

import json
from pathlib import Path

SKILL_SCENARIOS_SUBDIR = Path("evals") / "skills"


class CoverageConfigError(Exception):
    """A structural or config problem that must fail the gate as exit 2."""


def _case_gate(prompt: Path) -> tuple[str, str]:
    """Return (expected gate or "", body) of one converted case, from its prompt.md.

    Frontmatter values are JSON, so no YAML reader is needed. The gate is the `gate:` tag.
    """
    lines = prompt.read_text(encoding="utf-8").split("\n")
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise CoverageConfigError(f"case has no frontmatter: {prompt}")
    end = lines.index("---", 1)
    tags: object = []
    for line in lines[1:end]:
        key, _, raw = line.partition(": ")
        if key == "tags":
            try:
                tags = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise CoverageConfigError(f"case tags are not JSON in {prompt}: {exc}") from exc
    body = "\n".join(lines[end + 1 :])
    if not body.strip():
        raise CoverageConfigError(f"case has an empty prompt body in {prompt}")
    gates = (
        [t[5:] for t in tags if isinstance(t, str) and t.startswith("gate:")]
        if isinstance(tags, list)
        else []
    )
    return (gates[0] if gates else ""), body


def skill_case_gates(repo_root: Path) -> dict[str, list[str]]:
    """Map each skill that owns cases to the expected gate of each scenario-corpus case.

    Skips `_`-prefixed directories (`_trust`) and plain files (`run.py`, the ledger). The
    verdict corpus (`verdict-*` directories) is not an activation scenario and is left out.
    """
    base = repo_root / SKILL_SCENARIOS_SUBDIR
    if not base.is_dir():
        raise CoverageConfigError(f"skill case directory not found: {base}")
    skills = sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith("_"))
    if not skills:
        raise CoverageConfigError(
            f"skill case directory has no cases, so the gate would pass without measuring "
            f"anything: {base}"
        )
    return {
        skill.name: [
            _case_gate(prompt)[0]
            for prompt in sorted(skill.glob("*/prompt.md"))
            if not prompt.parent.name.startswith("verdict-")
        ]
        for skill in skills
    }
