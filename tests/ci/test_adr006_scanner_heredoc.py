"""Quoted-heredoc masking tests for the ADR-006 run-block scanner (#3540).

Split from ``test_adr006_run_block_scanner.py`` to keep both modules under the
500-line taste-lint ceiling. The shared helpers stay in that module so the two
files build run blocks the same way.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.ci import adr006_run_block_scanner as scanner
from scripts.ci.adr006_heredoc_mask import mask_quoted_heredocs
from tests.ci.test_adr006_run_block_scanner import REPO_ROOT, _run_block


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
        """Edge: with no terminator line, the scanner cannot tell body from code.

        Bash ends such a body early at ``EOF)`` inside ``$( )`` and runs the rest,
        so a gate that hides it can hide live code.
        """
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
            if scanner.is_violation(block, scanner._DEFAULT_THRESHOLD)
        ]
        assert violations == []


_LOGIC = tuple(f"if [ -s out-{i}.md ]; then exit 1; fi" for i in range(11))


class TestTextThatOpensNoHeredoc:
    """Issue #8547: text that only looks like an opener hid the code after it.

    In each case the shell runs ``_LOGIC``, so the block must stay a violation.
    """

    @pytest.mark.parametrize(
        "lines",
        [
            pytest.param(("# usage: <<'EOF'",), id="comment"),
            pytest.param(("true # <<'EOF'",), id="trailing-comment"),
            pytest.param(("echo \"usage: <<'EOF'\"",), id="echo-operand"),
            pytest.param(("log \"usage: <<'EOF'\"",), id="other-command-operand"),
            pytest.param(('msg="first', "second <<'EOF'\""), id="multi-line-string"),
            pytest.param(("cat <<<'EOF'",), id="here-string"),
            pytest.param(("cat <<EOF", "don't type <<'X'", "EOF"), id="unquoted-body"),
        ],
    )
    def test_the_code_after_it_is_still_a_violation(self, lines: tuple[str, ...]) -> None:
        block = _run_block(*lines, *_LOGIC)
        assert scanner.is_violation(block, scanner._DEFAULT_THRESHOLD)

    def test_the_gate_exits_nonzero_on_the_reported_block(self, tmp_path: Path) -> None:
        """The CI command must fail, not only the helper."""
        workflow = tmp_path / ".github" / "workflows" / "hidden.yml"
        workflow.parent.mkdir(parents=True)
        body = "".join(f"          {line}\n" for line in ("# usage: <<'EOF'", *_LOGIC))
        workflow.write_text(f"      - run: |\n{body}", encoding="utf-8")
        assert scanner.main(["--root", str(tmp_path), "--max", "0"]) == scanner.EXIT_OVER_MAX


class TestWhereARealBodyStartsAndEnds:
    """The mask covers the body the shell reads, no more and no less."""

    def test_an_opener_inside_a_quoted_substitution_is_masked(self) -> None:
        """Negative: ``"$(cat <<'EOF'`` is a real opener although a quote is open."""
        assert mask_quoted_heredocs(["b=\"$(cat <<'EOF'", "for you", "EOF", ')"']) == [
            "b=\"$(cat <<'EOF'",
            "",
            "EOF",
            ')"',
        ]

    def test_two_heredocs_on_one_line_mask_only_the_quoted_body(self) -> None:
        lines = ["cat <<A <<'B'", "$(run)", "A", "for you", "B", "echo done"]
        assert mask_quoted_heredocs(lines) == [*lines[:3], "", *lines[4:]]

    def test_a_continued_opener_line_is_not_body(self) -> None:
        """The shell joins the next line to the command before it reads the body."""
        lines = ["cat <<'EOF' | \\", "  while read -r l; do run; done", "for you", "EOF"]
        assert mask_quoted_heredocs(lines) == [*lines[:2], "", "EOF"]

    @pytest.mark.parametrize("tail", ["# note \\", "x\\\\"])
    def test_a_backslash_that_joins_nothing_starts_the_body(self, tail: str) -> None:
        """Edge: a backslash in a comment, or an escaped one, continues nothing."""
        lines = [f"cat <<'EOF' {tail}", "for you", "EOF"]
        assert mask_quoted_heredocs(lines) == [lines[0], "", "EOF"]


