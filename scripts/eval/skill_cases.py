#!/usr/bin/env python3
"""Read the converted skill case tree under `evals/skills/`.

One reader for every consumer that used to open `tests/evals/skill-scenarios/<skill>.json`.
The tree holds `evals/skills/<skill>/<case>/prompt.md` plus `graders/*.md`, written by
`convert_skill_scenarios.py`. Frontmatter values are JSON, so the parser needs no YAML library.

Route data comes from tags (`route:`, `forbid-route:`, `order:<i>:`, `gate:`, `family:`), not from
grader files, so it survives a decision to drop route graders. Decision content comes from the
`decision.json` sidecar. Directories whose name starts with `_` (`_trust`) and every non-directory
entry (`run.py`, `ledger.jsonl`) are not skills.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CASES_ROOT = REPO_ROOT / "evals" / "skills"
CASES_REL = "evals/skills"
SIGNALS_PREFIX = "Expected signals, judged by meaning: "


class CaseTreeError(ValueError):
    """A case file is missing frontmatter or holds a value that is not JSON."""


def frontmatter_lines(text: str, where: str) -> tuple[list[str], list[str]]:
    """Split a case file at its `---` fences into the frontmatter lines and the body lines.

    Returns:
        The lines between the fences, then the lines after the closing fence.

    Raises:
        CaseTreeError: The file has no opening fence, or the frontmatter is not closed.
    """
    lines = text.split("\n")
    if not lines or lines[0] != "---":
        raise CaseTreeError(f"{where}: no frontmatter")
    try:
        end = lines.index("---", 1)
    except ValueError as exc:
        raise CaseTreeError(f"{where}: frontmatter is not closed") from exc
    return lines[1:end], lines[end + 1 :]


def parse_frontmatter(text: str, where: str) -> tuple[dict[str, object], str]:
    """Split `---` frontmatter of `key: <json>` lines from the body."""
    head, rest = frontmatter_lines(text, where)
    meta: dict[str, object] = {}
    for line in head:
        key, sep, raw = line.partition(": ")
        if not sep:
            raise CaseTreeError(f"{where}: bad frontmatter line {line!r}")
        try:
            meta[key] = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise CaseTreeError(f"{where}: {key} is not JSON: {exc}") from exc
    return meta, "\n".join(rest)


def _tag_values(tags: list[str], prefix: str) -> list[str]:
    return [t[len(prefix) :] for t in tags if t.startswith(prefix)]


def parse_signals(judge_text: str) -> list[str]:
    """The expected signals the converter folded into a judge grader's criteria."""
    for line in judge_text.splitlines():
        if line.startswith(SIGNALS_PREFIX):
            return line[len(SIGNALS_PREFIX) :].removesuffix(".").split("; ")
    return []


def route_fields(prompt_text: str, judge_text: str | None, where: str) -> dict[str, object]:
    """The fields a route-change gate compares, from the text of `prompt.md` and `judge.md`.

    Works on text so a caller can feed blobs read from git as well as files on disk.
    """
    meta, body = parse_frontmatter(prompt_text, where)
    tags = meta.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise CaseTreeError(f"{where}: tags must be a list of strings")
    gates = _tag_values(tags, "gate:")
    return {
        "input": body.strip(),
        "expected_route": _tag_values(tags, "route:"),
        "forbidden_routes": _tag_values(tags, "forbid-route:"),
        "expected_gate": gates[0] if gates else "",
        "expected_signals": parse_signals(judge_text) if judge_text else [],
    }


@dataclass(frozen=True)
class SkillCase:
    path: Path
    skill: str
    name: str
    description: str
    expected_outcome: str
    tags: list[str]
    body: str
    decision: dict[str, object] | None = field(default=None)
    proof_points: list[dict[str, str]] | None = field(default=None)

    @property
    def case_id(self) -> str:
        """Directory name; a verdict-corpus case keeps its `verdict-` prefix."""
        return self.path.name

    @property
    def is_verdict(self) -> bool:
        return "corpus:verdict" in self.tags

    @property
    def is_report(self) -> bool:
        return "corpus:report" in self.tags

    @property
    def routes(self) -> list[str]:
        return _tag_values(self.tags, "route:")

    @property
    def forbidden_routes(self) -> list[str]:
        return _tag_values(self.tags, "forbid-route:")

    @property
    def order(self) -> list[str]:
        """Ordered skills from `order:<i>:<skill>` tags."""
        pairs = []
        for value in _tag_values(self.tags, "order:"):
            index, _, skill = value.partition(":")
            pairs.append((int(index), skill))
        return [skill for _, skill in sorted(pairs)]

    @property
    def gate(self) -> str | None:
        gates = _tag_values(self.tags, "gate:")
        return gates[0] if gates else None

    @property
    def family(self) -> str | None:
        families = _tag_values(self.tags, "family:")
        return families[0] if families else None

    @property
    def signals(self) -> list[str]:
        """Expected signals folded into the judge criteria (not those promoted to regex graders)."""
        judge = self.path / "graders" / "judge.md"
        if not judge.is_file():
            return []
        return parse_signals(judge.read_text(encoding="utf-8"))

    @property
    def grader_names(self) -> list[str]:
        graders = self.path / "graders"
        return sorted(p.stem for p in graders.glob("*.md")) if graders.is_dir() else []


def load_case(case_dir: Path) -> SkillCase:
    prompt = case_dir / "prompt.md"
    meta, body = parse_frontmatter(prompt.read_text(encoding="utf-8"), str(prompt))
    tags = meta.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise CaseTreeError(f"{prompt}: tags must be a list of strings")
    sidecar = case_dir / "decision.json"
    decision = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.is_file() else None
    proofs = case_dir / "proof-points.json"
    proof_points = json.loads(proofs.read_text(encoding="utf-8")) if proofs.is_file() else None
    return SkillCase(
        path=case_dir,
        skill=case_dir.parent.name,
        name=str(meta.get("name", case_dir.name)),
        description=str(meta.get("description", "")),
        expected_outcome=str(meta.get("expected_outcome", "")),
        tags=tags,
        body=body,
        decision=decision,
        proof_points=proof_points,
    )


def skill_names(root: Path = CASES_ROOT) -> list[str]:
    """Skills that own cases. Skips `_`-prefixed directories and every plain file."""
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith("_"))


def _natural(path: Path) -> list[object]:
    """Sort key that reads `S2` before `S10`, which is the order the source files used."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", path.name)]


def case_dirs(skill: str, root: Path = CASES_ROOT) -> list[Path]:
    base = root / skill
    if not base.is_dir() or skill.startswith("_"):
        return []
    return sorted((p.parent for p in base.glob("*/prompt.md")), key=_natural)


def load_cases(
    skill: str, root: Path = CASES_ROOT, *, verdict: bool | None = None
) -> list[SkillCase]:
    """Cases of *skill*. `verdict` True keeps the verdict corpus, False the D2 corpus.

    A `corpus:report` case grades the text of the answer. It is in neither of those two corpora,
    so only `verdict=None` returns it.
    """
    cases = [load_case(d) for d in case_dirs(skill, root)]
    if verdict is None:
        return cases
    return [c for c in cases if c.is_verdict is verdict and not c.is_report]


def case_by_id(skill: str, case_id: str, root: Path = CASES_ROOT) -> SkillCase:
    """One D2 case by its original scenario id (`S5`), not its directory name."""
    path = root / skill / case_id
    if not (path / "prompt.md").is_file():
        raise CaseTreeError(f"no case {skill}/{case_id} under {root}")
    return load_case(path)
