"""The skill rewrite gate verdicts on an agent edit: evidence, tiers, floors, and triggers."""

from __future__ import annotations

import importlib
import json
from typing import TYPE_CHECKING

import pytest

from tests.validation.skill_rewrite_helpers import (
    cases_mod,
    checker,
    commit,
    git,
    skills_mod,
    write,
)
from tests.validation.test_agent_rewrite_gate import (
    AGENT,
    AGENT_FILE,
    CASES,
    EDITED,
    EVID,
    Json,
    _agg,
    _edit_agent,
    _evidence,
    _receipt,
    _run,
    _surface_of,
    _write_cases,
    _write_pass,
)
from tests.validation.test_agent_rewrite_gate import repo as agent_repo

if TYPE_CHECKING:
    from pathlib import Path

repo = agent_repo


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
    _, problems = receipt.aggregate_stats(
        _agg(extra=extra), AGENT, tree, strict_scoring=True, agent=True
    )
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
