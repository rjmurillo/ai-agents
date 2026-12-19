"""Shared fixture repository for the skill rewrite evidence check tests.

Each test builds a throwaway git repository with a ``main`` branch and a
``feature`` branch, then runs the check against ``main``. Aggregates are built in
the host ``claude plugin eval --json`` shape the gate reads.
"""

from __future__ import annotations

import importlib.util
import itertools
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

_VALIDATION = Path(__file__).resolve().parents[2] / "scripts" / "validation"
if str(_VALIDATION) not in sys.path:
    sys.path.insert(0, str(_VALIDATION))

import check_skill_rewrite_evidence as checker
import skill_rewrite_cases as cases_mod
import skill_rewrite_receipt as receipt_mod
import skill_rewrite_skills as skills_mod
from _skillopt_evidence_receipt import canonical_sha256

__all__ = [
    "CASES",
    "RUNNER",
    "EVID",
    "MOVED",
    "REF",
    "SKILL",
    "_VALIDATION",
    "cases_mod",
    "checker",
    "commit",
    "commit_evidence",
    "driver_change",
    "expect_clean",
    "expect_findings",
    "extra_pass",
    "git",
    "on_main",
    "receipt_mod",
    "repo",
    "run",
    "run_gated",
    "skill_md",
    "skills_mod",
    "pass_receipt",
    "aggregate",
    "write",
    "write_pass",
]


def _load_runner() -> object:
    """The label-match runner, kept only to pin that the prompt surface text is the same."""
    path = _VALIDATION.parent / "eval" / "eval-prompt-change.py"
    sys.path.insert(0, str(path.parent))
    try:
        spec = importlib.util.spec_from_file_location("eval_prompt_change", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(path.parent))
    return module


RUNNER: Any = _load_runner()
SKILL = "src/claude/skills/demo/SKILL.md"
REF = "src/claude/skills/demo/references/detail.md"
CASES = "evals/skills/demo"
EVID = "evals/skill-rewrites/demo"
MOVED = [f"Moved line number {i} carries enough text to count as a move." for i in range(4)]
CLAUDE_VERSION = "2.1.332"
JUDGE = "haiku"


def _stdout(cmd: list[str], cwd: Path | None = None) -> str:
    return subprocess.run(
        cmd,
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    ).stdout


def git(root: Path, *args: str) -> str:
    return _stdout(["git", "-C", str(root), "-c", "commit.gpgsign=false", *args]).strip()


def run_python(code: str, cwd: Path) -> str:
    """Run *code* in a fresh interpreter, so its imports start from an empty module table.

    Returns:
        The standard output of the run.
    """
    return _stdout([sys.executable, "-c", code], cwd)


def skill_md(shape: str | None = None, body: str = "Body.", tools: str = "Read") -> str:
    meta = f"metadata:\n  shape: {shape}\n" if shape else ""
    return f"---\nname: demo\nallowed-tools: {tools}\n{meta}---\n\n# Demo\n\n{body}\n"


TRUST_PROMPT = (
    '---\nname: "trust.oracle"\ndescription: "Harness trust control."\ntags: ["trust"]\n'
    'model: "haiku"\nmax_turns: 2\nallowed_tools: []\nartifact_publish: false\n---\n'
    "Write one short hello sentence.\n"
)
TRUST_PROBE = "---\nname: zz-probe\ndescription: Harness trust probe.\n---\nYou are a probe.\n"
VERDICT_PROMPT = TRUST_PROMPT.replace(
    "allowed_tools: []", 'allowed_tools: ["Skill", "Read", "Glob", "Grep"]'
)


def write(root: Path, rel: str, text: str | bytes) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_text(text, encoding="utf-8")


def write_cases(root: Path, n: int = 8, *, deterministic: bool = True) -> None:
    for i in range(1, n + 1):
        base = f"{CASES}/S{i}"
        write(root, f"{base}/prompt.md", f'---\nname: "demo.S{i}"\n---\nDo task {i}.\n')
        kind = "regex" if deterministic else "llm"
        write(root, f"{base}/graders/rx.md", f'---\ntype: "{kind}"\nweight: 1\n---\nok\n')
        write(root, f"{base}/graders/judge.md", '---\ntype: "llm"\nweight: 1\n---\nGood.\n')


