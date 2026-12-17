"""`evals/agents/run.py` refuses a paid pass for a dirty, stray, or ignored guarded tree."""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests import test_agent_cases_owner_read as owner_read
from tests.test_agent_cases_owner_read import _expect_refused, _load, _refusal, guard, run
from tests.validation.skill_rewrite_helpers import commit, git, write

repo = owner_read.repo


@pytest.mark.parametrize(
    "rel",
    [
        "evals/agents/qa/verdict-S1/prompt.md",
        "src/claude/agents/qa.md",
        ".claude/skills/demo/SKILL.md",
    ],
)
def test_an_uncommitted_edit_of_a_guarded_tree_is_refused(repo: Path, rel: str) -> None:
    write(repo, rel, "uncommitted")
    _expect_refused(_refusal(repo), "uncommitted or untracked", rel)


@pytest.mark.parametrize(
    "rel", ["evals/agents/qa/notes.md", "src/claude/skills/new/SKILL.md", ".claude/skills/n.md"]
)
def test_an_untracked_file_in_a_guarded_tree_is_refused(repo: Path, rel: str) -> None:
    write(repo, rel, "new")
    _expect_refused(_refusal(repo), "uncommitted or untracked", rel)


def test_a_change_outside_the_guarded_trees_is_not_refused(repo: Path) -> None:
    write(repo, "docs/notes.md", "scratch")
    if _refusal(repo):
        pytest.fail(f"refused a change outside the guarded trees: {_refusal(repo)}")


def test_the_pass_ledger_is_not_an_uncommitted_change(repo: Path) -> None:
    write(repo, "evals/agents/ledger.jsonl", "{}\n")
    if _refusal(repo):
        pytest.fail(f"the runner's own ledger refused the next pass: {_refusal(repo)}")
    commit(repo, "ledger")
    write(repo, "evals/agents/ledger.jsonl", "{}\n{}\n")
    if _refusal(repo):
        pytest.fail(f"an appended ledger refused the next pass: {_refusal(repo)}")


def test_a_tracked_file_outside_the_case_layout_is_refused(repo: Path) -> None:
    write(repo, "evals/agents/qa/notes.md", "reaches the session through copytree")
    commit(repo, "stray")
    _expect_refused(_refusal(repo), "evals/agents/qa/notes.md", "outside the case layout")


def test_a_stray_file_of_another_agent_does_not_refuse_this_agent(repo: Path) -> None:
    write(repo, "evals/agents/critic/notes.md", "x")
    commit(repo, "stray")
    if _refusal(repo):
        pytest.fail(f"another agent's stray file refused qa: {_refusal(repo)}")


def test_split_json_is_the_one_tracked_file_that_is_allowed(repo: Path) -> None:
    write(repo, "evals/agents/qa/split.json", "{}")
    commit(repo, "split")
    if _refusal(repo):
        pytest.fail(f"split.json refused the pass: {_refusal(repo)}")


@pytest.mark.parametrize("trust", [False, True])
def test_a_gitignored_file_in_the_selected_directory_is_refused(repo: Path, *, trust: bool) -> None:
    write(repo, ".gitignore", ".DS_Store\n")
    commit(repo, "ignore")
    tree = "_trust" if trust else "qa"
    path = f"evals/agents/{tree}/.DS_Store"
    write(repo, path, "junk")
    if git(repo, "check-ignore", path) != path:
        pytest.fail("the fixture file is not ignored")
    _expect_refused(_refusal(repo, None if trust else "qa", trust=trust), path, "gitignored")


def test_a_gitignored_file_of_another_agent_does_not_refuse_this_agent(repo: Path) -> None:
    write(repo, ".gitignore", ".DS_Store\n")
    commit(repo, "ignore")
    write(repo, "evals/agents/critic/.DS_Store", "junk")
    if _refusal(repo):
        pytest.fail(f"another agent's ignored file refused qa: {_refusal(repo)}")


def test_plugin_exclusions_match_the_stager() -> None:
    adapter = importlib.import_module("_skillopt_plugin_eval")
    if frozenset(adapter.SCRATCH_IGNORE) != guard.PLUGIN_COPY_IGNORES:
        pytest.fail("guard plugin exclusions differ from the stager")


@pytest.mark.parametrize("trust", [False, True])
def test_an_ignored_plugin_file_that_staging_copies_is_refused(repo: Path, *, trust: bool) -> None:
    write(repo, ".gitignore", ".DS_Store\n")
    commit(repo, "ignore")
    path = "src/claude/agents/.DS_Store"
    write(repo, path, "junk")
    _expect_refused(_refusal(repo, None if trust else "qa", trust=trust), path, "gitignored")


def test_an_ignored_file_outside_the_agent_directory_does_not_refuse(repo: Path) -> None:
    write(repo, ".gitignore", "__pycache__/\n")
    commit(repo, "ignore")
    write(repo, "src/claude/agents/__pycache__/x.pyc", "junk")
    if _refusal(repo):
        pytest.fail(f"an ignored cache outside the agent directory refused: {_refusal(repo)}")


