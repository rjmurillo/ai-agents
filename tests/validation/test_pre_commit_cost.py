"""The pre-commit hook does no work twice and keeps its job order (ADR-104)."""

from __future__ import annotations

import json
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


def _shape(entry: dict) -> str | tuple[str, list]:
    """Describe one entry.

    Returns:
        The job name, or the kind of the group with the shape of each entry in it.
    """
    group = entry.get("group")
    if not group:
        return entry["name"]
    kind = next((kind for kind in ("parallel", "piped") if group.get(kind)), "plain")
    return kind, [_shape(child) for child in group["jobs"]]


@pytest.fixture(scope="module")
def entries() -> list[dict]:
    config = yaml.safe_load((REPO_ROOT / "lefthook.yml").read_text(encoding="utf-8"))
    return config["pre-commit"]["jobs"]


@pytest.fixture(scope="module")
def jobs(entries: list[dict]) -> list[tuple[str, bool]]:
    return list(_jobs(entries, parallel=False))


def test_the_first_guards_run_side_by_side_before_a_fixer(jobs: list[tuple[str, bool]]) -> None:
    names = [name for name, _ in jobs]
    guards = ["branch-policy", "branch-context-policy", "push-lock-commit-guard"]
    first = names.index(guards[0])

    expect_equal(jobs[first : first + 3], [(name, True) for name in guards])
    expect(first + 3 <= names.index("markdown-autofix"), "a fixer runs before a guard")


def test_memory_checks_read_the_new_token_counts_beside_the_policy_checks(
    jobs: list[tuple[str, bool]],
) -> None:
    names = [name for name, _ in jobs]
    readers = ["memory-size", "memory-index", "memory-token-counts", "memory-tier"]
    first = names.index(readers[0])

    expect_equal(jobs[first : first + 4], [(name, True) for name in readers])
    expect(names.index("stage-memory-index") < names.index("secret-scan"), "a reader ran early")
    expect(names.index("generate-agents") > first, "the memory readers wait for a generator")


def test_the_context_check_runs_after_the_generators_that_change_its_sources(
    jobs: list[tuple[str, bool]],
) -> None:
    names = [name for name, _ in jobs]
    context = names.index("context-output-check")

    expect_equal(jobs[context], ("context-output-check", True))
    for writer in ("markdown-autofix", "stage-mcp-config", "stage-generated-agents"):
        expect(names.index(writer) < context, f"{writer} runs after the context check")


def test_no_job_reads_a_memory_while_another_job_links_it(entries: list[dict]) -> None:
    writers = ["memory-cross-reference", "stage-memory-cross-references"]
    readers = ("parallel", ["memory-skill-format", "memory-placement"])

    expected = ("parallel", [("piped", [*writers, readers]), "context-output-check"])
    shapes = [_shape(entry) for entry in entries]
    expect(expected in shapes, f"{expected} is not in: {shapes}")


def test_no_context_output_reads_a_file_that_a_later_job_writes() -> None:
    """The context check runs beside the job that links memories, so neither may need the other."""
    manifest = json.loads(
        (REPO_ROOT / ".project-toolkit/context-output-manifest.json").read_text(encoding="utf-8")
    )
    paths = [path for entry in manifest["entries"] for path in entry.values()]
    expect(paths, "the manifest has no entries")
    written = (MEMORY_DIR, ".project-toolkit/memory/episodes")
    expect_equal([path for path in paths if path.startswith(written)], [])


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


def _symlink_or_skip(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("this platform cannot create a symlink")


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


def test_a_policy_job_loads_yaml_and_the_lane_planner_at_first_use() -> None:
    code = (
        f"import sys; sys.path.insert(0, {REPO_ROOT.as_posix()!r}); "
        "from scripts.validation import git_hook_policy as policy; "
        "print('yaml.loader' in sys.modules, 'concurrent.futures' in sys.modules); "
        "print(policy.yaml.safe_load('a: 1'), policy.pytest_lanes.plan_lanes.__name__); "
        "print(sys.modules['scripts.validation'].pytest_lanes is policy.pytest_lanes)"
    )
    result = run_python("-c", code)
    expect_equal(
        (result.returncode, result.stdout.splitlines()),
        (0, ["False False", "{'a': 1} plan_lanes", "True"]),
    )


@pytest.mark.parametrize("linked", ["b.md", "deep"])
def test_staging_refuses_a_symlink_after_a_safe_file_of_the_same_directory(
    memory_repo: Path, capsys: pytest.CaptureFixture[str], linked: str
) -> None:
    """``a.md`` proves the directory safe, and that must not cover a symlink inside it."""
    memories = memory_repo / MEMORY_DIR
    (memories / "a.md").write_text("a\n", encoding="utf-8")
    outside = memory_repo / "outside"
    outside.mkdir()
    (outside / "x.md").write_text("x\n", encoding="utf-8")
    target = outside / "x.md" if linked.endswith(".md") else outside
    _symlink_or_skip(memories / linked, target)

    found = [memories / "a.md", memories / linked]
    if target == outside:
        found[1] = memories / linked / "x.md"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(policy, "_generated_candidates", lambda *_: found)
        expect_equal(policy.stage_generated("memory", memory_repo), 2)

    expect("refusing to stage unsafe path" in capsys.readouterr().err, "no reason was printed")


def _imitate_junctions(monkeypatch: pytest.MonkeyPatch, targets: dict[Path, Path]) -> None:
    """A Windows junction is a directory that only ``resolve`` shows to lead elsewhere."""
    resolve = Path.resolve

    def resolve_junction(path: Path, *, strict: bool = False) -> Path:
        for place in (path, *path.parents):
            if place in targets:
                return targets[place] / path.relative_to(place)
        return resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve_junction)


