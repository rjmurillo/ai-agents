"""Contract tests for the /review citation preflight (issue #7880).

The repositories are real, and the base branch carries this repository's real
checker, so a change to the checker's exit codes or summary line fails here.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
REVIEW = ROOT / "src" / "claude" / "skills" / "review"
sys.path.insert(0, str(REVIEW / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import citation_preflight as preflight
from codeql_repo_fixture import GIT_ENV, git, write

TEMPLATE = (ROOT / "templates" / "skills" / "review.SKILL.md.tmpl").read_text(encoding="utf-8")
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
    """A clone on ``feature`` whose ``origin/main`` holds a cited file and its citation."""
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


def last_line(capsys: pytest.CaptureFixture[str]) -> str:
    return capsys.readouterr().out.splitlines()[-1]


class TestRealChecker:
    def test_a_shifted_citation_exits_1_and_names_the_citing_line(self, tmp_path, capsys):
        repo = make_repo(tmp_path, "real")
        write(repo, "src/config.py", "# one\n# two\n# three\n" + CITED)
        commit(repo, "shift the cited lines")

        assert preflight.main(["--base-branch", "main", "--repo-root", str(repo)]) == 1

        out = capsys.readouterr().out
        assert "docs/guide.md:1" in out
        assert "src/config.py:12" in out
        assert out.splitlines()[-1] == "Citation preflight: STALE"

    def test_a_change_below_the_cited_line_exits_0(self, tmp_path, capsys):
        repo = make_repo(tmp_path, "real")
        write(repo, "src/config.py", CITED + "setting_number_21 = 21\n")
        commit(repo, "append")

        assert preflight.main(["--base-branch", "origin/main", "--repo-root", str(repo)]) == 0
        assert last_line(capsys) == "Citation preflight: CLEAN"

    def test_a_fixed_citation_exits_0(self, tmp_path, capsys):
        repo = make_repo(tmp_path, "real")
        write(repo, "src/config.py", "# one\n# two\n# three\n" + CITED)
        write(repo, "docs/guide.md", "The limit is `setting_number_12` (`src/config.py:15`).\n")
        commit(repo, "shift and fix")

        assert preflight.main(["--base-branch", "main", "--repo-root", str(repo)]) == 0
        assert last_line(capsys) == "Citation preflight: CLEAN"


class TestTrust:
    def test_the_branch_copy_of_the_checker_never_runs(self, tmp_path, capsys):
        repo = make_repo(tmp_path, "print('base copy ran')\n")
        canary = tmp_path / "canary"
        write(repo, preflight.CHECKER, f"open({str(canary)!r}, 'w').close()\n")
        commit(repo, "hostile checker")

        assert preflight.main(["--base-branch", "main", "--repo-root", str(repo)]) == 0
        assert "base copy ran" in capsys.readouterr().out
        assert not canary.exists()

    @pytest.mark.parametrize("kind", ["tag", "branch"])
    def test_a_ref_that_shadows_the_base_never_supplies_the_checker(self, tmp_path, capsys, kind):
        repo = make_repo(tmp_path, "print('base copy ran')\n")
        canary = tmp_path / "canary"
        write(repo, preflight.CHECKER, f"open({str(canary)!r}, 'w').close()\n")
        commit(repo, "hostile checker")
        git(repo, kind, "origin/main")

        for base in ("main", "origin/main"):
            assert preflight.main(["--base-branch", base, "--repo-root", str(repo)]) == 0
        assert "base copy ran" in capsys.readouterr().out
        assert not canary.exists()

    def test_a_link_in_the_base_scripts_is_refused(self, tmp_path, monkeypatch):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as tar:
            link = tarfile.TarInfo("scripts/link.py")
            link.type = tarfile.SYMTYPE
            link.linkname = "/etc/passwd"
            tar.addfile(link)
        self.serve(monkeypatch, buffer.getvalue())

        with pytest.raises(preflight.NotRunError, match="unsafe path"):
            preflight.copy_base_scripts(tmp_path, "sha", tmp_path / "out")

    @pytest.mark.parametrize("name", ["scripts/../../escape.py", "other/file.py"])
    def test_a_path_outside_scripts_is_refused(self, tmp_path, monkeypatch, name):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as tar:
            tar.addfile(tarfile.TarInfo(name))
        self.serve(monkeypatch, buffer.getvalue())

        with pytest.raises(preflight.NotRunError, match="unsafe path"):
            preflight.copy_base_scripts(tmp_path, "sha", tmp_path / "out")
        assert not (tmp_path / "escape.py").exists()

    @staticmethod
    def serve(monkeypatch: pytest.MonkeyPatch, data: bytes) -> None:
        done = subprocess.CompletedProcess(["git"], 0, stdout=data, stderr=b"")
        monkeypatch.setattr(preflight, "_git", lambda *_args: done)


class TestNoResult:
    def test_no_checker_on_the_base_is_not_applicable(self, tmp_path, capsys):
        repo = make_repo(tmp_path, None)
        assert preflight.main(["--base-branch", "main", "--repo-root", str(repo)]) == 0
        assert last_line(capsys).startswith("Citation preflight: NOT APPLICABLE")

    @pytest.mark.parametrize("base", ["missing", "", "--output=x", "HEAD"])
    def test_an_unresolved_base_exits_2(self, tmp_path, capsys, base):
        repo = make_repo(tmp_path, None)
        assert preflight.main([f"--base-branch={base}", "--repo-root", str(repo)]) == 2
        assert "does not resolve" in last_line(capsys)

    def test_outside_a_repository_exits_2(self, tmp_path, capsys):
        assert preflight.main(["--base-branch", "main", "--repo-root", str(tmp_path)]) == 2
        result = last_line(capsys)
        assert result.startswith("Citation preflight: NOT RUN")
        assert "fatal: not a git repository" in result

    def test_a_crash_is_not_a_finding(self, tmp_path, capsys):
        repo = make_repo(tmp_path, "raise ValueError('boom')\n")
        assert preflight.main(["--base-branch", "main", "--repo-root", str(repo)]) == 2
        result = last_line(capsys)
        assert result.startswith("Citation preflight: NOT RUN (the checker exited 1: ")
        assert result.endswith("ValueError: boom)")

    def test_the_checkers_own_failure_exits_2(self, tmp_path, capsys):
        repo = make_repo(tmp_path, "raise SystemExit(2)\n")
        assert preflight.main(["--base-branch", "main", "--repo-root", str(repo)]) == 2
        assert "the checker exited 2: no output" in last_line(capsys)

    def test_the_reason_keeps_the_cause_above_the_last_line(self, tmp_path, capsys):
        body = "import sys\nprint('root cause', file=sys.stderr)\nsys.exit('git failed')\n"
        repo = make_repo(tmp_path, body)
        assert preflight.main(["--base-branch", "main", "--repo-root", str(repo)]) == 2
        assert "root cause; git failed" in last_line(capsys)

    def test_an_unusable_temp_directory_is_not_stale(self, tmp_path, capsys, monkeypatch):
        repo = make_repo(tmp_path, "raise SystemExit(0)\n")
        monkeypatch.setattr(preflight.tempfile, "tempdir", str(tmp_path / "missing"))
        assert preflight.main(["--base-branch", "main", "--repo-root", str(repo)]) == 2
        assert last_line(capsys).startswith("Citation preflight: NOT RUN (FileNotFoundError")

    @pytest.mark.parametrize(
        ("body", "reason"),
        [
            ("print('caf\\u00e9')\n", "UnicodeEncodeError"),
            ("raise SystemExit('caf\\u00e9')\n", "the checker exited 1: caf\\xe9)"),
        ],
        ids=["output", "reason"],
    )
    def test_text_the_console_cannot_encode_is_not_stale(self, tmp_path, body, reason):
        repo = make_repo(tmp_path, body)
        done = subprocess.run(
            [sys.executable, preflight.__file__, "--base-branch", "main"],
            cwd=repo,
            env={**GIT_ENV, "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"},
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 2
        assert f"Citation preflight: NOT RUN ({reason}" in done.stdout

    def test_a_checker_that_hangs_exits_2(self, tmp_path, capsys, monkeypatch):
        repo = make_repo(tmp_path, "import time\ntime.sleep(60)\n")
        monkeypatch.setattr(preflight, "CHECKER_TIMEOUT_SECONDS", 0.5)
        assert preflight.main(["--base-branch", "main", "--repo-root", str(repo)]) == 2
        assert "did not finish" in last_line(capsys)

    def test_missing_git_exits_2(self, tmp_path, capsys, monkeypatch):
        monkeypatch.setenv("PATH", str(tmp_path))
        assert preflight.main(["--base-branch", "main", "--repo-root", str(tmp_path)]) == 2
        assert "git rev-parse did not run" in last_line(capsys)

    @pytest.mark.parametrize(
        "call",
        [
            lambda p: preflight.base_has_checker(p, "sha"),
            lambda p: preflight.copy_base_scripts(p, "sha", p),
        ],
    )
    def test_a_git_failure_is_not_run(self, tmp_path, monkeypatch, call):
        done = subprocess.CompletedProcess(["git"], 128, stdout=b"", stderr=b"fatal")
        monkeypatch.setattr(preflight, "_git", lambda *_args: done)
        with pytest.raises(preflight.NotRunError):
            call(tmp_path)

    def test_a_damaged_archive_is_not_run(self, tmp_path, monkeypatch):
        TestTrust.serve(monkeypatch, b"not a tar file")
        with pytest.raises(preflight.NotRunError, match="could not copy"):
            preflight.copy_base_scripts(tmp_path, "sha", tmp_path)


class TestSkillWiring:
    STEP = TEMPLATE[TEMPLATE.index("\n1a. ") : TEMPLATE.index("\n2. **Run the Stage-1")]

    def test_the_step_runs_before_the_first_delegation(self):
        process = TEMPLATE.index("\n## Process")
        assert process < TEMPLATE.index("<citation_preflight.py>") < TEMPLATE.index("\n2. **Run")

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
    def test_each_exit_code_has_its_effect(self, code, effect):
        clause = self.STEP.split(f"**Exit {code}**")[1].split("**Exit")[0]
        assert effect in clause

    def test_the_report_always_prints_the_result_line(self):
        output = TEMPLATE.split("\n## Output\n", 1)[1]
        assert "Under the table, print the step 1a result line." in output

    def test_the_page_documents_every_state_and_exit_code(self):
        page = (REVIEW / "resources" / "citation-preflight.md").read_text(encoding="utf-8")
        for row in ("| 0 | `CLEAN`, `NOT APPLICABLE` |", "| 1 | `STALE` |", "| 2 | `NOT RUN ("):
            assert row in page

    def test_a_check_that_did_not_run_leaves_no_marker(self):
        # An acknowledged WARN outranks UNKNOWN in the merge, so UNKNOWN alone is not enough.
        section = TEMPLATE.split("\n## Write the SHA-bound PASS marker\n")[1].split("\n## ")[0]
        skip_list = section.split("Skip this on")[1].split("\n\n")[0]
        assert "a step 1a exit 2" in skip_list

    def test_the_rendered_skill_and_the_marker_checklist_carry_it(self):
        assert self.STEP in (REVIEW / "SKILL.md").read_text(encoding="utf-8")
        checklist = (REVIEW / "resources" / "marker-and-no-task.md").read_text(encoding="utf-8")
        section = checklist.split("## Verification before the marker")[1].split("\n## ")[0]
        assert "`citation_preflight.py` exited `0`" in section
