"""A throwaway git repository for the fix-presence tests (issue #7897)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from tests.skills.claude_skills_import import import_cached_module
from tests.skills.review.codeql_repo_fixture import git

if TYPE_CHECKING:
    from pathlib import Path

Record = dict[str, Any]

_SCRIPTS = ".claude/skills/github/scripts/pr"
_CHECKER = "check_review_thread_resolution_shas"
checker = import_cached_module(f"{_SCRIPTS}/{_CHECKER}.py", _CHECKER)
commit_ancestry = import_cached_module(f"{_SCRIPTS}/commit_ancestry.py", "commit_ancestry")
merge_ready = import_cached_module(f"{_SCRIPTS}/test_pr_merge_ready.py", "test_pr_merge_ready")

PATH = "src/app.py"
FILLER = "".join(f"def helper_{n}(value):\n    return value + {n}\n\n" for n in range(8))
BUGGY = FILLER + "def load(name):\n    return open(name).read()\n"
FIXED = FILLER + (
    "def load(name):\n"
    "    with open(name, encoding='utf-8') as stream:\n"
    "        content = stream.read(MAX_BYTES)\n"
    "    if not content:\n"
    "        raise EmptyInputError(name)\n"
    "    return content\n"
)


class Repo:
    def __init__(self, root: Path) -> None:
        root.mkdir()
        self.root = root
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str) -> str:
        return git(self.root, *args)

    @property
    def head(self) -> str:
        return self.git("rev-parse", "HEAD")

    # None removes the file.
    def commit(self, files: dict[str, str | bytes | None]) -> str:
        for name, content in files.items():
            target = self.root / name
            if content is None:
                target.unlink()
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode() if isinstance(content, str) else content)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "c")
        return self.head


def make_repo(tmp_path: Path) -> Repo:
    made = Repo(tmp_path / "repo")
    made.commit({PATH: BUGGY, "README.md": "readme\n"})
    return made
