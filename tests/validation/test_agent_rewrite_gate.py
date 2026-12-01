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
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.validation.skill_rewrite_helpers import (
    CLAUDE_VERSION,
    JUDGE,
    cases_mod,
    checker,
    commit,
    git,
    skills_mod,
    write,
)

# The helpers put the skillopt scripts on sys.path when they import the gate modules.
writer = importlib.import_module("_skillopt_evidence_receipt")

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


def _agg(stamp: int = 0) -> dict[str, Any]:
    run = {
        "graders": [
            {"name": "rx", "passed": True, "weight": 1, "scored": True},
            {"name": "judge", "passed": True, "weight": 1, "scored": True},
        ]
    }
    cases = [
        {"name": f"{AGENT}.verdict-S{i}", "arms": {"with": [run, run, run]}} for i in range(1, 9)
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
    root: Path, agg: dict[str, Any], kind: str, surface: str, **over: Any
) -> dict[str, Any]:
    """A receipt whose tree hash is the writer's own, run on the working tree."""
    plugin = root / "src/claude"
    tree = writer.agent_tree_sha256(plugin, plugin / "agents" / f"{AGENT}.md")
    case_tree = cases_mod.read_tree(skills_mod.Git(root), "HEAD", AGENT, "evals/agents")
    receipt: dict[str, Any] = {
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
        "trust": {"floor": {"valid": True}, "probe": {"passed": True}, "oracle": {"ok": True}},
        "cost_usd": 1.0,
        "judge_model": JUDGE,
        "pass_kind": kind,
    }
    receipt.update(over)
    return receipt


def _write_pass(root: Path, name: str, agg: dict[str, Any], receipt: dict[str, Any]) -> None:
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


def _context(root: Path) -> Any:
    return checker.Context(skills_mod.Git(root), "main", "HEAD", "main", [], checker.AGENT)


class TestHashParity:
    """The gate hashes git blobs. The writer hashes the working tree. They must agree."""

    def test_the_surface_hash_matches_the_writer(self, repo: Path) -> None:
        mine = checker.agent_prompt_surface_sha256(skills_mod.Git(repo), "HEAD", AGENT)
        theirs = writer.agent_prompt_surface_sha256(repo / AGENT_FILE)
        if mine != theirs:
            pytest.fail(f"gate {mine} differs from writer {theirs}")

    def test_the_tree_hash_matches_the_writer(self, repo: Path) -> None:
        mine = checker.agent_tree_sha256(_context(repo), "HEAD", AGENT)
        theirs = writer.agent_tree_sha256(repo / "src/claude", repo / AGENT_FILE)
        if mine != theirs:
            pytest.fail(f"gate {mine} differs from writer {theirs}")

    def test_a_symlink_is_left_out_by_both(self, repo: Path) -> None:
        (repo / "src/claude/skills/demo/link.md").symlink_to(repo / AGENT_FILE)
        commit(repo, "link")
        mine = checker.agent_tree_sha256(_context(repo), "HEAD", AGENT)
        if mine != writer.agent_tree_sha256(repo / "src/claude", repo / AGENT_FILE):
            pytest.fail("the gate and the writer disagree about a symlink")

    def test_an_agent_edit_keeps_the_tree_and_a_sibling_edit_moves_it(self, repo: Path) -> None:
        before = checker.agent_tree_sha256(_context(repo), "HEAD", AGENT)
        _edit_agent(repo, EDITED)
        if checker.agent_tree_sha256(_context(repo), "HEAD", AGENT) != before:
            pytest.fail("an agent edit moved the tree hash")
        write(repo, "src/claude/agents/critic.md", "critic, edited\n")
        commit(repo, "sibling")
        if checker.agent_tree_sha256(_context(repo), "HEAD", AGENT) == before:
            pytest.fail("a sibling agent edit left the tree hash unchanged")


