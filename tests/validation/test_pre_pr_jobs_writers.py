"""A gate that rewrites tracked files must not overlap other gates.

``pre_pr.py --jobs`` lets gates run at the same time because none of them
changes what another reads. Two gates do write the tree, and each has a guard
in ``pre_pr_jobs``:

- Markdown Linting passes ``--fix`` to markdownlint unless ``SKIP_AUTOFIX=1``;
  ``requested_jobs`` keeps the run serial without that variable.
- Generated Artifact Staleness regenerates the generated trees and restores
  them; ``_REWRITES_THE_TREE`` names it, and a run that includes it is serial.

This file is the tripwire for a third one. It reads the gate modules
(``pre_pr_sequence.py`` and each ``checks_*.py`` beside it) and fails when a
command word that writes appears where this file does not list it. The person
who adds it then decides: name the gate in ``_REWRITES_THE_TREE``, or show that
the command cannot run under ``--jobs``, and record the place in ``_KNOWN``.

Limit: it sees a command word in a gate module. A script that a gate starts
and that writes the tree with no such word is outside what it can see, as
Generated Artifact Staleness shows. For that kind the guard is the name in
``_REWRITES_THE_TREE``, so a second test fails when a name there matches no
gate: a renamed gate would otherwise lose its guard without a sound.

Coverage: positive (the known writer is found where listed; each guarded name
is a gate), negative (a writer word in a gate module that is not listed is
reported; a guarded name that is no gate is reported), edge (the same word in
a comment, in a docstring, or inside a longer string is not a command).
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import pre_pr_jobs
import pre_pr_sequence

#: Command words that make a tool write files in place.
_WRITER_WORDS = frozenset(
    {"--fix", "--write", "--write-baseline", "--update", "--update-baseline", "--in-place"}
)

#: Each place a gate module uses one, and the guard that keeps it from
#: overlapping another gate.
_KNOWN = {
    ("checks_tooling.py", "--fix"): "Markdown Linting: requested_jobs needs SKIP_AUTOFIX=1",
}


def writer_words(source: str) -> set[str]:
    """The writer words that ``source`` uses as whole string values."""
    return {
        node.value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and node.value in _WRITER_WORDS
    }


def unguarded_names(guarded: frozenset[str], gate_names: set[str]) -> list[str]:
    """The names in ``guarded`` that are not the name of a gate."""
    return sorted(guarded - gate_names)


def _gate_modules() -> list[Path]:
    return [_VALIDATION_DIR / "pre_pr_sequence.py", *sorted(_VALIDATION_DIR.glob("checks_*.py"))]


class TestWriterWords:
    def test_the_gate_modules_use_a_writer_word_only_where_listed(self) -> None:
        found = {
            (module.name, word)
            for module in _gate_modules()
            for word in writer_words(module.read_text(encoding="utf-8"))
        }

        assert found == set(_KNOWN), (
            "A gate module gained or lost a command word that writes files. A gate that "
            "writes the tree must not overlap other gates under --jobs: name it in "
            "pre_pr_jobs._REWRITES_THE_TREE or show its guard, then update _KNOWN."
        )

    def test_a_writer_word_in_a_command_is_reported(self) -> None:
        source = 'command = ["tool", "--check"]\ncommand.append("--fix")\n'

        assert writer_words(source) == {"--fix"}

    def test_the_word_in_prose_or_in_a_longer_string_is_not_a_command(self) -> None:
        source = (
            '"""Runs the tool. It never passes --fix."""\n'
            "# --write would change the tree\n"
            'HELP = "pass --update to refresh the baseline"\n'
        )

        assert writer_words(source) == set()

    def test_the_scan_reads_the_gate_table_and_the_check_modules(self) -> None:
        names = {module.name for module in _gate_modules()}

        assert "pre_pr_sequence.py" in names
        assert "checks_tooling.py" in names
        assert all(module.is_file() for module in _gate_modules())


class TestGuardedNames:
    def test_each_guarded_name_is_a_gate(self) -> None:
        gate_names = {gate.name for gate in pre_pr_sequence._SEQUENCE}

        assert pre_pr_jobs._REWRITES_THE_TREE
        assert unguarded_names(pre_pr_jobs._REWRITES_THE_TREE, gate_names) == []

    def test_a_guarded_name_that_is_no_gate_is_reported(self) -> None:
        guarded = frozenset({"Generated Artifact Staleness", "Renamed Away"})

        assert unguarded_names(guarded, {"Generated Artifact Staleness"}) == ["Renamed Away"]
