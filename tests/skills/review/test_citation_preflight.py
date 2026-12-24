"""Contract tests for the /review citation preflight (issue #7880).

The repositories are real, and the base branch carries this repository's real
checker, so a change to the checker's exit codes or summary line fails here.
"""

from __future__ import annotations

import io
import shutil
import sys
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
REVIEW = ROOT / "src" / "claude" / "skills" / "review"

import citation_preflight as preflight
from codeql_repo_fixture import git, write

from tests.lib.expectations import expect, expect_equal

TEMPLATE = (ROOT / "templates" / "skills" / "review.SKILL.md.tmpl").read_text(encoding="utf-8")
STEP = TEMPLATE[TEMPLATE.index("\n1a. ") : TEMPLATE.index("\n2. **Run the Stage-1")]
CITED = "".join(f"setting_number_{n} = {n}\n" for n in range(1, 21))
CITING = "The limit is `setting_number_12` (`src/config.py:12`).\n"


def commit(repo: Path, message: str) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-m", message)


def copy_real_checker(repo: Path) -> None:
    for pattern in ("__init__.py", "cli_exec.py", "ci/*.py", "validation/*.py"):
        for source in (ROOT / "scripts").glob(pattern):
            target = repo / source.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


def make_repo(tmp_path: Path, checker: str | None) -> Path:
    """Make a clone on ``feature`` whose ``origin/main`` holds a cited file and its citation.

    Returns:
        The clone's root.
    """
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "--bare", "-b", "main", str(origin))
    repo = tmp_path / "work"
    git(tmp_path, "clone", str(origin), str(repo))
    git(repo, "checkout", "-b", "main")
    write(repo, "src/config.py", CITED)
    write(repo, "docs/guide.md", CITING)
    if checker == "real":
        copy_real_checker(repo)
    elif checker is not None:
        write(repo, preflight.CHECKER, checker)
    commit(repo, "base")
    git(repo, "push", "origin", "main")
    git(repo, "checkout", "-b", "feature")
    return repo


def shift_the_cited_lines(repo: Path) -> None:
    write(repo, "src/config.py", "# one\n# two\n# three\n" + CITED)


def run(repo: Path, base: str = "main") -> int:
    return preflight.main([f"--base-branch={base}", "--repo-root", str(repo)])


def lines(capsys: pytest.CaptureFixture[str]) -> list[str]:
    return capsys.readouterr().out.splitlines()


def expect_not_run(repo: Path, capsys: pytest.CaptureFixture[str], reason: str) -> None:
    expect_equal(run(repo), 2)
    result = lines(capsys)[-1]
    expect(result.startswith("Citation preflight: NOT RUN ("), result)
    expect(reason in result, result)


def answer_git(monkeypatch: pytest.MonkeyPatch, subcommand: str, **result: int | bytes) -> None:
    """Give one git subcommand a fixed result, and run every other command."""
    real = preflight.run_process

    def fake(command, cwd, timeout, env=None):
        if command[:2] == ["git", subcommand]:
            return SimpleNamespace(**{"returncode": 0, "stdout": b"", "stderr": b"", **result})
        return real(command, cwd, timeout, env)

    monkeypatch.setattr(preflight, "run_process", fake)


def test_a_shifted_citation_exits_1_and_names_the_citing_line(tmp_path, capsys):
    repo = make_repo(tmp_path, "real")
    shift_the_cited_lines(repo)
    commit(repo, "shift the cited lines")

    expect_equal(run(repo), 1)

    out = lines(capsys)
    expect(any("docs/guide.md:1" in line and "src/config.py:12" in line for line in out), str(out))
    expect_equal(out[-1], "Citation preflight: STALE")


