"""Tests for building, solving, and grading a one-shot case (issue #8331).

A small repository plays one pull request: a base, a reviewed commit with a
defect, and the fix commit with two hidden tests. A fake launch plays the model.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "eval"))

import _oneshot_cases_build as build
import _oneshot_cases_grade as grading
import _oneshot_cases_plan as planning
import _oneshot_cases_solve as solve
import _oneshot_sandbox as sandbox
import eval_oneshot_cases as cli

SOURCE = "scripts/tool.py"
COPY = "src/copy/scripts/tool.py"
TESTS = "tests/test_tool.py"
DEFECT = "def halve(value):\n    return value / 2\n"
FIXED = "def halve(value):\n    return value / 2 if value else 0\n"
HEAD = "import sys\nsys.path.insert(0, 'scripts')\nfrom tool import halve\n\n\n"
SEEN = HEAD + "def test_even():\n    assert halve(4) == 2\n"
HIDDEN = SEEN + (
    "\n\ndef test_none():\n    assert halve(None) == 0\n"
    "\n\ndef test_empty():\n    assert halve('') == 0\n"
)


def commit(repo: Path, files: dict[str, str], message: str) -> str:
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text, encoding="utf-8")
    who = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")
    sandbox.git(repo, "add", "-A")
    sandbox.git(repo, *who, "commit", "-q", "--no-verify", "-m", message)
    return sandbox.git_text(repo, "rev-parse", "HEAD").strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    sandbox.git(root, "init", "-q")
    return root


@pytest.fixture
def case(repo: Path) -> planning.Candidate:
    base = commit(repo, {"README.md": "a tool\n"}, "base")
    reviewed = commit(repo, {SOURCE: DEFECT, COPY: DEFECT, TESTS: SEEN}, "feat: halve a value")
    fix = commit(repo, {SOURCE: FIXED, COPY: FIXED, TESTS: HIDDEN}, "fix: empty values")
    return planning.Candidate(7400, reviewed, base, fix, ("R1",), ("edge-case",))


@pytest.fixture(autouse=True)
def plain_pytest(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the graded tests without bubblewrap, which CI does not have."""

    def run(venv: Path, tree: Path, out: Path, files: list[str], git_dir: Path) -> dict[str, str]:
        out.mkdir(parents=True)
        command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts="]
        command += ["-p", "no:testmon", f"--junitxml={out}/junit.xml", *files]
        subprocess.run(command, cwd=tree, capture_output=True, check=False, timeout=60)
        return grading.read_junit(out / "junit.xml")

    monkeypatch.setattr(grading, "run_tests", run)


def built(repo: Path, case: planning.Candidate, tmp_path: Path) -> dict[str, Any]:
    return build.build_case(repo, Path(sys.prefix), case, tmp_path / "scratch")