def commit(root: Path, msg: str) -> str:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", msg)
    return git(root, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    write(root, SKILL, skill_md(body="\n".join(MOVED)))
    write(root, REF, "Reference.\n")
    write_cases(root)
    demo = "class TestX:\n    def test_replaces(self):\n        pass\n"
    write(root, "tests/skills/demo/test_demo.py", demo)
    commit(root, "base")
    git(root, "checkout", "-q", "-b", "feature")
    return root


def _run_dict(token: str) -> dict[str, Any]:
    """One with-arm run. P pass, F fail, T aborted, U expected grader unscored."""
    scored = token != "U"
    ok = token == "P"
    run: dict[str, Any] = {
        "graders": [
            {"name": "rx", "passed": ok, "weight": 1, "scored": scored},
            {"name": "judge", "passed": True, "weight": 1, "scored": True},
        ]
    }
    if token == "T":
        run["aborted"] = True
    return run


_CLOCK = itertools.count()


def aggregate(table: dict[str, str] | None = None, n: int = 8, **over: Any) -> dict[str, Any]:
    """A host result for cases S1..Sn. *table* maps a case id to a run pattern such as ``PPF``.

    Each call stamps a later ``startedAt`` than the one before, as the host does.
    """
    table = table or {}
    cases: list[dict[str, Any]] = []
    for i in range(1, n + 1):
        runs = [_run_dict(t) for t in table.get(f"S{i}", "PPP")]
        cases.append({"name": f"demo.S{i}", "arms": {"with": runs}})
    scores = []
    for case in cases:
        per_run = [
            sum(g["weight"] for g in r["graders"] if g["scored"] and g["passed"])
            / sum(g["weight"] for g in r["graders"] if g["scored"])
            for r in case["arms"]["with"]
        ]
        scores.append(sum(per_run) / len(per_run))
    doc: dict[str, Any] = {
        "schemaVersion": "1",
        "claudeVersion": CLAUDE_VERSION,
        "startedAt": f"2026-11-28T10:{next(_CLOCK) % 60:02d}:00.000Z",
        "partial": False,
        "suite": {"ablation": "none", "judgeModel": JUDGE},
        "cases": cases,
        "aggregates": {"overallScore": sum(scores) / len(scores)},
    }
    doc.update(over)
    return doc


def pass_receipt(
    root: Path,
    git_: Any,
    ref: str,
    agg: dict[str, Any],
    kind: str,
    **over: Any,
) -> dict[str, Any]:
    """A schema-2 receipt in the shape the skillopt adapter writes, bound to *agg*."""
    tree = cases_mod.read_tree(git_, "HEAD", "demo")
    skill_dir = "src/claude/skills/demo"
    receipt: dict[str, Any] = {
        "schema": 2,
        "skill": "demo",
        "prompt_surface_sha256": checker.prompt_surface_sha256(git_, ref, skill_dir),
        "skill_tree_sha256": checker.skill_tree_sha256(git_, ref, skill_dir),
        "cases_sha256": cases_mod.corpus_sha256(tree),
        "split_fingerprint": cases_mod.split_fingerprint(tree),
        "base_commit": git(root, "rev-parse", "main"),
        "claude_version": CLAUDE_VERSION,
        "served_model": "claude-opus-5-5",
        "served_model_verified": True,
        "ablation": "none",
        "runs": 6,
        "aggregate_sha256": canonical_sha256(agg),
        "gate": {"verdict": "PASS"},
        "trust": {
            "floor": {"valid": True, "floor": 0.1},
            "probe": {"passed": True},
            "oracle": {"ok": True},
        },
        "cost_usd": 1.5,
        "judge_model": JUDGE,
        "pass_kind": kind,
    }
    receipt.update(over)
    return receipt


def write_pass(root: Path, name: str, agg: dict[str, Any], receipt: dict[str, Any]) -> None:
    write(root, f"{EVID}/{name}/aggregate-result.json", json.dumps(agg))
    write(root, f"{EVID}/{name}/receipt.json", json.dumps(receipt))


def commit_evidence(
    root: Path,
    before: dict[str, str] | None = None,
    after: dict[str, str] | None = None,
    msg: str = "evidence",
    n: int = 8,
    **over: Any,
) -> str:
    """Commit a baseline pass and a candidate pass whose hashes match the trees.

    *over* overrides receipt fields on the candidate (deciding) pass only.
    """
    git_ = skills_mod.Git(root)
    base_agg, cand_agg = aggregate(before, n), aggregate(after, n)
    base_receipt = pass_receipt(root, git_, "main", base_agg, "baseline")
    cand_receipt = pass_receipt(root, git_, "HEAD", cand_agg, "candidate", **over)
    write_pass(root, "pass-0-baseline", base_agg, base_receipt)
    write_pass(root, "pass-1-candidate", cand_agg, cand_receipt)
    return commit(root, msg)


def run(root: Path, capsys: pytest.CaptureFixture[str], base: str = "main") -> tuple[int, str]:
    code = checker.main(["--repo-root", str(root), "--base-ref", base])
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def on_main(root: Path, files: dict[str, str], msg: str) -> None:
    """Commit *files* on main, then rebuild the feature branch from it."""
    git(root, "checkout", "-q", "main")
    for rel, text in files.items():
        write(root, rel, text)
    commit(root, msg)
    git(root, "checkout", "-q", "-B", "feature")


def driver_change(root: Path) -> None:
    """Make the skill a driver in its own commit, after the cases landed on main."""
    write(root, SKILL, skill_md("driver", body="\n".join(MOVED)))
    commit(root, "driver")


def run_gated(
    root: Path, capsys: pytest.CaptureFixture[str], evidence: bool = True
) -> tuple[int, str]:
    """Tag the skill a driver, optionally commit passing evidence, run the check."""
    driver_change(root)
    if evidence:
        commit_evidence(root)
    return run(root, capsys)


def extra_pass(
    root: Path,
    name: str,
    after: dict[str, str] | None = None,
    kind: str = "candidate",
    agg_over: dict[str, Any] | None = None,
    **over: Any,
) -> None:
    git_ = skills_mod.Git(root)
    agg = aggregate(after, 8, **(agg_over or {}))
    write_pass(root, name, agg, pass_receipt(root, git_, "HEAD", agg, kind, **over))
    commit(root, f"add {name}")


def expect_findings(code: int, out: str, *needles: str, absent: tuple[str, ...] = ()) -> None:
    """The gate exited 1, printed every needle, and printed none of *absent*."""
    missing = [n for n in needles if n not in out]
    present = [a for a in absent if a in out]
    if code != 1 or missing or present:
        pytest.fail(f"exit {code}, missing {missing}, unexpected {present}:\n{out}")


def expect_clean(code: int, out: str) -> None:
    """The gate exited 0."""
    if code != 0:
        pytest.fail(out)
