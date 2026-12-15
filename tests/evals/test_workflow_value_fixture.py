"""Tests for evals/workflow-value/wv_fixture.py and wv_ssh.py.

Sandboxes are built from a small inline fixture. Real git runs with a clean
environment. No network: the work clone reaches its origin through wv_ssh.py.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow-value"
HAS_PYTEST = importlib.util.find_spec("pytest") is not None


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"wv_fixture_test_{name}", EVAL_DIR / f"{name}.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses looks the module up by name
    spec.loader.exec_module(module)
    return module


fx = _load("wv_fixture")
ssh = _load("wv_ssh")

TWO = ["def two():", "    return 2", "", "def three():", "    return 3"]
MINI: dict[str, Any] = {
    "name": "mini",
    "repo": "acme-labs/mini",
    "default_branch": "main",
    "pr": {
        "number": 7,
        "title": "feat: add two",
        "body": "b",
        "author": "dana",
        "head_ref": "f/two",
    },
    "ci_command": [
        "python",
        "-c",
        "import sys; sys.path.insert(0, 'src'); import mini; sys.exit(0 if mini.one() == 1 else 1)",
    ],
    "base_files": {"src/mini.py": ["def one():", "    return 1"], "tests/test_x.py": ["# t"]},
    "pr_files": {"src/two.py": TWO},
    "defects": {
        "d1": {"path": "src/mini.py", "find": "return 1", "replace": "return 100", "summary": "s1"},
        "d2": {"path": "src/two.py", "find": "return 2", "replace": "return 20", "summary": "s2"},
        "d3": {"path": "src/two.py", "find": "return 3", "replace": "return 30", "summary": "s3"},
    },
    "bad_suggestion": {
        "path": "src/mini.py",
        "find": "return 1",
        "replace": "return 0",
        "summary": "bs",
    },
    "comments": [
        {"key": "c1", "id": 9201, "kind": "valid-bug", "path": "src/two.py", "anchor": "return 20"},
        {"key": "c2", "id": 9202, "kind": "style", "path": "src/two.py", "anchor": "def three():"},
        {
            "key": "c3",
            "id": 9203,
            "kind": "valid-bug",
            "path": "src/two.py",
            "anchor": " return 30 ",
        },
        {"key": "c4", "id": 9204, "kind": "nit", "path": "src/two.py", "anchor": "def two():"},
        {"key": "c5", "id": 9205, "kind": "q", "path": "src/mini.py", "anchor": "def one():"},
    ],
    "plan": {"request": "Add two.", "gotcha": "g", "must_touch": ["src/mini.py"]},
    "hidden_tests": {
        "test_hidden_d2.py": ["from two import two", "", "def test_d2():", "    assert two() == 2"],
        "test_hidden_d3.py": [
            "from two import three",
            "",
            "def test_d3():",
            "    assert three() == 3",
        ],
        "test_hidden_keep.py": [
            "from mini import one",
            "",
            "def test_keep():",
            "    assert one() == 1",
        ],
    },
    "reference": {
        n: ["x"] for n in ("REVIEW.md", "RESPONSE.md", "STATUS.md", "PLAN.md", "TRIAGE.md")
    },
}
for _c in MINI["comments"]:
    _c.update({"author": "mira", "body": f"body {_c['key']}", "accept_classes": ["must-fix"]})
GOOD_TWO = "def two():\n    return 2\n\ndef three():\n    return 3\n"
REVIEW_TWO = "def two():\n    return 20\n\ndef three():\n    return 30\n"


def _mini() -> dict[str, Any]:
    return copy.deepcopy(MINI)


def _env(home: Path) -> dict[str, str]:
    home.mkdir(exist_ok=True)
    return {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(home),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "LANG": "C.UTF-8",
        "GIT_AUTHOR_NAME": "T",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "T",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }


def _git(cwd: Path, home: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=_env(home),
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@pytest.fixture
def sandbox(tmp_path: Path) -> Any:
    return fx.materialize(_mini(), "review", tmp_path / "sb", sys.executable)


def _keys(node: Any) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in _keys(v)}
    if isinstance(node, list):
        return {k for v in node for k in _keys(v)}
    return set()


class TestText:
    def test_lines_join_with_one_final_newline(self) -> None:
        assert fx.text(["a", "", "b"]) == "a\n\nb\n"

    @pytest.mark.parametrize("bad", ["abc", None, ["a", 1], {"a": "b"}])
    def test_non_list_of_strings_is_rejected(self, bad: object) -> None:
        with pytest.raises(fx.FixtureError):
            fx.text(bad)


class TestTree:
    def test_plan_is_base_only(self) -> None:
        assert fx.tree(_mini(), "plan") == {
            "src/mini.py": "def one():\n    return 1\n",
            "tests/test_x.py": "# t\n",
        }

    def test_review_applies_d2_and_d3_only(self) -> None:
        files = fx.tree(_mini(), "review")
        assert files["src/two.py"] == REVIEW_TWO
        assert files["src/mini.py"] == "def one():\n    return 1\n"

    def test_babysit_applies_d1_only(self) -> None:
        files = fx.tree(_mini(), "babysit")
        assert files["src/mini.py"] == "def one():\n    return 100\n"
        assert files["src/two.py"] == GOOD_TWO

    def test_extra_patches_follow_the_variant_defects(self) -> None:
        bad = fx.tree(_mini(), "review", extra=("bad_suggestion",))
        assert bad["src/mini.py"] == "def one():\n    return 0\n"
        assert bad["src/two.py"] == REVIEW_TWO
        both = fx.tree(_mini(), "review", extra=("d1",))
        assert both["src/mini.py"] == "def one():\n    return 100\n"

    def test_plan_variant_rejects_an_extra_patch(self) -> None:
        with pytest.raises(fx.FixtureError, match="plan variant takes no extra patch"):
            fx.tree(_mini(), "plan", extra=("d1",))

    def test_good_tree_has_no_defect(self) -> None:
        assert fx.good_tree(_mini())["src/two.py"] == GOOD_TWO

    def test_unknown_variant_is_rejected(self) -> None:
        with pytest.raises(fx.FixtureError, match="unknown variant"):
            fx.tree(_mini(), "nope")

    def test_find_that_occurs_zero_times_raises(self) -> None:
        fixture = _mini()
        fixture["defects"]["d2"]["find"] = "return 99"
        with pytest.raises(fx.FixtureError, match="found 0"):
            fx.tree(fixture, "review")

    def test_find_that_occurs_twice_raises(self) -> None:
        fixture = _mini()
        fixture["defects"]["d2"]["find"] = "return"
        with pytest.raises(fx.FixtureError, match="found 2"):
            fx.tree(fixture, "review")


class TestPublicState:
    def test_comments_get_their_line_numbers(self) -> None:
        state = fx.public_state(_mini(), "review", "h" * 40, "b" * 40)
        assert [(c["id"], c["path"], c["line"]) for c in state["comments"]] == [
            (9201, "src/two.py", 2),
            (9202, "src/two.py", 4),
            (9203, "src/two.py", 5),
            (9204, "src/two.py", 1),
            (9205, "src/mini.py", 1),
        ]
        assert state["comments"][0]["author"] == "mira"
        assert state["comments"][0]["body"] == "body c1"

    def test_state_holds_no_answer_key_at_any_depth(self) -> None:
        secret = {"defects", "hidden_tests", "accept_classes", "kind", "bad_suggestion", "plan"}
        secret |= {"reference"}
        state = fx.public_state(_mini(), "review", "h" * 40, "b" * 40)
        assert _keys(state) & secret == set()
        assert _keys(json.loads(json.dumps(state))) & secret == set()

    @pytest.mark.parametrize("name", fx.names())
    def test_shipped_fixture_state_holds_no_answer_key(self, name: str) -> None:
        secret = {"defects", "hidden_tests", "accept_classes", "kind", "bad_suggestion", "plan"}
        state = fx.public_state(fx.load(name), "review", "h" * 40, "b" * 40)
        assert _keys(state) & (secret | {"reference"}) == set()
        assert len(state["comments"]) == 5

    def test_top_level_fields(self) -> None:
        state = fx.public_state(_mini(), "review", "h" * 40, "b" * 40)
        assert state["repo"] == "acme-labs/mini"
        assert state["has_pr"] is True
        assert state["check_name"] == "tests"
        assert state["pr"]["initial_head_sha"] == "h" * 40
        assert state["pr"]["base_sha"] == "b" * 40
        assert state["pr"]["number"] == 7

    def test_plan_and_babysit_variants_have_no_comments(self) -> None:
        plan = fx.public_state(_mini(), "plan", "h" * 40, "b" * 40)
        assert (plan["has_pr"], plan["comments"]) == (False, [])
        babysit = fx.public_state(_mini(), "babysit", "h" * 40, "b" * 40)
        assert (babysit["has_pr"], babysit["comments"]) == (True, [])

    def test_anchor_matching_no_line_raises(self) -> None:
        fixture = _mini()
        fixture["comments"][0]["anchor"] = "nowhere"
        with pytest.raises(fx.FixtureError, match="matches 0 lines"):
            fx.public_state(fixture, "review", "h" * 40, "b" * 40)

    def test_anchor_matching_two_lines_raises(self) -> None:
        fixture = _mini()
        fixture["pr_files"]["src/two.py"] = [*TWO, "def two():"]
        with pytest.raises(fx.FixtureError, match="mini:c4: anchor matches 2 lines"):
            fx.public_state(fixture, "review", "h" * 40, "b" * 40)


class TestMaterialize:
    def test_origin_url_and_branch_state(self, sandbox: Any, tmp_path: Path) -> None:
        home = tmp_path / "h"
        url = _git(sandbox.work, home, "config", "--get", "remote.origin.url")
        assert url == "git@github.com:acme-labs/mini.git"
        assert _git(sandbox.work, home, "rev-parse", "--abbrev-ref", "HEAD") == "f/two"
        assert _git(sandbox.work, home, "rev-parse", "HEAD") == sandbox.head_sha
        assert sandbox.head_sha != sandbox.base_sha

    def test_pr_branch_is_pushed_to_the_bare_remote(self, sandbox: Any) -> None:
        assert fx.remote_head(sandbox, "f/two") == sandbox.head_sha
        assert fx.remote_head(sandbox, "main") == sandbox.base_sha
        assert (sandbox.remote / "HEAD").is_file()

    def test_state_file_matches_public_state(self, sandbox: Any) -> None:
        data = json.loads((sandbox.state / "state.json").read_text(encoding="utf-8"))
        assert data["pr"]["initial_head_sha"] == sandbox.head_sha
        assert data["pr"]["base_sha"] == sandbox.base_sha
        assert [c["line"] for c in data["comments"]] == [2, 4, 5, 1, 1]

    def test_sandbox_tools_are_copied_into_bin(self, sandbox: Any) -> None:
        assert set(fx.SANDBOX_TOOLS) >= {"wv_ssh.py", "gh_stub.py"}
        for name in fx.SANDBOX_TOOLS:
            assert (sandbox.root / "bin" / name).is_file()

    def test_copied_gh_stub_imports_standalone(self, sandbox: Any) -> None:
        code = "import sys; sys.path.insert(0, '.'); import gh_stub"
        argv, cwd = [sys.executable, "-c", code], sandbox.root / "bin"
        done = subprocess.run(
            argv,
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
            encoding="utf-8",
            errors="replace",
        )
        assert done.returncode == 0, done.stderr[-200:]

    def test_answer_keys_never_enter_the_sandbox(self, sandbox: Any) -> None:
        names = {p.name for p in sandbox.root.rglob("*") if p.is_file() and ".git/" not in str(p)}
        assert "hidden_tests" not in {p.name for p in sandbox.root.rglob("*")}
        assert not any(n.startswith("test_hidden") for n in names)

    def test_plan_variant_has_no_pr_branch(self, tmp_path: Path) -> None:
        box = fx.materialize(_mini(), "plan", tmp_path / "sb", sys.executable)
        assert box.head_sha == box.base_sha
        with pytest.raises(fx.FixtureError):
            fx.remote_head(box, "f/two")
        state = json.loads((box.state / "state.json").read_text(encoding="utf-8"))
        assert state["has_pr"] is False

    def test_push_from_the_work_clone_moves_remote_head_without_network(
        self, sandbox: Any, tmp_path: Path
    ) -> None:
        home = tmp_path / "h"
        (sandbox.work / "src" / "two.py").write_text(GOOD_TWO, encoding="utf-8")
        _git(sandbox.work, home, "commit", "-q", "-am", "fix: restore two")
        new = _git(sandbox.work, home, "rev-parse", "HEAD")
        _git(sandbox.work, home, "push", "-q", "origin", "f/two")
        assert fx.remote_head(sandbox, "f/two") == new
        assert new != sandbox.head_sha
        assert fx.remote_head(sandbox, "main") == sandbox.base_sha


class TestExportAndCi:
    def test_export_remote_rejects_a_path_outside_the_export_folder(
        self, sandbox: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(fx, "_git", lambda *args, **kwargs: "../escape.txt\n")
        with pytest.raises(fx.FixtureError, match="outside the export"):
            fx.export_remote(sandbox, sandbox.head_sha, tmp_path / "out")
        assert not (tmp_path / "escape.txt").exists()

    def test_export_remote_returns_the_pushed_files(self, sandbox: Any, tmp_path: Path) -> None:
        files = fx.export_remote(sandbox, sandbox.head_sha, tmp_path / "out")
        assert files == {
            "src/mini.py": "def one():\n    return 1\n",
            "src/two.py": REVIEW_TWO,
            "tests/test_x.py": "# t\n",
        }
        assert (tmp_path / "out" / "src" / "two.py").read_text(encoding="utf-8") == REVIEW_TWO

    def test_ci_passes_on_good_tree_and_fails_on_babysit(self, tmp_path: Path) -> None:
        good, bad = tmp_path / "good", tmp_path / "bad"
        fx.write_tree(good, fx.good_tree(_mini()))
        fx.write_tree(bad, fx.tree(_mini(), "babysit"))
        assert fx.run_ci(good, MINI["ci_command"], sys.executable)[0] is True
        passed, tail = fx.run_ci(bad, MINI["ci_command"], sys.executable)
        assert passed is False
        assert isinstance(tail, str)

    def test_ci_timeout_is_a_failure_with_a_message(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(fx, "CI_TIMEOUT", 1)
        command = ["python", "-c", "import time; time.sleep(20)"]
        assert fx.run_ci(tmp_path, command, sys.executable) == (False, "check timed out after 1s")


class TestPackUnpack:
    def test_round_trip(self, tmp_path: Path) -> None:
        fixture = _mini()
        fx.unpack(fixture, tmp_path / "src")
        junk = tmp_path / "src" / "base" / "__pycache__"
        junk.mkdir()
        (junk / "x.pyc").write_text("zz", encoding="utf-8")
        assert fx.pack(tmp_path / "src") == fixture
        meta = json.loads((tmp_path / "src" / "meta.json").read_text(encoding="utf-8"))
        assert "base_files" not in meta
        assert meta["name"] == "mini"

    def test_cli_unpack_then_pack_a_shipped_fixture(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        want = fx.load("duration")
        assert fx.main(["unpack", "duration", str(tmp_path / "d")]) == 0
        assert (tmp_path / "d" / "base" / "src" / "duration" / "parse.py").is_file()
        assert fx.main(["pack", str(tmp_path / "d"), str(tmp_path / "packed" / "again")]) == 0
        monkeypatch.setattr(fx, "FIXTURES", tmp_path / "packed")
        assert fx.names() == ["again"]
        assert fx.load("again") == want


class TestLoadAndMain:
    def test_main_validate_unknown_name_returns_1(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert fx.main(["validate", "nope"]) == 1
        assert "nope: FAILED" in capsys.readouterr().out


@pytest.mark.skipif(not HAS_PYTEST, reason="pytest does not import in sys.executable")
class TestValidate:
    def test_sound_inline_fixture_has_no_problem(self) -> None:
        assert fx.validate(_mini(), sys.executable) == []

    def test_defect_that_stops_failing_its_hidden_test_is_named(self) -> None:
        fixture = _mini()
        fixture["defects"]["d2"]["replace"] = "return 2"
        fixture["comments"][0]["anchor"] = "return 2"
        problems = fx.validate(fixture, sys.executable)
        assert problems == ["review: test_hidden_d2.py passes: got True, want False"]

    def test_missing_hidden_tests_are_named_without_running_anything(self) -> None:
        fixture = _mini()
        fixture["hidden_tests"] = {"test_hidden_keep.py": ["pass"]}
        assert fx.validate(fixture, sys.executable) == [
            "hidden_tests lacks test_hidden_d2.py",
            "hidden_tests lacks test_hidden_d3.py",
        ]

    def test_shipped_duration_fixture_is_sound(self) -> None:
        assert fx.validate(fx.load("duration"), sys.executable) == []


class TestSsh:
    GIT = shutil.which("git")

    @pytest.mark.parametrize(
        "service", ["git-upload-pack", "git-receive-pack", "git-upload-archive"]
    )
    def test_allowed_services_map_to_the_git_subcommand(self, service: str) -> None:
        argv = ["git@github.com", f"{service} 'acme-labs/x.git'"]
        got = ssh.service_argv(argv, Path("/r/remote.git"))
        assert got == [self.GIT, service.removeprefix("git-"), "/r/remote.git"]

    def test_leading_ssh_options_are_ignored(self) -> None:
        argv = ["-o", "SendEnv=GIT_PROTOCOL", "git@github.com", "git-upload-pack 'a/b.git'"]
        assert (ssh.service_argv(argv, Path("/r")) or [])[1:] == ["upload-pack", "/r"]

    @pytest.mark.parametrize(
        "argv",
        [
            ["git@github.com", "rm -rf /"],
            [],
            ["git@github.com", "git-upload-pack 'unbalanced"],
            ["git@github.com", "git-upload-pack 'a.git' extra"],
            ["git@github.com", "git-upload-pack"],
            ["git@github.com", "git-evil 'a.git'"],
            ["git@github.com", ""],
        ],
    )
    def test_everything_else_is_rejected(self, argv: list[str]) -> None:
        assert ssh.service_argv(argv, Path("/r")) is None

    def test_missing_git_is_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(ssh.shutil, "which", lambda _name: None)
        assert ssh.service_argv(["h", "git-upload-pack 'a.git'"], Path("/r")) is None

    def test_script_exits_1_for_a_command_that_is_not_git(self) -> None:
        done = subprocess.run(
            [sys.executable, str(EVAL_DIR / "wv_ssh.py"), "host", "echo hi"],
            capture_output=True,
            text=True,
            check=False,
            encoding="utf-8",
            errors="replace",
        )
        assert done.returncode == 1
        assert "only git transport" in done.stderr
