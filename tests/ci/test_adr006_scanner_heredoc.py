"""Quoted-heredoc masking tests for the ADR-006 run-block scanner (#3540).

Split from ``test_adr006_run_block_scanner.py`` to keep both modules under the
500-line taste-lint ceiling. The shared helpers stay in that module so the two
files build run blocks the same way.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.ci import adr006_run_block_scanner as scanner
from tests.ci.test_adr006_run_block_scanner import REPO_ROOT, _run_block
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

_THRESHOLD = scanner._DEFAULT_THRESHOLD


class TestQuotedHeredocBodies:
    """A quoted heredoc body is data the shell copies out, not shell source.

    ``investigation-claim-backstop.yml`` writes a static remediation comment
    through ``cat <<'EOF'``. The comment closes with "See ADR-034 for
    details", and that lone ``for`` marked the block as shell logic.
    """

    def test_prose_in_a_quoted_heredoc_is_not_logic(self) -> None:
        """Positive: a quoted delimiter makes the body inert."""
        block = _run_block(
            "cat <<'EOF' > out.md",
            *(f"Check the log for item {i} if it is missing." for i in range(11)),
            "EOF",
            "cat out.md",
        )
        assert block.has_logic is False

    def test_an_unquoted_heredoc_still_expands(self) -> None:
        """Negative: without quotes the body evaluates, so it stays scanned."""
        block = _run_block(
            "cat <<EOF > out.md",
            "value is $(compute)",
            "EOF",
        )
        assert block.has_logic is True

    def test_the_opening_line_is_still_scanned(self) -> None:
        """Negative: only the body is inert; the command itself is not."""
        block = _run_block(
            "cat <<'EOF' > \"$(mktemp)\"",
            "plain text",
            "EOF",
        )
        assert block.has_logic is True

    def test_the_body_does_not_count_as_code(self) -> None:
        """Positive: inert text is data, so it must not inflate the metric."""
        block = _run_block(
            "cat <<'EOF' > out.md",
            *(f"line {i}" for i in range(20)),
            "EOF",
        )
        # Opener plus delimiter only.
        assert block.code_lines == 2

    def test_a_dash_delimiter_form_is_recognised(self) -> None:
        """Edge: ``<<-`` strips leading tabs but is still a heredoc."""
        block = _run_block(
            "cat <<-'EOF' > out.md",
            *(f"run the loop for step {i}" for i in range(11)),
            "EOF",
        )
        assert block.has_logic is False

    def test_a_second_heredoc_in_the_same_block_is_masked_too(self) -> None:
        """Edge: masking resumes after the first delimiter closes."""
        block = _run_block(
            "cat <<'A' > one.md",
            "wait for the first",
            "A",
            "cat <<'B' > two.md",
            "wait for the second",
            "B",
        )
        assert block.has_logic is False

    def test_shell_after_the_delimiter_is_scanned_again(self) -> None:
        """Edge: the mask must end, or real logic after it would be hidden."""
        block = _run_block(
            "cat <<'EOF' > out.md",
            "plain text",
            "EOF",
            "if [ -s out.md ]; then exit 1; fi",
        )
        assert block.has_logic is True

    def test_an_unterminated_heredoc_masks_nothing(self) -> None:
        """Edge: with no terminator line, the scanner cannot tell body from code."""
        block = _run_block(
            "cat <<'EOF' > out.md",
            "plain text",
            "if [ -s out.md ]; then exit 1; fi",
        )
        assert block.has_logic is True

    def test_the_static_comment_workflow_is_clean(self) -> None:
        """Edge: the live block this fix clears reports no violation."""
        path = REPO_ROOT / ".github" / "workflows" / "investigation-claim-backstop.yml"
        violations = [
            block
            for block in scanner.scan_text(path.read_text(encoding="utf-8"))
            if scanner.is_violation(block, _THRESHOLD)
        ]
        assert violations == []


_LIVE = "\n".join(["if :; then echo ran; fi"] * (_THRESHOLD + 1))
_PROSE = "\n".join(["wait for item"] * (_THRESHOLD + 1))


def _violates(script: str) -> bool:
    lines = script.replace("LIVE", _LIVE).replace("PROSE", _PROSE).split("\n")
    return scanner.is_violation(_run_block(*lines), _THRESHOLD)


@pytest.mark.parametrize(
    "script",
    [
        pytest.param("# usage: <<'EOF'\nLIVE", id="comment"),
        pytest.param("true # <<'EOF'\nLIVE", id="trailing-comment"),
        pytest.param("echo \"usage: <<'EOF'\"\nLIVE", id="echo-operand"),
        pytest.param("log \"usage: <<'EOF'\"\nLIVE", id="other-command-operand"),
        pytest.param("msg=\"first\nsecond <<'EOF'\"\nLIVE", id="string-over-two-lines"),
        pytest.param("cat <<<'EOF'\nLIVE", id="here-string"),
        pytest.param("cat <<EOF\ndon't type <<'X'\nEOF\nLIVE", id="unquoted-body"),
        pytest.param("cat <<' EOF'\nbody\n EOF\nLIVE\nE", id="space-before-the-word"),
        pytest.param("cat <<'EOF '\nbody\nEOF \nLIVE\nEOF", id="space-after-the-word"),
        pytest.param("cat <<'END-'OF\nbody\nEND-OF\nLIVE\nEND-", id="joined-delimiter"),
        pytest.param('cat <<"a\\$b"\nbody\na$b\nLIVE\na\\$b', id="escape-in-the-delimiter"),
        pytest.param("x=$(cat <<'EOF'\nbody\nEOF)\nLIVE\nEOF", id="ended-by-a-parenthesis"),
        pytest.param("x=`cat <<'EOF'`\nLIVE\nEOF", id="ended-by-a-backtick"),
        pytest.param("cat <<'EOF' - $(\nLIVE\n)\nbody\nEOF", id="substitution-after-the-word"),
        pytest.param("echo a\\ #'\nuse: <<'EOF'\n'\nLIVE\nEOF", id="hash-after-escaped-space"),
        pytest.param("echo {a}#'\nuse: <<'EOF'\n'\nLIVE\nEOF", id="hash-after-a-brace"),
        pytest.param(": 3>&-#'\n#' <<'EOF'\nLIVE\nEOF", id="hash-after-a-closed-descriptor"),
        pytest.param(":;#'\n#' <<'EOF'\nLIVE\nEOF", id="hash-after-a-semicolon"),
        pytest.param("a=( [ 1<<'b' ]\n$(\nLIVE\n)\nb\n)", id="shift-in-an-array-subscript"),
        pytest.param(
            "b=1; a[1<<b ]=3\ncat <<'X'\nb\nuse <<'Y'\nX\nLIVE\nY", id="shift-in-a-subscript"
        ),
        pytest.param("echo $[1<<'b' ]\nLIVE\nb", id="shift-in-old-arithmetic"),
        pytest.param("(( 1 <<'b' ))\nLIVE\nb", id="shift-in-arithmetic"),
        pytest.param(
            "[[ x == $?(a\nb <<'A'\n$(\nLIVE\n)\nA\n) ]]", id="pattern-after-an-expansion"
        ),
        pytest.param("[[ x == @(a #'\n) <<'A'\n') ]]\nLIVE\nA", id="hash-in-a-pattern"),
        pytest.param("echo '${v%' <<'A' # '}'\nuse <<'B'\nA\nLIVE\nB", id="expansion-in-a-string"),
        pytest.param("echo \"${v%'\"'}\" '}\" <<'A' # '\nLIVE\nA", id="quote-in-an-expansion"),
        pytest.param("echo $'a\\' <<'A' # '\nLIVE\nA", id="escape-in-an-ansi-string"),
        pytest.param("cat <\\\n<'A'\nuse <<'B'\nA\nLIVE\nB", id="operator-over-two-lines"),
        pytest.param("cat <<'A' <<'B'\nbody\nA\nbody\nB\nLIVE\nA", id="code-after-two-bodies"),
        # Bash runs the first live line of the next two. The rest is the body, and it counts too.
        pytest.param(
            "cat <<'A' - 'a\nb'; LIVE\nbody\nA", id="single-string-that-ends-on-the-next-line"
        ),
        pytest.param(
            "cat <<'A' - \"a\nb\"; LIVE\nbody\nA", id="double-string-that-ends-on-the-next-line"
        ),
        pytest.param('echo "$(echo "x <<\'A\' # ")"\nLIVE\nA', id="string-in-a-substitution"),
        pytest.param("echo ${v:-'} <<'A' # '}\nLIVE\nA", id="string-in-an-expansion"),
        pytest.param("cat <<'A'\n\tA\nuse <<'B'\nA\nLIVE\nB", id="tab-before-a-false-end"),
        pytest.param('echo "`echo "x <<\'A\' # "`"\nLIVE\nA', id="backtick-in-a-string"),
        pytest.param(
            "shopt -s expand_aliases\nalias note='#'\nnote <<'END-1'\nLIVE\nEND-1", id="alias"
        ),
        pytest.param("set -o posix\nalias note='#'\nnote <<'A'\nLIVE\nA", id="posix-alias"),
        pytest.param("alias note='#'\nnote <<'A'\nLIVE\nA", id="alias-in-sh"),
        pytest.param(
            "set -o history -o histexpand\necho '\" #'\necho \"!!:1\" <<'A'\nLIVE\nA",
            id="history-expansion",
        ),
        pytest.param(
            "set -o history\nset -H\necho '\" #'\necho \"!!:1\" <<'A'\nLIVE\nA",
            id="history-expansion-by-letter",
        ),
    ],
)
def test_code_that_bash_runs_is_a_violation(script: str) -> None:
    """Issue #8547: the scanner hid code after text that only looked like a heredoc."""
    expect(_violates(script), "the scanner hid the live lines")