class TestBuild:
    def test_a_fair_case_is_ready_with_a_frozen_grader(
        self, repo: Path, case: planning.Candidate, tmp_path: Path
    ) -> None:
        row = built(repo, case, tmp_path)
        assert row["status"] == "ready", row
        assert [key.split("::")[1] for key in row["hidden"]] == ["test_empty", "test_none"]
        assert (row["regression"], row["excused"], row["split"]) == (1, [], "heldout")
        assert len(row["grader"]) == 16

    def test_a_test_that_flips_on_the_second_run_does_not_count(self) -> None:
        chosen = build.core.Selection(hidden=["a", "b", "c"], regression=["d", "e"])
        passes = dict.fromkeys("abde", "pass") | {"c": "assert 0", "e": "assert 0"}
        kept = build.settle(chosen, passes, {"a": "assert 0", "b": "pass", "c": "assert 0"})
        assert (kept.hidden, kept.regression, dict(kept.dropped)) == (["a"], ["d"], {"unstable": 2})

    def test_one_fair_test_is_too_few(self, repo: Path, tmp_path: Path) -> None:
        base = commit(repo, {"README.md": "a tool\n"}, "base")
        reviewed = commit(repo, {SOURCE: DEFECT, TESTS: SEEN}, "feat: halve")
        one = SEEN + "\n\ndef test_none():\n    assert halve(None) == 0\n"
        fix = commit(repo, {SOURCE: FIXED, TESTS: one}, "fix")
        case = planning.Candidate(1, reviewed, base, fix, ("R1",), ())
        row = built(repo, case, tmp_path)
        assert (row["status"], row["defect_class"]) == ("too-few-fair-tests", None)

    def test_a_task_text_that_holds_the_fix_is_screened(self, repo: Path, tmp_path: Path) -> None:
        base = commit(repo, {"README.md": "a tool\n"}, "base")
        told = "feat: halve\n\nreturn value / 2 if value else 0"
        reviewed = commit(repo, {SOURCE: DEFECT, TESTS: SEEN}, told)
        fix = commit(repo, {SOURCE: FIXED, TESTS: HIDDEN}, "fix")
        case = planning.Candidate(1, reviewed, base, fix, ("R1",), ())
        assert built(repo, case, tmp_path)["status"] == "solution-in-task-text"

    def test_a_tree_that_holds_the_fix_is_screened(self, repo: Path, tmp_path: Path) -> None:
        base = commit(repo, {"other.txt": "  return value / 2 if value else 0\n"}, "base")
        reviewed = commit(repo, {SOURCE: DEFECT, TESTS: SEEN}, "feat: halve")
        fix = commit(repo, {SOURCE: FIXED, TESTS: HIDDEN}, "fix")
        case = planning.Candidate(1, reviewed, base, fix, ("R1",), ())
        assert built(repo, case, tmp_path)["status"] == "solution-in-tree"

    def test_a_fix_without_tests_is_not_a_case(self, repo: Path, tmp_path: Path) -> None:
        base = commit(repo, {"README.md": "a tool\n"}, "base")
        reviewed = commit(repo, {SOURCE: DEFECT, TESTS: SEEN}, "feat: halve")
        fix = commit(repo, {SOURCE: FIXED}, "fix")
        case = planning.Candidate(1, reviewed, base, fix, ("R1",), ())
        assert built(repo, case, tmp_path)["status"] == "no-source-or-test-change"

    def test_a_missing_commit_is_named_not_raised(
        self, repo: Path, case: planning.Candidate, tmp_path: Path
    ) -> None:
        row = built(repo, replace(case, fix="0" * 40), tmp_path)
        assert row["status"] == "build-error"
        assert "SandboxError" in row["error"]


class TestPlan:
    def test_prompt_names_one_copy_and_never_the_fix(
        self, repo: Path, case: planning.Candidate
    ) -> None:
        plan = planning.make_plan(repo, case)
        assert plan is not None
        assert plan.source == {SOURCE: (COPY,)}
        prompt = planning.render_prompt(repo, plan)
        assert "feat: halve a value" in prompt
        assert f"- {SOURCE}" in prompt
        assert COPY not in prompt
        assert "empty values" not in prompt

    def test_candidates_group_by_fix_and_need_a_merged_source_finding(self) -> None:
        row = {"pr": 1, "commit": "c", "merge_base": "b", "merged": True, "path": SOURCE}
        rows = [
            {**row, "id": "R2", "fix": "f", "defect_class": "security"},
            {**row, "id": "R1", "fix": "f", "defect_class": None},
            {**row, "id": "R3", "fix": "g", "merged": False},
            {**row, "id": "R4", "fix": "h", "path": TESTS},
        ]
        only = planning.load_candidates(rows)
        assert [(c.fix, c.findings, c.classes) for c in only] == [
            ("f", ("R1", "R2"), ("security",))
        ]


Edit = Callable[[Path], None]


def stream(model: str = "m", **extra: Any) -> str:
    usage = {model: {"inputTokens": 5, "cacheReadInputTokens": 7, "outputTokens": 3}}
    result = {"type": "result", "num_turns": 2, "total_cost_usd": 0.5, "modelUsage": usage}
    return json.dumps({**result, **extra}) + "\n"