def test_staging_refuses_a_junction_after_a_safe_file_of_the_same_directory(
    memory_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    memories = memory_repo / MEMORY_DIR
    (memories / "a.md").write_text("a\n", encoding="utf-8")
    junction = memories / "b.md"
    junction.mkdir()
    _imitate_junctions(monkeypatch, {junction: memory_repo.parent / "outside"})
    monkeypatch.setattr(policy, "_generated_candidates", lambda *_: [memories / "a.md", junction])

    expect_equal(policy.stage_generated("memory", memory_repo), 2)
    expect("refusing to stage unsafe path" in capsys.readouterr().err, "no reason was printed")


def test_a_junction_that_leads_back_inside_does_not_make_its_directory_safe(
    memory_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``deep`` leads outside, and its ``a.md`` leads back, so ``a.md`` alone is safe."""
    memories = memory_repo / MEMORY_DIR
    deep = memories / "deep"
    (deep / "a.md").mkdir(parents=True)
    (deep / "b.md").write_text("b\n", encoding="utf-8")
    outside = memory_repo.parent / "outside"
    _imitate_junctions(monkeypatch, {deep / "a.md": memories, deep: outside})
    found = [deep / "a.md", deep / "b.md"]
    monkeypatch.setattr(policy, "_generated_candidates", lambda *_: found)

    expect_equal(policy.stage_generated("memory", memory_repo), 2)
    expect("deep/b.md" in capsys.readouterr().err, "b.md was not the refused path")


def test_staging_checks_one_directory_in_full_once(
    memory_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checked: list[str] = []

    def full_check(repo_root: Path, relative_path: str) -> Path:
        checked.append(relative_path)
        return repo_root / relative_path

    monkeypatch.setattr(policy, "_safe_output_path", full_check)
    memories = memory_repo / MEMORY_DIR
    found = [memories / f"{name}.md" for name in ("changed", "gone", "same")]
    monkeypatch.setattr(policy, "_generated_candidates", lambda *_: found)

    expect_equal(policy.stage_generated("memory", memory_repo), 0)
    # The output directory itself, then only the first of its three files.
    expect_equal(checked, [MEMORY_DIR, f"{MEMORY_DIR}/changed.md"])


@pytest.mark.parametrize(
    ("reference", "reason"),
    [
        ("../outside", "Path traversal"),
        ("topic/../../outside", "Path traversal"),
        ("linked", "symbolic link"),
        ("linked-topic/note", "symbolic link"),
        ("missing", "non-existent file"),
        ("topic/../note", ""),
        ("topic/note", ""),
    ],
)
def test_an_index_reference_still_resolves_inside_the_memory_root(
    tmp_path: Path, reference: str, reason: str
) -> None:
    memories = tmp_path / "memories"
    (memories / "topic").mkdir(parents=True)
    for path in ("outside.md", "memories/note.md", "memories/topic/note.md"):
        (tmp_path / path).write_text("note\n", encoding="utf-8")
    _symlink_or_skip(memories / "linked.md", memories / "note.md")
    _symlink_or_skip(memories / "linked-topic", memories / "topic")
    text = f"| Keywords | File |\n|---|---|\n| word | [note]({reference}.md) |\n"
    (memories / "memory-index.md").write_text(text, encoding="utf-8")

    issues = memory_index.check_memory_index_references(memories, []).issues

    expect_equal(len(issues), 1 if reason else 0)
    expect(all(reason in issue for issue in issues), f"{issues} does not say {reason}")