@pytest.mark.parametrize(
    "script",
    [
        pytest.param("cat <<'EOF'\nPROSE\nEOF", id="single-quotes"),
        pytest.param('cat << "END-1" > out.md\nPROSE\nEND-1', id="double-quotes"),
        pytest.param("cat <<-'EOF'\nPROSE\n\tEOF", id="terminator-after-a-tab"),
        pytest.param("cat <<'A' <<'B'\nPROSE\nA\nPROSE\nB", id="two-on-one-line"),
        pytest.param("cat <<'EOF' | \\\n  tee out.md\nPROSE\nEOF", id="opener-over-two-lines"),
        pytest.param("cat <<'EOF' # note \\\nPROSE\nEOF", id="backslash-ends-a-comment"),
        pytest.param("cat <<'EOF'\npath \\\nPROSE\nEOF", id="backslash-ends-a-body-line"),
        pytest.param("cat <<'EOF'\nEOF tail\nPROSE\nEOF", id="body-line-starts-like-the-end"),
        pytest.param("# don't\necho 'uses << x'\ncat <<'EOF'\nPROSE\nEOF", id="plain-lines-before"),
        pytest.param(
            "a=\"$b/${c:-.}\" \\\n  d 2>&1\ncat <<'EOF'\nPROSE\nEOF", id="expansions-before"
        ),
        pytest.param("# the history\ncat <<'EOF'\nPROSE\nEOF", id="option-name-in-a-comment"),
        pytest.param("cat <<'EOF';# note\nPROSE\nEOF", id="comment-after-a-semicolon"),
    ],
)
def test_prose_that_bash_only_copies_is_clean(script: str) -> None:
    expect(not _violates(script), "the scanner read the body as code")


