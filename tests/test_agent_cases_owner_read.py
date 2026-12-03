"""`evals/agents/run.py` refuses a paid pass without a matching owner read.

ADR-057 Amendment 2026-12-01 item 6. Every test that touches a hash uses a real temporary git
repository, because the hash is `git ls-tree` rows piped to `git hash-object`.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.validation.skill_rewrite_helpers import commit, git, write

if TYPE_CHECKING:
    from types import ModuleType

REPO = Path(__file__).resolve().parents[1]
CASE = "evals/agents/qa/verdict-S1"
# The fixture binds two agents with a prompt and a grader each, and two trust files.
BOUND_FILES = 4
TRUST_FILES = 2


def _load(name: str, relative: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO / relative)
    if not (spec and spec.loader):
        pytest.fail(f"cannot load {relative}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load("agent_owner_read_run", "evals/agents/run.py")
sys.path.insert(0, str(REPO / "scripts" / "validation"))
guard = importlib.import_module("skill_rewrite_owner_read")


def _record(root: Path, *, trust: bool = False) -> None:
    """Write `owner-read.json` for the current tree and commit it."""
    entry = {"hash": guard.read_hash(root)[0], "files": guard.read_hash(root)[1]}
    doc: dict[str, str | int | dict[str, str]] = dict(entry)
    if trust:
        doc["trust"] = {"hash": guard.read_hash(root, trust=True)[0]}
    write(root, "evals/agents/owner-read.json", json.dumps(doc))
    commit(root, "owner read")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Build a git repo with two agents, trust cases, a skill, and a recorded owner read.

    Returns:
        The repository root.
    """
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    write(root, "src/claude/.claude-plugin/plugin.json", "{}")
    for agent in ("qa", "critic"):
        write(root, f"src/claude/agents/{agent}.md", "agent")
        write(root, f"evals/agents/{agent}/verdict-S1/prompt.md", f"prompt {agent}")
        write(root, f"evals/agents/{agent}/verdict-S1/graders/g.md", f"grader {agent}")
    write(root, "evals/agents/_trust/cases/oracle/prompt.md", "oracle")
    write(root, "evals/agents/_trust/agents/zz-probe.md", "probe")
    write(root, "evals/agents/run.py", "# runner")
    write(root, ".claude/skills/demo/SKILL.md", "skill")
    commit(root, "base")
    _record(root)
    return root


def _refusal(root: Path, agent: str | None = "qa", *, trust: bool = False) -> str:
    return str(run.owner_read_refusal(root, agent, trust=trust))


def _expect_refused(reason: str, *needles: str) -> None:
    if not reason:
        pytest.fail("the pass was not refused")
    for needle in needles:
        if needle not in reason:
            pytest.fail(f"{needle!r} missing from {reason!r}")


def test_the_hash_is_git_hash_object_over_the_filtered_ls_tree_rows(repo: Path) -> None:
    rows = git(repo, "ls-tree", "-r", "HEAD", "--", "evals/agents").splitlines()
    bound = [r for r in rows if "verdict-S1/" in r and "/_trust/" not in r]
    data = "".join(f"{r}\n" for r in bound).encode("utf-8")
    # git hash-object names a blob by the SHA-1 of its header and bytes.
    want = hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()
    got, count = guard.read_hash(repo)
    if (got, count) != (want, BOUND_FILES):
        pytest.fail(f"read_hash {(got, count)}, expected {(want, BOUND_FILES)}")


def test_an_edit_to_a_bound_file_changes_the_hash(repo: Path) -> None:
    before = guard.read_hash(repo)[0]
    write(repo, f"{CASE}/prompt.md", "changed")
    commit(repo, "edit")
    if guard.read_hash(repo)[0] == before:
        pytest.fail("a bound edit left the hash unchanged")


@pytest.mark.parametrize("rel", ["evals/agents/qa/split.json", "evals/agents/run.py"])
def test_a_file_outside_the_bound_paths_leaves_the_hash(repo: Path, rel: str) -> None:
    before = guard.read_hash(repo)
    write(repo, rel, "x")
    commit(repo, "outside")
    if guard.read_hash(repo) != before:
        pytest.fail(f"{rel} changed the hash")


