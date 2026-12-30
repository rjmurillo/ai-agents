"""The skill rewrite gate on agents (ADR-057 Amendment 2026-12-01 item 4).

Each test builds a throwaway git repository whose ``src/claude`` holds two agents and a skill,
and whose ``evals/agents/qa/`` holds a case tree. The receipt hashes come from the skillopt
writer functions run on the working tree, so a drift between the writer and the gate shows up
as a failed pass, not as a test that restates the gate.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import sys
from pathlib import Path
from typing import TypeAlias

import pytest

from tests.validation.skill_rewrite_helpers import (
    CLAUDE_VERSION,
    JUDGE,
    cases_mod,
    checker,
    commit,
    git,
    run_python,
    skills_mod,
    write,
)

# The helpers put the skillopt scripts on sys.path when they import the gate modules.
writer = importlib.import_module("_skillopt_evidence_receipt")
agent_writer = importlib.import_module("_skillopt_agent_receipt")
rows_mod = importlib.import_module("skill_rewrite_agent_rows")
passes_mod = importlib.import_module("skill_rewrite_passes")

Json: TypeAlias = "str | int | float | bool | list[Json] | dict[str, Json]"
AGENT = "qa"
AGENT_FILE = f"src/claude/agents/{AGENT}.md"
CASES = f"evals/agents/{AGENT}"
EVID = f"evals/agent-rewrites/{AGENT}"
ROOT = Path(__file__).resolve().parents[2]
EDITED = "qa agent, edited\n"


def _write_cases(root: Path, n: int = 8) -> None:
    for i in range(1, n + 1):
        base = f"{CASES}/verdict-S{i}"
        write(root, f"{base}/prompt.md", f'---\nname: "{AGENT}.verdict-S{i}"\n---\nTask {i}.\n')
        write(root, f"{base}/graders/rx.md", '---\ntype: "regex"\nweight: 1\n---\nok\n')
        write(root, f"{base}/graders/judge.md", '---\ntype: "llm"\nweight: 1\n---\nGood.\n')


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path)


def make_repo(tmp_path: Path) -> Path:
    """A git repository on branch ``feature`` with two agents, a skill, and the qa cases.

    Returns:
        The repository root.
    """
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    write(root, "src/claude/.claude-plugin/plugin.json", "{}")
    write(root, AGENT_FILE, "qa agent\n")
    write(root, "src/claude/agents/critic.md", "critic agent\n")
    write(root, "src/claude/skills/demo/SKILL.md", "---\nname: demo\n---\nDemo.\n")
    _write_cases(root)
    commit(root, "base")
    git(root, "checkout", "-q", "-b", "feature")
    return root


def _agg(stamp: int = 0, runs: int = 3, *, extra: Json | None = None) -> dict[str, Json]:
    run: Json = {
        "graders": [
            {"name": "rx", "passed": True, "weight": 1, "scored": True},
            {"name": "judge", "passed": True, "weight": 1, "scored": True},
        ],
        "skilloptClass": "genuine",
    }
    cases: list[Json] = [
        {
            "name": f"{AGENT}.verdict-S{i}",
            "arms": {"with": [run] * runs + ([extra] if extra else [])},
        }
        for i in range(1, 9)
    ]
    return {
        "schemaVersion": "1",
        "claudeVersion": CLAUDE_VERSION,
        "startedAt": f"2026-12-01T10:{stamp:02d}:00.000Z",
        "partial": False,
        "suite": {"ablation": "none", "judgeModel": JUDGE},
        "cases": cases,
        "aggregates": {"overallScore": 1.0},
    }


def _surface_of(text: str) -> str:
    row = [f"{AGENT}.md", hashlib.sha256(text.encode()).hexdigest()]
    return writer.canonical_sha256([row])


def _receipt(
    root: Path, agg: dict[str, Json], kind: str, surface: str, **over: str
) -> dict[str, Json]:
    """Build a receipt whose tree hash is the writer's own, run on the working tree.

    Returns:
        The receipt fields.
    """
    tree = agent_writer.surface_hashes(AGENT, None, str(root / AGENT_FILE))[1]
    case_tree = cases_mod.read_tree(skills_mod.Git(root), "HEAD", AGENT, "evals/agents")
    receipt: dict[str, Json] = {
        "schema": 2,
        "skill": AGENT,
        "prompt_surface_sha256": surface,
        "skill_tree_sha256": tree,
        "cases_sha256": cases_mod.corpus_sha256(case_tree),
        "split_fingerprint": cases_mod.split_fingerprint(case_tree),
        "base_commit": git(root, "rev-parse", "main"),
        "claude_version": CLAUDE_VERSION,
        "served_model": "claude-opus-5-5",
        "served_model_verified": True,
        "ablation": "none",
        "runs": 24,
        "aggregate_sha256": writer.canonical_sha256(agg),
        "gate": {"verdict": "PASS"},
        "trust": {
            "floor": {"valid": True, "floor": 0.1},
            "probe": {"passed": True},
            "oracle": {"ok": True},
        },
        "cost_usd": 1.0,
        "judge_model": JUDGE,
        "pass_kind": kind,
    }
    receipt.update(over)
    return receipt


def _write_pass(root: Path, name: str, agg: dict[str, Json], receipt: dict[str, Json]) -> None:
    write(root, f"{EVID}/{name}/aggregate-result.json", json.dumps(agg))
    write(root, f"{EVID}/{name}/receipt.json", json.dumps(receipt))


def _edit_agent(root: Path, text: str) -> None:
    write(root, AGENT_FILE, text)
    commit(root, "edit agent")


def _evidence(root: Path, stamp: int = 0) -> None:
    """Commit a baseline on the main agent text and a candidate on the head agent text."""
    head_text = (root / AGENT_FILE).read_text(encoding="utf-8")
    base, cand = _agg(stamp), _agg(stamp + 1)
    base_receipt = _receipt(root, base, "baseline", _surface_of("qa agent\n"))
    cand_receipt = _receipt(root, cand, "candidate", _surface_of(head_text))
    _write_pass(root, f"pass-{stamp}-base", base, base_receipt)
    _write_pass(root, f"pass-{stamp + 1}-cand", cand, cand_receipt)
    commit(root, "evidence")


def _run(root: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    code = checker.main(["--repo-root", str(root), "--base-ref", "main"])
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def _tree(root: Path) -> str:
    rows = rows_mod.plugin_rows(skills_mod.Git(root), "HEAD")
    return rows_mod.agent_tree_sha256(rows, AGENT)


# The gate hashes git blobs. The writer hashes the working tree. They must agree.


def test_the_surface_hash_matches_the_writer(repo: Path) -> None:
    mine = rows_mod.agent_prompt_surface_sha256(skills_mod.Git(repo), "HEAD", AGENT)
    theirs = agent_writer.surface_hashes(AGENT, None, str(repo / AGENT_FILE))[0]
    if mine != theirs:
        pytest.fail(f"gate {mine} differs from writer {theirs}")


def test_the_tree_hash_matches_the_writer(repo: Path) -> None:
    mine = _tree(repo)
    theirs = agent_writer.surface_hashes(AGENT, None, str(repo / AGENT_FILE))[1]
    if mine != theirs:
        pytest.fail(f"gate {mine} differs from writer {theirs}")


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs Developer Mode on Windows")
def test_the_gate_refuses_a_nonregular_plugin_input(repo: Path) -> None:
    (repo / "src/claude/skills/demo/link.md").symlink_to(repo / AGENT_FILE)
    commit(repo, "link")
    with pytest.raises(skills_mod.GitError, match="non-regular tracked inputs"):
        _tree(repo)


def test_an_agent_edit_keeps_the_tree_and_a_sibling_edit_moves_it(repo: Path) -> None:
    before = _tree(repo)
    _edit_agent(repo, EDITED)
    if _tree(repo) != before:
        pytest.fail("an agent edit moved the tree hash")
    write(repo, "src/claude/agents/critic.md", "critic, edited\n")
    commit(repo, "sibling")
    if _tree(repo) == before:
        pytest.fail("a sibling agent edit left the tree hash unchanged")


def test_each_subject_reads_only_its_own_paths() -> None:
    paths = {"src/claude/skills/demo/SKILL.md": "M", "src/claude/agents/qa.md": "M"}
    if checker.skill_names(paths) != {"demo"}:
        pytest.fail("the skill subject picked up an agent path")
    if checker.skill_names(paths, checker.AGENT) != {"qa"}:
        pytest.fail("the agent subject missed the rendered agent file")


@pytest.mark.parametrize(
    "path",
    [
        "evals/agents/_trust/cases/oracle/prompt.md",
        "evals/agents/run.py",
        "evals/agents/qa/notes.md",
    ],
)
def test_a_path_outside_the_agent_patterns_names_no_agent(path: str) -> None:
    if checker.skill_names({path: "M"}, checker.AGENT):
        pytest.fail(f"{path} named an agent")


def test_every_module_the_gate_and_both_runners_load_is_a_judge_path() -> None:
    probe = (
        "import importlib, importlib.util, sys\n"
        "from pathlib import Path\n"
        "root = Path.cwd().resolve()\n"
        "sys.path.insert(0, 'scripts/validation')\n"
        "import check_skill_rewrite_evidence, checks_common\n"
        "def load(rel, name):\n"
        "    spec = importlib.util.spec_from_file_location(name, root / rel)\n"
        "    mod = importlib.util.module_from_spec(spec)\n"
        "    sys.modules[name] = mod\n"
        "    spec.loader.exec_module(mod)\n"
        "    return mod\n"
        "skills = load('evals/skills/run.py', 'probe_skills_run')\n"
        "agents = load('evals/agents/run.py', 'probe_agents_run')\n"
        "skills._skillopt()\n"
        "sys.path.insert(0, str(agents.aggregate.SKILLOPT_SCRIPTS))\n"
        "importlib.import_module('_skillopt_trust')\n"
        "agents.owner_read_refusal(root, None, trust=False)\n"
        "for m in list(sys.modules.values()):\n"
        "    f = getattr(m, '__file__', None)\n"
        "    if not f:\n"
        "        continue\n"
        "    p = Path(f).resolve()\n"
        "    if p.is_relative_to(root) and not {'.venv', 'site-packages'} & set(p.parts):\n"
        "        print(p.relative_to(root).as_posix())\n"
    )
    out = run_python(probe, ROOT).split()
    if not out:
        pytest.fail("the probe found no repo modules")
    missing = sorted(p for p in out if not p.startswith(checker.JUDGE_PATHS))
    if missing:
        pytest.fail(f"modules the gate loads that no judge path covers: {missing}")


@pytest.mark.parametrize(
    "path",
    [
        "evals/skills/run.py",
        "evals/agents/run.py",
        "evals/agents/run_aggregate.py",
        "evals/agents/run_args.py",
        "evals/agents/run_guards.py",
        "evals/agents/run_host_temp.py",
        "evals/agents/run_probe.py",
        "evals/agents/_trust/agents/zz-probe.md",
    ],
)
def test_the_runners_and_the_agent_trust_inputs_are_judge_paths(path: str) -> None:
    if not path.startswith(checker.JUDGE_PATHS):
        pytest.fail(f"{path} is not a judge path")


def test_a_case_path_is_not_a_judge_path() -> None:
    if f"{CASES}/verdict-S1/prompt.md".startswith(checker.JUDGE_PATHS):
        pytest.fail("a case file is a judge path, so no case could change with its agent")
