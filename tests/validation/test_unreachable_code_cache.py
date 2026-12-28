"""The unreachable-code gate gives the same verdict with an empty, full, or damaged cache."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from scripts.validation import check_unreachable_code as gate

CLEAN = "def f():\n    return 1\n"
DIRTY = "def f():\n    return 1\n    x = 2\n"
SCRIPT = Path(gate.__file__)

Track = Callable[[str, str], Path]


@pytest.fixture(autouse=True)
def cache_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep every test, and each process it starts, out of the user's own cache."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    return tmp_path / "cache" / "ai-agents" / "unreachable-code-clean-digests"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    return root


@pytest.fixture
def track(repo: Path) -> Track:
    def write_and_add(name: str, source: str) -> Path:
        path = repo / name
        path.write_text(source, encoding="utf-8")
        subprocess.run(["git", "add", name], cwd=repo, check=True)
        return path

    return write_and_add


@pytest.fixture
def parsed(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record the name of each file the gate parses."""
    names: list[str] = []
    find_in_source = gate._find_in_source

    def record(source: bytes, path: Path) -> list[tuple[Path, str, int]]:
        names.append(path.name)
        return find_in_source(source, path)

    monkeypatch.setattr(gate, "_find_in_source", record)
    return names


def test_clean_source_is_parsed_once(repo: Path, track: Track, parsed: list[str]) -> None:
    track("a.py", CLEAN)
    track("copy_of_a.py", CLEAN)

    assert gate._scan(repo) == ([], 2)
    assert gate._scan(repo) == ([], 2)

    assert parsed == ["a.py"]


def test_a_planted_statement_fails_with_a_cold_and_a_warm_cache(repo: Path, track: Track) -> None:
    track("clean.py", CLEAN)
    dirty = track("dirty.py", DIRTY)

    assert gate._scan(repo) == ([(dirty, "f", 3)], 2)
    assert gate._scan(repo) == ([(dirty, "f", 3)], 2)


def test_a_statement_planted_in_a_cached_file_is_found(repo: Path, track: Track) -> None:
    path = track("a.py", CLEAN)
    assert gate._scan(repo) == ([], 1)

    path.write_text(DIRTY, encoding="utf-8")

    assert gate._scan(repo) == ([(path, "f", 3)], 1)


def test_each_copy_of_a_dirty_file_is_reported(repo: Path, track: Track) -> None:
    copies = [track("a.py", DIRTY), track("b.py", DIRTY)]

    for _run in range(2):
        findings, _count = gate._scan(repo)
        assert [path for path, _function, _line in findings] == copies


@pytest.mark.parametrize("bad_source", [b"def f(:\n", b"x = '\xff'\n"], ids=["syntax", "encoding"])
def test_a_file_that_cannot_be_parsed_fails_on_every_run(
    repo: Path, track: Track, bad_source: bytes
) -> None:
    track("clean.py", CLEAN)
    track("bad.py", CLEAN).write_bytes(bad_source)

    for _run in range(2):
        with pytest.raises(gate.ScanError, match=r"bad\.py"):
            gate._scan(repo)


def test_a_cached_file_that_goes_missing_fails(repo: Path, track: Track) -> None:
    path = track("a.py", CLEAN)
    gate._scan(repo)
    path.unlink()

    with pytest.raises(gate.ScanError, match=r"a\.py"):
        gate._scan(repo)


@pytest.mark.parametrize(
    "damage",
    [b"", b"\n\n", b"\xff\xfe\x00", b"not a digest\n"],
    ids=["empty", "blank-lines", "not-ascii", "wrong-text"],
)
def test_a_damaged_cache_matches_nothing(
    repo: Path, track: Track, cache_file: Path, parsed: list[str], damage: bytes
) -> None:
    track("clean.py", CLEAN)
    dirty = track("dirty.py", DIRTY)
    gate._scan(repo)
    parsed.clear()
    cache_file.write_bytes(damage)

    assert gate._scan(repo) == ([(dirty, "f", 3)], 2)
    assert parsed == ["clean.py", "dirty.py"]


def test_a_cut_digest_matches_nothing(
    repo: Path, track: Track, cache_file: Path, parsed: list[str]
) -> None:
    track("a.py", CLEAN)
    gate._scan(repo)
    parsed.clear()
    cache_file.write_text(cache_file.read_text(encoding="ascii")[:-1], encoding="ascii")

    gate._scan(repo)

    assert parsed == ["a.py"]


@pytest.mark.parametrize("changed", ["python", "flags", "warnings", "checker"])
def test_another_python_or_checker_does_not_use_the_old_results(
    repo: Path,
    track: Track,
    parsed: list[str],
    monkeypatch: pytest.MonkeyPatch,
    changed: str,
) -> None:
    track("a.py", CLEAN)
    gate._scan(repo)
    parsed.clear()
    if changed == "python":
        monkeypatch.setattr(sys, "version", "another Python")
    elif changed == "flags":
        monkeypatch.setattr(sys, "flags", "other flags")
    elif changed == "warnings":
        monkeypatch.setattr(sys, "warnoptions", ["error"])
    else:
        monkeypatch.setattr(gate, "_CHECKER_SOURCE", b"another checker")

    gate._scan(repo)

    assert parsed == ["a.py"]