@pytest.mark.parametrize(
    "line", ["x=$(date)", "[ -f x ]", "echo `date`", "echo ${#x}", "f() { :; }"]
)
def test_a_body_after_shell_that_is_not_plain_is_shown(line: str) -> None:
    """The accepted cost: a false finding, never a hidden one."""
    expect(_violates(f"{line}\ncat <<'EOF'\nPROSE\nEOF"), "the scanner read past the line")


@pytest.mark.parametrize("tail", ["         # note", "         # note\n\n        # more"])
def test_a_yaml_comment_after_the_block_changes_nothing(tail: str) -> None:
    """The comment is left of the script, so it is not part of the script's indentation."""
    body = f"cat <<'EOF'\n{_PROSE}\nEOF".replace("\n", "\n          ")
    (block,) = scanner.scan_text(f"      - run: |\n          {body}\n{tail}\n")
    expect(not scanner.is_violation(block, _THRESHOLD), "the scanner read the body as code")


def test_a_yaml_comment_after_the_block_does_not_end_a_heredoc() -> None:
    """``#EOF`` left of the script is no terminator, so the live lines stay in view."""
    body = f"cat <<'EOF'\ntext\nEOF\n{_LIVE}".replace("\n", "\n           ")
    tail = "          # a\n           # b\n         #EOF"
    (block,) = scanner.scan_text(f"      - run: |\n           {body}\n{tail}\n")
    expect(scanner.is_violation(block, _THRESHOLD), "the scanner hid the live lines")