def test_inherited_git_variables_do_not_select_another_repository(tmp_path, capsys, monkeypatch):
    for name in ("stale", "clean"):
        (tmp_path / name).mkdir()
    stale, clean = (make_repo(tmp_path / name, "real") for name in ("stale", "clean"))
    shift_the_cited_lines(stale)
    commit(stale, "shift the cited lines")
    monkeypatch.setenv("GIT_DIR", str(clean / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(clean))

    expect_equal(run(stale), 1)
    expect_equal(lines(capsys)[-1], "Citation preflight: STALE")


def test_a_change_below_the_cited_line_exits_0(tmp_path, capsys):
    repo = make_repo(tmp_path, "real")
    write(repo, "src/config.py", CITED + "setting_number_21 = 21\n")
    commit(repo, "append")

    expect_equal(run(repo, "origin/main"), 0)
    expect_equal(lines(capsys)[-1], "Citation preflight: CLEAN")


def test_a_fixed_citation_exits_0(tmp_path, capsys):
    repo = make_repo(tmp_path, "real")
    shift_the_cited_lines(repo)
    write(repo, "docs/guide.md", "The limit is `setting_number_12` (`src/config.py:15`).\n")
    commit(repo, "shift and fix")

    expect_equal(run(repo), 0)
    expect_equal(lines(capsys)[-1], "Citation preflight: CLEAN")


@pytest.mark.parametrize("shadow", [None, "tag", "branch"])
def test_only_the_base_copy_of_the_checker_runs(tmp_path, capsys, shadow):
    repo = make_repo(tmp_path, "print('base copy ran')\n")
    canary = tmp_path / "canary"
    write(repo, preflight.CHECKER, f"open({canary.as_posix()!r}, 'w').close()\n")
    commit(repo, "hostile checker")
    if shadow:
        git(repo, shadow, "origin/main")

    for base in ("main", "origin/main"):
        expect_equal(run(repo, base), 0)
        expect_equal(lines(capsys), ["base copy ran", "Citation preflight: CLEAN"])
    expect(not canary.exists(), "the branch copy of the checker ran")


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("scripts/link.py", tarfile.SYMTYPE),
        ("scripts/../../escape.py", tarfile.REGTYPE),
        ("other/file.py", tarfile.REGTYPE),
    ],
)
def test_an_unsafe_archive_member_is_refused(tmp_path, capsys, monkeypatch, name, kind):
    repo = make_repo(tmp_path, "raise SystemExit(0)\n")
    member = tarfile.TarInfo(name)
    member.type = kind
    member.linkname = "/etc/passwd" if kind == tarfile.SYMTYPE else ""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        tar.addfile(member)
    answer_git(monkeypatch, "archive", stdout=buffer.getvalue())

    expect_not_run(repo, capsys, "unsafe path in the base scripts")


def test_no_checker_on_the_base_is_not_applicable(tmp_path, capsys):
    expect_equal(run(make_repo(tmp_path, None)), 0)
    expect(lines(capsys)[-1].startswith("Citation preflight: NOT APPLICABLE"), "wrong state")


@pytest.mark.parametrize("base", ["missing", "", "--output=x", "HEAD"])
def test_an_unresolved_base_exits_2(tmp_path, capsys, base):
    expect_equal(run(make_repo(tmp_path, None), base), 2)
    expect("does not resolve; fetch it" in lines(capsys)[-1], "wrong reason")


def test_outside_a_repository_exits_2(tmp_path, capsys):
    expect_not_run(tmp_path, capsys, "fatal: not a git repository")


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ("raise ValueError('boom')\n", "the checker exited 1: "),
        ("raise ValueError('boom')\n", "ValueError: boom)"),
        ("raise SystemExit(2)\n", "the checker exited 2: no output"),
        (
            "import sys\nprint('root cause', file=sys.stderr)\nsys.exit('git failed')\n",
            "root cause; git failed",
        ),
    ],
)
def test_a_checker_fault_is_not_a_finding(tmp_path, capsys, body, reason):
    expect_not_run(make_repo(tmp_path, body), capsys, reason)


def test_an_unusable_temp_directory_is_not_stale(tmp_path, capsys, monkeypatch):
    repo = make_repo(tmp_path, "raise SystemExit(0)\n")
    monkeypatch.setattr(preflight.tempfile, "tempdir", str(tmp_path / "missing"))
    expect_not_run(repo, capsys, "No such file or directory")


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ("print('caf\\u00e9')\n", "'ascii' codec can't encode"),
        ("raise SystemExit('caf\\u00e9')\n", "the checker exited 1: caf\\xe9)"),
    ],
    ids=["output", "reason"],
)
def test_text_the_console_cannot_encode_is_not_stale(tmp_path, monkeypatch, body, reason):
    repo = make_repo(tmp_path, body)
    console = io.TextIOWrapper(io.BytesIO(), encoding="ascii", write_through=True)
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", console)
        code = run(repo)

    expect_equal(code, 2)
    out = console.buffer.getvalue().decode("ascii")
    expect(f"Citation preflight: NOT RUN ({reason}" in out, out)


