"""Resource bounds on the memory load path recall uses (issue #7493, ADR-109 2026-11-20)."""

from __future__ import annotations

import time
import tracemalloc
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar

import pytest

from memory_enhancement import serena_integration as si
from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from collections.abc import Callable

_T = TypeVar("_T")
# Peak memory at depth 3, then 4: 132,832 then 132,942 bytes as shipped (1.00 times), and 132,776
# then 654,954 (4.93 times) with the title stringified (2026-12-06). The same mutant peaked at
# 6,530,232 bytes at depth 5 and 65,280,507 bytes at depth 6, and took 5.965 s of CPU there.
# The bound sits between 1.00 and 4.93.
_BOMB_DEPTHS = (3, 4)
_BOMB_GROWTH = 1.5

_BODY = "Move every service behind the gateway.\n"


def _write(tmp_path: Path, text: str, name: str = "note.md") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_a_file_over_the_limit_is_skipped_before_it_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _write(tmp_path, "x" * (si.MAX_MEMORY_BYTES + 1))
    reads: list[Path] = []
    original = Path.read_text

    def counting_read(self: Path, *args: Any, **kwargs: Any) -> str:
        reads.append(self)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", counting_read)

    assert si.load_memory(path, tmp_path, si.MAX_MEMORY_BYTES) is None

    assert reads == []
    assert "over" in capsys.readouterr().err


def test_a_file_at_the_limit_still_loads(tmp_path: Path) -> None:
    path = _write(tmp_path, "y" * si.MAX_MEMORY_BYTES)

    assert si.MAX_MEMORY_BYTES == 256 * 1024
    assert si.load_memory(path, tmp_path, si.MAX_MEMORY_BYTES) is not None


def test_load_memory_has_no_size_cap_unless_asked(tmp_path: Path) -> None:
    """Health, graph, reflection and the CLI read every file."""
    path = _write(tmp_path, "z" * (si.MAX_MEMORY_BYTES + 1))

    assert si.load_memory(path, tmp_path) is not None


def test_load_memories_reads_a_large_file_too(tmp_path: Path) -> None:
    _write(tmp_path, "z" * (si.MAX_MEMORY_BYTES + 1), "big.md")
    _write(tmp_path, f"# Small\n\n{_BODY}", "small.md")

    assert sorted(m.memory_id for m in si.load_memories(tmp_path)) == ["big", "small"]


@pytest.mark.parametrize(
    "title_yaml",
    ["[a, b]", "{k: v}", "123", "true", "null", "2026-01-02", "[[1, 2], [3]]"],
)
def test_a_non_string_title_is_treated_as_absent(tmp_path: Path, title_yaml: str) -> None:
    path = _write(tmp_path, f"---\ntitle: {title_yaml}\ntags: [x]\n---\n\n{_BODY}", "stem-name.md")

    memory = si.load_memory(path, tmp_path)

    assert memory is not None
    assert memory.title == "stem-name"


def test_a_string_title_is_kept(tmp_path: Path) -> None:
    path = _write(tmp_path, f"---\ntitle: Gateway cutover\ntags: [x]\n---\n\n{_BODY}")

    memory = si.load_memory(path, tmp_path)

    assert memory is not None
    assert memory.title == "Gateway cutover"


def _bomb_document(depth: int) -> str:
    # A title that is an alias of ``depth`` levels of ten aliases each: 10**depth leaves.
    levels = ["a0: &a0 [x, x, x, x, x, x, x, x, x, x]"]
    for level in range(1, depth + 1):
        refs = ", ".join([f"*a{level - 1}"] * 10)
        levels.append(f"a{level}: &a{level} [{refs}]")
    return "---\n" + "\n".join(levels) + f"\ntitle: *a{depth}\n---\n\n" + _BODY


def _peak_bytes(run: Callable[[], None]) -> int:
    """Measure the most memory that ``run()`` holds at one time.

    Returns:
        The peak, in bytes, of memory that Python allocated while ``run()`` ran.
    """
    started_here = not tracemalloc.is_tracing()
    try:
        if started_here:
            tracemalloc.start()
        tracemalloc.reset_peak()
        base = tracemalloc.get_traced_memory()[0]
        run()
        peak = tracemalloc.get_traced_memory()[1] - base
    finally:
        if started_here and tracemalloc.is_tracing():
            tracemalloc.stop()
    return peak


def _title_peak_bytes(load: Callable[[Path, Path], _T], tmp_path: Path, depth: int) -> int:
    path = _write(tmp_path, _bomb_document(depth), f"bomb{depth}.md")

    def run() -> None:
        load(path, tmp_path)

    return _peak_bytes(run)


def _assert_flat_title_memory(load: Callable[[Path, Path], _T], tmp_path: Path) -> None:
    small, large = (_title_peak_bytes(load, tmp_path, depth) for depth in _BOMB_DEPTHS)
    if small < 1:
        pytest.fail("the meter saw no allocation, so it sees nothing")
    assert large <= _BOMB_GROWTH * small, (
        f"peak memory {small} bytes at depth {_BOMB_DEPTHS[0]}, {large} at depth {_BOMB_DEPTHS[1]}"
    )