_LIVE = ("if :; then echo ran; fi",) * 11
_PROSE = ("wait for item",) * 11


def _violates(*lines: str) -> bool:
    return scanner.is_violation(_run_block(*lines), scanner._DEFAULT_THRESHOLD)


class TestCodeThatBashRunsStaysVisible:
    """Bash runs every ``_LIVE`` line below, so the block must stay a violation."""

    @pytest.mark.parametrize(
        "before",
        [
            pytest.param(("cat <<' EOF'", "body", " EOF"), id="leading-space"),
            pytest.param(("cat <<'EOF '", "body", "EOF "), id="trailing-space"),
            pytest.param(("cat <<'END-'OF", "body", "END-OF"), id="joined-pieces"),
            pytest.param(("cat <<'E'OF", "body", "EOF"), id="joined-letter"),
            pytest.param((r"cat <<\E\O\F", "body", "EOF"), id="escaped-letters"),
            pytest.param((r"cat <<\E'OF'", "body", "EOF"), id="escaped-then-quoted"),
            pytest.param((r'cat <<"a\$b"', "body", "a$b"), id="escape-in-double-quotes"),
            pytest.param((r"x=$(cat <<\EOF", "body", "EOF)"), id="closed-by-the-paren"),
        ],
    )
    def test_the_code_is_a_violation(self, before: tuple[str, ...]) -> None:
        # A later line that reads like the wrong terminator must not matter.
        assert _violates(*before, *_LIVE, "E")

    @pytest.mark.parametrize(("opened", "closed"), [('"$(', ')"'), ("$(", ")"), ("`", "`")])
    def test_a_substitution_opened_after_the_delimiter(self, opened: str, closed: str) -> None:
        assert _violates(f"cat <<'EOF' - {opened}", *_LIVE, closed, "body", "EOF")

    @pytest.mark.parametrize("quoted", [r"<<\EOF", "<<'EOF'"])
    @pytest.mark.parametrize("end", ["EOF)", "EOF tail)"])
    def test_a_later_heredoc_with_the_same_word(self, quoted: str, end: str) -> None:
        """The body ends at ``end``, not at the ``EOF`` of the second heredoc."""
        first, second = (f"{name}=$(cat {quoted}" for name in "xy")
        assert _violates(first, "body", end, *_LIVE, second, "body", "EOF", ")")

    def test_a_tab_before_the_early_end(self) -> None:
        opener = "=$(cat <<-'EOF'"
        assert _violates(f"x{opener}", "\tEOF)", *_LIVE, f"y{opener}", "\tEOF", ")")

    def test_a_backtick_that_ends_the_body_on_any_line(self) -> None:
        assert _violates("x=`cat <<'EOF'", "body`", *_LIVE, "y=`cat <<'EOF'", "body", "EOF", "`")

    @pytest.mark.parametrize(
        "opener",
        [r"x=`cat <<\EOF`", "x=`cat <<'E-F'`", r'echo "`cat <<\EOF`"'],
    )
    def test_backticks_that_close_on_the_opener_line(self, opener: str) -> None:
        """The body is empty: bash runs the next line."""
        assert _violates(opener, *_LIVE, "EOF", "E-F")

    def test_backticks_after_another_opener(self) -> None:
        """The first body ends at ``A``. The one in the backticks is empty."""
        assert _violates("cat <<'A' `cat <<'EOF'`", "body", "A", *_LIVE, "EOF")

    @pytest.mark.parametrize(
        "word", [(r"echo a\ #'",), ("echo a\\\t#'",), ("echo a\u00a0#'",), ("echo a\\", "#'")]
    )
    def test_a_hash_inside_a_word(self, word: tuple[str, ...]) -> None:
        """The quote after the ``#`` opens a string, and the ``<<`` is text in it."""
        assert _violates(*word, r"usage: <<\EOF", "'", *_LIVE, r"cat <<\EOF", "EOF")

    def test_a_string_joined_to_the_process_id(self) -> None:
        """Bash closes the string at ``\\'``. The ``<<`` is text in the next string."""
        before = (r"echo $$'a\'", "echo '", r"usage: <<\EOF", "'")
        assert _violates(*before, *_LIVE, r"cat <<\EOF", "EOF")

    @pytest.mark.parametrize(
        "line",
        [
            "echo '${v%' <<'A' # '}'",
            "echo '${v%' <<'A' # ${v%'x'}",
            r"echo \${v%' '<<'A' # '}'",
            """echo "$${v%'"'x'<<'A' # '}" """,
            "echo $${v <<'A' }",
            """echo "$$(" <<'A' ")" """,
        ],
    )
    def test_an_expansion_that_is_only_text(self, line: str) -> None:
        """The ``<<'A'`` is live, so the ``<<'B'`` is body text and opens nothing."""
        assert _violates(line, "text <<'B'", "A", *_LIVE, "cat <<'B'", "B")

    @pytest.mark.parametrize("keyword", ["if", "while", "until"])
    def test_a_case_as_a_condition_in_a_substitution(self, keyword: str) -> None:
        """The body ends at ``EOF)``, not at the ``EOF`` of the second heredoc."""
        done = "fi" if keyword == "if" else "done"
        then = "then" if keyword == "if" else "do"
        condition = f"x=$({keyword} case $v in a) false;; *) false;; esac; {then} :; {done}"
        opener = r"cat <<\EOF"
        assert _violates(condition, opener, "z", "EOF)", *_LIVE, opener, "z", "EOF")

    @pytest.mark.parametrize(
        "command",
        [
            "for i in a;do {case};done",
            "if :;then {case};fi",
            "if false; then :;else {case};fi",
            "if false; then :;elif {case}; then :; fi",
            "time {case}",
            "time -p {case}",
            "coproc {case}",
        ],
    )
    def test_a_case_after_a_keyword_in_a_substitution(self, command: str) -> None:
        """The body ends at ``EOF)``, not at the ``EOF`` of the second heredoc."""
        before = f"x=$({command.format(case='case $v in a) :;; esac')})"
        opener = r"cat <<\EOF"
        assert _violates(before[:-1], opener, "z", "EOF)", *_LIVE, opener, "z", "EOF")

    def test_a_comment_joined_to_a_paren_in_backticks(self) -> None:
        """Both comments end at a closing backtick, so the first body is empty."""
        lines = ("x=`(echo a)# b`", r"y=`cat <<\EOF`", "w=`(:)# c`")
        assert _violates(*lines, *_LIVE, r"cat <<\EOF", "EOF")

    @pytest.mark.parametrize(
        "opened",
        [("((cat <<'X'); true)",), ("x=$((echo a); true)", "cat <<'X'")],
    )
    def test_two_subshells_that_look_like_arithmetic(self, opened: tuple[str, ...]) -> None:
        """The ``))`` and the ``<<'EOF'`` are body text, so the later ``EOF`` ends nothing."""
        assert _violates(*opened, "))", "cat <<'EOF'", "X", *_LIVE, "EOF")

    @pytest.mark.parametrize(("quoted", "end"), [(r"\$X", "$X"), ("$'EOF'", "EOF")])
    def test_an_opener_the_lexer_cannot_read(self, quoted: str, end: str) -> None:
        """The ``<<'Y'`` is body text, so the later ``Y`` ends nothing."""
        assert _violates(f"cat <<{quoted}", "text <<'Y'", end, *_LIVE, "cat <<'Y'", "Y")

    @pytest.mark.parametrize("pattern", ["a[0]%'\"'", "!v%'\"'", "v^'\"'"])
    def test_a_quote_the_lexer_misreads(self, pattern: str) -> None:
        """The lexer stays in the ``${``. The lone ``}`` then swaps code and string."""
        before = (f'w="${{{pattern}}}"', "f() { :", "}", "echo \"usage: <<'EOF'", 'more"')
        assert _violates("v=a; a=(b)", *before, *_LIVE, "cat <<'EOF'", "EOF")

    def test_an_escape_in_the_delimiter_with_its_raw_text_later(self) -> None:
        """Bash ends the body at ``a$b``, and ``a\\$b`` is a later line."""
        assert _violates(r'cat <<"a\$b"', "body", "a$b", *_LIVE, r": <<'X'", r"a\$b", "X")


