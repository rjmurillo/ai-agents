"""Every redactor and secret scan covers the GitHub tokens, old and new forms.

GitHub changed the installation token, which GitHub Actions also hands out as
``GITHUB_TOKEN``, from ``ghs_`` plus 36 characters to ``ghs_APPID_JWT``. The new
form has underscores, dots, and hyphens, and no fixed length:
https://github.blog/changelog/2026-10-02-stateless-github-app-installation-tokens-rolled-out/

Each token here is made up.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, TypeVar

import pytest

from scripts.eval.actionability_scan import BLOCKING_PATTERNS
from scripts.failure_classifier.workarounds import redact_text
from scripts.github_core.api import sanitize_failure_detail
from scripts.redact_secrets import redact, redact_ci_sink
from scripts.review_memory_export_security import scan_file
from tests.skills.claude_skills_import import import_cached_module

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

T = TypeVar("T")
SKILLS = ".claude/skills"
TIME_LIMIT_SECONDS = 5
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
USER_TOKENS = [
    pytest.param(prefix + "xY3" * 12, id=prefix.rstrip("_"))
    for prefix in ("ghp_", "gho_", "ghu_", "ghr_")
]
FINE_GRAINED = "github_pat_" + "xY3" * 7 + "z_" + "xY3" * 19 + "zz"
TOKENS = [
    pytest.param(CLASSIC, id="classic"),
    pytest.param(STATELESS, id="stateless"),
    pytest.param(CUT, id="cut"),
    *USER_TOKENS,
    pytest.param(FINE_GRAINED, id="fine-grained"),
]
CONTEXTS = [
    pytest.param("value {} end", id="bare"),
    pytest.param("GITHUB_TOKEN={} end", id="assignment"),
    pytest.param("Authorization: token {} end", id="header"),
    pytest.param('{{"value": "{}"}} end', id="json"),
    pytest.param(r'{{"log": "a\n{}"}} end', id="escaped-newline"),
    pytest.param(r'{{"log": "a\u000a{}"}} end', id="escaped-code-point"),
    pytest.param("\x1b[0m{} end", id="terminal-color"),
    pytest.param("\x1b[K{} end", id="terminal-erase"),
    pytest.param("my_{}_x end", id="inside-a-name"),
    pytest.param("a%3D{} end", id="url-encoded"),
    pytest.param("https://x-access-token:{}@github.com/a/b end", id="url"),
    pytest.param("https://{}:x-oauth-basic@github.com/a/b end", id="url-user"),
    pytest.param(r"a\n{}: bad credentials end", id="escape-and-colon"),
    pytest.param("my_{}=x end", id="end-of-a-name"),
]

ASSIGNMENT_REDACTORS = [
    pytest.param(lambda text: redact_ci_sink(text).text, id="redact_secrets.redact_ci_sink"),
    pytest.param(redact_text, id="failure_classifier"),
]
REDACTORS = [
    *ASSIGNMENT_REDACTORS,
    pytest.param(lambda text: redact(text).text, id="redact_secrets.redact"),
    pytest.param(sanitize_failure_detail, id="github_core"),
    pytest.param(lambda text: prefilter.SECRET.sub("[REDACTED]", text), id="panning-for-gold"),
    pytest.param(session_corpus.redact, id="skill-doctor"),
]


def _leaked_parts(token: str, text: str) -> list[str]:
    """Find the readable parts of ``token``.

    Returns:
        Each run of 8 characters after the prefix of ``token`` that is in ``text``.
    """
    body = token.removeprefix("github_pat_").removeprefix(token[:4])
    return [body[i : i + 8] for i in range(len(body) - 7) if body[i : i + 8] in text]


def _expect(actual: T, expected: T) -> None:
    if actual != expected:
        pytest.fail(f"got {actual!r}, expected {expected!r}")


@pytest.mark.parametrize("token", TOKENS)
@pytest.mark.parametrize("context", CONTEXTS)
@pytest.mark.parametrize("redactor", REDACTORS)
def test_no_part_of_the_token_stays(
    redactor: Callable[[str], str], context: str, token: str
) -> None:
    cleaned = redactor(context.format(token))

    _expect(_leaked_parts(token, cleaned), [])
    _expect(cleaned[-4:], " end")


@pytest.mark.parametrize("redactor", REDACTORS)
def test_a_short_name_with_the_prefix_stays(redactor: Callable[[str], str]) -> None:
    text = "the ghs_token_kind field"

    _expect(redactor(text), text)


@pytest.mark.parametrize("redactor", ASSIGNMENT_REDACTORS)
@pytest.mark.parametrize(
    "name",
    [
        "highs_production_service_account_client_secret",
        "ghs_production_service_account_client_secret",
        "highs_readonly_access_token",
        "highs_productionServiceAccountClientSecret",
        "highs_1_eyJ_client_secret",
        "ghs_productionServiceAccountDeployments_client_secret",
        "my_github_pat_for_the_production_client_secret",
        "my_github_pat_productiondeployments_client_secret",
    ],
)
@pytest.mark.parametrize("suffix", ["", ".value", "-prod", "-password"])
def test_a_name_that_holds_a_prefix_does_not_unmask_its_value(
    redactor: Callable[[str], str], name: str, suffix: str
) -> None:
    """These redactors mask ``name=value``. A token rule that takes the name first exposes it."""

    def leaks(key: str) -> list[bool]:
        texts = [
            f"{key}=Wq12vutz9",
            f'{{"{key}": "Wq12vutz9"}}',
            rf"a\n{key}=Wq12vutz9",
            rf"{{\"{key}\": \"Wq12vutz9\"}}",
        ]
        return ["Wq12vutz9" in redactor(text) for text in texts]

    if not suffix:
        _expect(leaks(name)[:2], [False, False])
    _expect(leaks(name + suffix), leaks("my_client_secret" + suffix))


@pytest.mark.parametrize("redactor", ASSIGNMENT_REDACTORS)
@pytest.mark.parametrize("token", USER_TOKENS)
def test_a_token_in_an_email_address_does_not_unmask_the_address(
    redactor: Callable[[str], str], token: str
) -> None:
    text = redactor(f"mail jane.doe_{token}@corp.example end")

    _expect([part for part in ("jane", "corp") if part in text], [])


@pytest.mark.parametrize(
    "text",
    [
        "xghp_" + "a" * 16000 + "=",
        "xgithub_pat_" + "a" * 16000 + "=",
        ("ghp_" + "a" * 36) * 400 + "=",
        "ghs_a_ey" * 2000,
    ],
    ids=["long-name", "long-pat-name", "many-prefixes", "many-app-prefixes"],
)
@pytest.mark.parametrize("redactor", ASSIGNMENT_REDACTORS)
def test_a_long_word_does_not_make_the_rules_slow(
    redactor: Callable[[str], str], text: str
) -> None:
    start = time.perf_counter()
    redactor(text)
    seconds = time.perf_counter() - start

    if seconds >= TIME_LIMIT_SECONDS:
        pytest.fail(f"took {seconds:.1f} seconds, limit {TIME_LIMIT_SECONDS}")


@pytest.mark.parametrize("token", TOKENS)
def test_the_actionability_scan_blocks_the_token(token: str) -> None:
    patterns = dict(BLOCKING_PATTERNS)
    is_fine_grained = token.startswith("github_pat_")
    pattern = patterns["github-pat-embedded" if is_fine_grained else "github-token-embedded"]

    texts = [f"value {token} end", rf"a\n{token} end"]
    _expect([text for text in texts if not pattern.search(text)], [])


@pytest.mark.parametrize("token", TOKENS)
def test_the_memory_export_review_reports_the_token(token: str, tmp_path: Path) -> None:
    """Its rules for long random strings report the new form. Its ``gh[ps]_`` rule does not."""
    export = tmp_path / "export.json"
    export.write_text(f'{{"value": "{token}"}}', encoding="utf-8")

    _expect(scan_file(export, quiet=True) != 0, expected=True)


def test_the_memory_export_review_accepts_a_short_name(tmp_path: Path) -> None:
    export = tmp_path / "export.json"
    export.write_text('{"value": "the ghs_kind field"}', encoding="utf-8")

    _expect(scan_file(export, quiet=True), 0)