def test_an_alias_heavy_title_is_never_stringified(tmp_path: Path) -> None:
    """Nine levels of ten aliases each is 10**9 leaves if anything expands it with str()."""
    _assert_flat_title_memory(si.load_memory, tmp_path)  # on depths 3 and 4, before depth 8 runs

    memory = si.load_memory(_write(tmp_path, _bomb_document(8), "bomb.md"), tmp_path)

    assert memory is not None
    assert memory.title == "bomb"


def test_the_title_memory_bound_fails_when_the_title_is_stringified(tmp_path: Path) -> None:
    """Negative control: the same check on the shipped module with ``str()`` on the title.

    The mutant also returns another title, so the check runs on the two small documents only,
    where the mutant's cost is bounded.
    """
    stringified = mutant_of(
        si,
        "load_memory",
        "title = raw_title[:MAX_TITLE_CHARS] if isinstance(raw_title, str) else None",
        "title = str(raw_title)[:MAX_TITLE_CHARS] if raw_title is not None else None",
    )

    with pytest.raises(AssertionError, match="peak memory"):
        _assert_flat_title_memory(stringified, tmp_path)


def test_only_scalar_tags_are_kept() -> None:
    value = ["a", 1, 2.5, True, ["nested"], {"k": "v"}, None, ("t",)]

    assert si._parse_tags(value) == ["a", "1", "2.5", "True"]


def test_a_scalar_string_tag_still_wraps_and_non_lists_are_empty() -> None:
    assert si._parse_tags("solo") == ["solo"]
    assert si._parse_tags({"k": "v"}) == []
    assert si._parse_tags(None) == []


# Clock kept: one regex call on one hostile line. No count sees it: the meter counts 543 steps
# for the whole load at 100,000 spaces, and the cost of the old pattern sits inside one regex
# call. Shipped it takes 0.0131 to 0.0134 s of CPU at 100,000 spaces (5 runs), so the 1.0 s
# bound leaves about 75 times headroom. With the dated-header test put back as the old whole-line
# regex `^#\s+(.+?)\s*\((\d{4}-\d{2}-\d{2})\)\s*$`, the load ran past 8 s where an 8 s alarm
# stopped it, at 4,000 spaces and at 100,000 (2026-12-06). A loaded runner can fail this with
# correct code.
def test_a_whitespace_flooded_h1_line_parses_in_well_under_a_second(tmp_path: Path) -> None:
    # The previous regex took about 31 seconds on "#" plus 4,000 spaces.
    path = _write(tmp_path, "#" + " " * 100_000 + "x\n\nbody\n")

    started = time.monotonic()
    memory = si.load_memory(path, tmp_path, si.MAX_MEMORY_BYTES)

    assert time.monotonic() - started < 1.0
    assert memory is not None


def test_an_h1_title_is_capped_like_a_frontmatter_title(tmp_path: Path) -> None:
    path = _write(tmp_path, "# " + "t" * 273 + " (2026-11-20)\n\nbody\n")

    memory = si.load_memory(path, tmp_path, si.MAX_MEMORY_BYTES)

    assert memory is not None
    assert memory.title == "t" * si.MAX_TITLE_CHARS
    assert memory.created_at.date().isoformat() == "2026-11-20"
    assert memory.updated_at == memory.created_at


def test_a_normal_h1_title_and_date_still_parse(tmp_path: Path) -> None:
    path = _write(tmp_path, "# Gateway cutover (2026-11-20)\n\nbody\n")

    memory = si.load_memory(path, tmp_path, si.MAX_MEMORY_BYTES)

    assert memory is not None
    assert memory.title == "Gateway cutover"
    assert memory.created_at.date().isoformat() == "2026-11-20"


def test_a_non_utf8_file_is_skipped_with_a_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "cp1252.md"
    path.write_bytes("# Gateway cutover\n\ncafé notes\n".encode("cp1252"))

    assert si.load_memory(path, tmp_path) is None

    assert "cannot read" in capsys.readouterr().err


def test_one_non_utf8_match_leaves_recall_for_the_valid_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from memory_enhancement.hooks import user_prompt_submit_memory as hook

    (tmp_path / ".git").mkdir()
    memories = tmp_path / ".serena" / "memories"
    memories.mkdir(parents=True)
    (memories / "gateway-cutover-notes.md").write_bytes(
        "# Gateway cutover notes\n\ncutover café\n".encode("cp1252")
    )
    (memories / "gateway-cutover-policy.md").write_text(
        "# Gateway cutover policy\n\nRun the cutover at night.\n", encoding="utf-8"
    )
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))

    out = hook.recall_block("gateway cutover")

    assert "<memory-context>" in out
    assert "gateway-cutover-policy" in out
    assert "gateway-cutover-notes" not in out
