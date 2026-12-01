"""`evals/agents/run.py` refuses a paid pass without a matching owner read.

ADR-057 Amendment 2026-12-01 item 6. Every test that touches a hash uses a real temporary git
repository, because the hash is `git ls-tree` rows piped to `git hash-object`.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

REPO = Path(__file__).resolve().parents[1]
CASE = "evals/agents/qa/verdict-S1"


def _load(name: str, relative: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO / relative)
    if not (spec and spec.loader):
        pytest.fail(f"cannot load {relative}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load("agent_owner_read_run", "evals/agents/run.py")


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(root), "-c", "commit.gpgsign=false", *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    return done.stdout.strip()


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _commit(root: Path, msg: str) -> None:
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", msg)


def _record(root: Path, *, trust: bool = False) -> None:
    """Write `owner-read.json` for the current tree and commit it."""
    entry = {"hash": run.read_hash(root)[0], "files": run.read_hash(root)[1]}
    doc: dict[str, object] = dict(entry)
    if trust:
        doc["trust"] = {"hash": run.read_hash(root, trust=True)[0]}
    _write(root, "evals/agents/owner-read.json", json.dumps(doc))
    _commit(root, "owner read")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A git repo with two agents, trust cases, a skill, and a recorded owner read."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test")
    _write(root, "src/claude/.claude-plugin/plugin.json", "{}")
    for agent in ("qa", "critic"):
        _write(root, f"src/claude/agents/{agent}.md", "agent")
        _write(root, f"evals/agents/{agent}/verdict-S1/prompt.md", f"prompt {agent}")
        _write(root, f"evals/agents/{agent}/verdict-S1/graders/g.md", f"grader {agent}")
    _write(root, "evals/agents/_trust/cases/oracle/prompt.md", "oracle")
    _write(root, "evals/agents/_trust/agents/zz-probe.md", "probe")
    _write(root, "evals/agents/run.py", "# runner")
    _write(root, ".claude/skills/demo/SKILL.md", "skill")
    _commit(root, "base")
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


class TestReadHash:
    def test_the_hash_is_git_hash_object_over_the_filtered_ls_tree_rows(self, repo: Path) -> None:
        rows = _git(repo, "ls-tree", "-r", "HEAD", "--", "evals/agents").splitlines()
        bound = [r for r in rows if "verdict-S1/" in r and "/_trust/" not in r]
        want = subprocess.run(
            ["git", "-C", str(repo), "hash-object", "--stdin"],
            input="".join(f"{r}\n" for r in bound),
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        ).stdout.strip()
        got, count = run.read_hash(repo)
        if (got, count) != (want, 4):
            pytest.fail(f"read_hash {(got, count)}, expected {(want, 4)}")

    def test_an_edit_to_a_bound_file_changes_the_hash(self, repo: Path) -> None:
        before = run.read_hash(repo)[0]
        _write(repo, f"{CASE}/prompt.md", "changed")
        _commit(repo, "edit")
        if run.read_hash(repo)[0] == before:
            pytest.fail("a bound edit left the hash unchanged")

    @pytest.mark.parametrize("rel", ["evals/agents/qa/split.json", "evals/agents/run.py"])
    def test_a_file_outside_the_bound_paths_leaves_the_hash(self, repo: Path, rel: str) -> None:
        before = run.read_hash(repo)
        _write(repo, rel, "x")
        _commit(repo, "outside")
        if run.read_hash(repo) != before:
            pytest.fail(f"{rel} changed the hash")

    def test_the_trust_files_are_a_separate_read(self, repo: Path) -> None:
        bound, trust = run.read_hash(repo), run.read_hash(repo, trust=True)
        if trust[1] != 2 or trust[0] == bound[0]:
            pytest.fail(f"trust read {trust}, bound read {bound}")
        _write(repo, "evals/agents/_trust/cases/oracle/prompt.md", "changed")
        _commit(repo, "trust edit")
        if run.read_hash(repo) != bound:
            pytest.fail("a trust edit changed the bound hash")

    def test_an_older_ref_is_read_from_that_ref(self, repo: Path) -> None:
        old = _git(repo, "rev-parse", "HEAD")
        before = run.read_hash(repo)
        _write(repo, f"{CASE}/prompt.md", "changed")
        _commit(repo, "edit")
        if run.read_hash(repo, old) != before:
            pytest.fail("the ref argument was ignored")

    def test_a_directory_that_is_not_a_repository_raises(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="git ls-tree"):
            run.read_hash(tmp_path)

    def test_the_committed_owner_read_matches_the_committed_tree(self) -> None:
        """The recorded value is what the ADR says `git ls-tree` prints at HEAD."""
        recorded = json.loads((REPO / "evals/agents/owner-read.json").read_text(encoding="utf-8"))
        got, count = run.read_hash(REPO)
        if (got, count) != (recorded["hash"], recorded["files"]):
            pytest.fail(f"HEAD reads {(got, count)}, owner-read.json records {recorded}")
        if (recorded["commit"], recorded["date"]) != ("01684fd8cf", "2026-12-01"):
            pytest.fail(f"owner-read.json commit or date changed: {recorded}")


class TestRefusal:
    def test_a_clean_tree_with_a_matching_read_is_not_refused(self, repo: Path) -> None:
        if _refusal(repo):
            pytest.fail(f"refused a clean tree: {_refusal(repo)}")

    def test_a_changed_case_since_the_read_is_refused_with_both_hashes(self, repo: Path) -> None:
        recorded = run.read_hash(repo)[0]
        _write(repo, f"{CASE}/prompt.md", "changed")
        _commit(repo, "edit")
        _expect_refused(_refusal(repo), "owner has not read this change", recorded)

    def test_a_changed_case_of_another_agent_is_refused_too(self, repo: Path) -> None:
        _write(repo, "evals/agents/critic/verdict-S1/prompt.md", "changed")
        _commit(repo, "edit")
        _expect_refused(_refusal(repo), "owner has not read this change")

    @pytest.mark.parametrize(
        "rel",
        [
            "evals/agents/qa/verdict-S1/prompt.md",
            "src/claude/agents/qa.md",
            ".claude/skills/demo/SKILL.md",
        ],
    )
    def test_an_uncommitted_edit_of_a_guarded_tree_is_refused(self, repo: Path, rel: str) -> None:
        _write(repo, rel, "uncommitted")
        _expect_refused(_refusal(repo), "uncommitted or untracked", rel)

    @pytest.mark.parametrize(
        "rel", ["evals/agents/qa/notes.md", "src/claude/skills/new/SKILL.md", ".claude/skills/n.md"]
    )
    def test_an_untracked_file_in_a_guarded_tree_is_refused(self, repo: Path, rel: str) -> None:
        _write(repo, rel, "new")
        _expect_refused(_refusal(repo), "uncommitted or untracked", rel)

    def test_a_change_outside_the_guarded_trees_is_not_refused(self, repo: Path) -> None:
        _write(repo, "docs/notes.md", "scratch")
        if _refusal(repo):
            pytest.fail(f"refused a change outside the guarded trees: {_refusal(repo)}")

    def test_the_pass_ledger_is_not_an_uncommitted_change(self, repo: Path) -> None:
        _write(repo, "evals/agents/ledger.jsonl", "{}\n")
        if _refusal(repo):
            pytest.fail(f"the runner's own ledger refused the next pass: {_refusal(repo)}")
        _commit(repo, "ledger")
        _write(repo, "evals/agents/ledger.jsonl", "{}\n{}\n")
        if _refusal(repo):
            pytest.fail(f"an appended ledger refused the next pass: {_refusal(repo)}")

    def test_a_tracked_file_outside_the_bound_paths_is_refused(self, repo: Path) -> None:
        _write(repo, "evals/agents/qa/notes.md", "reaches the session through copytree")
        _commit(repo, "stray")
        _expect_refused(_refusal(repo), "evals/agents/qa/notes.md", "skips")

    def test_a_stray_file_of_another_agent_does_not_refuse_this_agent(self, repo: Path) -> None:
        _write(repo, "evals/agents/critic/notes.md", "x")
        _commit(repo, "stray")
        if _refusal(repo):
            pytest.fail(f"another agent's stray file refused qa: {_refusal(repo)}")

    def test_split_json_is_the_one_tracked_file_that_is_allowed(self, repo: Path) -> None:
        _write(repo, "evals/agents/qa/split.json", "{}")
        _commit(repo, "split")
        if _refusal(repo):
            pytest.fail(f"split.json refused the pass: {_refusal(repo)}")

    def test_a_missing_owner_read_is_refused(self, repo: Path) -> None:
        _git(repo, "rm", "-q", "evals/agents/owner-read.json")
        _commit(repo, "drop")
        _expect_refused(_refusal(repo), "owner-read.json", "no owner read covers")

    @pytest.mark.parametrize("text", ["not json", "[]", "{}", '{"hash": 5}'])
    def test_an_unusable_owner_read_is_refused(self, repo: Path, text: str) -> None:
        _write(repo, "evals/agents/owner-read.json", text)
        _commit(repo, "bad")
        _expect_refused(_refusal(repo), "owner-read.json")

    @pytest.mark.parametrize("name", ["../x", "a/b", "", "-q"])
    def test_a_bad_agent_name_is_refused(self, repo: Path, name: str) -> None:
        _expect_refused(_refusal(repo, name), "bad agent name")

    def test_a_directory_that_is_not_a_repository_is_refused_not_raised(
        self, tmp_path: Path
    ) -> None:
        _expect_refused(_refusal(tmp_path), "git status")

    def test_every_reason_is_reported_at_once(self, repo: Path) -> None:
        _write(repo, f"{CASE}/prompt.md", "changed")
        _commit(repo, "edit")
        _write(repo, "src/claude/agents/qa.md", "uncommitted")
        _expect_refused(_refusal(repo), "uncommitted or untracked", "owner has not read")


class TestTrustRead:
    def test_a_trust_pass_without_a_trust_hash_names_the_missing_read(self, repo: Path) -> None:
        _expect_refused(
            _refusal(repo, None, trust=True),
            "evals/agents/_trust/",
            "records no `trust` hash",
        )

    def test_a_trust_pass_with_a_matching_trust_hash_is_not_refused(self, repo: Path) -> None:
        _record(repo, trust=True)
        if _refusal(repo, None, trust=True):
            pytest.fail(f"refused a matching trust read: {_refusal(repo, None, trust=True)}")

    def test_a_trust_edit_after_the_trust_read_is_refused(self, repo: Path) -> None:
        _record(repo, trust=True)
        _write(repo, "evals/agents/_trust/agents/zz-probe.md", "changed probe")
        _commit(repo, "trust edit")
        _expect_refused(_refusal(repo, None, trust=True), "evals/agents/_trust/", "owner has not")

    def test_an_agent_pass_does_not_need_a_trust_read(self, repo: Path) -> None:
        if _refusal(repo, "qa"):
            pytest.fail("an agent pass asked for a trust read")


def _argv(tmp_path: Path, *head: str, dry: bool) -> list[str]:
    rest = ["--max-cost-usd", "1.00", "--judge-model", "haiku", "--stage", "0", "--kind", "trust"]
    return [*head, "--out", str(tmp_path / "work"), *rest, *(["--dry-run"] if dry else [])]


class TestMain:
    def test_a_paid_pass_with_a_stale_read_exits_2_and_never_loads_the_runner(
        self,
        repo: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _write(repo, f"{CASE}/prompt.md", "changed")
        _commit(repo, "edit")
        monkeypatch.setattr(run, "REPO", repo)
        monkeypatch.setattr(run, "_skills_run", lambda: pytest.fail("the runner was loaded"))
        code = run.main(_argv(tmp_path, "--agent", "qa", dry=False))
        err = capsys.readouterr().err
        if code != run.EXIT_CONFIG or "a paid pass is refused" not in err:
            pytest.fail(f"exit {code}, stderr {err!r}")
        if (tmp_path / "work/root").exists():
            pytest.fail("a refused pass built a root")

    def test_a_trust_pass_with_no_trust_read_exits_2(
        self,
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
        self, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write(repo, "evals/agents/owner-read.json", "not json")
        _write(repo, "src/claude/agents/qa.md", "uncommitted")
        monkeypatch.setattr(run, "REPO", repo)
        code = run.main(_argv(tmp_path, "--agent", "qa", dry=True))
        if code != run.EXIT_OK:
            pytest.fail(f"a dry run exited {code}")

    def test_paid_passes_append_to_the_agent_ledger_and_the_second_is_not_refused(
        self, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        runner = _load("skills_run_owner_read_stub", "evals/skills/run.py")
        monkeypatch.setattr(runner, "LEDGER", tmp_path / "skills-ledger.jsonl")
        host = SimpleNamespace(
            run=lambda *_a, **_k: SimpleNamespace(returncode=0, stdout="", stderr="")
        )
        monkeypatch.setattr(runner, "subprocess", host)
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
