"""Issue #7501: ``using System...;`` names the .NET root namespace, not a repo symbol."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from example_scope_helpers import run_cli, unresolved


@pytest.mark.parametrize(
    "code",
    [
        "using System;",
        "using System.Collections.Generic;",
        "global using System;",
        "using static System.Math;",
        "using Clock = System.DateTime;",
        "    using System ;",
        "using global::System.Text;",
        "namespace A { using System; }",
    ],
)
def test_a_system_using_directive_is_not_a_repo_claim(code: str) -> None:
    assert "System" not in unresolved(code, "csharp")


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("using Acme.System;", {"Acme", "System"}),
        ("using Systems;", {"Systems"}),
        ("using Clock = System.DateTime;", {"Clock"}),
        ("var x = new System();", {"System"}),
        ("System.Invented.Go();", {"System"}),
        ("using System.IO.Stream input = Open();", {"System", "Open"}),
        ("using System;\nvar x = new System();", {"System"}),
        ("using System;\nvar x = new MissingWidget();", {"MissingWidget"}),
    ],
)
def test_other_names_stay_reported(code: str, expected: set[str]) -> None:
    assert expected <= unresolved(code, "csharp")


def test_the_rule_covers_csharp_only() -> None:
    assert "System" in unresolved("System.go();", "typescript")


def test_cli_passes_the_directive_and_blocks_drift_beside_it(tmp_path: Path) -> None:
    assert run_cli(tmp_path, "csharp", "using System;\nusing System.Linq;") == (0, set())
    code, findings = run_cli(tmp_path, "csharp", "using System;\nvar x = new MissingWidget();")
    assert (code, findings) == (10, {("unresolved_symbol", "MissingWidget")})