def test_the_trust_files_are_a_separate_read(repo: Path) -> None:
    bound, trust = guard.read_hash(repo), guard.read_hash(repo, trust=True)
    if trust[1] != TRUST_FILES or trust[0] == bound[0]:
        pytest.fail(f"trust read {trust}, bound read {bound}")
    write(repo, "evals/agents/_trust/cases/oracle/prompt.md", "changed")
    commit(repo, "trust edit")
    if guard.read_hash(repo) != bound:
        pytest.fail("a trust edit changed the bound hash")


def test_an_older_ref_is_read_from_that_ref(repo: Path) -> None:
    old = git(repo, "rev-parse", "HEAD")
    before = guard.read_hash(repo)
    write(repo, f"{CASE}/prompt.md", "changed")
    commit(repo, "edit")
    if guard.read_hash(repo, old) != before:
        pytest.fail("the ref argument was ignored")


def test_a_directory_that_is_not_a_repository_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="git ls-tree"):
        guard.read_hash(tmp_path)


def test_a_git_that_cannot_start_raises_and_refuses(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(repo / "no-such-bin"))
    with pytest.raises(ValueError, match="git ls-tree"):
        guard.read_hash(repo)
    _expect_refused(_refusal(repo), "git status")


def test_the_committed_owner_read_matches_the_committed_tree() -> None:
    """The recorded value is what the ADR says `git ls-tree` prints at HEAD."""
    recorded = json.loads((REPO / "evals/agents/owner-read.json").read_text(encoding="utf-8"))
    got, count = guard.read_hash(REPO)
    if (got, count) != (recorded["hash"], recorded["files"]):
        pytest.fail(f"HEAD reads {(got, count)}, owner-read.json records {recorded}")
    if not re.fullmatch(r"[0-9a-f]{7,40}", str(recorded["commit"])):
        pytest.fail(f"owner-read.json commit is not a 7 to 40 hex string: {recorded}")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(recorded["date"])):
        pytest.fail(f"owner-read.json date is not an ISO date: {recorded}")


def test_a_clean_tree_with_a_matching_read_is_not_refused(repo: Path) -> None:
    if _refusal(repo):
        pytest.fail(f"refused a clean tree: {_refusal(repo)}")


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs Developer Mode on Windows")
def test_a_tracked_nonregular_plugin_input_is_refused(repo: Path) -> None:
    (repo / "src/claude/link.md").symlink_to(repo / "src/claude/agents/qa.md")
    commit(repo, "plugin link")
    _expect_refused(_refusal(repo), "non-regular tracked inputs", "src/claude/link.md")


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs Developer Mode on Windows")
@pytest.mark.parametrize("trust", [False, True])
@pytest.mark.parametrize("inputs", ["plugin", "cases"])
def test_stager_refuses_nonregular_inputs(
    repo: Path, tmp_path: Path, inputs: str, *, trust: bool
) -> None:
    case_prefix = "evals/agents/_trust/cases/oracle" if trust else CASE
    prefix = "src/claude" if inputs == "plugin" else case_prefix
    (repo / prefix / "link.md").symlink_to(repo / "src/claude/agents/qa.md")
    work = tmp_path / "work"
    builder = run.build_trust_root if trust else run.build_agent_root
    args = (repo, work) if trust else (repo, work, "qa")
    with pytest.raises(ValueError, match="non-regular inputs"):
        builder(*args)


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs Developer Mode on Windows")
@pytest.mark.parametrize("trust", [False, True])
def test_a_nonregular_case_input_is_refused_even_with_a_matching_read(
    repo: Path, *, trust: bool
) -> None:
    prefix = "evals/agents/_trust/cases/oracle" if trust else f"{CASE}/graders"
    path = f"{prefix}/link.md"
    (repo / path).symlink_to(repo / "src/claude/agents/qa.md")
    commit(repo, "case link")
    _record(repo, trust=trust)
    _expect_refused(
        _refusal(repo, None if trust else "qa", trust=trust), path, "non-regular tracked inputs"
    )


