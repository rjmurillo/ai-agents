"""``Git.sha256_of_files`` raises ``GitError`` on short or malformed ``cat-file --batch`` output."""

from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.validation.skill_rewrite_helpers import commit, git, skills_mod, write


def _stream(monkeypatch: pytest.MonkeyPatch, out: bytes) -> Any:
    git_reader = skills_mod.Git(Path("."))
    monkeypatch.setattr(git_reader, "_run", lambda *_a, **_k: SimpleNamespace(stdout=out))
    return git_reader


@pytest.mark.parametrize(
    "out",
    [
        b"",
        b"abc blob 5",
        b"abc blob 5\nab",
        b"abc blob five\nhello\n",
    ],
)
def test_a_short_or_malformed_batch_stream_raises_git_error(
    monkeypatch: pytest.MonkeyPatch, out: bytes
) -> None:
    reader = _stream(monkeypatch, out)
    with pytest.raises(skills_mod.GitError, match="cat-file --batch"):
        reader.sha256_of_files("HEAD", ["a.md"])


def test_a_well_formed_batch_stream_is_hashed(monkeypatch: pytest.MonkeyPatch) -> None:
    reader = _stream(monkeypatch, b"abc blob 5\nhello\n")
    got = reader.sha256_of_files("HEAD", ["a.md"])
    if got != {"a.md": hashlib.sha256(b"hello").hexdigest()}:
        pytest.fail(f"unexpected hashes {got}")


def test_a_real_repository_hashes_the_blob(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "T")
    write(tmp_path, "a.md", "hello")
    commit(tmp_path, "a")
    got = skills_mod.Git(tmp_path).sha256_of_files("HEAD", ["a.md"])
    if got != {"a.md": hashlib.sha256(b"hello").hexdigest()}:
        pytest.fail(f"unexpected hashes {got}")