def test_the_guard_refuses_without_yaml_instead_of_raising(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Drop the cached gate module so an import of it would run its `import yaml` again.
    monkeypatch.delitem(sys.modules, "skill_rewrite_skills", raising=False)
    monkeypatch.delitem(sys.modules, "skill_rewrite_owner_read", raising=False)
    monkeypatch.setitem(sys.modules, "yaml", None)
    reason = _refusal(repo)
    if "the rewrite gate cannot load" not in reason:
        pytest.fail(f"the guard did not refuse with a reason without yaml: {reason!r}")
    monkeypatch.setattr(run, "REPO", repo)
    monkeypatch.setattr(run, "_skills_run", lambda: pytest.fail("the runner was loaded"))
    code = run.main(_argv(tmp_path, "--agent", "qa", dry=False))
    if code != run.EXIT_CONFIG or "a paid pass is refused" not in capsys.readouterr().err:
        pytest.fail(f"exit {code}")


@pytest.mark.parametrize("name", ["../x", "a/b", "", "-q"])
def test_a_bad_agent_name_is_refused(repo: Path, name: str) -> None:
    _expect_refused(_refusal(repo, name), "bad agent name")


def test_a_directory_that_is_not_a_repository_is_refused_not_raised(tmp_path: Path) -> None:
    _expect_refused(_refusal(tmp_path), "git status")


def test_every_reason_is_reported_at_once(repo: Path) -> None:
    write(repo, "evals/agents/qa/notes.md", "stray committed")
    commit(repo, "stray")
    write(repo, "src/claude/agents/qa.md", "uncommitted")
    _expect_refused(_refusal(repo), "uncommitted or untracked", "outside the case layout")


def _argv(tmp_path: Path, *head: str, dry: bool) -> list[str]:
    rest = ["--max-cost-usd", "1.00", "--judge-model", "haiku", "--stage", "0", "--kind", "trust"]
    return [*head, "--out", str(tmp_path / "work"), *rest, *(["--dry-run"] if dry else [])]


def test_a_paid_pass_with_a_dirty_tree_exits_2_and_never_loads_the_runner(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write(repo, "src/claude/agents/qa.md", "uncommitted")
    monkeypatch.setattr(run, "REPO", repo)
    monkeypatch.setattr(run, "_skills_run", lambda: pytest.fail("the runner was loaded"))
    code = run.main(_argv(tmp_path, "--agent", "qa", dry=False))
    err = capsys.readouterr().err
    if code != run.EXIT_CONFIG or "a paid pass is refused" not in err:
        pytest.fail(f"exit {code}, stderr {err!r}")
    if (tmp_path / "work/root").exists():
        pytest.fail("a refused pass built a root")


def test_a_trust_pass_with_a_dirty_tree_exits_2(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write(repo, "evals/agents/_trust/agents/zz-probe.md", "uncommitted")
    monkeypatch.setattr(run, "REPO", repo)
    monkeypatch.setattr(run, "_skills_run", lambda: pytest.fail("the runner was loaded"))
    code = run.main(_argv(tmp_path, "--trust", dry=False))
    err = capsys.readouterr().err
    if code != run.EXIT_CONFIG or "uncommitted or untracked" not in err:
        pytest.fail(f"exit {code}, stderr {err!r}")
    if (tmp_path / "work/root").exists():
        pytest.fail("a refused trust pass built a root")


def test_a_trust_pass_with_a_stray_trust_file_exits_2(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write(repo, "evals/agents/_trust/notes.md", "stray")
    commit(repo, "stray trust file")
    monkeypatch.setattr(run, "REPO", repo)
    monkeypatch.setattr(run, "_skills_run", lambda: pytest.fail("the runner was loaded"))
    code = run.main(_argv(tmp_path, "--trust", dry=False))
    err = capsys.readouterr().err
    if code != run.EXIT_CONFIG or "outside the trust layout" not in err:
        pytest.fail(f"exit {code}, stderr {err!r}")
    if (tmp_path / "work/root").exists():
        pytest.fail("a refused trust pass built a root")


def test_a_dry_run_is_never_refused_for_a_dirty_tree(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(repo, "src/claude/agents/qa.md", "uncommitted")
    monkeypatch.setattr(run, "REPO", repo)
    code = run.main(_argv(tmp_path, "--agent", "qa", dry=True))
    if code != run.EXIT_OK:
        pytest.fail(f"a dry run exited {code}")


def test_paid_passes_append_to_the_agent_ledger_and_the_second_is_not_refused(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = _load("skills_run_owner_read_stub", "evals/skills/run.py")
    monkeypatch.setattr(runner, "LEDGER", tmp_path / "skills-ledger.jsonl")

    def fake_run(cmd: list[str], **_kwargs: bool | float | str) -> SimpleNamespace:
        Path(cmd[cmd.index("--json") + 1]).write_text('{"cases": []}', encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(runner, "subprocess", SimpleNamespace(run=fake_run))
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    monkeypatch.setattr(run, "REPO", repo)
    for n in (1, 2):
        work = tmp_path / f"work{n}"
        argv = _argv(tmp_path, "--agent", "qa", dry=False)
        argv[argv.index("--out") + 1] = str(work)
        code = run.main(argv)
        if code != run.EXIT_OK:
            pytest.fail(f"paid pass {n} exited {code}")
    ledger = repo / "evals/agents/ledger.jsonl"
    labels = [json.loads(line)["skill"] for line in ledger.read_text("utf-8").splitlines()]
    if labels != ["agent:qa", "agent:qa"]:
        pytest.fail(f"agent ledger labels {labels}")
    if (tmp_path / "skills-ledger.jsonl").exists():
        pytest.fail("a pass wrote the skills ledger")