@pytest.mark.parametrize("path", ["missing", "src/claude/agents/qa.md"])
def test_regular_files_requires_a_tracked_directory(repo: Path, path: str) -> None:
    blobs = importlib.import_module("skill_rewrite_blobs")
    with pytest.raises(blobs.GitError):
        blobs.regular_files(blobs.Git(repo), "HEAD", f"{path}/")


def test_trust_root_requires_a_directory(tmp_path: Path) -> None:
    write(tmp_path, "evals/agents/_trust", "file")
    with pytest.raises(ValueError, match="non-regular inputs"):
        run.build_trust_root(tmp_path, tmp_path / "work")


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs Developer Mode on Windows")
def test_trust_root_rejects_a_linked_repo(repo: Path, tmp_path: Path) -> None:
    linked = tmp_path / "linked"
    linked.symlink_to(repo, target_is_directory=True)
    with pytest.raises(ValueError, match="non-regular inputs"):
        run.build_trust_root(linked, tmp_path / "work")


def test_a_changed_case_since_the_read_is_refused_with_both_hashes(repo: Path) -> None:
    recorded = guard.read_hash(repo)[0]
    write(repo, f"{CASE}/prompt.md", "changed")
    commit(repo, "edit")
    _expect_refused(_refusal(repo), "owner has not read this change", recorded)


def test_a_changed_case_of_another_agent_is_refused_too(repo: Path) -> None:
    write(repo, "evals/agents/critic/verdict-S1/prompt.md", "changed")
    commit(repo, "edit")
    _expect_refused(_refusal(repo), "owner has not read this change")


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


def test_a_tracked_file_outside_the_bound_paths_is_refused(repo: Path) -> None:
    write(repo, "evals/agents/qa/notes.md", "reaches the session through copytree")
    commit(repo, "stray")
    _expect_refused(_refusal(repo), "evals/agents/qa/notes.md", "skips")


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
def test_a_gitignored_file_under_the_selected_directory_is_refused(repo: Path, trust: bool) -> None:
    write(repo, ".gitignore", ".DS_Store\n")
    commit(repo, "ignore")
    if trust:
        _record(repo, trust=True)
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
        pytest.fail("owner-read plugin exclusions differ from the stager")


@pytest.mark.parametrize("trust", [False, True])
def test_an_ignored_plugin_file_that_staging_copies_is_refused(repo: Path, *, trust: bool) -> None:
    write(repo, ".gitignore", ".DS_Store\n")
    commit(repo, "ignore")
    if trust:
        _record(repo, trust=True)
    path = "src/claude/agents/.DS_Store"
    write(repo, path, "junk")
    _expect_refused(_refusal(repo, None if trust else "qa", trust=trust), path, "gitignored")


def test_an_ignored_file_outside_the_agent_directory_does_not_refuse(repo: Path) -> None:
    write(repo, ".gitignore", "__pycache__/\n")
    commit(repo, "ignore")
    write(repo, "src/claude/agents/__pycache__/x.pyc", "junk")
    if _refusal(repo):
        pytest.fail(f"an ignored cache outside the agent directory refused: {_refusal(repo)}")


def test_a_trust_pass_with_a_stale_agent_read_is_refused_and_names_it(repo: Path) -> None:
    _record(repo, trust=True)
    write(repo, f"{CASE}/prompt.md", "changed after the read")
    commit(repo, "edit a case")
    reason = _refusal(repo, None, trust=True)
    _expect_refused(reason, "evals/agents/<agent>/verdict-*/", "owner has not read")
    if "evals/agents/_trust/ at HEAD" in reason:
        pytest.fail(f"the trust hash still matched, so the stale one is the agent read: {reason}")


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


