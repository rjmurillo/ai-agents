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
    """A git repository on branch ``feature`` with two agents, a skill, and the qa cases."""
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
    tree = writer.surface_hashes(AGENT, None, str(root / AGENT_FILE))[1]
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
        "trust": {"floor": {"valid": True}, "probe": {"passed": True}, "oracle": {"ok": True}},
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
    theirs = writer.surface_hashes(AGENT, None, str(repo / AGENT_FILE))[0]
    if mine != theirs:
        pytest.fail(f"gate {mine} differs from writer {theirs}")


def test_the_tree_hash_matches_the_writer(repo: Path) -> None:
    mine = _tree(repo)
    theirs = writer.surface_hashes(AGENT, None, str(repo / AGENT_FILE))[1]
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


def test_an_agent_edit_without_evidence_fails_closed(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _edit_agent(repo, EDITED)
    code, out = _run(repo, capsys)
    if code != 1 or f"the rendered agent file {AGENT_FILE} changes" not in out:
        pytest.fail(f"exit {code}\n{out}")
    if "no pass directory added by this change" not in out:
        pytest.fail(out)


def test_a_baseline_run_on_the_edited_agent_text_is_refused(
    repo: Path, capsys: pytest.CaptureFixture[str]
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
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _edit_agent(repo, EDITED)
    _evidence(repo)
    code, out = _run(repo, capsys)
    if code != 0 or "agent qa is gated" not in out:
        pytest.fail(f"exit {code}\n{out}")


@pytest.mark.parametrize(
    ("side", "extra_kind"),
    [
        ("", "aborted"),
        ("baseline", "aborted"),
        ("candidate", "aborted"),
        ("baseline", "unscored"),
        ("candidate", "unscored"),
        ("baseline", "duplicate"),
        ("candidate", "duplicate"),
    ],
)
def test_security_agent_requires_genuine_runs(
    repo: Path, capsys: pytest.CaptureFixture[str], side: str, extra_kind: str
) -> None:
    ids = [f"verdict-S{i}" for i in range(1, 9)]
    write(repo, f"{CASES}/split.json", json.dumps({"tier": "security", "splits": {"all": ids}}))
    commit(repo, "security tier")
    _edit_agent(repo, EDITED)
    grade: Json = {"name": "rx", "passed": True, "weight": 1, "scored": True}
    extras: dict[str, Json] = {
        "aborted": {"aborted": True, "graders": [grade], "skilloptClass": "timeout"},
        "unscored": {
            "graders": [{"name": "rx", "passed": True, "weight": 1}],
            "skilloptClass": "grader_error",
        },
        "duplicate": {"graders": [grade, grade], "skilloptClass": "grader_error"},
    }
    extra = extras[extra_kind]
    for name, kind, surface in (
        ("b", "baseline", _surface_of("qa agent\n")),
        ("c", "candidate", _surface_of(EDITED)),
    ):
        agg = _agg(0 if kind == "baseline" else 1, 5, extra=extra if side == kind else None)
        _write_pass(repo, name, agg, _receipt(repo, agg, kind, surface))
    commit(repo, "synthetic security evidence")
    code, out = _run(repo, capsys)
    if side:
        finding = (
            f"security tier has non-genuine runs in {side}"
            if extra_kind == "aborted"
            else "lacks explicit deterministic scoring evidence"
        )
        if code != 1 or finding not in out:
            pytest.fail(f"exit {code}\n{out}")
    elif code != 0:
        pytest.fail(f"exit {code}\n{out}")


@pytest.mark.parametrize("outcome", [1, "unknown"])
def test_security_agent_needs_a_boolean_outcome(repo: Path, outcome: Json) -> None:
    receipt = importlib.import_module("skill_rewrite_receipt")
    tree = cases_mod.read_tree(skills_mod.Git(repo), "HEAD", AGENT, "evals/agents")
    extra: Json = {"graders": [{"name": "rx", "passed": outcome, "weight": 1, "scored": True}]}
    _, problems = receipt.aggregate_stats(_agg(extra=extra), AGENT, tree, strict_scoring=True)
    if not any("lacks explicit deterministic scoring evidence" in p for p in problems):
        pytest.fail(f"invalid outcome was not refused: {problems}")


def test_security_agent_refuses_an_advisory_only_case(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_cases(repo, 9)
    git(repo, "add", "--", CASES)
    git(repo, "rm", "-f", f"{CASES}/verdict-S9/graders/rx.md")
    ids = [f"verdict-S{i}" for i in range(1, 10)]
    write(repo, f"{CASES}/split.json", json.dumps({"tier": "security", "splits": {"all": ids}}))
    commit(repo, "security case without deterministic grader")
    _edit_agent(repo, EDITED)
    code, out = _run(repo, capsys)
    if code != 1 or "security tier needs deterministic graders: verdict-S9" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_an_agent_with_no_case_tree_is_not_gated(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, "src/claude/agents/critic.md", "critic, edited\n")
    commit(repo, "critic")
    code, out = _run(repo, capsys)
    if code != 0 or "agent critic is not gated: evals/agents/critic/ holds no case tree" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_an_agent_under_the_gated_floor_fails_with_a_named_reason(
    repo: Path, capsys: pytest.CaptureFixture[str]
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
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, f"{EVID}/note.txt", "x")
    commit(repo, "declare")
    code, out = _run(repo, capsys)
    if code != 1 or f"the branch changes {EVID}/" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_a_case_edit_alone_is_not_a_trigger(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, f"{CASES}/verdict-S1/prompt.md", '---\nname: "qa.verdict-S1"\n---\nNew.\n')
    commit(repo, "case")
    code, out = _run(repo, capsys)
    if code != 0 or "agent qa is not gated" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_a_gated_change_may_not_also_change_the_agent_runner(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _edit_agent(repo, EDITED)
    _evidence(repo)
    write(repo, "evals/agents/run.py", "# loosened\n")
    commit(repo, "runner")
    out = _run(repo, capsys)[1]
    if "may not also change ['evals/agents/run.py']" not in out:
        pytest.fail(out)


def test_a_second_edit_needs_its_own_passes(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _edit_agent(repo, EDITED)
    _evidence(repo)
    _edit_agent(repo, "qa agent, edited twice\n")
    code, out = _run(repo, capsys)
    if code != 1 or "no whole-corpus candidate pass holds the head agent file" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_a_skill_edit_after_the_passes_leaves_the_agent_evidence_stale(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _edit_agent(repo, EDITED)
    _evidence(repo)
    write(repo, "src/claude/skills/demo/SKILL.md", "---\nname: demo\n---\nEdited.\n")
    commit(repo, "skill")
    code, out = _run(repo, capsys)
    if code != 1:
        pytest.fail(f"a plugin tree change left the evidence valid\n{out}")


def test_a_skill_receipt_copied_under_the_agent_root_fails_the_hash_check(
    repo: Path, capsys: pytest.CaptureFixture[str]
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
        "sys.path.insert(0, str(agents.SKILLOPT_SCRIPTS))\n"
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
    ["evals/skills/run.py", "evals/agents/run.py", "evals/agents/_trust/agents/zz-probe.md"],
)
def test_the_runners_and_the_agent_trust_inputs_are_judge_paths(path: str) -> None:
    if not path.startswith(checker.JUDGE_PATHS):
        pytest.fail(f"{path} is not a judge path")


def test_a_case_path_is_not_a_judge_path() -> None:
    if f"{CASES}/verdict-S1/prompt.md".startswith(checker.JUDGE_PATHS):
        pytest.fail("a case file is a judge path, so no case could change with its agent")


def test_the_security_agent_holds_every_case_in_one_split_with_the_tier() -> None:
    directory = ROOT / "evals/agents/security"
    data = json.loads((directory / "split.json").read_text(encoding="utf-8"))
    ids = sorted(p.name for p in directory.iterdir() if p.is_dir())
    if data != {"tier": "security", "splits": {"all": ids}}:
        pytest.fail(f"split.json does not hold every case in one split: {data}")


def test_the_tier_reaches_the_case_tree(repo: Path) -> None:
    ids = [f"verdict-S{i}" for i in range(1, 9)]
    write(repo, f"{CASES}/split.json", json.dumps({"tier": "security", "splits": {"all": ids}}))
    commit(repo, "split")
    tree = cases_mod.read_tree(skills_mod.Git(repo), "HEAD", AGENT, "evals/agents")
    if tree.tier != "security" or tree.problems:
        pytest.fail(f"tier {tree.tier}, problems {tree.problems}")


def test_a_split_that_misses_a_case_is_a_problem(repo: Path) -> None:
    write(
        repo,
        f"{CASES}/split.json",
        json.dumps({"tier": "security", "splits": {"all": ["verdict-S1"]}}),
    )
    commit(repo, "split")
    tree = cases_mod.read_tree(skills_mod.Git(repo), "HEAD", AGENT, "evals/agents")
    if not tree.problems:
        pytest.fail("an incomplete split passed")


@pytest.mark.parametrize(
    ("model", "verified", "aggregate", "valid"),
    [
        ("model-a", True, {}, True),
        ("model-a", False, {"pinned_model": "model-a"}, True),
        ("model-a", False, {"pinned_model": "model-b"}, False),
        ("model-a", False, {}, False),
        ("model-a", False, {"pinned_model": None}, False),
        (None, True, {}, False),
        ("", True, {}, False),
        ("  ", True, {}, False),
        (42, True, {}, False),
    ],
)
def test_agent_model_provenance(model: Json, verified: bool, aggregate: dict, valid: bool) -> None:
    receipt = {"served_model": model, "served_model_verified": verified}
    assert (not writer.agent_model_findings(receipt, aggregate)) is valid


@pytest.mark.parametrize("verified", [True, False])
def test_agent_model_verification_comparability(verified: bool) -> None:
    receipt = {
        "served_model": "model-a",
        "served_model_verified": verified,
        "judge_model": "judge-a",
        "claude_version": "1",
        "ablation": "none",
    }
    base = passes_mod.Pass("baseline", receipt, {"startedAt": "2026-01-01T00:00:00Z"})
    candidate = passes_mod.Pass("candidate", dict(receipt), {"startedAt": "2026-01-01T00:01:00Z"})
    assert passes_mod.comparable_findings(base, candidate, agent=True) == []
    candidate.receipt["served_model_verified"] = not verified
    assert passes_mod.comparable_findings(base, candidate, agent=True) == [
        "baseline and deciding pass differ in served_model_verified"
    ]
    assert passes_mod.comparable_findings(base, candidate, agent=False) == []
    candidate.receipt.update(served_model="model-b", served_model_verified=verified)
    assert passes_mod.comparable_findings(base, candidate, agent=True) == [
        "baseline and deciding pass differ in served_model: 'model-a' vs 'model-b'"
    ]


@pytest.mark.parametrize(
    ("pin", "verified", "expected_code", "message"),
    [
        ("model-a", False, 0, "unverified pinned-model fallback comparison"),
        (None, False, 1, "unverified served_model must equal aggregate pinned_model"),
        ("model-b", False, 1, "unverified served_model must equal aggregate pinned_model"),
        ("model-a", "false", 1, "served_model_verified must be a boolean"),
    ],
)
def test_agent_fallback_receipt_gate(
    repo: Path,
    capsys: pytest.CaptureFixture[str],
    pin: Json,
    verified: Json,
    expected_code: int,
    message: str,
) -> None:
    _edit_agent(repo, EDITED)
    for stamp, kind, text in [(0, "baseline", "qa agent\n"), (1, "candidate", EDITED)]:
        agg = _agg(stamp)
        if pin is not None:
            agg["pinned_model"] = pin
        receipt = _receipt(repo, agg, kind, _surface_of(text))
        receipt.update(served_model="model-a", served_model_verified=verified)
        _write_pass(repo, f"pass-{stamp}", agg, receipt)
    commit(repo, "synthetic provenance evidence")
    code, out = _run(repo, capsys)
    assert code == expected_code, out
    assert message in out