def test_an_open_quote_at_the_block_end_masks_nothing() -> None:
    """Such a script does not parse, so nothing in it is known to be a body."""
    assert _violates("cat <<'EOF'", *_LIVE, "EOF", 'echo "open')


class TestProseStaysMasked:
    """Bash prints every ``_PROSE`` line below, so the block must stay clean."""

    @pytest.mark.parametrize("sibling", ["env:", "working-directory: src", "# note"])
    def test_a_line_after_a_run_key_on_the_dash(self, sibling: str) -> None:
        """A line at the column of ``run:`` is not in the block."""
        body = "\n".join(f"      {line}" for line in ("cat <<'EOF'", *_PROSE, "EOF"))
        (block,) = scanner.scan_text(f"steps:\n  - run: |\n{body}\n    {sibling}\n")
        assert sibling not in block.body
        assert not scanner.is_violation(block, scanner._DEFAULT_THRESHOLD)

    @pytest.mark.parametrize(
        "line",
        [
            "# Retry if case sensitivity differs",
            'echo "Fails if case differs"',
            "# Follow up (required)#123",
            "# see `f(x)#y`",
            "echo 'a\u00a0b' # c\u00a0d",
        ],
    )
    def test_text_that_only_looks_like_a_misread_line(self, line: str) -> None:
        assert not _violates(line, "cat <<'EOF'", *_PROSE, "EOF")

    @pytest.mark.parametrize("pattern", ["%'\"'", "#'\"'", "//'\"'/", "%%'\"'*"])
    def test_a_quote_in_an_expansion_pattern(self, pattern: str) -> None:
        assert not _violates(f'v="${{v{pattern}}}"', "cat <<'EOF'", *_PROSE, "EOF")

    def test_an_escaped_quote_in_an_expansion_pattern(self) -> None:
        line = """echo "${v//\\'/}" | awk '{print $1}'"""
        assert not _violates(line, "cat <<'EOF'", *_PROSE, "EOF")

    def test_a_body_starts_after_an_open_case(self) -> None:
        opener = "( cat <<'EOF' | case x in"
        assert not _violates(opener, *_PROSE, "EOF", "x) cat ;; esac )")

    @pytest.mark.parametrize(
        "line",
        ["grep -q '<<' x", "n=3; : $(( 1 << $n ))", "# uses << (a heredoc)", 'echo "<< $HOME >>"'],
    )
    def test_a_shift_or_a_quoted_operator_before_it(self, line: str) -> None:
        assert not _violates(line, "cat <<'EOF'", *_PROSE, "EOF")

    @pytest.mark.parametrize(
        "lines", [("(( a = 1 +", "2 ))"), ("if (( a > 1 &&", "b < 2 )); then :; fi")]
    )
    def test_arithmetic_that_spans_lines_before_it(self, lines: tuple[str, ...]) -> None:
        assert not _violates(*lines, "cat <<'EOF'", *_PROSE, "EOF")

    def test_a_here_string_before_it(self) -> None:
        assert not _violates('cat <<< "$y"', "cat <<'EOF'", *_PROSE, "EOF")

    def test_a_delimiter_with_more_text_inside_a_substitution(self) -> None:
        """Only a ``)`` after the delimiter ends the body early."""
        assert not _violates("x=$(cat <<'EOF'", "EOF tail", *_PROSE, "EOF", ")")

    @pytest.mark.parametrize("opened", ["", "( "])
    def test_a_body_line_that_starts_with_the_delimiter(self, opened: str) -> None:
        """Only ``$( )`` ends a body early."""
        closed = ")" if opened else ""
        lines = (f"{opened}cat <<'SUMMARY'", "SUMMARY (nightly)", *_PROSE, "SUMMARY", closed)
        assert not _violates(*lines)

    def test_a_quoted_argument_that_ends_on_the_next_line(self) -> None:
        assert not _violates(
            "cat <<'EOF' | sed 's/a/b/", "s/c/d/'", "body", "EOF", "cat <<'EOF'", *_PROSE, "EOF"
        )

    @pytest.mark.parametrize(
        ("opener", "closer"),
        [("cat <<'EOF' | (", "cat )"), ("cat <<'EOF' | {", "cat; }")],
    )
    def test_a_body_starts_inside_a_group(self, opener: str, closer: str) -> None:
        assert not _violates(opener, *_PROSE, "EOF", closer)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