class TestAgentGate:
    def test_an_agent_edit_without_evidence_fails_closed(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _edit_agent(repo, EDITED)
        code, out = _run(repo, capsys)
        if code != 1 or f"the rendered agent file {AGENT_FILE} changes" not in out:
            pytest.fail(f"exit {code}\n{out}")
        if "no pass directory added by this change" not in out:
            pytest.fail(out)

    def test_a_baseline_run_on_the_edited_agent_text_is_refused(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _edit_agent(repo, EDITED)
        base, cand = _agg(0), _agg(1)
        for name, agg, kind in (("b", base, "baseline"), ("c", cand, "candidate")):
            _write_pass(repo, name, agg, _receipt(repo, agg, kind, _surface_of(EDITED)))
        commit(repo, "baseline on the head text")
        code, out = _run(repo, capsys)
        if code != 1 or "no whole-corpus baseline pass holds the merge-base agent file" not in out:
            pytest.fail(f"exit {code}\n{out}")

    def test_an_agent_edit_with_matching_evidence_passes(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _edit_agent(repo, EDITED)
        _evidence(repo)
        code, out = _run(repo, capsys)
        if code != 0 or "agent qa is gated" not in out:
            pytest.fail(f"exit {code}\n{out}")

    def test_an_agent_with_no_case_tree_is_not_gated(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        write(repo, "src/claude/agents/critic.md", "critic, edited\n")
        commit(repo, "critic")
        code, out = _run(repo, capsys)
        if (
            code != 0
            or "agent critic is not gated: evals/agents/critic/ holds no case tree" not in out
        ):
            pytest.fail(f"exit {code}\n{out}")

    def test_an_agent_under_the_gated_floor_fails_with_a_named_reason(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        git(repo, "checkout", "-q", "main")
        git(repo, "rm", "-rq", f"{CASES}/verdict-S8")
        commit(repo, "seven cases")
        git(repo, "checkout", "-q", "-B", "feature")
        _edit_agent(repo, EDITED)
        code, out = _run(repo, capsys)
        if code != 1 or "holds 7 gated cases, at least 8 needed" not in out:
            pytest.fail(f"exit {code}\n{out}")

    def test_touching_the_agent_evidence_root_gates_without_an_agent_edit(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        write(repo, f"{EVID}/note.txt", "x")
        commit(repo, "declare")
        code, out = _run(repo, capsys)
        if code != 1 or f"the branch changes {EVID}/" not in out:
            pytest.fail(f"exit {code}\n{out}")

    def test_a_case_edit_alone_is_not_a_trigger(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        write(repo, f"{CASES}/verdict-S1/prompt.md", '---\nname: "qa.verdict-S1"\n---\nNew.\n')
        commit(repo, "case")
        code, out = _run(repo, capsys)
        if code != 0 or "agent qa is not gated" not in out:
            pytest.fail(f"exit {code}\n{out}")

    def test_a_gated_change_may_not_also_change_the_agent_runner(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _edit_agent(repo, EDITED)
        _evidence(repo)
        write(repo, "evals/agents/run.py", "# loosened\n")
        commit(repo, "runner")
        out = _run(repo, capsys)[1]
        if "may not also change ['evals/agents/run.py']" not in out:
            pytest.fail(out)

    def test_a_second_edit_needs_its_own_passes(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _edit_agent(repo, EDITED)
        _evidence(repo)
        _edit_agent(repo, "qa agent, edited twice\n")
        code, out = _run(repo, capsys)
        if code != 1 or "no whole-corpus candidate pass holds the head agent file" not in out:
            pytest.fail(f"exit {code}\n{out}")

    def test_a_skill_edit_after_the_passes_leaves_the_agent_evidence_stale(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _edit_agent(repo, EDITED)
        _evidence(repo)
        write(repo, "src/claude/skills/demo/SKILL.md", "---\nname: demo\n---\nEdited.\n")
        commit(repo, "skill")
        code, out = _run(repo, capsys)
        if code != 1:
            pytest.fail(f"a plugin tree change left the evidence valid\n{out}")

    def test_a_skill_receipt_copied_under_the_agent_root_fails_the_hash_check(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _edit_agent(repo, EDITED)
        git_ = skills_mod.Git(repo)
        skill_dir = "src/claude/skills/demo"
        for name, stamp, kind, ref in (("b", 0, "baseline", "main"), ("c", 1, "candidate", "HEAD")):
            agg = _agg(stamp)
            surface = checker.prompt_surface_sha256(git_, ref, skill_dir)
            tree = checker.skill_tree_sha256(git_, ref, skill_dir)
            _write_pass(repo, name, agg, _receipt(repo, agg, kind, surface, skill_tree_sha256=tree))
        commit(repo, "copied skill receipts")
        code, out = _run(repo, capsys)
        if code != 1 or "no whole-corpus" not in out:
            pytest.fail(f"a skill receipt cleared an agent gate: exit {code}\n{out}")


class TestSubjects:
    def test_each_subject_reads_only_its_own_paths(self) -> None:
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
    def test_a_path_outside_the_agent_patterns_names_no_agent(self, path: str) -> None:
        if checker.skill_names({path: "M"}, checker.AGENT):
            pytest.fail(f"{path} named an agent")


class TestJudgePaths:
    def test_every_module_the_gate_and_both_runners_load_is_a_judge_path(self) -> None:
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
            "sys.path.insert(0, str(agents.SKILLOPT_SCRIPTS))\n"
            "importlib.import_module('_skillopt_trust')\n"
            "for m in list(sys.modules.values()):\n"
            "    f = getattr(m, '__file__', None)\n"
            "    if not f:\n"
            "        continue\n"
            "    p = Path(f).resolve()\n"
            "    if p.is_relative_to(root) and not {'.venv', 'site-packages'} & set(p.parts):\n"
            "        print(p.relative_to(root).as_posix())\n"
        )
        out = subprocess.run(
            [sys.executable, "-c", probe],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=120,
        ).stdout.split()
        if not out:
            pytest.fail("the probe found no repo modules")
        missing = sorted(p for p in out if not p.startswith(checker._JUDGE_PATHS))
        if missing:
            pytest.fail(f"modules the gate loads that no judge path covers: {missing}")

    @pytest.mark.parametrize(
        "path",
        ["evals/skills/run.py", "evals/agents/run.py", "evals/agents/_trust/agents/zz-probe.md"],
    )
    def test_the_runners_and_the_agent_trust_inputs_are_judge_paths(self, path: str) -> None:
        if not path.startswith(checker._JUDGE_PATHS):
            pytest.fail(f"{path} is not a judge path")

    def test_a_case_path_is_not_a_judge_path(self) -> None:
        if f"{CASES}/verdict-S1/prompt.md".startswith(checker._JUDGE_PATHS):
            pytest.fail("a case file is a judge path, so no case could change with its agent")


class TestSecuritySplit:
    def test_the_security_agent_holds_every_case_in_one_split_with_the_tier(self) -> None:
        directory = ROOT / "evals/agents/security"
        data = json.loads((directory / "split.json").read_text(encoding="utf-8"))
        ids = sorted(p.name for p in directory.iterdir() if p.is_dir())
        if data != {"tier": "security", "splits": {"all": ids}}:
            pytest.fail(f"split.json does not hold every case in one split: {data}")

    def test_the_tier_reaches_the_case_tree(self, repo: Path) -> None:
        ids = [f"verdict-S{i}" for i in range(1, 9)]
        write(repo, f"{CASES}/split.json", json.dumps({"tier": "security", "splits": {"all": ids}}))
        commit(repo, "split")
        tree = cases_mod.read_tree(skills_mod.Git(repo), "HEAD", AGENT, "evals/agents")
        if tree.tier != "security" or tree.problems:
            pytest.fail(f"tier {tree.tier}, problems {tree.problems}")

    def test_a_split_that_misses_a_case_is_a_problem(self, repo: Path) -> None:
        write(
            repo,
            f"{CASES}/split.json",
            json.dumps({"tier": "security", "splits": {"all": ["verdict-S1"]}}),
        )
        commit(repo, "split")
        tree = cases_mod.read_tree(skills_mod.Git(repo), "HEAD", AGENT, "evals/agents")
        if not tree.problems:
            pytest.fail("an incomplete split passed")
