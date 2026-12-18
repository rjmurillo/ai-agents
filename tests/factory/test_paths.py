"""check-paths: glob matching, git diff collection, and the base-ref protected list."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_paths
from scripts.factory.loop_core import (
    DEFAULT_BLUEPRINT,
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    LoopError,
    blueprint_repo_path,
)
from tests.factory.factory_helpers import CONFIG, git

PATTERNS = [*CONFIG["protected_paths"], "scripts/factory/**", "tests/factory/**", "scripts/ci/**"]
BLUEPRINT_REL = blueprint_repo_path(DEFAULT_BLUEPRINT)


class TestMatching:
    @pytest.mark.parametrize(
        ("path", "expected"),
        [
            ("evals/cases/a.yaml", "evals/**"),
            ("evals/a.yaml", "evals/**"),
            ("./evals/a.yaml", "evals/**"),
            (".claude/settings.json", ".claude/settings.json"),
            (
                ".project-toolkit/factory/improvement-loop/blueprint.yaml",
                ".project-toolkit/factory/**",
            ),
            ("scripts/factory/improvement_loop.py", "scripts/factory/**"),
            ("tests/factory/test_queue.py", "tests/factory/**"),
            ("scripts/ci/anti_slop_ts/package.json", "scripts/ci/**"),
            ("secret.txt", "**/secret.txt"),
            ("a/b/secret.txt", "**/secret.txt"),
            ("scripts/other.py", None),
            ("scripts/factoryx/a.py", None),
            ("tests/other/test_a.py", None),
            ("evalsx/a.yaml", None),
            ("docs/evals/a.yaml", None),
            (".claude/settings.json.bak", None),
            (".claude/settings.local.json", None),
            ("mysecret.txt", None),
        ],
    )
    def test_matching(self, path: str, expected: str | None) -> None:
        assert loop_paths.match_protected(path, PATTERNS) == expected

    def test_single_star_does_not_cross_directories(self) -> None:
        assert loop_paths.match_protected("a/b.txt", ["a/*.txt"]) == "a/*.txt"
        assert loop_paths.match_protected("a/c/b.txt", ["a/*.txt"]) is None

    def test_question_mark_and_special_characters(self) -> None:
        assert loop_paths.match_protected("a1.py", ["a?.py"]) == "a?.py"
        assert loop_paths.match_protected("a/b.py", ["a?.py"]) is None
        assert loop_paths.match_protected("x+y.py", ["x+y.py"]) == "x+y.py"


def _init_repo(path: Path) -> None:
    git(path, "init", "-q", "-b", "main")
    (path / "keep.txt").write_text("a", encoding="utf-8")
    (path / "evals").mkdir()
    (path / "evals" / "old.yaml").write_text("a", encoding="utf-8")
    git(path, "add", ".")
    git(path, "commit", "-q", "-m", "base")


class TestChangedPaths:
    def test_collects_committed_uncommitted_and_untracked(self, tmp_path: Path) -> None:
        _init_repo(tmp_path)
        git(tmp_path, "checkout", "-q", "-b", "feature")
        (tmp_path / "committed.txt").write_text("b", encoding="utf-8")
        git(tmp_path, "add", ".")
        git(tmp_path, "commit", "-q", "-m", "work")
        (tmp_path / "keep.txt").write_text("changed", encoding="utf-8")
        (tmp_path / "untracked file.txt").write_text("c", encoding="utf-8")

        paths = loop_paths.changed_paths("main", tmp_path)
        assert paths == ["committed.txt", "keep.txt", "untracked file.txt"]

    def test_committed_rename_out_of_a_protected_directory_lists_the_old_path(
        self, tmp_path: Path
    ) -> None:
        _init_repo(tmp_path)
        git(tmp_path, "checkout", "-q", "-b", "feature")
        git(tmp_path, "mv", "evals/old.yaml", "moved.yaml")
        git(tmp_path, "commit", "-q", "-m", "move out of evals")

        paths = loop_paths.changed_paths("main", tmp_path)
        # Without --no-renames git reports only "moved.yaml" and the old path is lost.
        assert paths == ["evals/old.yaml", "moved.yaml"]
        assert loop_paths.match_protected("evals/old.yaml", PATTERNS) == "evals/**"

    def test_uncommitted_rename_lists_the_old_path(self, tmp_path: Path) -> None:
        _init_repo(tmp_path)
        git(tmp_path, "checkout", "-q", "-b", "feature")
        git(tmp_path, "mv", "evals/old.yaml", "moved.yaml")
        assert "evals/old.yaml" in loop_paths.changed_paths("main", tmp_path)

    @pytest.mark.parametrize("base", ["--output=x", "-p", ""])
    def test_option_like_or_empty_base_is_rejected(self, tmp_path: Path, base: str) -> None:
        with pytest.raises(LoopError) as excinfo:
            loop_paths.changed_paths(base, tmp_path)
        assert excinfo.value.code == EXIT_LOGIC

    def test_unknown_ref_is_external_error(self, tmp_path: Path) -> None:
        _init_repo(tmp_path)
        with pytest.raises(LoopError) as excinfo:
            loop_paths.changed_paths("nope", tmp_path)
        assert excinfo.value.code == EXIT_EXTERNAL


def _commit_blueprint(repo: Path, text: str) -> Path:
    path = repo / BLUEPRINT_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class TestBaseRefBlueprint:
    BASE = "config:\n  protected_paths:\n    - evals/**\n    - scripts/factory/**\n"

    def test_reads_the_list_committed_at_the_base(self, tmp_path: Path) -> None:
        _init_repo(tmp_path)
        _commit_blueprint(tmp_path, self.BASE)
        git(tmp_path, "add", ".")
        git(tmp_path, "commit", "-q", "-m", "blueprint")
        paths = loop_paths.load_protected_paths("main", DEFAULT_BLUEPRINT, tmp_path)
        assert paths == ["evals/**", "scripts/factory/**"]

    def test_working_tree_edit_that_drops_an_entry_changes_nothing(self, tmp_path: Path) -> None:
        _init_repo(tmp_path)
        _commit_blueprint(tmp_path, self.BASE)
        git(tmp_path, "add", ".")
        git(tmp_path, "commit", "-q", "-m", "blueprint")
        git(tmp_path, "checkout", "-q", "-b", "feature")
        # The fix branch removes the evals entry in the working tree and touches an eval.
        _commit_blueprint(tmp_path, "config:\n  protected_paths:\n    - nothing/**\n")
        (tmp_path / "evals" / "old.yaml").write_text("tampered", encoding="utf-8")

        patterns = loop_paths.load_protected_paths("main", DEFAULT_BLUEPRINT, tmp_path)
        paths = loop_paths.changed_paths("main", tmp_path)
        offending = [p for p in paths if loop_paths.match_protected(p, patterns)]
        assert patterns == ["evals/**", "scripts/factory/**"]
        assert "evals/old.yaml" in offending

    def test_base_without_a_blueprint_is_a_config_error(self, tmp_path: Path) -> None:
        _init_repo(tmp_path)
        with pytest.raises(LoopError) as excinfo:
            loop_paths.load_protected_paths("main", DEFAULT_BLUEPRINT, tmp_path)
        assert excinfo.value.code == EXIT_CONFIG
        assert "has no blueprint" in excinfo.value.message

    def test_unknown_base_is_a_config_error(self, tmp_path: Path) -> None:
        _init_repo(tmp_path)
        with pytest.raises(LoopError) as excinfo:
            loop_paths.load_protected_paths("nope", DEFAULT_BLUEPRINT, tmp_path)
        assert excinfo.value.code == EXIT_CONFIG

    @pytest.mark.parametrize(
        "text",
        [
            "config: {}\n",
            "config:\n  protected_paths: []\n",
            "config:\n  protected_paths: x\n",
            "- a\n",
            "a: [\n",
        ],
    )
    def test_unusable_list_is_a_config_error(self, tmp_path: Path, text: str) -> None:
        _init_repo(tmp_path)
        _commit_blueprint(tmp_path, text)
        git(tmp_path, "add", ".")
        git(tmp_path, "commit", "-q", "-m", "blueprint")
        with pytest.raises(LoopError) as excinfo:
            loop_paths.load_protected_paths("main", DEFAULT_BLUEPRINT, tmp_path)
        assert excinfo.value.code == EXIT_CONFIG

    def test_blueprint_outside_the_repository_is_a_config_error(self, tmp_path: Path) -> None:
        with pytest.raises(LoopError) as excinfo:
            loop_paths.load_protected_paths("main", tmp_path / "blueprint.yaml", tmp_path)
        assert excinfo.value.code == EXIT_CONFIG


class TestCheckPathsCommand:
    def _patch(self, monkeypatch: pytest.MonkeyPatch, changed: list[str]) -> list[str]:
        asked: list[str] = []

        def load(base: str, blueprint: Path, root: Path) -> list[str]:
            asked.append(base)
            return PATTERNS

        monkeypatch.setattr(loop_paths, "load_protected_paths", load)
        monkeypatch.setattr(loop_paths, "changed_paths", lambda base, cwd: changed)
        return asked

    def test_offending_exits_one(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        asked = self._patch(monkeypatch, ["evals/x.yaml", "src/ok.py"])
        assert cli.main(["check-paths", "--base", "main"]) == EXIT_LOGIC
        out = json.loads(capsys.readouterr().out)
        assert out["offending"] == [{"path": "evals/x.yaml", "pattern": "evals/**"}]
        assert out["checked"] == 2
        assert out["protected_from"] == f"main:{BLUEPRINT_REL}"
        assert asked == ["main"]

    def test_clean_exits_zero(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._patch(monkeypatch, ["src/ok.py"])
        assert cli.main(["check-paths", "--base", "main"]) == EXIT_OK
        assert json.loads(capsys.readouterr().out)["offending"] == []

    def test_missing_base_blueprint_exits_two(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _init_repo(tmp_path)
        monkeypatch.setattr(loop_paths, "REPO_ROOT", tmp_path)
        assert cli.main(["check-paths", "--base", "main"]) == EXIT_CONFIG
        assert "has no blueprint" in json.loads(capsys.readouterr().out)["error"]
