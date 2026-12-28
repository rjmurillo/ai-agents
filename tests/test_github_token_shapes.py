"""Every redactor and secret scan covers both forms of a GitHub App token.

GitHub changed the installation token, which GitHub Actions also hands out as
``GITHUB_TOKEN``, from ``ghs_`` plus 36 characters to ``ghs_APPID_JWT``. The new
form has underscores, dots, and hyphens, and no fixed length:
https://github.blog/changelog/2026-10-02-stateless-github-app-installation-tokens-rolled-out/

Each token here is made up.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from scripts.eval.actionability_scan import BLOCKING_PATTERNS
from scripts.failure_classifier.workarounds import redact_text
from scripts.github_core.api import sanitize_failure_detail
from scripts.redact_secrets import redact, redact_ci_sink
from scripts.review_memory_export_security import scan_file
from tests.skills.claude_skills_import import import_cached_module

SKILLS = ".claude/skills"
prefilter = import_cached_module(
    f"{SKILLS}/panning-for-gold/scripts/prefilter.py", "token_shapes_prefilter"
)
session_corpus = import_cached_module(
    f"{SKILLS}/skill-doctor/scripts/session_corpus.py", "token_shapes_session_corpus"
)

CLASSIC = "ghs_" + "xY3" * 12
HEADER = "eyJ" + "hbGciOiJSUzI1NiIs" * 2
PAYLOAD = "eyJ" + "pc3MiOiJnaXRodWIi" * 12
SIGNATURE = "x-Y_z9" * 40
STATELESS = f"ghs_1234567_{HEADER}.{PAYLOAD}.{SIGNATURE}"
# A log can cut the token before its first dot.
CUT = STATELESS[:45]
TOKENS = [
    pytest.param(CLASSIC, id="classic"),
    pytest.param(STATELESS, id="stateless"),
    pytest.param(CUT, id="cut"),
]
CONTEXTS = [
    pytest.param("value {} end", id="bare"),
    pytest.param("GITHUB_TOKEN={} end", id="assignment"),
    pytest.param("Authorization: token {} end", id="header"),
    pytest.param('{{"value": "{}"}} end', id="json"),
    pytest.param(r'{{"log": "a\n{}"}} end', id="escaped-newline"),
    pytest.param("a%3D{} end", id="url-encoded"),
    pytest.param("https://x-access-token:{}@github.com/a/b end", id="url"),
]

REDACTORS = [
    pytest.param(lambda text: redact(text).text, id="redact_secrets.redact"),
    pytest.param(lambda text: redact_ci_sink(text).text, id="redact_secrets.redact_ci_sink"),
    pytest.param(redact_text, id="failure_classifier"),
    pytest.param(sanitize_failure_detail, id="github_core"),
    pytest.param(lambda text: prefilter.SECRET.sub("[REDACTED]", text), id="panning-for-gold"),
    pytest.param(session_corpus.redact, id="skill-doctor"),
]


def _leaked_parts(token: str, text: str) -> list[str]:
    """Return each piece of ``token`` whose first 12 characters are in ``text``."""
    pieces = [token, *token.removeprefix("ghs_1234567_").split(".")]
    return [piece for piece in pieces if piece[:12] in text]


@pytest.mark.parametrize("token", TOKENS)
@pytest.mark.parametrize("context", CONTEXTS)
@pytest.mark.parametrize("redactor", REDACTORS)
def test_no_part_of_the_token_stays(
    redactor: Callable[[str], str], context: str, token: str
) -> None:
    cleaned = redactor(context.format(token))

    assert _leaked_parts(token, cleaned) == []
    assert cleaned.endswith(" end")


@pytest.mark.parametrize("redactor", REDACTORS)
def test_a_short_name_with_the_prefix_stays(redactor: Callable[[str], str]) -> None:
    text = "the ghs_token_kind field"

    assert redactor(text) == text


@pytest.mark.parametrize("token", TOKENS)
def test_the_actionability_scan_blocks_the_token(token: str) -> None:
    patterns = dict(BLOCKING_PATTERNS)

    assert patterns["github-token-embedded"].search(f"value {token} end")
    assert patterns["github-token-embedded"].search(rf"a\n{token} end")


@pytest.mark.parametrize("token", TOKENS)
def test_the_memory_export_review_reports_the_token(token: str, tmp_path: Path) -> None:
    export = tmp_path / "export.json"
    export.write_text(f'{{"value": "{token}"}}', encoding="utf-8")

    assert scan_file(export, quiet=True) != 0


def test_the_memory_export_review_accepts_a_short_name(tmp_path: Path) -> None:
    export = tmp_path / "export.json"
    export.write_text('{"value": "the ghs_kind field"}', encoding="utf-8")

    assert scan_file(export, quiet=True) == 0
