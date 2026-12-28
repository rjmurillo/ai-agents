"""Tests for context-output filesystem and Git-index access."""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(
    0,
    str(Path(__file__).parent.parent / ".claude" / "skills" / "context-optimizer" / "scripts"),
)

import context_output_storage as storage


def _raise_os_error(*args, **kwargs):
    raise OSError("Git unavailable")


def test_read_staged_text_maps_process_error(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.subprocess, "run", _raise_os_error)

    with pytest.raises(RuntimeError, match="Unable to read the Git index"):
        storage._read_staged_text(tmp_path / "source.md", tmp_path)


def test_read_staged_text_rejects_non_utf8(tmp_path, monkeypatch):
    monkeypatch.setattr(
        storage.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=b"\xff"),
    )

    with pytest.raises(ValueError, match="not UTF-8"):
        storage._read_staged_text(tmp_path / "source.md", tmp_path)


def test_read_staged_text_returns_none_for_missing_index_entry(tmp_path, monkeypatch):
    monkeypatch.setattr(
        storage.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout=b""),
    )

    assert storage._read_staged_text(tmp_path / "source.md", tmp_path) is None


def test_staged_paths_maps_process_error(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.subprocess, "run", _raise_os_error)

    with pytest.raises(RuntimeError, match="Unable to list the Git index"):
        storage._staged_paths_under(tmp_path, tmp_path)


def test_staged_paths_maps_nonzero_exit(tmp_path, monkeypatch):
    monkeypatch.setattr(
        storage.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout=b""),
    )

    with pytest.raises(RuntimeError, match="Unable to list the Git index"):
        storage._staged_paths_under(tmp_path, tmp_path)


def test_staged_paths_filters_entries_outside_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(
        storage.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout=b"other.md\0details/file.md\0",
        ),
    )

    assert storage._staged_paths_under(tmp_path / "details", tmp_path) == {"details/file.md"}


def test_detail_names_returns_empty_for_missing_directory(tmp_path):
    assert storage._detail_names(tmp_path / "missing", tmp_path, staged=False) == set()


def test_output_files_returns_empty_for_missing_root(tmp_path):
    assert storage._output_files(tmp_path / "missing", tmp_path, staged=False) == set()


def test_output_files_reports_file_root(tmp_path):
    output = tmp_path / "output.md"
    output.write_text("output\n", encoding="utf-8")

    assert storage._output_files(output, tmp_path, staged=False) == {"output.md"}


def test_manifest_path_value_requires_nonempty_string():
    with pytest.raises(ValueError, match="must be a non-empty string"):
        storage._manifest_path_value(None, "source")


@pytest.fixture
def staged_repo(tmp_path):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    contents = {
        "plain.md": b"one\ntwo\n",
        "empty.md": b"",
        "no-end.md": b"no line end",
        "sp ace.md": "caf\u00e9\n".encode(),
        "bad.md": b"\xff",
        "header.md": b":x missing\n",
    }
    for name, content in contents.items():
        (tmp_path / name).write_bytes(content)
    git("add", "-A")
    (tmp_path / "plain.md").write_bytes(b"not staged\n")
    return tmp_path


def test_shared_reader_gives_what_single_reads_give(staged_repo, monkeypatch):
    names = ["plain.md", "gone.md", "empty.md", "no-end.md", "header.md", "sp ace.md", "plain.md"]
    alone = [storage._read_staged_text(staged_repo / name, staged_repo) for name in names]
    with storage.shared_index_reader(staged_repo):
        monkeypatch.setattr(storage.subprocess, "run", _raise_os_error)
        shared = [storage._read_staged_text(staged_repo / name, staged_repo) for name in names]
    assert shared == alone
    assert shared[:3] == ["one\ntwo\n", None, ""]


def test_shared_reader_rejects_non_utf8_and_reads_on(staged_repo):
    with storage.shared_index_reader(staged_repo):
        with pytest.raises(ValueError, match="not UTF-8"):
            storage._read_staged_text(staged_repo / "bad.md", staged_repo)
        assert storage._read_staged_text(staged_repo / "empty.md", staged_repo) == ""


def test_path_with_a_line_break_cannot_shift_the_answers(staged_repo):
    with storage.shared_index_reader(staged_repo):
        odd = staged_repo / "gone\n:empty.md"
        assert storage._read_staged_text(odd, staged_repo) is None
        assert storage._read_staged_text(staged_repo / "plain.md", staged_repo) == "one\ntwo\n"


def test_shared_reader_that_cannot_answer_is_an_error_and_not_a_missing_file(tmp_path):
    with storage.shared_index_reader(tmp_path):
        with pytest.raises(RuntimeError, match="Unable to read the Git index"):
            storage._read_staged_text(tmp_path / "source.md", tmp_path)


def test_shared_reader_maps_start_error(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.subprocess, "Popen", _raise_os_error)
    with pytest.raises(RuntimeError, match="Unable to read the Git index"):
        with storage.shared_index_reader(tmp_path):
            pass


def test_shared_reader_ends_with_its_block(staged_repo):
    with storage.shared_index_reader(staged_repo):
        reader = storage._INDEX_READER.get()
    assert reader.returncode == 0
    assert storage._INDEX_READER.get() is None