def test_a_checker_that_hangs_exits_2(tmp_path, capsys, monkeypatch):
    repo = make_repo(tmp_path, "import time\ntime.sleep(60)\n")
    monkeypatch.setattr(preflight, "CHECKER_TIMEOUT_SECONDS", 0.5)
    expect_not_run(repo, capsys, "did not finish in 0.5 seconds")


def test_missing_git_exits_2(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    expect_not_run(tmp_path, capsys, "'git'")


@pytest.mark.parametrize("subcommand", ["ls-tree", "archive"])
def test_a_git_failure_is_not_run(tmp_path, capsys, monkeypatch, subcommand):
    repo = make_repo(tmp_path, "raise SystemExit(0)\n")
    answer_git(monkeypatch, subcommand, returncode=128, stderr=b"fatal: bad object")
    expect_not_run(repo, capsys, f"git {subcommand} failed: fatal: bad object")


def test_a_damaged_archive_is_not_run(tmp_path, capsys, monkeypatch):
    repo = make_repo(tmp_path, "raise SystemExit(0)\n")
    answer_git(monkeypatch, "archive", stdout=b"not a tar file")
    expect_not_run(repo, capsys, "ReadError")


def test_the_step_runs_before_the_first_delegation():
    places = [TEMPLATE.index(t) for t in ("\n## Process", "<citation_preflight.py>", "\n2. **Run")]
    expect_equal(places, sorted(places))


@pytest.mark.parametrize(
    ("code", "effect"),
    [
        ("1", "`SKIPPED`"),
        ("1", "`CRITICAL_FAIL`"),
        ("2", "`UNKNOWN`"),
        ("2", "once more"),
        ("0", "go on"),
    ],
)
def test_each_exit_code_has_its_effect(code, effect):
    clause = STEP.split(f"**Exit {code}**")[1].split("**Exit")[0]
    expect(effect in clause, clause)


def test_the_report_always_prints_the_result_line():
    every_exit = STEP.split("**Exit 1**")[0]
    expect("Print its result line under the table." in every_exit, every_exit)


def test_hermes_drops_the_step_and_every_mention_of_it():
    # The Hermes build drops a line that names an excluded file, so a mention of the
    # step on any other line would name a step that copy does not define.
    pack = ROOT / "src" / "hermes" / "project-toolkit-delivery" / "skills" / "review"
    expect("1a" not in (pack / "SKILL.md").read_text(encoding="utf-8"), "step 1a is mentioned")
    pages = sorted(pack.rglob("*.md"))
    expect(len(pages) > 1, "the pack holds no pages")
    dangling = [p.name for p in pages if "citation-preflight.md" in p.read_text(encoding="utf-8")]
    expect_equal(dangling, [])


def test_the_page_documents_every_state_and_exit_code():
    page = (REVIEW / "resources" / "citation-preflight.md").read_text(encoding="utf-8")
    for row in ("| 0 | `CLEAN`, `NOT APPLICABLE` |", "| 1 | `STALE` |", "| 2 | `NOT RUN ("):
        expect(row in page, f"the page lacks {row}")


def test_a_check_that_did_not_run_leaves_no_marker():
    # An acknowledged WARN outranks UNKNOWN in the merge, so UNKNOWN alone is not enough.
    clause = STEP.split("**Exit 2**")[1].split("**Exit")[0]
    expect("write no marker" in clause, clause)


def test_the_rendered_skill_and_the_marker_checklist_carry_it():
    expect(STEP in (REVIEW / "SKILL.md").read_text(encoding="utf-8"), "SKILL.md lacks step 1a")
    checklist = (REVIEW / "resources" / "marker-and-no-task.md").read_text(encoding="utf-8")
    section = checklist.split("## Verification before the marker")[1].split("\n## ")[0]
    expect("`citation_preflight.py` exited `0`" in section, section)
