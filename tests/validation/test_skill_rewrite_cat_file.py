"""``Git.sha256_of_files`` raises ``GitError`` on short or malformed ``cat-file --batch`` output."""

from __future__ import annotations

import hashlib
import importlib
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.validation.skill_rewrite_helpers import commit, git, skills_mod, write

blobs_mod = importlib.import_module("skill_rewrite_blobs")

if TYPE_CHECKING:
    from pathlib import Path


def _hash_stream(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, out: bytes) -> dict[str, str]:
    """Hash one path from a canned ``cat-file --batch`` stream.

    Returns:
        The path to hash map.
    """
    reader = skills_mod.Git(tmp_path)
    monkeypatch.setattr(reader, "run", lambda *_a, **_k: SimpleNamespace(stdout=out))
    return dict(blobs_mod.sha256_of_files(reader, "HEAD", ["a.md"]))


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
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, out: bytes
) -> None:
    with pytest.raises(skills_mod.GitError, match="cat-file --batch"):
        _hash_stream(tmp_path, monkeypatch, out)


def test_a_well_formed_batch_stream_is_hashed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    got = _hash_stream(tmp_path, monkeypatch, b"abc blob 5\nhello\n")
    if got != {"a.md": hashlib.sha256(b"hello").hexdigest()}:
        pytest.fail(f"unexpected hashes {got}")


def test_a_real_repository_hashes_the_blob(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "T")
    write(tmp_path, "a.md", "hello")
    commit(tmp_path, "a")
    got = blobs_mod.sha256_of_files(skills_mod.Git(tmp_path), "HEAD", ["a.md"])
    if got != {"a.md": hashlib.sha256(b"hello").hexdigest()}:
        pytest.fail(f"unexpected hashes {got}")
