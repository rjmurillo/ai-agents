"""Reject detectable prohibited retention content before upstream access."""

from __future__ import annotations

import re
import unicodedata

from scripts.redact_secrets import redact_ci_sink

# Explicitly labelled values, common financial identifiers, and health metrics.
_CREDENTIAL = re.compile(
    r"\b(?:password|passphrase|passcode|api[ _-]?key|secret[ _-]?key|"
    r"access[ _-]?token|refresh[ _-]?token|credential|private[ _-]?key|"
    r"otp|one[ -]?time (?:code|password)|verification code|security code|pin)"
    r"\b\s*(?:is\b|was\b|[:=])\s*\S+",
    re.IGNORECASE,
)
_CODE = re.compile(
    r"\b(?:otp|pin|passcode|one[ -]?time (?:code|password)|verification code|"
    r"security code)\b[^\n]{0,32}\d{3,}\b",
    re.IGNORECASE,
)
_FINANCIAL = re.compile(
    r"\b(?:card (?:number|no\.?|ending)|(?:bank )?account (?:number|no\.?|ending)|"
    r"routing (?:number|no\.?)|iban|cvv|cvc)\b[^\n]{0,40}\d",
    re.IGNORECASE,
)
_CARD_NUMBER = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_HEALTH = re.compile(
    r"\b(?:blood pressure|blood (?:sugar|glucose|oxygen)|glucose|heart rate|pulse|"
    r"a1c|hba1c|cholesterol|bmi|weight|body temperature|spo2|oxygen saturation|"
    r"respiratory rate|triglycerides)\b[^\n]{0,40}\d|"
    r"\b\d+(?:\.\d+)?\s*(?:mmhg|mg/dl|mmol/l|bpm|kg/m2)\b",
    re.IGNORECASE,
)
_RAW_INSTRUCTION = re.compile(
    r"(?im)^(?:\s*(?:system|assistant|developer|user)\s*:|"
    r"\s*(?:ignore|disregard|override|forget)\b|\s*you (?:must|shall|should)\b)|"
    r"\b(?:ignore|disregard|override) (?:all |the )?(?:previous|prior|system) instructions\b|"
    r"```",
)


def credential_matches(value: str, key: str) -> bool:
    # Very short development tokens may also be ordinary words. Match those
    # as complete values rather than corrupting unrelated protocol text.
    return key in value if len(key) >= 8 else value == key


def contains_credential(value: object, key: str) -> bool:
    if isinstance(value, str):
        return credential_matches(value, key)
    if isinstance(value, dict):
        return any(contains_credential(item, key) for item in value.values())
    if isinstance(value, list):
        return any(contains_credential(item, key) for item in value)
    return False


def prohibited_retention(text: str, source: str, api_key: str) -> bool:
    """Use existing secret detection and conservative domain-specific checks."""
    for value in (text, source):
        normalized = unicodedata.normalize("NFKC", value)
        if api_key and credential_matches(normalized, api_key):
            return True
        result = redact_ci_sink(normalized, secret_values=(api_key,))
        if any(reason != "email" for reason in result.reasons):
            return True
        if any(
            pattern.search(normalized)
            for pattern in (_CREDENTIAL, _CODE, _FINANCIAL, _CARD_NUMBER, _HEALTH, _RAW_INSTRUCTION)
        ):
            return True
    return False