def test_an_edit_during_a_run_does_not_vouch_for_the_new_checker(
    repo: Path, track: Track, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The old checker, still loaded, misses a finding that the new one on disk reports."""
    dirty = track("dirty.py", DIRTY)
    edited = tmp_path / "check_unreachable_code.py"
    edited.write_bytes(SCRIPT.read_bytes() + b"# edited\n")
    with monkeypatch.context() as old_checker:
        old_checker.setattr(gate, "__file__", str(edited))
        old_checker.setattr(gate, "_find_in_source", lambda _source, _path: [])
        assert gate._scan(repo) == ([], 1)

    monkeypatch.setattr(gate, "__file__", str(edited))
    monkeypatch.setattr(gate, "_CHECKER_SOURCE", edited.read_bytes())

    assert gate._scan(repo) == ([(dirty, "f", 3)], 1)


def test_a_cache_that_cannot_be_saved_keeps_the_verdict(
    repo: Path, track: Track, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "cache").write_text("a file where the folder goes", encoding="utf-8")
    dirty = track("dirty.py", DIRTY)
    track("clean.py", CLEAN)

    assert gate._scan(repo) == ([(dirty, "f", 3)], 2)
    assert "cache not saved" in capsys.readouterr().err


def test_a_user_without_a_home_folder_gets_a_full_scan(
    repo: Path, track: Track, monkeypatch: pytest.MonkeyPatch, parsed: list[str]
) -> None:
    def no_home(_source: object) -> Path:
        raise RuntimeError("Could not determine home directory.")

    monkeypatch.setattr(gate, "cache_home", no_home)
    track("clean.py", CLEAN)
    dirty = track("dirty.py", DIRTY)

    for _run in range(2):
        assert gate._scan(repo) == ([(dirty, "f", 3)], 2)
    assert parsed == ["clean.py", "dirty.py"] * 2


def test_a_stopped_run_keeps_the_results_it_saved(
    repo: Path, track: Track, monkeypatch: pytest.MonkeyPatch, parsed: list[str]
) -> None:
    monkeypatch.setattr(gate, "_SAVE_EVERY", 1)
    track("a.py", CLEAN)
    last = track("b.py", CLEAN + "# b\n")
    record = gate._find_in_source

    def stop_at_the_last_file(source: bytes, path: Path) -> list[tuple[Path, str, int]]:
        if path == last:
            raise KeyboardInterrupt
        return record(source, path)

    with monkeypatch.context() as patch:
        patch.setattr(gate, "_find_in_source", stop_at_the_last_file)
        with pytest.raises(KeyboardInterrupt):
            gate._scan(repo)

    assert gate._scan(repo) == ([], 2)
    assert parsed == ["a.py", "b.py"]


def test_a_new_version_keeps_the_results_of_the_old_one(
    repo: Path, track: Track, parsed: list[str]
) -> None:
    """Two checkouts that differ share the cache and do not push each other out."""
    path = track("a.py", CLEAN)
    gate._scan(repo)
    path.write_text(CLEAN + "# other checkout\n", encoding="utf-8")
    gate._scan(repo)
    path.write_text(CLEAN, encoding="utf-8")
    gate._scan(repo)

    assert parsed == ["a.py", "a.py"]


def test_a_failed_replace_leaves_no_partial_file(
    repo: Path, track: Track, cache_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    track("a.py", CLEAN)

    def refuse(_source: object, _target: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("scripts.validation.check_unreachable_code.os.replace", refuse)

    assert gate._scan(repo) == ([], 1)
    assert list(cache_file.parent.iterdir()) == []


def test_a_full_cache_keeps_only_the_current_tree(
    repo: Path, track: Track, cache_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = track("a.py", CLEAN)
    gate._scan(repo)
    old = cache_file.read_text(encoding="ascii")
    monkeypatch.setattr(gate, "_MAX_CACHED_DIGESTS", 1)
    path.write_text(CLEAN + "\n", encoding="utf-8")

    gate._scan(repo)

    new = cache_file.read_text(encoding="ascii").splitlines()
    assert len(new) == 1
    assert new != old.splitlines()


def test_the_command_blocks_a_planted_statement_on_every_run(repo: Path, track: Track) -> None:
    track("clean.py", CLEAN)
    path = track("a.py", CLEAN)

    def run() -> tuple[int, str]:
        done = subprocess.run(
            [sys.executable, str(SCRIPT), str(repo)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        return done.returncode, done.stdout + done.stderr

    assert run()[0] == 0
    path.write_text(DIRTY, encoding="utf-8")
    for _run in range(2):
        code, output = run()
        assert code == 1, output
        assert "a.py" in output


def test_a_warning_filter_for_one_file_applies_to_its_copy(repo: Path, track: Track) -> None:
    source = 'x = "\\q"\n'
    track("one.py", source)
    copy = track("two.py", source)

    done = subprocess.run(
        [sys.executable, "-W", f"error::SyntaxWarning:{copy.with_suffix('')}", SCRIPT, repo],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    assert done.returncode == 2, done.stdout + done.stderr
    assert "two.py" in done.stderr


def test_a_path_and_its_source_do_not_run_together(
    repo: Path, track: Track, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both files give the same bytes when the source directly follows the path."""
    monkeypatch.setattr(sys, "warnoptions", ["default"])
    source = "def f(): return; x = 1"
    track("a.py", f"#.py{source}")
    dirty = track("a.py#.py", source)

    findings, count = gate._scan(repo)

    assert count == 2
    assert [path for path, _function, _line in findings] == [dirty]