def test_a_block_with_a_margin_digit_is_not_masked() -> None:
    """With ``|2`` the first line can sit right of the margin, so nothing is hidden."""
    body = "\n".join(f"          {line}" for line in ["cat <<'EOF'", *_PROSE.splitlines(), "EOF"])
    (block,) = scanner.scan_text(f"      - run: |2\n{body}\n")
    expect(scanner.is_violation(block, _THRESHOLD), "the scanner masked the block")


def test_an_option_change_after_a_comment_still_shows_the_text() -> None:
    """Only the comment is skipped, not the line after it."""
    script = "# the history\nalias note='#'\nnote <<'A'\nLIVE\nA"
    expect(_violates(script), "the scanner hid the live lines")


def test_the_second_line_of_an_opener_is_not_body() -> None:
    """Bash joins it to the command before it reads the body."""
    block = _run_block("cat <<'EOF' | \\", "  while read -r l; do run; done", "text", "EOF")
    expect(block.has_logic, "the scanner hid the loop")


def test_the_gate_exits_nonzero_on_the_reported_block(tmp_path: Path) -> None:
    """The CI command must fail, not only the helper."""
    workflow = tmp_path / ".github" / "workflows" / "hidden.yml"
    workflow.parent.mkdir(parents=True)
    body = f"# usage: <<'EOF'\n{_LIVE}".replace("\n", "\n          ")
    workflow.write_text(f"      - run: |\n          {body}\n", encoding="utf-8")
    expect_equal(scanner.main(["--root", str(tmp_path), "--max", "0"]), scanner.EXIT_OVER_MAX)


def test_a_folded_block_is_not_masked() -> None:
    """YAML joins the lines of a ``>`` block, so the opener is part of a comment."""
    body = "\n".join(f"      {line}" for line in ("# note", "cat <<'EOF'", _LIVE, "EOF"))
    (block,) = scanner.scan_text(f"steps:\n  - run: >\n{body}\n".replace("\nif", "\n      if"))
    expect(scanner.is_violation(block, _THRESHOLD), "the scanner hid the folded lines")


@pytest.mark.parametrize("break_", ["\r", "\v", "\f", "\x1c", "\x85", "\u2028", "\u2029"])
def test_an_unusual_line_break_masks_nothing(break_: str) -> None:
    """Bash can read the opener as the end of the comment."""
    block = _run_block(f"# note{break_}          cat <<'EOF'", *_LIVE.split("\n"), "EOF")
    expect(scanner.is_violation(block, _THRESHOLD), "the scanner hid the live lines")


@pytest.mark.parametrize("sibling", ["env:", "working-directory: src", "# note"])
def test_a_line_after_a_run_key_on_the_dash(sibling: str) -> None:
    """A line at the column of ``run:`` is not in the block."""
    (block,) = scanner.scan_text(f"steps:\n  - run: |\n      true\n    {sibling}\n")
    expect(sibling not in block.body, f"{sibling!r} is in the block")


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