def test_a_missing_owner_read_is_refused(repo: Path) -> None:
    git(repo, "rm", "-q", "evals/agents/owner-read.json")
    commit(repo, "drop")
    _expect_refused(_refusal(repo), "owner-read.json", "no owner read covers")


@pytest.mark.parametrize("text", ["not json", "[]", "{}", '{"hash": 5}'])
def test_an_unusable_owner_read_is_refused(repo: Path, text: str) -> None:
    write(repo, "evals/agents/owner-read.json", text)
    commit(repo, "bad")
    _expect_refused(_refusal(repo), "owner-read.json")


@pytest.mark.parametrize("name", ["../x", "a/b", "", "-q"])
def test_a_bad_agent_name_is_refused(repo: Path, name: str) -> None:
    _expect_refused(_refusal(repo, name), "bad agent name")


def test_a_directory_that_is_not_a_repository_is_refused_not_raised(tmp_path: Path) -> None:
    _expect_refused(_refusal(tmp_path), "git status")


def test_every_reason_is_reported_at_once(repo: Path) -> None:
    write(repo, f"{CASE}/prompt.md", "changed")
    commit(repo, "edit")
    write(repo, "src/claude/agents/qa.md", "uncommitted")
    _expect_refused(_refusal(repo), "uncommitted or untracked", "owner has not read")


def test_a_trust_pass_without_a_trust_hash_names_the_missing_read(repo: Path) -> None:
    _expect_refused(
        _refusal(repo, None, trust=True),
        "evals/agents/_trust/",
        "records no `trust` hash",
    )


def test_a_trust_pass_with_a_matching_trust_hash_is_not_refused(repo: Path) -> None:
    _record(repo, trust=True)
    if _refusal(repo, None, trust=True):
        pytest.fail(f"refused a matching trust read: {_refusal(repo, None, trust=True)}")


def test_a_trust_edit_after_the_trust_read_is_refused(repo: Path) -> None:
    _record(repo, trust=True)
    write(repo, "evals/agents/_trust/agents/zz-probe.md", "changed probe")
    commit(repo, "trust edit")
    _expect_refused(_refusal(repo, None, trust=True), "evals/agents/_trust/", "owner has not")


def test_an_agent_pass_does_not_need_a_trust_read(repo: Path) -> None:
    if _refusal(repo, "qa"):
        pytest.fail("an agent pass asked for a trust read")


def _argv(tmp_path: Path, *head: str, dry: bool) -> list[str]:
    rest = ["--max-cost-usd", "1.00", "--judge-model", "haiku", "--stage", "0", "--kind", "trust"]
    return [*head, "--out", str(tmp_path / "work"), *rest, *(["--dry-run"] if dry else [])]


def test_a_paid_pass_with_a_stale_read_exits_2_and_never_loads_the_runner(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write(repo, f"{CASE}/prompt.md", "changed")
    commit(repo, "edit")
    monkeypatch.setattr(run, "REPO", repo)
    monkeypatch.setattr(run, "_skills_run", lambda: pytest.fail("the runner was loaded"))
    code = run.main(_argv(tmp_path, "--agent", "qa", dry=False))
    err = capsys.readouterr().err
    if code != run.EXIT_CONFIG or "a paid pass is refused" not in err:
        pytest.fail(f"exit {code}, stderr {err!r}")
    if (tmp_path / "work/root").exists():
        pytest.fail("a refused pass built a root")


def test_a_trust_pass_with_no_trust_read_exits_2(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(run, "REPO", repo)
    monkeypatch.setattr(run, "_skills_run", lambda: pytest.fail("the runner was loaded"))
    code = run.main(_argv(tmp_path, "--trust", dry=False))
    if code != run.EXIT_CONFIG or "records no `trust` hash" not in capsys.readouterr().err:
        pytest.fail(f"exit {code}")


def test_a_dry_run_is_never_refused_for_a_missing_read_or_a_dirty_tree(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(repo, "evals/agents/owner-read.json", "not json")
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

    def fake_run(cmd: list[str], **_kwargs: object) -> SimpleNamespace:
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