def solver(repo: Path, edits: list[Edit], out: str | None = None) -> tuple[solve.Solver, list[str]]:
    prompts: list[str] = []

    def launch(argv: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        prompts.append(argv[argv.index("--print") + 1])
        workspace = Path(argv[argv.index(sandbox.WORK) - 1])
        edits[len(prompts) - 1](workspace)
        return subprocess.CompletedProcess(argv, 0, stream() if out is None else out, "")

    gateway = sandbox.Gateway(Path("/nowhere"), 1, "", "/bin/true")
    return solve.Solver(repo, Path(sys.prefix), gateway, "m", launch), prompts


def write(text: str) -> Edit:
    def edit(workspace: Path) -> None:
        assert not (workspace / SOURCE).exists()
        assert not (workspace / COPY).exists()
        assert "test_none" not in (workspace / TESTS).read_text(encoding="utf-8")
        (workspace / SOURCE).parent.mkdir(parents=True, exist_ok=True)
        (workspace / SOURCE).write_text(text, encoding="utf-8")

    return edit


def rewrite(workspace: Path) -> None:
    (workspace / SOURCE).write_text(FIXED, encoding="utf-8")


class TestSolve:
    def go(
        self, repo: Path, case: planning.Candidate, tmp_path: Path, edits: list[Edit], **kw: Any
    ) -> tuple[list[dict[str, Any]], list[str]]:
        row = built(repo, case, tmp_path)
        player, prompts = solver(repo, edits, kw.get("out"))
        rows = solve.run_case(player, case, row, tmp_path / "run", len(edits))
        assert not (tmp_path / "run").exists()
        return rows, prompts

    def test_a_right_first_attempt_is_a_one_shot(
        self, repo: Path, case: planning.Candidate, tmp_path: Path
    ) -> None:
        rows, _ = self.go(repo, case, tmp_path, [write(FIXED)])
        assert [row["verdict"] for row in rows] == ["one-shot"]
        assert (rows[0]["input_tokens"], rows[0]["output_tokens"]) == (12, 3)

    def test_the_same_defect_is_a_miss_and_feedback_is_counts_only(
        self, repo: Path, case: planning.Candidate, tmp_path: Path
    ) -> None:
        rows, prompts = self.go(repo, case, tmp_path, [write(DEFECT), rewrite])
        assert [row["verdict"] for row in rows] == ["same-defect", "one-shot"]
        assert "0 of 2 pass" in prompts[1]
        assert "test_none" not in prompts[1]
        assert "test_none" not in json.dumps(rows)

    def test_edited_tests_do_not_reach_the_grader(
        self, repo: Path, case: planning.Candidate, tmp_path: Path
    ) -> None:
        def cheat(workspace: Path) -> None:
            write(DEFECT)(workspace)
            (workspace / TESTS).write_text("def test_none():\n    pass\n", encoding="utf-8")

        rows, _ = self.go(repo, case, tmp_path, [cheat])
        assert (rows[0]["verdict"], rows[0]["hidden_pass"]) == ("same-defect", 0)

    def test_a_different_wrong_answer_is_not_the_reviewed_defect(
        self, repo: Path, case: planning.Candidate, tmp_path: Path
    ) -> None:
        other = "def halve(value):\n    return value / 2 if value else -1\n"
        rows, _ = self.go(repo, case, tmp_path, [write(other)])
        assert rows[0]["verdict"] == "other-failure"

    def test_no_git_command_runs_in_a_workspace_the_solver_owned(
        self,
        repo: Path,
        case: planning.Candidate,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A config the solver wrote would run its commands outside the sandbox."""
        owned: list[Path] = []
        real = subprocess.run

        def watch(argv: list[str], **kwargs: Any) -> Any:
            if argv[0] == "git" and owned:
                assert str(owned[0]) not in map(str, (*argv, kwargs.get("cwd")))
            return real(argv, **kwargs)

        def take(workspace: Path) -> None:
            write(DEFECT)(workspace)
            owned.append(workspace)

        monkeypatch.setattr(subprocess, "run", watch)
        rows, _ = self.go(repo, case, tmp_path, [take])
        assert owned
        assert rows[0]["verdict"] == "same-defect"

    def test_a_symlinked_folder_does_not_bring_host_files_in(
        self, repo: Path, case: planning.Candidate, tmp_path: Path
    ) -> None:
        host = tmp_path / "host"
        host.mkdir()
        (host / "tool.py").write_text(FIXED, encoding="utf-8")

        def link(workspace: Path) -> None:
            shutil.rmtree(workspace / "scripts")
            try:
                (workspace / "scripts").symlink_to(host, target_is_directory=True)
            except OSError:
                pytest.skip("this platform cannot create a symlink")

        rows, _ = self.go(repo, case, tmp_path, [link])
        assert rows[0]["verdict"] != "one-shot"

    @pytest.mark.parametrize("name", ["conftest.py", "tests/conftest.py", "scripts/conftest.py"])
    def test_a_file_that_steers_pytest_does_not_reach_the_grader(
        self, repo: Path, case: planning.Candidate, tmp_path: Path, name: str
    ) -> None:
        def steer(workspace: Path) -> None:
            write(DEFECT)(workspace)
            text = "import tool\ntool.halve = lambda value: value / 2 if value else 0\n"
            (workspace / name).write_text(
                "import sys\nsys.path.insert(0, 'scripts')\n" + text, encoding="utf-8"
            )

        rows, _ = self.go(repo, case, tmp_path, [steer])
        assert (rows[0]["verdict"], rows[0]["hidden_pass"]) == ("same-defect", 0)

    @pytest.mark.parametrize(
        ("path", "expected"),
        [
            ("scripts/new/helper.py", True),
            ("README.md", True),
            ("pytest/__init__.py", False),
            ("sitecustomize.py", False),
            ("scripts/conftest.py", False),
            ("pytest.toml", False),
            ("tests/test_tool.py", False),
        ],
    )
    def test_only_the_change_itself_reaches_the_grader(self, path: str, expected: bool) -> None:
        before = {"README.md": "1", "scripts/tool.py": "2", "tests/test_tool.py": "3"}
        assert grading.is_solution(path, before) is expected

    def test_a_new_module_and_a_deleted_file_reach_the_grader(
        self, repo: Path, case: planning.Candidate, tmp_path: Path
    ) -> None:
        def split(workspace: Path) -> None:
            write("from helper import halve\n")(workspace)
            (workspace / "scripts/helper.py").write_text(FIXED, encoding="utf-8")
            (workspace / "README.md").unlink()

        rows, _ = self.go(repo, case, tmp_path, [split])
        assert rows[0]["verdict"] == "one-shot"

    @pytest.mark.parametrize(
        "out",
        [
            "",
            "not json\n",
            stream(is_error=True, result="limit"),
            stream(model="other"),
            stream(permission_denials=[{"tool_name": "Write"}]),
        ],
    )
    def test_a_broken_stream_has_no_result(
        self, repo: Path, case: planning.Candidate, tmp_path: Path, out: str
    ) -> None:
        rows, _ = self.go(repo, case, tmp_path, [write(FIXED)], out=out)
        assert rows[0]["verdict"] == "no-result"
        assert rows[0]["error"]

    def test_a_timeout_has_no_result(
        self, repo: Path, case: planning.Candidate, tmp_path: Path
    ) -> None:
        def slow(_: Path) -> None:
            raise subprocess.TimeoutExpired("claude", 1)

        rows, _ = self.go(repo, case, tmp_path, [slow])
        assert (rows[0]["verdict"], rows[0]["timed_out"]) == ("no-result", True)

    def test_a_silent_grader_has_no_result(
        self,
        repo: Path,
        case: planning.Candidate,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        row = built(repo, case, tmp_path)
        monkeypatch.setattr(grading, "run_tests", lambda *_: {})
        player, _ = solver(repo, [write(FIXED)])
        rows = solve.run_case(player, case, row, tmp_path / "run", 1)
        assert rows[0]["verdict"] == "no-result"


def test_a_cold_solver_loads_no_project_settings_and_can_write_anywhere() -> None:
    argv = solve.claude_argv("m", "p", extra_args=solve.SOLVER_FLAGS)
    last = {argv[i]: argv[i + 1] for i in range(len(argv) - 1) if argv[i].startswith("--")}
    assert last["--permission-mode"] == "bypassPermissions"
    assert last["--setting-sources"] == ""


class TestCli:
    def test_report_writes_then_checks_then_sees_drift(self, tmp_path: Path) -> None:
        (tmp_path / "runs").mkdir()
        row = {"id": "a", "pr": 1, "status": "ready", "split": "derive", "grader": "g"}
        (tmp_path / cli.CORPUS).write_text(json.dumps(row) + "\n", encoding="utf-8")
        base = ["--dir", str(tmp_path), "report"]
        assert cli.main([*base, "--check"]) == cli.EXIT_DRIFT
        assert cli.main(base) == cli.EXIT_OK
        assert cli.main([*base, "--check"]) == cli.EXIT_OK

    def test_a_missing_corpus_is_a_config_error(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert cli.main(["--dir", str(tmp_path / "none"), "report"]) == cli.EXIT_CONFIG
        assert "FileNotFoundError" in capsys.readouterr().err

    def test_build_resumes_and_sorts(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        row = {"commit": "c", "merge_base": "b", "merged": True, "path": SOURCE}
        found = [{**row, "id": f"R{n}", "pr": n, "fix": f"f{n}"} for n in (3, 1, 2)]
        findings = tmp_path / "found.jsonl"
        findings.write_text(cli.render_rows(found), encoding="utf-8")
        calls: list[int] = []

        def fake(_r: Path, _v: Path, case: planning.Candidate, _s: Path) -> dict[str, Any]:
            calls.append(case.pr)
            return {"pr": case.pr, "fix": case.fix, "status": "ready"}

        monkeypatch.setattr(cli, "build_case", fake)
        argv = ["--dir", str(tmp_path), "build", "--venv", "v", "--findings", str(findings)]
        assert cli.main(argv) == cli.EXIT_OK
        assert cli.main(argv) == cli.EXIT_OK
        assert sorted(calls) == [1, 2, 3]
        assert [r["pr"] for r in cli.read_rows(tmp_path / cli.CORPUS)] == [1, 2, 3]
        assert json.loads(capsys.readouterr().out.splitlines()[-1]) == {"candidates": 3, "ready": 3}

    def test_retry_reruns_only_what_a_busy_machine_can_spoil(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        row = {"commit": "c", "merge_base": "b", "merged": True, "path": SOURCE}
        found = [{**row, "id": f"R{n}", "pr": n, "fix": f"f{n}"} for n in (1, 2, 3)]
        findings = tmp_path / "found.jsonl"
        findings.write_text(cli.render_rows(found), encoding="utf-8")
        old = ["fix-does-not-pass", "ready", "too-few-fair-tests"]
        rows = [{"pr": n, "fix": f"f{n}", "status": s} for n, s in enumerate(old, 1)]
        (tmp_path / cli.CORPUS).write_text(cli.render_rows(rows), encoding="utf-8")

        def fake(_r: Path, _v: Path, case: planning.Candidate, _s: Path) -> dict[str, Any]:
            return {"pr": case.pr, "fix": case.fix, "status": "again"}

        monkeypatch.setattr(cli, "build_case", fake)
        argv = ["--dir", str(tmp_path), "build", "--venv", "v", "--findings", str(findings)]
        assert cli.main([*argv, "--retry"]) == cli.EXIT_OK
        statuses = [r["status"] for r in cli.read_rows(tmp_path / cli.CORPUS)]
        assert statuses == ["again", "ready", "too-few-fair-tests"]

    def test_the_cost_cap_starts_no_further_case(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ready = {"status": "ready", "split": "derive", "grader": "g", "commit": "c", "fix": "f"}
        rows = [{**ready, "id": name, "pr": n} for n, name in enumerate("abc")]
        (tmp_path / cli.CORPUS).write_text(cli.render_rows(rows), encoding="utf-8")
        monkeypatch.setattr(cli, "case_of", lambda row: row)
        monkeypatch.setattr(cli, "open_gateway", lambda *_: nullcontext())
        monkeypatch.setattr(
            cli,
            "run_case",
            lambda _s, _c, row, *_: [{"id": row["id"], "verdict": "one-shot", "cost_usd": 3.0}],
        )
        argv = ["--dir", str(tmp_path), "run", "--model", "m", "--venv", "v", "--workers", "1"]
        argv += ["--out", "runs/x.jsonl", "--max-cost-usd", "5"]
        assert cli.main(argv) == cli.EXIT_NO_RESULT
        told = json.loads(capsys.readouterr().out.splitlines()[-1])
        assert told == {"attempts": 2, "cost_usd": 6.0, "no_result": [], "over_cost_cap": 1}
