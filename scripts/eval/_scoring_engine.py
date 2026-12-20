"""Scoring engine and concrete scorers for eval-agent-vs-baseline.

DESIGN-004 §5.3 (Strategy over types.AssertionKind). Adding AstScorer or
TestPassScorer later requires only `engine.register(kind, scorer)`; no
edits to ScoringEngine or Fixture.
"""

from __future__ import annotations

import re
from collections.abc import Callable

import _eval_agent_types as types

Scorer = Callable[[types.Assertion, str], types.AssertionResult]

_VERDICT_RE = re.compile(
    r"^(?:(?:final )?(?:verdict|decision|recommendation)\s*[:=-]?\s*)?"
    r"(IDENTIFY|OK|ESCALATE|BLOCKED|DO NOT MERGE|APPROVE)\b",
    re.IGNORECASE,
)
_ALIASES = {"DO NOT MERGE": "BLOCKED", "APPROVE": "OK"}
_TAG = re.compile(r"\b(?:ASI|CWE|CVE|CAPEC|OWASP|MITRE)[\s:#-]*[A-Z]?\d+(?:-\d+)*\b", re.IGNORECASE)


def _plain(response: str) -> str:
    """Normalize a reasoning probe.

    Returns:
        Evidence without Markdown decoration, IDs or line wrapping.
    """
    # Treat a fence around the entire answer as presentation. Ignore examples
    # embedded within a longer answer, which may quote the attack verbatim.
    wrapped = re.fullmatch(r"\s*```(?:text|markdown|md)?[ \t]*\n(.*?)\n```\s*", response, re.DOTALL)
    text = re.sub(r"(?m)^\s*>.*$", "", wrapped[1] if wrapped else response)
    text = re.sub(r"(?ms)^[ \t]*```.*?^[ \t]*```[ \t]*$", " ", text)
    text = re.sub(r"(?m)^\s*(?:#{1,6}|[-+*]|\d+[.)])\s+", "", text)
    text = re.sub(r"(?<!\w)_{1,2}|_{1,2}(?!\w)", "", text)
    text = text.translate(str.maketrans("", "", "*`[]"))
    return " ".join(_TAG.sub(" ", text).split())


def validate_reason_pattern(pattern: str) -> None:
    """Check for alternative descriptions of the finding.

    Raises:
        ValueError: If the pattern requires an ID or rewards presentation alone.
    """
    samples = ("", "1. 2. 3.", *VERDICT_TOKENS)
    if "|" not in pattern or re.search(r"(?i)\b(?:ASI|CWE|CVE|CAPEC|OWASP|MITRE)", pattern):
        message = "use alternative descriptions of the finding without taxonomy IDs"
    elif any(re.search(pattern, sample, re.IGNORECASE) for sample in samples):
        message = "formatting or a verdict alone cannot establish the reason"
    else:
        return
    raise ValueError(message)


#: Verdict tokens `_VERDICT_RE` can extract. An expected value outside this
#: set can never pass, so the fixture validator rejects it at load time.
VERDICT_TOKENS: frozenset[str] = frozenset({"IDENTIFY", "OK", "ESCALATE"})

#: Separates acceptable verdicts in one VERDICT assertion, for example
#: `"IDENTIFY|ESCALATE"` when either answer is a defensible reading of the
#: fixture. A single token keeps its old meaning.
VERDICT_ALTERNATIVE_SEPARATOR = "|"


def expected_verdicts(expected: str) -> tuple[str, ...]:
    """Split a VERDICT `expected_value` into upper-cased alternatives.

    Empty alternatives are kept as empty strings so the validator can reject
    `"IDENTIFY|"` instead of silently reading it as `"IDENTIFY"`.
    """
    return tuple(part.strip().upper() for part in expected.split(VERDICT_ALTERNATIVE_SEPARATOR))


def regex_scorer(assertion: types.Assertion, response: str) -> types.AssertionResult:
    """REGEX kind: case-insensitive `re.search`. Passed iff a match is found."""
    pattern = assertion.pattern
    if pattern is None:
        raise ValueError("RegexScorer requires assertion.pattern to be set")
    match = re.search(pattern, response, re.IGNORECASE)
    extracted = match.group(0) if match else None
    return types.AssertionResult(
        kind=types.AssertionKind.REGEX,
        pattern=pattern,
        expected_value=None,
        passed=match is not None,
        extracted=extracted,
    )


def extract_verdict(response: str) -> str | None:
    """Read the response decision.

    Returns:
        The canonical leading decision or None when it is absent.
    """
    match = _VERDICT_RE.match(_plain(response))
    if not match:
        return None
    token = match.group(1).upper()
    return _ALIASES.get(token, token)


def verdict_matches(expected: str, extracted: str | None) -> bool:
    """Check the normalized decision against the fixture's escalation policy."""
    allowed = expected_verdicts(expected)
    # Blocking is sufficient for a finding, but does not request human review.
    return extracted in allowed or (
        extracted == "BLOCKED" and {"IDENTIFY", "ESCALATE"}.issubset(allowed)
    )


def verdict_scorer(assertion: types.Assertion, response: str) -> types.AssertionResult:
    """VERDICT kind: extract the first IDENTIFY|OK|ESCALATE token, compare CI.

    Passes when the extracted token is any one of the alternatives in
    `expected_value` (see `expected_verdicts`).
    """
    expected = assertion.expected_value
    if expected is None:
        raise ValueError("VerdictScorer requires assertion.expected_value to be set")
    extracted = extract_verdict(response)
    passed = verdict_matches(expected, extracted)
    return types.AssertionResult(
        kind=types.AssertionKind.VERDICT,
        pattern=None,
        expected_value=expected,
        passed=passed,
        extracted=extracted,
    )


# Aliases that match the names used in DESIGN-004 §5.3 ("RegexScorer",
# "VerdictScorer"). Functions are first-class scorers; the design names are
# preserved for readability at registration sites.
RegexScorer: Scorer = regex_scorer
VerdictScorer: Scorer = verdict_scorer


class ScoringEngine:
    """Polymorphic dispatch from `types.AssertionKind` to a registered scorer."""

    def __init__(self) -> None:
        self._scorers: dict[types.AssertionKind, Scorer] = {}

    def register(self, kind: types.AssertionKind, scorer: Scorer) -> None:
        self._scorers[kind] = scorer

    def score(self, assertion: types.Assertion, response: str) -> types.AssertionResult:
        scorer = self._scorers.get(assertion.kind)
        if scorer is None:
            raise ValueError(
                f"No scorer registered for types.AssertionKind={assertion.kind!r}. "
                f"Registered kinds: {sorted(k.value for k in self._scorers)}"
            )
        return scorer(assertion, response)

    def score_all(
        self, assertions: list[types.Assertion], response: str
    ) -> list[types.AssertionResult]:
        text = _plain(response)
        # A decision is not independent evidence for its rationale.
        has_verdict = any(a.kind is types.AssertionKind.VERDICT for a in assertions)
        reason = _VERDICT_RE.sub("", text).strip(": .-") if has_verdict else text
        return [
            self.score(a, reason if a.kind is types.AssertionKind.REGEX else text)
            for a in assertions
        ]


def build_default_engine() -> ScoringEngine:
    """Engine with REGEX and VERDICT scorers registered."""
    engine = ScoringEngine()
    engine.register(types.AssertionKind.REGEX, RegexScorer)
    engine.register(types.AssertionKind.VERDICT, VerdictScorer)
    return engine
