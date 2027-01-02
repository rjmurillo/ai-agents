"""The pre-commit hook does no work twice, so a commit stays under 5 seconds (ADR-104)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import yaml

from scripts.validation import git_hook_policy as policy
from scripts.validation import memory_index
from tests.build_scripts.orphan_test_helpers import git
from tests.lib.expectations import expect, expect_equal
from tests.lib.python_process import run_process, run_python

if TYPE_CHECKING:
    from collections.abc import Iterator

REPO_ROOT = Path(__file__).resolve().parents[2]
MEMORY_DIR = ".serena/memories"


def _jobs(entries: list[dict], *, parallel: bool) -> Iterator[tuple[str, bool]]:
    """List the jobs in order.

    Yields:
        Each job name, with whether its group runs side by side.
    """
    for entry in entries:
        group = entry.get("group")
        if group:
            yield from _jobs(group["jobs"], parallel=bool(group.get("parallel")))
        else:
            yield entry["name"], parallel


@pytest.fixture(scope="module")
def jobs() -> list[tuple[str, bool]]:
    config = yaml.safe_load((REPO_ROOT / "lefthook.yml").read_text(encoding="utf-8"))
    return list(_jobs(config["pre-commit"]["jobs"], parallel=False))


def test_the_first_guards_run_side_by_side_before_a_fixer(jobs: list[tuple[str, bool]]) -> None:
    names = [name for name, _ in jobs]
    guards = ["branch-policy", "branch-context-policy", "push-lock-commit-guard"]
    first = names.index(guards[0])

    expect_equal(jobs[first : first + 3], [(name, True) for name in guards])
    expect(first + 3 <= names.index("markdown-autofix"), "a fixer runs before a guard")


def test_the_last_readers_run_side_by_side_after_the_generators(
    jobs: list[tuple[str, bool]],
) -> None:
    names = [name for name, _ in jobs]
    readers = ["memory-placement", "memory-skill-format", "context-output-check"]
    first = names.index(readers[0])

    expect_equal(jobs[first : first + 3], [(name, True) for name in readers])
    expect(names.index("stage-memory-cross-references") < first, "a generator runs after a reader")


@pytest.fixture
def memory_repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    for name in ("same", "changed", "gone"):
        path = tmp_path / MEMORY_DIR / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("one\n", encoding="utf-8")
    git(tmp_path, "add", "-A")
    return tmp_path


def _watch_git(monkeypatch: pytest.MonkeyPatch, *, broken: str = "no command") -> list[str]:
    """Record each path that goes to ``git add``, and make the option ``broken`` a wrong one.

    Returns:
        The list that receives the paths.
    """
    added: list[str] = []
    start = policy.subprocess.Popen

    def popen(command, **options):
        if "add" in command:
            added.extend(command[command.index("--") + 1 :])
        words = ["--no-such-option" if word == broken else word for word in command]
        return start(words, **options)

    monkeypatch.setattr(policy.subprocess, "Popen", popen)
    return added


def test_staging_gives_git_only_the_files_that_differ(
    memory_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    memories = memory_repo / MEMORY_DIR
    (memories / "changed.md").write_text("two\n", encoding="utf-8")
    (memories / "new.md").write_text("new\n", encoding="utf-8")
    (memories / "gone.md").unlink()
    added = _watch_git(monkeypatch)

    expect_equal(policy.stage_generated("memory", memory_repo), 0)

    expect_equal(added, [f"{MEMORY_DIR}/{name}.md" for name in ("changed", "gone", "new")])
    left = run_process(["git", "ls-files", "--modified", "--others"], cwd=memory_repo)
    expect_equal((left.returncode, left.stdout), (0, ""))


def test_staging_finds_outputs_that_a_file_name_prefix_names(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    episode = tmp_path / ".project-toolkit/memory/episodes/episode-1.json"
    episode.parent.mkdir(parents=True)
    episode.write_text("{}\n", encoding="utf-8")

    expect_equal(policy.stage_generated("episodes", tmp_path), 0)

    staged = run_process(["git", "ls-files"], cwd=tmp_path)
    expect_equal(staged.stdout.split(), [episode.relative_to(tmp_path).as_posix()])


def test_staging_adds_nothing_when_no_file_differs(
    memory_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    added = _watch_git(monkeypatch)

    expect_equal(policy.stage_generated("memory", memory_repo), 0)
    expect_equal(added, [])


def test_staging_adds_every_file_when_git_cannot_compare(
    memory_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    added = _watch_git(monkeypatch, broken="--modified")

    expect_equal(policy.stage_generated("memory", memory_repo), 0)
    expect_equal(added, [f"{MEMORY_DIR}/{name}.md" for name in ("changed", "gone", "same")])


def test_two_checks_of_one_index_parse_it_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The path makes the text new, so no other test left it in the cache.
    text = f"{tmp_path}\n\n| Keywords | File |\n|---|---|\n| word | [note](note.md) |\n"
    (tmp_path / "memory-index.md").write_text(text, encoding="utf-8")
    (tmp_path / "note.md").write_text("note\n", encoding="utf-8")
    parsed: list[str] = []
    monkeypatch.setattr(
        memory_index, "_raise_if_nesting_truncated", lambda content, *_: parsed.append(content)
    )

    references = memory_index.check_memory_index_references(tmp_path, [])
    orphans = memory_index.find_orphaned_files([], tmp_path)

    expect_equal((references.issues, orphans), ([], []))
    expect_equal(parsed, [text])


def test_a_policy_job_does_not_load_the_redactor() -> None:
    """Each policy job imports the module, and only a failed workflow test needs the redactor."""
    code = (
        f"import sys; sys.path.insert(0, {REPO_ROOT.as_posix()!r}); "
        "from scripts.validation import run_workflow_local_test; "
        "print('scripts.redact_secrets' in sys.modules)"
    )
    result = run_python("-c", code)
    expect_equal((result.returncode, result.stdout.strip()), (0, "False"))
