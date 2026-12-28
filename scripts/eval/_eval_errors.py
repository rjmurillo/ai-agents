"""Stable exception identities shared by script-style eval modules."""

from __future__ import annotations


class MalformedProviderMetadataError(RuntimeError):
    """A provider returned metadata that cannot be recorded truthfully."""


class GatewayUnusableError(RuntimeError):
    """The Claude gateway cannot carry this run: half a pair, a bad URL, or no answer.

    The cause is the operator's setup, so the same call fails the same way. A
    retry loop reads this type as not transient. The message names the
    variables and the host, never a token.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)


class TemperatureDeprecatedError(RuntimeError):
    """The model rejected `temperature` as HTTP 400 `"temperature" is deprecated
    for this model`.

    Raised by a transport's response-reading layer so the caller can retry
    once without `temperature`, per `_eval_common.call_with_temperature_fallback`.
    Carries a fixed message; the provider-controlled body text is never
    attached, matching the redaction policy the rest of this module follows.
    """

    def __init__(self) -> None:
        super().__init__("temperature is deprecated for this model")


class SpendCeilingReachedError(Exception):
    """The next request could exceed the invocation's spend ceiling."""

    def __init__(self) -> None:
        super().__init__("remaining funds cannot cover the next request")
