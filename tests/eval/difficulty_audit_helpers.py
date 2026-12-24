"""Shared builders for the difficulty audit tests (issue #8334).

The host runner and `gh` are injected, so no test spends a model call or reaches the network.
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = str(REPO / "scripts" / "eval")

_ADDED = EVAL_DIR not in sys.path
if _ADDED:
    sys.path.insert(0, EVAL_DIR)
try:
    da = importlib.import_module("difficulty_audit")
    core = importlib.import_module("difficulty_audit_core")
    rep = importlib.import_module("difficulty_audit_report")
    runmod = importlib.import_module("difficulty_audit_run")
    RunResult = importlib.import_module("model_watch_values").RunResult
finally:
    if _ADDED:
        sys.path.remove(EVAL_DIR)

MODEL = "claude-opus-5-6"


def write_case(root: Path, corpus: str, case: str, tags: tuple[str, ...] = ()) -> None:
    tree, folder = corpus.split("/")
    base = root / core.TREES[tree] / folder / case
    (base / "graders").mkdir(parents=True)
    head = f'---\nname: "{folder}.{case}"\ntags: {json.dumps(list(tags))}\n---\n\nDo it.\n'
    (base / "prompt.md").write_text(head, encoding="utf-8")
    (base / "graders" / "judge.md").write_text("judge", encoding="utf-8")
    (base / "decision.json").write_text("{}", encoding="utf-8")


def make_repo(root: Path, skills: int = 4, agents: int = 1) -> Path:
    for index in range(1, skills + 1):
        write_case(root, "skills/alpha", f"S{index}")
    for index in range(1, agents + 1):
        write_case(root, "agents/beta", f"S{index}")
    return root


def host_run(
    *, passed: bool = True, at: str = "2026-12-24T01:00:00Z", **extra: str | bool | None
) -> dict:
    base = {"passed": passed, "startedAt": at, "error": None, "costUsd": 0.1, "judgeCostUsd": 0.01}
    return base | extra


def host_result(
    cases: dict[str, list[dict]], model: str = MODEL, **extra: str | bool | None
) -> dict:
    # Keys of `cases` are `<folder>/<case>`.
    rows = [{"dir": f"evals/{key}", "arms": {"with": runs}} for key, runs in cases.items()]
    base = {
        "startedAt": "2026-12-24T01:00:00Z",
        "claudeVersion": "2.1.358",
        "partial": False,
        "suite": {"modelOverride": model, "judgeModel": "claude-sonnet-5-5"},
        "cases": rows,
    }
    return base | extra


def write_result(run_dir: Path, tree: str, result: dict) -> Path:
    path = run_dir / tree / "result.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(result), encoding="utf-8")
    return run_dir


class FakeRunner:
    """Stands in for `evals/skills/run.py`: it builds the root and writes a canned result."""

    EXIT_CONFIG = 2

    def __init__(
        self,
        code: int = 3,
        timed_out: str | None = None,
        *,
        partial: bool = False,
        reason: str | None = "cost ceiling",
        error: str | None = None,
        silent: bool = False,
    ) -> None:
        self.code, self.timed_out, self.partial = code, timed_out, partial
        self.error, self.silent, self.reason = error, silent, reason
        self.calls: list[list[str]] = []
        self.roots: list[Path] = []
        self.ledgers: list[Path] = []

    def run_pass(self, argv, *, build, ledger):
        self.calls.append(argv)
        out = Path(argv[argv.index("--out") + 1])
        self.ledgers.append(ledger)
        self.roots.append(build(self.repo, out))
        folders = [p.parent.relative_to(out / "root/evals") for p in out.rglob("prompt.md")]
        cases = {str(folder): [host_run(error=self.error)] for folder in folders}
        result = host_result(cases, partial=self.partial)
        if self.partial and self.reason:
            result["partialReason"] = self.reason
        if not self.silent:
            (out / "result.json").write_text(json.dumps(result), encoding="utf-8")
        return self.code, self.timed_out

    repo = Path()


class FakeGh:
    """Answers `gh issue list` with the given titles and records each call."""

    def __init__(self, listing: str = "[]", milestones: str = "") -> None:
        self.listing, self.milestones = listing, milestones
        self.calls: list[list[str]] = []

    def __call__(self, argv) -> str:
        self.calls.append(list(argv))
        if list(argv)[:2] == ["issue", "list"]:
            return self.listing
        if "api" in argv:
            return self.milestones
        return "https://github.com/o/r/issues/1\n" if list(argv)[:2] == ["issue", "create"] else ""

    def created(self) -> list[list[str]]:
        return [c for c in self.calls if c[:2] == ["issue", "create"]]
