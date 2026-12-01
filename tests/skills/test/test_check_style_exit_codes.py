"""Exit-code contract tests for ``check_style.py`` (fold of ``style-enforcement`` into ``test``).

The ``test`` skill documents ``0`` compliant, ``1`` script error, ``10`` violations.
Each case runs ``main()`` in process and pins one documented code against a literal
value, so renumbering the script's constants fails here.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

TESTS_SKILLS_DIR = str(Path(__file__).resolve().parents[1])
if TESTS_SKILLS_DIR not in sys.path:
    sys.path.insert(0, TESTS_SKILLS_DIR)

from claude_skills_import import import_skill_script

mod = import_skill_script(
    ".claude/skills/test/scripts/check_style.py",
    module_name="test_check_style_exit_codes_mod",
)

COMPLIANT = 0
SCRIPT_ERROR = 1
VIOLATIONS = 10

EDITORCONFIG = (
    "root = true\n\n[*.py]\nindent_style = space\nindent_size = 4\ninsert_final_newline = true\n"
)

CASES = {
    "compliant file exits 0": ("x = 1\n", "work", COMPLIANT),
    "tab indent under indent_style=space exits 10": ("if True:\n\tx = 1\n", "work", VIOLATIONS),
    "path outside the working directory exits 1": ("x = 1\n", "elsewhere", SCRIPT_ERROR),
}


@pytest.mark.parametrize(("body", "folder", "expected"), CASES.values(), ids=CASES.keys())
def test_check_style_exit_code(
    body: str, folder: str, expected: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = tmp_path / "work"
    work.mkdir()
    (work / ".editorconfig").write_text(EDITORCONFIG, encoding="utf-8")
    target = tmp_path / folder / "sample.py"
    target.parent.mkdir(exist_ok=True)
    target.write_text(body, encoding="utf-8")
    monkeypatch.chdir(work)
    monkeypatch.setattr(sys, "argv", ["check_style.py", str(target)])

    with pytest.raises(SystemExit) as raised:
        mod.main()

    if raised.value.code != expected:
        pytest.fail(f"expected exit {expected}, got {raised.value.code}")
