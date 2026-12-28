"""Tests for context-output filesystem and Git-index access."""

import io
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(
    0,
    str(Path(__file__).parent.parent / ".claude" / "skills" / "context-optimizer" / "scripts"),
)

import context_output_storage as storage

from tests.build_scripts.orphan_test_helpers import git
from tests.lib.expectations import expect, expect_equal

read_staged_text = storage._read_staged_text


def _raise_os_error(*args, **kwargs):
    raise OSError("Git unavailable")


def test_read_staged_text_maps_process_error(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.subprocess, "run", _raise_os_error)

    with pytest.raises(RuntimeError, match="Unable to read the Git index"):
        read_staged_text(tmp_path / "source.md", tmp_path)


def test_read_staged_text_rejects_non_utf8(tmp_path, monkeypatch):
    monkeypatch.setattr(
        storage.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=b"\xff"),
    )

    with pytest.raises(ValueError, match="not UTF-8"):
        read_staged_text(tmp_path / "source.md", tmp_path)


def test_read_staged_text_returns_none_for_missing_index_entry(tmp_path, monkeypatch):
    monkeypatch.setattr(
        storage.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout=b""),
    )

    assert read_staged_text(tmp_path / "source.md", tmp_path) is None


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
    git(tmp_path, "init", "-q")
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
    git(tmp_path, "add", "-A")
    (tmp_path / "plain.md").write_bytes(b"not staged\n")
    return tmp_path


@pytest.fixture
def started(monkeypatch):
    processes = []
    start = storage.subprocess.Popen

    def recorded(*args, **kwargs):
        processes.append(start(*args, **kwargs))
        return processes[-1]

    monkeypatch.setattr(storage.subprocess, "Popen", recorded)
    return processes


def test_shared_reader_gives_what_single_reads_give(staged_repo, started):
    names = ["plain.md", "gone.md", "empty.md", "no-end.md", "header.md", "sp ace.md", "plain.md"]
    alone = [read_staged_text(staged_repo / name, staged_repo) for name in names]
    expect_equal(len(started), len(names))
    started.clear()
    with storage.shared_index_reader(staged_repo):
        shared = [read_staged_text(staged_repo / name, staged_repo) for name in names]
    expect_equal(shared, alone)
    expect_equal(shared[:3], ["one\ntwo\n", None, ""])
    expect_equal(len(started), 1)


def test_shared_reader_rejects_non_utf8_and_reads_on(staged_repo):
    with storage.shared_index_reader(staged_repo):
        with pytest.raises(ValueError, match="not UTF-8"):
            read_staged_text(staged_repo / "bad.md", staged_repo)
        expect_equal(read_staged_text(staged_repo / "no-end.md", staged_repo), "no line end")


@pytest.mark.parametrize("name", ["gone\n:empty.md", "plain.md\r"])
def test_path_with_a_line_break_cannot_give_another_file(staged_repo, name):
    with storage.shared_index_reader(staged_repo):
        odd = staged_repo / name
        expect(read_staged_text(odd, staged_repo) is None, "a path that is not staged")
        expect_equal(read_staged_text(staged_repo / "plain.md", staged_repo), "one\ntwo\n")


def test_shared_reader_that_stopped_is_an_error_and_not_a_missing_file(staged_repo, started):
    with storage.shared_index_reader(staged_repo):
        started[0].kill()
        started[0].wait()
        with pytest.raises(RuntimeError, match="Unable to read the Git index"):
            read_staged_text(staged_repo / "plain.md", staged_repo)


def test_shared_reader_refuses_an_answer_that_is_cut_short(staged_repo, monkeypatch):
    answers = SimpleNamespace(
        stdin=io.BytesIO(), stdout=io.BytesIO(b"id blob 9\nshort"), communicate=Mock()
    )
    monkeypatch.setattr(storage.subprocess, "Popen", Mock(return_value=answers))
    with (
        storage.shared_index_reader(staged_repo),
        pytest.raises(RuntimeError, match="Unable to read the Git index"),
    ):
        read_staged_text(staged_repo / "plain.md", staged_repo)


def test_shared_reader_maps_start_error(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.subprocess, "Popen", _raise_os_error)
    with (
        pytest.raises(RuntimeError, match="Unable to read the Git index"),
        storage.shared_index_reader(tmp_path),
    ):
        pytest.fail("the block must not run")


def test_shared_reader_ends_with_its_block(staged_repo, started):
    with storage.shared_index_reader(staged_repo):
        expect(started[0].poll() is None, "the process runs inside the block")
    expect_equal(started[0].returncode, 0)
    read_staged_text(staged_repo / "plain.md", staged_repo)
    expect_equal(len(started), 2)
